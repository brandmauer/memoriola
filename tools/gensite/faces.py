"""Метки лиц из XMP: сопоставление имён с людьми, подтверждение, обрезка лиц для аватаров, очередь имён."""
import csv
import io
import os
import re
from collections import Counter

from . import textio

ASPECT = 0.774            # соотношение сторон аватаров (ширина к высоте)
OK = {"подтверждено", "подтвердить", "ok", "да", "confirmed", "yes"}
OUT = {"отклонено", "нет", "вне родословной", "reject", "rejected", "no"}


def norm(s):
    s = (s or "").casefold().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def read_aliases(path):
    """name_aliases.csv: Имя в метке; ID; Коллекция; Статус (подтверждено или отклонено)."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    first = True
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("имя" in r[0].lower() or "name" in r[0].lower()):
            first = False
            continue
        first = False
        r = [x.strip() for x in r] + [""] * 4
        st = r[3].lower() or ("подтверждено" if r[1] else "отклонено")
        status = "ok" if st in OK else "out" if st in OUT else ""
        if status and r[0]:
            rows.append((norm(r[0]), r[1].strip("@ "), r[2], status))
    return rows


def _tokens(model):
    out = {}
    for p in model.persons.values():
        sets = []
        for n in p.names:
            s = set(norm("%s %s" % (n["given"], n["surname"])).split())
            if s:
                sets.append(s)
        out[p.id] = sets
    return out


def crop(face, W, H):
    """Прямоугольник аватара вокруг лица -> (масштаб %, смещение x %, смещение y %) для CSS background."""
    if not (W and H and face.get("w")):
        return None
    fw, fh = face["w"] * W, face["h"] * H
    cx, cy = (face["x"] + face["w"] / 2) * W, (face["y"] + face["h"] / 2) * H
    ch = max(fh * 2.6, fw * 1.9 / ASPECT)
    cw = ch * ASPECT
    if cw > W:
        cw, ch = W, W / ASPECT
    if ch > H:
        ch, cw = H, H * ASPECT
    x0 = min(max(cx - cw / 2, 0), W - cw)
    y0 = min(max(cy + 0.12 * ch - ch / 2, 0), H - ch)
    return (round(W / cw * 100, 2), round(x0 / (W - cw) * 100, 2) if W > cw else 0, round(y0 / (H - ch) * 100, 2) if H > ch else 0)


def apply(model, items, rev, aliases, show_unconfirmed=True):
    """Сопоставляет имена из меток с людьми. Возвращает список имён (для страницы и очереди подтверждения)."""
    by_id = {p.id: p for p in model.persons.values()}
    by_xref = {(p.xref or "").strip("@"): p for p in model.persons.values()}
    tok = _tokens(model)
    names, cache = {}, {}

    def resolve(name, coll):
        n = norm(name)
        for an, pid, col, st in aliases:
            if an == n and (not col or col.casefold() == coll.casefold()):
                p = by_id.get(pid) or by_xref.get(pid)
                return (p.id, "подтверждено", []) if st == "ok" and p else (None, "вне родословной", [])
        key = (n, coll)
        if key in cache:
            return cache[key]
        ft = set(n.split())
        res = (None, "нет", [])
        if len(ft) >= 2:
            exact = [pid for pid, ss in tok.items() if any(ft == s for s in ss)]
            part = [pid for pid, ss in tok.items() if any(ft < s or (s < ft and len(s) >= 2) for s in ss)] if not exact else []
            cand = exact or part
            if len(cand) == 1:
                res = (cand[0], "предположение", cand)
            elif cand:
                res = (None, "неоднозначно", cand)
        cache[key] = res
        return res

    for it in items:
        for f in it["faces"]:
            pid, status, cand = resolve(f["name"], it["collection"])
            f["pid"], f["status"], f["cand"] = pid, status, cand
            n = names.setdefault(norm(f["name"]), {"name": f["name"], "variants": Counter(), "items": [], "pid": pid, "status": status, "cand": cand, "colls": set()})
            n["variants"][f["name"]] += 1
            n["items"].append((it, f))
            n["colls"].add(it["collection"])
            if pid and (status == "подтверждено" or show_unconfirmed):
                p = by_id[pid]
                if it not in p.media_items:
                    p.media_items.append(it)
                    rev.setdefault(it["path"], []).append(p)
    for n in names.values():
        n["name"] = n["variants"].most_common(1)[0][0]
    # аватар из лица для тех, у кого нет фото в GEDCOM
    best = {}
    for n in names.values():
        for it, f in n["items"]:
            if f.get("pid") and f["x"] is not None and it["w"] and it["h"] and (f["status"] == "подтверждено" or show_unconfirmed):
                score = (f["status"] == "подтверждено", f["w"] * f["h"])
                if f["pid"] not in best or score > best[f["pid"]][0]:
                    best[f["pid"]] = (score, it, f)
    for pid, (_, it, f) in best.items():
        p = by_id[pid]
        if not getattr(p, "portrait", None):
            c = crop(f, it["w"], it["h"])
            if c:
                p.crop = (it["path"],) + c
    return sorted(names.values(), key=lambda n: (-len(n["items"]), n["name"].casefold()))


def queue_rows(model, names):
    by_id = {p.id: p for p in model.persons.values()}
    rows = []
    for n in names:
        if n["status"] == "подтверждено":
            continue
        cand = [by_id[c] for c in n["cand"] if c in by_id]
        rows.append([n["name"], len(n["items"]), n["status"], " ".join(c.id for c in cand),
                     "; ".join("%s (%s)" % (c.name, c.years()) for c in cand), ", ".join(sorted(x for x in n["colls"] if x)),
                     n["items"][0][0]["path"]])
    return rows
