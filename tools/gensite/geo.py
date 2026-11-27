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

from . import textio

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
    pts = []
    for tup in (text or "").split():
        parts = tup.split(",")
        try:
            pts.append((float(parts[1]), float(parts[0])))     # KML хранит lon,lat
        except (IndexError, ValueError):
            continue
    return pts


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


def parse_kml(path):
    """-> (точки [{name, lat, lon, folder, desc}], ошибки). Понимает .kml и .kmz, Folder, Point, линии и полигоны (берётся центр)."""
    points, errors = [], []
    try:
        with open(path, "rb") as f:
            data = f.read()
        if path.lower().endswith(".kmz") or data[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                name = next((n for n in z.namelist() if n.lower().endswith(".kml")), None)
                if not name:
                    return [], ["%s: в архиве нет .kml" % os.path.basename(path)]
                data = z.read(name)
        root = ET.fromstring(data)
    except (OSError, ET.ParseError, zipfile.BadZipFile) as e:
        return [], ["%s: не прочитан (%s)" % (os.path.basename(path), e)]

    def walk(el, folder):
        for ch in el:
            t = _tag(ch)
            if t in ("Folder", "Document"):
                nm = next((c.text for c in ch if _tag(c) == "name" and c.text), "")
                walk(ch, nm.strip() or folder)
            elif t == "Placemark":
                name = next((c.text.strip() for c in ch if _tag(c) == "name" and c.text), "")
                desc = next((c.text.strip() for c in ch if _tag(c) == "description" and c.text), "")
                cs = []
                for node in ch.iter():
                    if _tag(node) == "coordinates":
                        cs += _coords(node.text)
                        if cs and _tag(node) == "coordinates":
                            break
                if not name or not cs:
                    errors.append("%s: метка без имени или координат (%s)" % (os.path.basename(path), name or "без имени"))
                    continue
                lat, lon = sum(c[0] for c in cs) / len(cs), sum(c[1] for c in cs) / len(cs)
                if abs(lat) > 90 or abs(lon) > 180:
                    errors.append("%s: неверные координаты у «%s»" % (os.path.basename(path), name))
                    continue
                pt = {"name": name, "lat": round(lat, 6), "lon": round(lon, 6), "folder": folder, "desc": desc}
                if len(cs) > 1:                                  # линия или контур: рисуется на карте
                    pt["line"] = _simplify(cs)
                points.append(pt)

    walk(root, "")
    return points, errors


def parse_gpx(path):
    """GPX -> (точки [{name, lat, lon, folder, desc, line?}], ошибки). Путевые точки (wpt) как есть; треки (trk) и маршруты (rte):
    точка в начале, вся линия рисуется на карте, в описании длина и число точек."""
    points, errors = [], []
    base = os.path.basename(path)
    try:
        with open(path, "rb") as f:
            root = ET.fromstring(f.read())
    except (OSError, ET.ParseError) as e:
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

    for el in root:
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


def load_offline(folders):
    """Офлайн-карта: project/offline_map.geojson (любой GeoJSON в градусах), иначе грубый контур России."""
    for d in folders:
        for fn in ("offline_map.geojson", "offline_map.json"):
            p = os.path.join(d or "", fn)
            if d and os.path.isfile(p):
                try:
                    rings = []
                    _rings(json.loads(textio.read_text(p).text), rings)
                    if rings:
                        return {"rings": rings, "placeholder": False, "source": fn}
                except (ValueError, KeyError, TypeError):
                    pass
    return {"rings": [RU_OUTLINE + [RU_OUTLINE[0]]], "placeholder": True, "source": ""}


def map_data(model, cfg, offline):
    places = []
    for pl in model.places.values():
        if pl.lat is None or pl.lon is None:
            continue
        counts, people, seen = {}, [], set()
        for owner, ev in pl.uses:
            c = TAG_CAT.get(ev.tag, "o")
            counts[c] = counts.get(c, 0) + 1
            for p in ([owner] if hasattr(owner, "sex") else [x for x in (getattr(owner, "husb", None), getattr(owner, "wife", None)) if x]):
                if p.id not in seen and len(people) < 12:
                    seen.add(p.id)
                    people.append([p.id, p.name, p.years()])
        dom = max(CAT_ORDER, key=lambda k: (counts.get(k, 0), -CAT_ORDER.index(k)))
        places.append({"id": pl.id, "name": pl.name, "lat": pl.lat, "lon": pl.lon, "cat": dom, "n": counts,
                       "uses": len(pl.uses), "people": people, "src": getattr(pl, "coord_src", "")})
    return {"places": places, "cats": {k: list(v) for k, v in CATS.items()}, "layers": cfg.get("maps", []), "keys": cfg.get("keys", {}),
            "light": cfg.get("map_light", "voyager"), "dark": cfg.get("map_dark", "cartod"), "placeholder": offline["placeholder"]}


def unmatched_rows(model, left_points):
    rows = [["Место без координат", p.name, "", "", len(p.uses)] for p in sorted(model.places.values(), key=lambda p: p.name.casefold())
            if p.lat is None or p.lon is None]
    rows += [["Точка KML без места", pt["name"], pt["lat"], pt["lon"], pt["folder"]] for pt in left_points]
    return rows
