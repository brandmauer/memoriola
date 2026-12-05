"""Карта и KML: координаты мест из GEDCOM и KML, ручные соответствия, данные для страницы «Места»."""
import csv
import io
import json
import os
import functools
import math
import re
import zipfile
import xml.etree.ElementTree as ET

from . import mapfetch, offmap, textio

CATS = {"b": ("Рождения", "#2F6DB5"), "r": ("Жительство", "#C2761B"), "m": ("Браки", "#C23B6B"),
        "d": ("Захоронения", "#5F6B7A"), "o": ("Другое", "#3A8C5C")}
TAG_CAT = {"BIRT": "b", "CHR": "b", "BAPM": "b", "RESI": "r", "MARR": "m", "DEAT": "d", "BURI": "d", "CREM": "d"}
CAT_ORDER = "brmdo"

# Грубый контур России (lon, lat) для офлайн-режима. Настоящую карту положите в project/offline_map.geojson
RU_OUTLINE = [[30, 70], [41, 67], [44, 68.7], [60, 69.5], [70, 73], [80, 73.5], [95, 76], [112, 74], [130, 71.5], [150, 71],
              [170, 69.5], [180, 68.5], [180, 65], [170, 60], [163, 59], [158, 53], [156, 51], [155, 57], [143, 59], [137, 54],
              [141, 52], [140, 48], [135, 43], [131, 42.5], [131, 48], [127, 50], [119, 53], [116, 50], [108, 50], [98, 50.5],
              [87, 49], [80, 51], [70, 55], [61, 51], [50, 51], [47, 45], [47, 42], [40, 43.5], [38, 47], [40, 49], [35, 52],
              [32, 53], [31, 56], [28, 58], [28, 60], [30, 62], [30, 65]]


def norm(s):
    s = (s or "").casefold().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def _tag(e):
    return e.tag.rsplit("}", 1)[-1]


def _coords(text):
    """Строка coordinates KML (lon,lat[,alt] через пробелы; допустимы пробелы после запятых) -> [(lat, lon)]."""
    pts = []
    for tup in re.sub(r"\s*,\s*", ",", (text or "").strip()).split():
        parts = tup.split(",")
        try:
            pts.append((float(parts[1]), float(parts[0])))     # KML хранит lon,lat
        except (IndexError, ValueError):
            continue
    return pts


def _gxcoord(text):
    """gx:coord: «lon lat alt» через пробел -> (lat, lon) или None."""
    p = (text or "").split()
    try:
        return (float(p[1]), float(p[0]))
    except (IndexError, ValueError):
        return None


def _simplify(pts, n=250):
    """Линия для карты: не больше n точек (равномерно, первая и последняя сохраняются), координаты до 5 знаков (около 1 м)."""
    pts = [(round(a, 5), round(b, 5)) for a, b in pts]
    if len(pts) > n:
        step = (len(pts) - 1) / (n - 1)
        pts = [pts[int(round(i * step))] for i in range(n)]
    return [[a, b] for a, b in pts]


def _km(pts):
    t = 0.0
    for (a1, o1), (a2, o2) in zip(pts, pts[1:]):
        p1, p2 = math.radians(a1), math.radians(a2)
        h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(o2 - o1) / 2) ** 2
        t += 12742 * math.asin(min(1, math.sqrt(h)))
    return t


_BAD_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BAD_AMP = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")


def _xml_root(data):
    """Байты -> корень XML. Терпимо к BOM, пробелам перед <?xml, любой кодировке (UTF-8, UTF-16, cp1251), &nbsp; и лишнему «&»."""
    text = textio.decode_bytes(data).text.lstrip("\ufeff \t\r\n")
    text = re.sub(r"^<\?xml[^>]*\?>", "", text)
    text = _BAD_AMP.sub("&amp;", _BAD_CTRL.sub("", text))
    return ET.fromstring(text)


def _unzip_kml(data, base):
    """KMZ -> байты основного .kml (doc.kml, иначе первый .kml)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".kml")]
        if not names:
            return None
        names.sort(key=lambda n: (n.lower() != "doc.kml", "/" in n, n.lower()))
        return z.read(names[0])


def _strip_tags(s):
    return re.sub(r"<[^>]+>", "", s or "")


def _kml_regex(text, base):
    """Запасной разбор KML регулярными выражениями, если XML повреждён."""
    points, errors = [], []
    for m in re.finditer(r"(?is)<Placemark\b.*?</Placemark>", text):
        blk = m.group(0)
        nm = re.search(r"(?is)<name[^>]*>(.*?)</name>", blk)
        ds = re.search(r"(?is)<description[^>]*>(.*?)</description>", blk)
        cs = []
        for c in re.finditer(r"(?is)<coordinates[^>]*>(.*?)</coordinates>", blk):
            cs += _coords(c.group(1))
        if not cs:
            continue
        name = re.sub(r"(?is)<!\[CDATA\[(.*?)\]\]>", r"\1", nm.group(1)).strip() if nm else ""
        desc = re.sub(r"(?is)<!\[CDATA\[(.*?)\]\]>", r"\1", ds.group(1)).strip() if ds else ""
        pt = {"name": name or "Без названия", "lat": round(sum(c[0] for c in cs) / len(cs), 6), "lon": round(sum(c[1] for c in cs) / len(cs), 6),
              "folder": "", "desc": desc}
        if len(cs) > 1:
            pt["line"] = _simplify(cs)
        points.append(pt)
    if points:
        errors.append("%s: XML повреждён, метки прочитаны упрощённым способом" % base)
    return points, errors


_BLANK = re.compile(r"^\s*(untitled(\s+(layer|map|folder|document))?(\s*\(?\d+\)?)?|new\s+layer|слой\s+без\s+(названия|имени)(\s*\d+)?|без\s+названия|безымянн\w+(\s+слой)?)\s*$", re.I)


def blank_name(t):
    """Служебное имя слоя («Untitled layer», «Слой без названия»): его не показываем."""
    return bool(_BLANK.match(t or ""))


def parse_kml(path):
    """-> (точки [{name, lat, lon, folder, desc, line?}], ошибки). Понимает .kml и .kmz, Folder, Point, линии, полигоны, MultiGeometry, gx:Track.
    Метка без имени получает название папки или «Без названия»."""
    points, errors = [], []
    base = os.path.basename(path)
    try:
        with open(path, "rb") as f:
            data = f.read()
        if path.lower().endswith(".kmz") or data[:2] == b"PK":
            data = _unzip_kml(data, base)
            if data is None:
                return [], ["%s: в архиве нет .kml" % base]
    except (OSError, zipfile.BadZipFile) as e:
        return [], ["%s: не прочитан (%s)" % (base, e)]
    try:
        root = _xml_root(data)
    except (ET.ParseError, ValueError) as e:
        pts, errs = _kml_regex(textio.decode_bytes(data).text, base)
        return pts, (errs if pts else ["%s: не прочитан (%s)" % (base, e)])

    def kids(el, name):
        return [c for c in el if _tag(c) == name]

    def ext_desc(ch):
        rows = []
        for n in ch.iter():
            if _tag(n) == "Data":
                v = next((c.text for c in n if _tag(c) == "value" and c.text and c.text.strip()), "")
                if v:
                    rows.append("%s: %s" % (n.get("name") or "", v.strip()))
            elif _tag(n) == "SimpleData" and n.text and n.text.strip():
                rows.append("%s: %s" % (n.get("name") or "", n.text.strip()))
        return "\n".join(rows)

    def walk(el, folder):
        for ch in el:
            t = _tag(ch)
            if t in ("Folder", "Document"):
                nm = next((c.text for c in ch if _tag(c) == "name" and c.text), "")
                nm = (nm or "").strip()
                walk(ch, folder if (not nm or blank_name(nm)) else nm)
            elif t == "Placemark":
                name = next((c.text.strip() for c in ch if _tag(c) == "name" and c.text and c.text.strip()), "")
                desc = next((c.text.strip() for c in ch if _tag(c) == "description" and c.text and c.text.strip()), "") or ext_desc(ch)
                cs, single = [], 0
                for node in ch.iter():
                    nt = _tag(node)
                    if nt == "coordinates":
                        got = _coords(node.text)
                        cs += got
                        single += 1 if len(got) == 1 else 2 if got else 0
                    elif nt == "coord":
                        g = _gxcoord(node.text)
                        if g:
                            cs.append(g)
                            single += 2
                if not cs:
                    errors.append("%s: метка без координат (%s)" % (base, name or "без имени"))
                    continue
                lat, lon = sum(c[0] for c in cs) / len(cs), sum(c[1] for c in cs) / len(cs)
                if abs(lat) > 90 or abs(lon) > 180:
                    errors.append("%s: неверные координаты у «%s»" % (base, name or "без имени"))
                    continue
                pt = {"name": name or folder or "Без названия", "lat": round(lat, 6), "lon": round(lon, 6), "folder": folder, "desc": desc}
                if len(cs) > 1 and single > 1:                   # линия, контур или трек: рисуется на карте
                    pt["line"] = _simplify(cs)
                points.append(pt)

    walk(root, "")
    if _tag(root) == "Placemark":                        # корень без обёртки kml
        holder = ET.Element("kml")
        holder.append(root)
        walk(holder, "")
    if not points and not errors:
        errors.append("%s: в файле нет меток, треков и маршрутов" % base)
    return points, errors


def parse_gpx(path):
    """GPX -> (точки [{name, lat, lon, folder, desc, line?}], ошибки). Путевые точки (wpt) как есть; треки (trk) и маршруты (rte):
    точка в начале, вся линия рисуется на карте, в описании длина и число точек. Работает с GPX 1.0 и 1.1, любой кодировкой."""
    points, errors = [], []
    base = os.path.basename(path)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        return [], ["%s: не прочитан (%s)" % (base, e)]
    try:
        root = _xml_root(data)
    except (ET.ParseError, ValueError) as e:
        pts = []
        text = textio.decode_bytes(data).text
        for m in re.finditer(r"(?is)<wpt\b([^>]*)>(.*?)</wpt>", text):
            la, lo = re.search(r'lat\s*=\s*["\']([^"\']+)', m.group(1)), re.search(r'lon\s*=\s*["\']([^"\']+)', m.group(1))
            nm = re.search(r"(?is)<name[^>]*>(.*?)</name>", m.group(2))
            try:
                pts.append({"name": _strip_tags(nm.group(1)).strip() if nm else "Без названия", "lat": round(float(la.group(1)), 6),
                            "lon": round(float(lo.group(1)), 6), "folder": "Путевые точки", "desc": ""})
            except (AttributeError, ValueError):
                continue
        for m in re.finditer(r"(?is)<(trk|rte)\b[^>]*>(.*?)</\1>", text):
            cs = []
            for p in re.finditer(r'(?is)<(?:trkpt|rtept)\b[^>]*?lat\s*=\s*["\']([^"\']+)["\'][^>]*?lon\s*=\s*["\']([^"\']+)', m.group(2)):
                try:
                    cs.append((float(p.group(1)), float(p.group(2))))
                except ValueError:
                    continue
            if cs:
                nm = re.search(r"(?is)<name[^>]*>(.*?)</name>", m.group(2))
                pt = {"name": _strip_tags(nm.group(1)).strip() if nm else ("Трек" if m.group(1).lower() == "trk" else "Маршрут"),
                      "lat": round(cs[0][0], 6), "lon": round(cs[0][1], 6), "folder": "Треки" if m.group(1).lower() == "trk" else "Маршруты",
                      "desc": "Длина около %.1f км, точек: %d" % (_km(cs), len(cs))}
                if len(cs) > 1:
                    pt["line"] = _simplify(cs)
                pts.append(pt)
        if pts:
            return pts, ["%s: XML повреждён, данные прочитаны упрощённым способом" % base]
        return [], ["%s: не прочитан (%s)" % (base, e)]

    def txt(el, *names):
        for c in el:
            if _tag(c) in names and c.text and c.text.strip():
                return c.text.strip()
        return ""

    def ll(el):
        try:
            a, o = float(el.get("lat")), float(el.get("lon"))
        except (TypeError, ValueError):
            return None
        return (a, o) if abs(a) <= 90 and abs(o) <= 180 else None

    for el in root.iter():
        t = _tag(el)
        if t == "wpt":
            c = ll(el)
            if not c:
                errors.append("%s: путевая точка без верных координат (%s)" % (base, txt(el, "name") or "без имени"))
                continue
            desc = [x for x in (txt(el, "desc"), txt(el, "cmt")) if x]
            if txt(el, "ele"):
                desc.append("Высота: %s м" % txt(el, "ele"))
            if txt(el, "time"):
                desc.append(txt(el, "time"))
            points.append({"name": txt(el, "name") or "Без названия", "lat": round(c[0], 6), "lon": round(c[1], 6), "folder": "Путевые точки", "desc": "\n".join(desc)})
        elif t in ("trk", "rte"):
            cs = []
            for node in el.iter():
                if _tag(node) in ("trkpt", "rtept"):
                    c = ll(node)
                    if c:
                        cs.append(c)
            if not cs:
                errors.append("%s: %s без точек (%s)" % (base, "трек" if t == "trk" else "маршрут", txt(el, "name") or "без имени"))
                continue
            nm = txt(el, "name") or ("Трек" if t == "trk" else "Маршрут")
            desc = [x for x in (txt(el, "desc"), txt(el, "cmt")) if x] + ["Длина около %.1f км, точек: %d" % (_km(cs), len(cs))]
            pt = {"name": nm, "lat": round(cs[0][0], 6), "lon": round(cs[0][1], 6), "folder": "Треки" if t == "trk" else "Маршруты", "desc": "\n".join(desc)}
            if len(cs) > 1:
                pt["line"] = _simplify(cs)
            points.append(pt)
    if not points and not errors:
        errors.append("%s: в файле нет точек, треков и маршрутов" % base)
    return points, errors


@functools.lru_cache(maxsize=64)
def _parse_geo_cached(path, mtime):
    return parse_gpx(path) if path.lower().endswith(".gpx") else parse_kml(path)


def parse_geo(path):
    """KML, KMZ или GPX -> (точки, ошибки). Результат кэшируется, один файл читается один раз за сборку."""
    try:
        mt = os.stat(path).st_mtime
    except OSError:
        mt = 0
    pts, errs = _parse_geo_cached(path, mt)
    return [dict(p) for p in pts], list(errs)


@functools.lru_cache(maxsize=64)
def _title_cached(path, mtime):
    base = os.path.splitext(os.path.basename(path))[0]
    try:
        with open(path, "rb") as f:
            data = f.read()
        if path.lower().endswith(".kmz") or data[:2] == b"PK":
            data = _unzip_kml(data, base)
        root = _xml_root(data)
    except (OSError, zipfile.BadZipFile, ET.ParseError, ValueError, TypeError):
        return base
    def own(el):
        t = next((c.text.strip() for c in el if _tag(c) == "name" and c.text and c.text.strip()), "")
        return "" if blank_name(t) else t
    if path.lower().endswith(".gpx"):
        md = next((c for c in root if _tag(c) == "metadata"), None)
        t = own(md) if md is not None else ""
        return t or own(root) or base
    node = root
    while node is not None and _tag(node) in ("kml", "Document", "Folder"):    # название карты: имя верхнего Document или Folder
        t = own(node)
        if t:
            return t
        node = next((c for c in node if _tag(c) in ("Document", "Folder")), None)
    return base


def geo_title(path):
    """Название карты внутри файла KML/KMZ/GPX (Document/name, metadata/name); нет названия: имя файла без расширения."""
    try:
        mt = os.stat(path).st_mtime
    except OSError:
        mt = 0
    return _title_cached(path, mt)


def read_overrides(path):
    """places_map.csv: Название в KML; Место в GEDCOM; Действие (add по умолчанию, remove отменяет сопоставление)."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    text = textio.read_text(path).text
    first = True
    for r in csv.reader(io.StringIO(text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("kml" in r[0].lower() or "назван" in r[0].lower()):
            first = False
            continue
        first = False
        if len(r) >= 2:
            act = (r[2].strip().lower() if len(r) > 2 else "add") or "add"
            rows.append((r[0].strip(), r[1].strip(), act))
    return rows


_ID_TOKEN = re.compile(r"(?<![^\W_])@?([A-Za-z]{1,4})0*([0-9]+)@?(?![^\W_])")


def _idkey(xref):
    """«I0007», «@I7@», «i7» -> ('i', 7); иначе None."""
    mt = _ID_TOKEN.fullmatch(str(xref or "").strip())
    return (mt.group(1).casefold(), int(mt.group(2))) if mt else None


def _name_targets(model, fname):
    """Номера людей и семей в ЛЮБОМ месте имени файла: «Д.Д.Рыков.I0007.kml», «Семья Булах.F0060.kml», «F12 маршрут.kml», «F1_F2_маршрут.kml».
    -> [('p', человек) или ('f', семья)] без повторов; I7, I0007 и @I7@ считаются одним номером."""
    idx = {}
    for kind, items in (("p", model.persons.values()), ("f", model.families.values())):
        for o in items:
            for x in (o.id, (o.xref or "").strip("@")):
                k = _idkey(x)
                if k:
                    idx.setdefault(k, [])
                    if (kind, o) not in idx[k]:
                        idx[k].append((kind, o))
    exact = {}
    for kind, items in (("p", model.persons.values()), ("f", model.families.values())):
        for o in items:
            for x in (o.id, (o.xref or "").strip("@")):
                if x:
                    exact.setdefault(x.casefold(), [])
                    if (kind, o) not in exact[x.casefold()]:
                        exact[x.casefold()].append((kind, o))
    stem, out = os.path.splitext(fname)[0], []
    for mt in _ID_TOKEN.finditer(stem):
        # точное совпадение номера важнее числового (I0007 и I7 разные люди, если в файле есть оба)
        hits = exact.get(mt.group(0).strip("@").casefold()) or idx.get((mt.group(1).casefold(), int(mt.group(2))), [])
        for hit in hits:
            if hit not in out:
                out.append(hit)
    return out


def _name_families(model, fname):
    return [o for kind, o in _name_targets(model, fname) if kind == "f"]


def _nk(s):
    """Имя для сравнения: без регистра, ё, знаков, слова «и», слова по алфавиту (порядок «Имя Фамилия» не важен)."""
    return " ".join(sorted(w for w in norm(s).split() if w not in ("и", "and")))


def read_family_map(path):
    """families_map.csv: Файл; Семья; Кому. Файл: имя .kml/.kmz/.gpx. Семья: номер (F12, @F12@) или имена супругов.
    Кому (необязательно): пусто или «все» (супруги и дети), «супруги», «дети»."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    first = True
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("файл" in r[0].lower() or "file" in r[0].lower()):
            first = False
            continue
        first = False
        if len(r) >= 2 and r[0].strip() and r[1].strip():
            rows.append((r[0].strip(), r[1].strip(), r[2].strip() if len(r) > 2 else ""))
    return rows


def _who(s):
    s = norm(s)
    if "дет" in s or "child" in s:
        return "c"
    if "супруг" in s or "родител" in s or "spous" in s or "parent" in s:
        return "s"
    return "a"


def _find_families(model, key):
    k = key.strip().strip("@").casefold()
    hit = [f for f in model.families.values() if f.id.casefold() == k or (f.xref or "").strip("@").casefold() == k]
    if hit:
        return hit
    nk = _nk(key)
    hit = []
    for f in model.families.values():
        names = {_nk(x.name) for x in (f.husb, f.wife) if x}
        if f.husb and f.wife:
            names.add(_nk(f.husb.name + " " + f.wife.name))
        if nk and nk in names:
            hit.append(f)
    return hit


def _find_people(model, key):
    k = key.strip().strip("@").casefold()
    hit = [p for p in model.persons.values() if p.id.casefold() == k or (p.xref or "").strip("@").casefold() == k]
    if not hit and _idkey(key):
        hit = [p for p in model.persons.values() if _idkey(p.id) == _idkey(key)]
    if hit:
        return hit
    nk = _nk(key)
    return [p for p in model.persons.values() if nk and _nk(p.name) == nk]


def _members(obj, kind, who):
    if kind == "p":
        return [obj]
    mem = []
    if who in ("a", "s"):
        mem += [x for x in (obj.husb, obj.wife) if x]
    if who in ("a", "c"):
        mem += list(obj.children)
    return mem


def bind_families(model, files, rows):
    """Привязывает файлы KML/KMZ/GPX к семьям и людям. Семья: файл виден на страницах супругов и детей и на странице семьи; человек: на его странице.
    Способы: строка в families_map.csv (семья или человек: номер или имя) или номер в ЛЮБОМ месте имени файла
    («Семья Булах.F0060.kml», «Д.Д.Рыков.I0007.kml», «F12 поездка.gpx», «F12_F22_маршрут.kml»).
    -> (данные для data/fgeo.js {ключ: {n: имя файла, p: точки}}, файлы, не идущие в сопоставление мест, сообщения, описание привязок).
    Каждому человеку и семье проставляются geo_keys и geo_files."""
    problems, fgeo, used, info, jobs, keys = [], {}, set(), [], [], {}
    by_name = {}
    for fp in files:
        by_name.setdefault(os.path.basename(fp).casefold(), []).append(fp)
    for fn, fam, who in rows:
        paths = by_name.get(os.path.basename(fn).casefold())
        if not paths:
            problems.append("families_map.csv: файл «%s» не найден (положите его в project)" % fn)
            continue
        fams = _find_families(model, fam)
        ppl = [] if fams else _find_people(model, fam)
        if not fams and not ppl:
            problems.append("families_map.csv: семья или человек «%s» не найдены (файл %s)" % (fam, fn))
        elif len(fams) + len(ppl) > 1:
            problems.append("families_map.csv: «%s» подходит к нескольким записям (%s), укажите номер (файл %s)" % (
                fam, ", ".join(x.id for x in fams + ppl), fn))
        elif fams:
            jobs.append((paths[0], "f", fams[0], _who(who)))
        else:
            jobs.append((paths[0], "p", ppl[0], "a"))
    for fp in files:
        if not any(j[0] == fp for j in jobs):
            for kind, obj in _name_targets(model, os.path.basename(fp)):
                jobs.append((fp, kind, obj, "a"))
    for fp, kind, obj, who in jobs:
        base = os.path.basename(fp)
        pts, errs = parse_geo(fp)
        problems += errs
        if not pts:
            continue
        used.add(fp)
        key = keys.setdefault(fp, "f%d" % len(keys))
        fgeo.setdefault(key, {"n": base, "t": geo_title(fp), "p": [[pt["name"], pt["lat"], pt["lon"], pt["folder"], pt["desc"]] + ([pt["line"]] if pt.get("line") else [])
                                               for pt in pts]})
        n = 0
        targets = _members(obj, kind, who) + ([obj] if kind == "f" else [])      # у семьи свои geo_keys: карта на странице семьи
        for p in targets:
            gk = p.__dict__.setdefault("geo_keys", [])
            if key not in gk:
                gk.append(key)
                p.__dict__.setdefault("geo_files", []).append(fgeo[key]["t"])
                n += 1
        info.append("%s: %s %s, привязок %d, точек %d" % (base, "семья" if kind == "f" else "человек", obj.id, n, len(pts)))
    return fgeo, used, problems, info


def assign(model, points, overrides=()):
    """Проставляет координаты местам без них. Возвращает (сопоставлено, неоднозначные, неиспользованные точки)."""
    idx = {}
    for pt in points:
        idx.setdefault(norm(pt["name"]), []).append(pt)
    used, ambiguous, matched = set(), [], 0
    banned = {(norm(a), norm(b)) for a, b, act in overrides if act in ("remove", "нет", "delete")}
    by_place = {norm(p.name): p for p in model.places.values()}
    for a, b, act in overrides:
        if act in ("remove", "нет", "delete"):
            continue
        pt, pl = idx.get(norm(a), [None])[0], by_place.get(norm(b))
        if pt and pl:
            pl.lat, pl.lon, pl.coord_src = pt["lat"], pt["lon"], "places_map.csv"
            used.add(id(pt))
            matched += 1
    for pl in model.places.values():
        if pl.lat is not None and pl.lon is not None:
            pl.coord_src = getattr(pl, "coord_src", "") or "GEDCOM"
            continue
        segs = [s.strip() for s in pl.name.split(",") if s.strip()]
        for key in dict.fromkeys([norm(pl.name)] + ([norm(segs[0]), norm(segs[-1])] if segs else [])):
            cand = [c for c in idx.get(key, []) if (key, norm(pl.name)) not in banned and (norm(c["name"]), norm(pl.name)) not in banned]
            if len(cand) == 1:
                pl.lat, pl.lon, pl.coord_src = cand[0]["lat"], cand[0]["lon"], "KML"
                used.add(id(cand[0]))
                matched += 1
                break
            if len(cand) > 1:
                ambiguous.append((pl.name, len(cand)))
                break
    return matched, ambiguous, [pt for pt in points if id(pt) not in used]


def _rings(geom, out):
    t = geom.get("type")
    if t == "Polygon":
        out += [[[round(x, 3), round(y, 3)] for x, y in ring] for ring in geom["coordinates"]]
    elif t == "MultiPolygon":
        for poly in geom["coordinates"]:
            _rings({"type": "Polygon", "coordinates": poly}, out)
    elif t == "GeometryCollection":
        for g in geom.get("geometries", []):
            _rings(g, out)
    elif t == "Feature":
        _rings(geom.get("geometry") or {}, out)
    elif t == "FeatureCollection":
        for f in geom.get("features", []):
            _rings(f, out)


def _pack_key(files, focus, km, zmax):
    import hashlib
    h = hashlib.sha1(("%s|%s|%s|%s" % (offmap.VERSION, km, zmax, sorted(focus or []))).encode("utf-8"))
    for fp in files:
        st = os.stat(fp)
        h.update(("%s|%d|%d" % (os.path.basename(fp), st.st_size, int(st.st_mtime))).encode("utf-8"))
    return h.hexdigest()


def _from_mapdata(folder, focus, km, zmax, max_mb=100.0):
    """project/mapdata/*.geojson: слои районов, лесов, воды, рек, мест. Результат кэшируется рядом с файлами."""
    files = sorted(os.path.join(folder, fn) for fn in os.listdir(folder)
                   if fn.lower().endswith((".geojson", ".json", ".geojsonl", ".geojsons")) and not fn.startswith(".") and not fn.endswith(".pack.json"))
    if not files:
        return None
    key = _pack_key(files, focus, km, "%s|%s" % (zmax, max_mb))
    cache = os.path.join(folder, ".offline_pack.cache")
    try:
        with open(cache, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("key") == key:
            return c["pack"]
    except (OSError, ValueError, KeyError):
        pass
    boxes = offmap.focus_boxes(focus, km) if focus else None
    limit = max_mb * 1048576
    for z in range(zmax, 7, -1):          # не помещается в лимит: убираем самые мелкие детали и пробуем снова
        pack = offmap.build_pack([(fp, "") for fp in files], boxes, z, log=lambda s: print("Офлайн-карта: " + s))
        size = len(offmap.dumps(pack))
        print("Офлайн-карта: размер %.1f МБ (лимит %.0f МБ)" % (size / 1048576.0, max_mb))
        if size <= limit:
            break
    try:
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"key": key, "pack": pack}, f, ensure_ascii=False, separators=(",", ":"))
    except OSError:
        pass
    return pack


def load_offline(folders, focus=None, km=40.0, zmax=12, fetch=False, fetch_km=25.0, russia=True, crimea=True, max_mb=100.0):
    """Офлайн-карта. Порядок поиска в каждой папке:
    offline_map.pack.json (готовый пакет tools/make_offline_map.py), папка mapdata/ (слои GeoJSON, собирается при сборке),
    offline_map.geojson (один файл; считается слоем регионов). Иначе грубый контур России.
    fetch: если своих данных нет, один раз скачать: Россию целиком (russia: области, крупные реки, озёра, города; Natural Earth)
    и район вокруг мест (fetch_km) из OpenStreetMap в mapdata/osm_auto.geojson. max_mb: предел размера карты в data/map.js.
    focus: список (широта, долгота) мест родословной: вокруг них (км) оставляется полная детальность."""
    for d in folders:
        if not d:
            continue
        try:
            p = os.path.join(d, "offline_map.pack.json")
            if os.path.isfile(p):
                pack = json.loads(textio.read_text(p).text)
                if pack.get("v") == offmap.VERSION:
                    return {"pack": pack, "rings": [], "placeholder": False, "source": "offline_map.pack.json", "zmax": pack.get("zmax", zmax)}
            md = os.path.join(d, "mapdata")
            legacy = any(os.path.isfile(os.path.join(d, fn)) for fn in ("offline_map.geojson", "offline_map.json"))
            own = os.path.isdir(md) and any(fn.lower().endswith((".geojson", ".json", ".geojsonl", ".geojsons")) and not mapfetch.is_auto(fn) and not fn.startswith(".")
                                            for fn in os.listdir(md))
            if fetch and d == folders[0] and not own and not legacy:
                os.makedirs(md, exist_ok=True)
                say = lambda s: print("Офлайн-карта: " + s)   # noqa: E731
                if russia:
                    mapfetch.fetch_country(md, crimea, log=say)
                if focus:
                    mapfetch.fetch(os.path.join(md, "osm_auto.geojson"), list(dict.fromkeys(focus)), fetch_km, log=say)
            if os.path.isdir(md):
                pack = _from_mapdata(md, focus, km, zmax, max_mb)
                if pack and (pack["L"] or pack["riv"] or pack["pl"]):
                    return {"pack": pack, "rings": [], "placeholder": False, "source": "mapdata", "zmax": zmax}
            for fn in ("offline_map.geojson", "offline_map.json"):
                p = os.path.join(d, fn)
                if os.path.isfile(p):
                    rings = []
                    _rings(json.loads(textio.read_text(p).text), rings)
                    if rings:
                        pack = offmap.build_pack([(p, "reg")], offmap.focus_boxes(focus, km) if focus else None, zmax, sea=True)
                        return {"pack": pack, "rings": rings, "placeholder": False, "source": fn, "zmax": zmax}
        except (ValueError, KeyError, TypeError, OSError):
            continue
    geom = {"type": "Polygon", "coordinates": [RU_OUTLINE + [RU_OUTLINE[0]]]}
    pack = offmap.build_pack([({"name": ""}, geom, "reg")], None, 7, sea=True)
    return {"pack": pack, "rings": [RU_OUTLINE + [RU_OUTLINE[0]]], "placeholder": True, "source": "", "zmax": 7}


def place_entry(pl):
    """Место для карты: координаты, категория, число упоминаний, до 12 людей."""
    counts, people, seen = {}, [], set()
    for owner, ev in pl.uses:
        c = TAG_CAT.get(ev.tag, "o")
        counts[c] = counts.get(c, 0) + 1
        for p in ([owner] if hasattr(owner, "sex") else [x for x in (getattr(owner, "husb", None), getattr(owner, "wife", None)) if x]):
            if p.id not in seen and len(people) < 12:
                seen.add(p.id)
                people.append([p.id, p.name, p.years()])
    dom = max(CAT_ORDER, key=lambda k: (counts.get(k, 0), -CAT_ORDER.index(k)))
    return {"id": pl.id, "name": pl.name, "lat": pl.lat, "lon": pl.lon, "cat": dom, "n": counts,
            "uses": len(pl.uses), "people": people, "src": getattr(pl, "coord_src", ""), "ap": 1 if getattr(pl, "coord_approx", False) else 0}


def map_data(model, cfg, offline):
    places = [place_entry(pl) for pl in model.places.values() if pl.lat is not None and pl.lon is not None]
    return {"places": places, "cats": {k: list(v) for k, v in CATS.items()}, "layers": cfg.get("maps", []), "keys": cfg.get("keys", {}),
            "light": cfg.get("map_light", "voyager"), "dark": cfg.get("map_dark", "cartod"), "placeholder": offline["placeholder"], "offz": offline.get("zmax", 7), "nooff": bool(offline.get("disabled"))}


def unmatched_rows(model, left_points):
    rows = [["Место без координат", p.name, "", "", len(p.uses)] for p in sorted(model.places.values(), key=lambda p: p.name.casefold())
            if p.lat is None or p.lon is None]
    rows += [["Точка KML без места", pt["name"], pt["lat"], pt["lon"], pt["folder"]] for pt in left_points]
    return rows
