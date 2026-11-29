"""Автозагрузка данных для офлайн-карты из OpenStreetMap (Overpass API) вокруг мест родословной.

Скачивается один раз при сборке и сохраняется в project/mapdata/osm_auto.geojson. Дальше сборка идёт без интернета;
если появились новые места вне скачанной зоны, докачивается только недостающее.
Только стандартная библиотека Python.
"""
import json
import math
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

ENDPOINTS = ("https://overpass-api.de/api/interpreter", "https://z.overpass-api.de/api/interpreter",
             "https://lz4.overpass-api.de/api/interpreter", "https://overpass.openstreetmap.fr/api/interpreter",
             "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter")
UA = "gensite-genealogy/0.1 (offline map builder)"
KEEP = ("name", "name:ru", "boundary", "admin_level", "landuse", "natural", "water", "waterway", "place", "population")
MAX_CELLS = 20
REQ_TIMEOUT = 45          # секунд на один запрос к серверу
TOTAL_LIMIT = 150         # секунд на всю докачку OSM (переменная GENSITE_OSM_LIMIT), потом сборка идёт дальше
FAIL_LIMIT = 3            # столько подряд неудачных запросов, и докачка прекращается
NE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
RU_BOX = (19.0, 41.0, 180.0, 82.0)         # запад, юг, восток, север
CRIMEA_BOX = (32.4, 44.3, 36.7, 46.3)
NE_KEEP = ("name", "name_ru", "NAME", "NAME_RU", "featurecla", "FEATURECLA", "scalerank", "SCALERANK", "pop_max", "POP_MAX",
           "adm0_a3", "ADM0_A3", "admin", "ADMIN")


def box_around(points, km):
    """Точки (lat, lon) -> один прямоугольник (юг, запад, север, восток) с запасом km."""
    la = [p[0] for p in points]
    lo = [p[1] for p in points]
    dl = km / 111.0
    mid = (min(la) + max(la)) / 2.0
    dn = dl / max(0.2, math.cos(math.radians(mid)))
    return round(min(la) - dl, 4), round(min(lo) - dn, 4), round(max(la) + dl, 4), round(max(lo) + dn, 4)


def cells(points, km):
    """Места группируются по сетке (около 70 км), на каждую группу один запрос."""
    groups = {}
    for lat, lon in points:
        groups.setdefault((int(lat // 0.7), int(lon // 1.2)), []).append((lat, lon))
    ordered = sorted(groups.values(), key=lambda g: -len(g))[:MAX_CELLS]
    return [box_around(g, km) for g in ordered]


def covered(pt, boxes):
    return any(b[0] <= pt[0] <= b[2] and b[1] <= pt[1] <= b[3] for b in boxes)


def queries(b):
    bb = "%s,%s,%s,%s" % b
    head = "[out:json][timeout:40][maxsize:268435456];"
    return [
        ("границы районов и областей", head + 'relation["boundary"="administrative"]["admin_level"~"^(4|6)$"](%s);out geom(%s);' % (bb, bb)),
        ("леса, вода, застройка", head + '(way["landuse"~"^(forest|reservoir|residential)$"](%s);relation["landuse"~"^(forest|reservoir|residential)$"](%s);'
         'way["natural"~"^(wood|water)$"](%s);relation["natural"~"^(wood|water)$"](%s););out geom(%s);' % (bb, bb, bb, bb, bb)),
        ("реки", head + '(way["waterway"~"^(river|canal)$"](%s);way["waterway"="stream"]["name"](%s););out geom(%s);' % (bb, bb, bb)),
        ("населённые пункты", head + 'node["place"~"^(city|town|village|hamlet)$"](%s);out;' % bb),
    ]


def post(query, opener=None, log=None, deadline=None):
    """POST к Overpass с запасными серверами (по одной попытке на сервер). opener(url, data) -> bytes (для тестов)."""
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last = ""
    urls = list(ENDPOINTS)
    random.shuffle(urls)
    for url in urls:
        if deadline and time.time() > deadline:
            raise OSError(last or "время ожидания Overpass вышло")
        try:
            if opener:
                raw = opener(url, data)
            else:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
                left = REQ_TIMEOUT if not deadline else max(5, min(REQ_TIMEOUT, deadline - time.time()))
                with urllib.request.urlopen(req, timeout=left) as r:
                    raw = r.read()
            return json.loads(raw.decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = "%s: %s" % (url.split("/")[2], e)
            if log:
                log("   не получилось (%s)" % last)
            if not opener:
                time.sleep(1)
    raise OSError(last or "Overpass недоступен")


def assemble(segs):
    """Отрезки линий -> замкнутые кольца. Не сошедшиеся цепочки замыкаются хордой."""
    segs = [[tuple(p) for p in s] for s in segs if len(s) > 1]
    rings = []
    while segs:
        cur = segs.pop()
        while not (len(cur) > 3 and cur[0] == cur[-1]):
            for i, s in enumerate(segs):
                if s[0] == cur[-1]:
                    cur += s[1:]
                    segs.pop(i)
                    break
                if s[-1] == cur[-1]:
                    cur += s[::-1][1:]
                    segs.pop(i)
                    break
            else:
                break
        if cur[0] != cur[-1]:
            cur.append(cur[0])
        if len(cur) >= 4:
            rings.append([list(p) for p in cur])
    return rings


def _inside(pt, ring):
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _props(tags):
    return {k: tags[k] for k in KEEP if k in tags}


def to_features(elements, seen=None):
    """Ответ Overpass (out geom) -> объекты GeoJSON. seen: множество уже добавленных (type, id)."""
    seen = seen if seen is not None else set()
    out = []
    for e in elements:
        key = (e.get("type"), e.get("id"))
        if key in seen:
            continue
        tags = e.get("tags") or {}
        pr = _props(tags)
        t = e.get("type")
        geom = None
        if t == "node" and "lat" in e:
            geom = {"type": "Point", "coordinates": [e["lon"], e["lat"]]}
        elif t == "way":
            pts = [[p["lon"], p["lat"]] for p in e.get("geometry") or [] if p]
            if "waterway" in tags:
                if len(pts) >= 2:
                    geom = {"type": "LineString", "coordinates": pts}
            elif len(pts) >= 4 and pts[0] == pts[-1]:
                geom = {"type": "Polygon", "coordinates": [pts]}
        elif t == "relation":
            outer, inner = [], []
            for m in e.get("members") or []:
                g = [[p["lon"], p["lat"]] for p in m.get("geometry") or [] if p]
                if m.get("type") != "way" or len(g) < 2:
                    continue
                (inner if m.get("role") == "inner" else outer).append(g)
            polys = [[r] for r in assemble(outer)]
            for h in assemble(inner):
                for poly in polys:
                    if _inside(h[0], poly[0]):
                        poly.append(h)
                        break
            if polys:
                geom = {"type": "MultiPolygon", "coordinates": polys}
        if geom:
            seen.add(key)
            out.append({"type": "Feature", "properties": pr, "geometry": geom, "_id": "%s%s" % (str(t)[:1], e.get("id"))})
    return out


def fetch(dest, points, km=25.0, log=None, opener=None):
    """Докачивает в dest (GeoJSON) данные вокруг points [(lat, lon)], которых там ещё нет. True, если файл пригоден."""
    log = log or (lambda s: None)
    if os.environ.get("GENSITE_OSM_OFF"):
        return os.path.isfile(dest)
    have, boxes = [], []
    try:
        with open(dest, encoding="utf-8") as f:
            d = json.load(f)
        have, boxes = d.get("features", []), [tuple(b) for b in d.get("gs_boxes", [])]
    except (OSError, ValueError):
        pass
    todo = [p for p in points if not covered(p, boxes)]
    if not todo:
        return bool(have)
    new_boxes = cells(todo, km)
    ids = {f.get("_id") for f in have}
    log("загрузка из OpenStreetMap: областей %d (один раз, потом интернет не нужен)" % len(new_boxes))
    ok = False
    try:
        limit = float(os.environ.get("GENSITE_OSM_LIMIT", TOTAL_LIMIT))
    except ValueError:
        limit = TOTAL_LIMIT
    deadline = time.time() + limit
    fails = 0
    stop = False
    for i, b in enumerate(new_boxes, 1):
        if stop:
            break
        got = 0
        for title, q in queries(b):
            log("  [%d/%d] %s" % (i, len(new_boxes), title))
            try:
                data = post(q, opener, log, deadline)
                fails = 0
            except OSError as e:
                log("  пропущено: %s" % e)
                fails += 1
                if fails >= FAIL_LIMIT or time.time() > deadline:
                    log("Overpass недоступен или перегружен: докачка остановлена, сборка продолжается без неё. Повторится при следующей сборке.")
                    stop = True
                    break
                continue
            for f in to_features(data.get("elements") or []):
                if f["_id"] not in ids:
                    ids.add(f["_id"])
                    have.append(f)
                    got += 1
        if got:
            ok = True
            if not stop:
                boxes.append(b)
    if ok:
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        with open(dest, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "gs_boxes": [list(b) for b in boxes], "features": have}, f, ensure_ascii=False, separators=(",", ":"))
        log("сохранено: %s (%d объектов)" % (dest, len(have)))
    return bool(have)


def is_auto(fn):
    """Файлы, которыми управляет программа (скачаны автоматически, не считаются вашими)."""
    return fn.startswith("auto_") or fn == "osm_auto.geojson"


def get(url, opener=None, log=None):
    last = ""
    for attempt in range(3):
        try:
            if opener:
                return opener(url, None)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read()
        except (urllib.error.URLError, OSError) as e:
            last = str(e)
            if log:
                log("   не получилось (%s)" % last)
            if not opener:
                time.sleep(3 + 4 * attempt)
    raise OSError(last or "нет соединения")


def _bbox(g):
    xs, ys = [], []

    def walk(c):
        if c and isinstance(c[0], (int, float)):
            xs.append(c[0])
            ys.append(c[1])
        else:
            for x in c or []:
                walk(x)
    walk((g or {}).get("coordinates") or [])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _meets(b, box):
    return bool(b) and b[2] >= box[0] and b[0] <= box[2] and b[3] >= box[1] and b[1] <= box[3]


def _centre_in(b, box):
    cx, cy = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def russia_features(kind, data, crimea=True):
    """Фильтр глобального файла Natural Earth: только Россия (и по желанию Крым с Севастополем). kind: regions, rivers, lakes, places."""
    out = []
    for f in data.get("features", []):
        g = f.get("geometry")
        if not g:
            continue
        pr = f.get("properties") or {}
        low = {str(k).lower(): v for k, v in pr.items()}
        b = _bbox(g)
        if not b:
            continue
        keep = {k: pr[k] for k in NE_KEEP if k in pr}
        if kind == "regions":
            adm = str(low.get("admin", ""))
            if adm == "Russia":
                pass
            elif crimea and adm == "Ukraine" and _centre_in(b, CRIMEA_BOX):
                sev = "sevast" in str(low.get("name", "")).lower()
                keep["name_ru"], keep["name"] = ("Севастополь", "Sevastopol") if sev else ("Республика Крым", "Crimea")
            else:
                continue
        elif kind == "places":
            a3 = str(low.get("adm0_a3", low.get("iso_a3", "")))
            if not (a3 == "RUS" or (crimea and a3 == "UKR" and _centre_in(b, CRIMEA_BOX))):
                continue
        elif not _meets(b, RU_BOX):
            continue
        out.append({"type": "Feature", "properties": keep, "geometry": g})
    return out


def fetch_country(folder, crimea=True, log=None, opener=None):
    """Россия целиком: области, крупные реки, озёра и города (Natural Earth, русские названия). Один раз, около 60 МБ трафика."""
    log = log or (lambda s: None)
    jobs = (("regions", "ne_10m_admin_1_states_provinces.geojson", "auto_regions.geojson", "области"),
            ("rivers", "ne_10m_rivers_lake_centerlines.geojson", "auto_rivers.geojson", "крупные реки"),
            ("lakes", "ne_10m_lakes.geojson", "auto_lakes.geojson", "озёра"),
            ("places", "ne_10m_populated_places.geojson", "auto_places.geojson", "города"))
    os.makedirs(folder, exist_ok=True)
    ok = False
    for kind, src, name, title in jobs:
        dest = os.path.join(folder, name)
        if os.path.isfile(dest):
            ok = True
            continue
        log("Россия целиком: %s" % title)
        try:
            data = json.loads(get(NE + src, opener, log).decode("utf-8"))
        except (OSError, ValueError) as e:
            log("  пропущено: %s" % e)
            if kind == "regions":
                log("Интернета нет или GitHub недоступен: карта России будет добавлена при следующей сборке с интернетом.")
                return False
            continue
        feats = russia_features(kind, data, crimea)
        with open(dest, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False, separators=(",", ":"))
        log("  сохранено %s: %d объектов" % (name, len(feats)))
        ok = ok or bool(feats)
    return ok
