"""Приватность: данные о живых людях скрываются в модели, в поиске, в таблицах и в GEDCOM для экспорта.

Живым считается человек без даты смерти, родившийся не раньше чем privacy_years лет назад (при privacy_unknown = yes ещё и без даты рождения).
Исключения: project/privacy.csv (ID; скрыть или показать)."""
import csv
import datetime
import io
import re
from . import textio

HIDE = {"скрыть", "скрыт", "hide", "да", "yes", "1"}
SHOW = {"показать", "показ", "show", "нет", "no", "0"}


def read_overrides(path):
    out = {}
    if not path:
        return out
    try:
        text = textio.read_text(path).text
    except OSError:
        return out
    for r in csv.reader(io.StringIO(text), delimiter=";"):
        r = [x.strip() for x in r] + ["", ""]
        k, v = r[0].strip("@ "), r[1].lower()
        if k and v in HIDE:
            out[k] = True
        elif k and v in SHOW:
            out[k] = False
    return out


def _year(ev):
    try:
        d = ev.date
        return int(d["year"]) if d and d.get("year") else None
    except (AttributeError, TypeError, ValueError):
        return None


def living(model, years=100, unknown=False, overrides=None, now=None):
    """Множество id людей, данные которых скрываются."""
    now = now or datetime.date.today().year
    ov = overrides or {}
    out = set()
    for p in model.persons.values():
        o = ov.get(p.id, ov.get((p.xref or "").strip("@")))
        if o is not None:
            if o:
                out.add(p.id)
            continue
        if p.death:
            continue
        b = _year(p.birth) if p.birth else None
        if b is None:
            if unknown:
                out.add(p.id)
        elif b > now - years:
            out.add(p.id)
    return out


def placeholder(p, mode="initials"):
    """(имя, фамилия) для замены: инициалы или общая подпись."""
    if mode != "initials":
        return "Живой человек", ""
    n = p.names[0] if p.names else {}
    ini = lambda s: " ".join(w[0].upper() + "." for w in re.split(r"[\s\-]+", s or "") if w)
    g, s = ini(n.get("given")), ini(n.get("surname"))
    return (g or "Живой", s) if (g or s) else ("Живой человек", "")


def apply(model, ids, mode="initials"):
    """Заменяет данные живых людей заглушкой. Возвращает {"ids", "refs", "xrefs"} для медиа и GEDCOM."""
    info = {"ids": set(ids), "refs": [], "xrefs": {}}
    objs = {p.id: p for p in model.persons.values() if p.id in ids}
    for p in objs.values():
        info["refs"] += list(p.media)
        g, s = placeholder(p, mode)
        info["xrefs"][p.xref] = (g, s)
        p.names = [{"given": g, "surname": s, "prefix": "", "suffix": "", "nick": "", "type": "", "disp": (g + " " + s).strip()}]
        p.events, p.notes, p.cites, p.media, p.media_prim = [], [], [], [], ""
        p.private = True
    hidden = set(objs.values())

    def priv_owner(o):
        if o in hidden:
            return True
        return any(x in hidden for x in (getattr(o, "husb", None), getattr(o, "wife", None)))

    for f in model.families.values():
        if priv_owner(f):
            f.events, f.notes, f.cites = [], [], []
    for pl in list(model.places.values()):
        pl.uses = [(o, e) for o, e in pl.uses if not priv_owner(o)]
        if not pl.uses:
            del model.places[next(k for k, v in model.places.items() if v is pl)]
    for s in model.sources.values():
        s.cites = [(o, pg) for o, pg in s.cites if not priv_owner(o)]
    return info


def filter_media(items, info, idents, faces, media, mode="hide"):
    """Файлы с живыми людьми: из GEDCOM (OBJE) и по меткам лиц XMP. hide: файл убирается с сайта, keep: убираются только метки лиц."""
    by_path = {it["path"].lower(): it for it in items}
    by_name = {}
    for it in items:
        by_name.setdefault(it["name"].lower(), []).append(it)
    drop = set()
    for ref in info["refs"]:
        it = media.resolve(ref, by_path, by_name)
        if it is not None:
            drop.add(it["path"])
    labels = 0
    for it in items:
        keep = []
        for f in it["faces"]:
            cand, _top = faces.best_persons(f["name"], idents)
            if any(c in info["ids"] for c in cand):
                labels += 1
                if mode == "hide":
                    drop.add(it["path"])
                continue
            keep.append(f)
        it["faces"] = keep if mode != "hide" else it["faces"]
    kept = [it for it in items if it["path"] not in drop] if mode == "hide" else items
    return kept, len(drop) if mode == "hide" else 0, labels


_LINE = re.compile(r"^(\d+)\s+(?:(@[^@\s]+@)\s+)?([A-Za-z0-9_]+)(?:[ \t](.*))?$")
_PTR = re.compile(r"^@[^@\s]+@$")
_FAM_KEEP = {"HUSB", "WIFE", "CHIL"}
_INDI_KEEP = {"SEX", "FAMC", "FAMS"}


def sanitize_gedcom(text, info):
    """GEDCOM для экспорта: у живых остаются имя-заглушка, пол и семейные связи; у их семей нет событий, заметок и источников."""
    xr = info["xrefs"]
    recs, cur = [], None
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not raw.strip():
            continue
        m = _LINE.match(raw.strip())
        if m and m.group(1) == "0":
            cur = {"x": m.group(2) or "", "t": m.group(3).upper(), "lines": [(0, "", m.group(3), m.group(4) or "", raw.rstrip())]}
            recs.append(cur)
        elif cur is not None:
            lv = int(m.group(1)) if m else 9
            cur["lines"].append((lv, m.group(2) or "" if m else "", m.group(3).upper() if m else "", (m.group(4) or "") if m else "", raw.rstrip()))
    byx = {r["x"]: r for r in recs if r["x"]}

    def fam_private(r):
        return any(l[2] in ("HUSB", "WIFE") and l[3] in xr for l in r["lines"][1:] if l[0] == 1)

    out = []
    for r in recs:
        ls = r["lines"]
        if r["t"] == "INDI" and r["x"] in xr:
            g, s = xr[r["x"]]
            keep, skip = [ls[0], (1, "", "NAME", "", "1 NAME %s /%s/" % (g, s))], False
            for l in ls[1:]:
                if l[0] == 1:
                    skip = l[2] not in _INDI_KEEP
                if not skip:
                    keep.append(l)
            out.append((r, keep))
        elif r["t"] == "FAM" and fam_private(r):
            keep, skip = [ls[0]], False
            for l in ls[1:]:
                if l[0] == 1:
                    skip = l[2] not in _FAM_KEEP
                if not skip:
                    keep.append(l)
            out.append((r, keep))
        else:
            out.append((r, ls))
    used = set()
    for r, ls in out:
        if r["t"] in ("NOTE", "OBJE"):
            continue
        for l in ls[1:]:
            if _PTR.match(l[3]):
                used.add(l[3])
    lines = []
    for r, ls in out:
        if r["t"] in ("NOTE", "OBJE") and r["x"] and r["x"] not in used:
            continue
        lines += [l[4] for l in ls]
    return "\n".join(lines) + "\n"
