"""Офлайн-карта: слои (районы, леса, застройка, вода, реки, населённые пункты) из GeoJSON в компактный пакет для сайта.

Что делает вместо прежнего «округлить и слить в один контур»:
  * топологическое упрощение: общие границы соседних районов упрощаются один раз, щелей и наложений нет;
  * у каждой вершины хранится «уровень видимости» (по Дугласу-Пекеру), браузер сам выбирает детальность под масштаб;
  * слои сохраняются раздельно: у каждого свой цвет, названия, ранг; реки как линии, места как точки;
  * соседние районы получают разные цвета (раскраска карты по общим границам);
  * мелкие объекты вне зоны интереса отбрасываются, вокруг мест родословной детальность полная.
Только стандартная библиотека Python.
"""
import json
import math
import os
import re

Q = 10000                      # сетка координат: 1/10000 градуса (около 11 м)
VERSION = 2
LAYERS = ("reg", "dist", "res", "for", "wat", "riv", "pl")
POLY_LAYERS = ("reg", "dist", "res", "for", "wat")
FILE_HINTS = {                 # имя файла -> слой (если в файле нет признаков OSM)
    "reg": "reg", "region": "reg", "regions": "reg", "oblast": "reg", "oblasts": "reg", "admin1": "reg", "admin_1": "reg",
    "dist": "dist", "district": "dist", "districts": "dist", "rayon": "dist", "raiony": "dist", "admin2": "dist", "admin_2": "dist",
    "res": "res", "residential": "res", "builtup": "res", "urban": "res",
    "for": "for", "forest": "for", "forests": "for", "wood": "for", "woods": "for",
    "wat": "wat", "water": "wat", "lakes": "wat", "lake": "wat",
    "riv": "riv", "river": "riv", "rivers": "riv", "waterway": "riv", "waterways": "riv",
    "pl": "pl", "places": "pl", "place": "pl", "settlements": "pl", "cities": "pl",
}
MIN_AREA = {"res": 4e-7, "for": 4e-6, "wat": 2e-7}     # квадратные градусы (1e-6 примерно 1,2 км² на широте 60)
NAME_KEYS = ("name:ru", "name_ru", "NAME_RU", "name", "NAME", "NAME_LOCAL", "name_local", "NAMEASCII", "name:en", "shapeName")
PLACE_RANK = {"city": 1, "town": 3, "village": 4, "hamlet": 5, "suburb": 4, "locality": 5}
INF = float("inf")


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def pick_name(p):
    for k in NAME_KEYS:
        v = _s(p.get(k))
        if v:
            return v
    return ""


def _num(v):
    try:
        return float(str(v).replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def classify(p, gtype, hint=""):
    """Свойства объекта и тип геометрии -> (слой, ранг) или (None, 0)."""
    poly = gtype in ("Polygon", "MultiPolygon")
    line = gtype in ("LineString", "MultiLineString")
    pt = gtype in ("Point", "MultiPoint")
    low = {str(k): v for k, v in (p or {}).items()}
    tag = lambda k: _s(low.get(k)).lower()      # noqa: E731
    if pt:
        if hint not in ("", "pl"):
            return None, 0
        pl = tag("place") or tag("featurecla") or tag("fclass")
        pop = max(_num(low.get("population")), _num(low.get("pop_max")), _num(low.get("POP_MAX")), _num(low.get("pop")))
        rank = 1 if "capital" in pl else PLACE_RANK.get(pl)
        if rank is None:
            if not (hint == "pl" or pl):
                return None, 0
            rank = 4
        if pop >= 1000000:
            rank = 0
        elif pop >= 250000:
            rank = min(rank, 1)
        elif pop >= 100000:
            rank = min(rank, 2)
        elif pop >= 15000 and rank > 3:
            rank = 3
        if pl in ("isolated_dwelling", "farm", "plot", "square", "neighbourhood", "quarter", "island", "islet", "sea", "ocean"):
            return None, 0
        return "pl", rank
    if line:
        w = tag("waterway") or tag("fclass") or tag("featurecla")
        if hint == "riv" or w in ("river", "canal", "stream", "drain", "ditch", "lake centerline", "river"):
            if w in ("stream", "drain", "ditch"):
                return "riv", 3
            if w == "canal":
                return "riv", 2
            sr = _num(low.get("scalerank"))
            return "riv", 1 if (not sr or sr <= 4) else 2
        return None, 0
    if not poly:
        return None, 0
    if hint in POLY_LAYERS:
        return hint, 0
    if tag("boundary") == "administrative" or "admin_level" in low or tag("featurecla").startswith("admin"):
        lv = int(_num(low.get("admin_level")) or 0)
        if tag("featurecla").startswith("admin-1") or lv == 4:
            return "reg", 0
        if tag("featurecla").startswith("admin-2") or lv in (5, 6):
            return "dist", 0
        return (None, 0) if lv else ("reg", 0)
    nat, lu, wt = tag("natural"), tag("landuse"), tag("water")
    if nat in ("water", "bay") or wt or lu in ("reservoir", "basin") or tag("fclass") in ("water", "reservoir") or tag("featurecla") == "lake":
        return "wat", 0
    if lu == "forest" or nat in ("wood", "scrub") or tag("fclass") in ("forest", "wood"):
        return "for", 0
    if lu in ("residential", "commercial", "industrial", "retail", "garages", "farmyard", "allotments") or tag("fclass") in ("residential", "industrial", "commercial"):
        return "res", 0
    if tag("place") in ("city", "town", "village", "hamlet"):
        return "res", 0
    return None, 0


def read_features(path):
    """GeoJSON (FeatureCollection, Feature, геометрия) или построчный GeoJSONSeq (osmium export -f geojsonseq)."""
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig", "replace")
    try:
        d = json.loads(text)
    except ValueError:
        d = [json.loads(ln.strip("\x1e \r\t")) for ln in text.split("\n") if ln.strip("\x1e \r\t")]
    out = []

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            t = o.get("type")
            if t == "FeatureCollection":
                walk(o.get("features") or [])
            elif t == "Feature":
                g = o.get("geometry")
                if g:
                    out.append((o.get("properties") or {}, g))
            elif t == "GeometryCollection":
                for g in o.get("geometries") or []:
                    out.append(({}, g))
            elif t:
                out.append(({}, o))
    walk(d)
    return out


def _parts(g):
    """Геометрия -> (тип, список частей); у Polygon часть = [кольца], у линии часть = [точки], у точки часть = [lon, lat]."""
    t, c = g.get("type"), g.get("coordinates")
    if t == "Polygon":
        return "Polygon", [c]
    if t == "MultiPolygon":
        return "Polygon", list(c)
    if t == "LineString":
        return "LineString", [c]
    if t == "MultiLineString":
        return "LineString", list(c)
    if t == "Point":
        return "Point", [c]
    if t == "MultiPoint":
        return "Point", list(c)
    return None, []


def _quant(ring):
    out = []
    for pt in ring:
        try:
            q = (int(round(float(pt[0]) * Q)), int(round(float(pt[1]) * Q)))
        except (TypeError, ValueError, IndexError):
            continue
        if not out or out[-1] != q:
            out.append(q)
    return out


def _frac(q):
    """Квантованные lon, lat -> доли мировой карты Меркатора (x, y в 0..1), как у wp() в map.js."""
    lon, lat = q[0] / Q, max(-85.0511, min(85.0511, q[1] / Q))
    s = math.sin(math.radians(lat))
    return (lon + 180.0) / 360.0, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def _area(ring):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0 / (Q * Q)


def dp_weights(P):
    """Дуглас-Пекер: вес вершины = расстояние при выборе (не больше веса родителя); концы бесконечны."""
    n = len(P)
    w = [0.0] * n
    if n:
        w[0] = w[-1] = INF
    stack = [(0, n - 1, INF)]
    while stack:
        a, b, pw = stack.pop()
        if b - a < 2:
            continue
        ax, ay = P[a]
        dx, dy = P[b][0] - ax, P[b][1] - ay
        l2 = dx * dx + dy * dy
        best, bi = -1.0, a + 1
        for i in range(a + 1, b):
            px, py = P[i]
            if l2 == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                t = ((px - ax) * dx + (py - ay) * dy) / l2
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > best:
                best, bi = d, i
        v = min(best, pw)
        w[bi] = v
        stack.append((a, bi, v))
        stack.append((bi, b, v))
    return w


def _weights(pts, closed):
    """Веса вершин дуги; замкнутая дуга делится на две половины по самой дальней точке."""
    P = [_frac(q) for q in pts]
    if not closed or len(P) < 4:
        return dp_weights(P)
    x0, y0 = P[0]
    f = max(range(1, len(P) - 1), key=lambda i: (P[i][0] - x0) ** 2 + (P[i][1] - y0) ** 2)
    a, b = dp_weights(P[:f + 1]), dp_weights(P[f:])
    return a[:-1] + b


def _vis(d, zmax):
    """Расстояние (доли мира) -> уровень видимости v: вершина рисуется при 8*zoom >= v."""
    if d == INF:
        return 0
    if d <= 0:
        return 255
    zv = math.log2(0.6 / (256.0 * d))
    return 0 if zv <= 0 else min(255, int(round(8 * zv)))


class Topo:
    """Дуги одного слоя: общие участки границ хранятся один раз."""

    def __init__(self, zmax):
        self.zmax = zmax
        self.arcs = []         # список [(x, y), ...] в каноническом направлении
        self.index = {}

    def add_arc(self, pts):
        key = tuple(pts)
        rkey = key[::-1]
        if key in self.index:
            return self.index[key]
        if rkey in self.index:
            return ~self.index[rkey]
        self.arcs.append(list(pts))
        self.index[key] = len(self.arcs) - 1
        return len(self.arcs) - 1

    def add_all(self, groups):
        """groups: для каждого объекта список колец (квантованные точки без замыкающего дубля).
        Узлы стыка ищутся сразу по всему слою, поэтому общие границы соседей получают общие дуги.
        Возвращает для каждого объекта список колец из номеров дуг (отрицательные: обратное направление)."""
        groups = [[r for r in g if len(r) >= 3] for g in groups]
        pairs = {}
        for g in groups:
            for r in g:
                n = len(r)
                for i, p in enumerate(r):
                    pr, nx = r[i - 1], r[(i + 1) % n]
                    pairs.setdefault(p, set()).add((pr, nx) if pr <= nx else (nx, pr))
        return [[self._ring_ids(r, pairs) for r in g] for g in groups]

    def _ring_ids(self, r, pairs):
        n = len(r)
        junc = [i for i, p in enumerate(r) if len(pairs[p]) > 1]
        if not junc:
            s = min(range(n), key=lambda i: r[i])
            return [self.add_arc(r[s:] + r[:s] + [r[s]])]
        ids = []
        for k, j in enumerate(junc):
            e = junc[(k + 1) % len(junc)]
            seg = [r[(j + t) % n] for t in range(((e - j) % n or n) + 1)]
            ids.append(self.add_arc(seg))
        return ids

    def encode(self):
        res = []
        for pts in self.arcs:
            closed = pts[0] == pts[-1]
            w = _weights(pts, closed)
            keep = [i for i in range(len(pts)) if i in (0, len(pts) - 1) or w[i] == INF or _vis(w[i], self.zmax) <= 8 * self.zmax + 4]
            flat = [pts[0][0], pts[0][1]]
            px, py = pts[0]
            for i in keep[1:]:
                x, y = pts[i]
                flat += [x - px, y - py, _vis(w[i], self.zmax)]
                px, py = x, y
            res.append(flat)
        return res


def _bbox_of(rings):
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return min(xs), min(ys), max(xs), max(ys)


def _inside(pt, ring):
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _dist_edges(pt, ring):
    x, y = pt
    best = INF
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        t = 0.0 if not l2 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / l2))
        d = (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2
        if d < best:
            best = d
    return math.sqrt(best)


def label_point(ring):
    """Точка внутри кольца, далёкая от границ (приближённый полюс недоступности), в квантованных единицах."""
    P = [(float(x), float(y)) for x, y in ring]
    if len(P) > 400:
        x0, y0, x1, y1 = _bbox_of([ring])
        tol = max(x1 - x0, y1 - y0) / 150.0
        w = dp_weights(P + [P[0]])
        P = [p for p, v in zip(P, w) if v >= tol] or P[:3]
    x0, y0, x1, y1 = _bbox_of([P])
    best, bd = ((x0 + x1) / 2, (y0 + y1) / 2), -1.0
    n, cx0, cy0, sx, sy = 12, x0, y0, (x1 - x0) / 12.0, (y1 - y0) / 12.0
    for _ in range(4):
        cand = [(cx0 + (i + 0.5) * sx, cy0 + (j + 0.5) * sy) for i in range(n) for j in range(n)]
        for c in cand:
            if _inside(c, P):
                d = _dist_edges(c, P)
                if d > bd:
                    bd, best = d, c
        cx0, cy0, sx, sy = best[0] - sx, best[1] - sy, sx * 2.0 / n, sy * 2.0 / n
    return int(round(best[0])), int(round(best[1]))


def _color(feats, topo_rings):
    """Жадная раскраска: объекты с общей дугой получают разные цвета (0..5)."""
    owner = {}
    nb = [set() for _ in feats]
    for i, rs in enumerate(topo_rings):
        for ring in rs:
            for a in ring:
                k = a if a >= 0 else ~a
                for j in owner.setdefault(k, set()):
                    if j != i:
                        nb[i].add(j)
                        nb[j].add(i)
                owner[k].add(i)
    col = [-1] * len(feats)
    for i in sorted(range(len(feats)), key=lambda i: -len(nb[i])):
        used = {col[j] for j in nb[i] if col[j] >= 0}
        col[i] = next(c for c in range(len(feats) + 6) if c not in used) % 6
    return col


def _near(bb, focus):
    x0, y0, x1, y1 = bb
    return any(x1 >= f[0] and x0 <= f[2] and y1 >= f[1] and y0 <= f[3] for f in focus)


def focus_boxes(points, km):
    """Точки (lat, lon) -> прямоугольники (в квантованных единицах) со стороной ±km."""
    out = []
    for lat, lon in points:
        dl = km / 111.0
        dn = dl / max(0.2, math.cos(math.radians(lat)))
        out.append((int((lon - dn) * Q), int((lat - dl) * Q), int((lon + dn) * Q), int((lat + dl) * Q)))
    return out


def build_pack(sources, focus=None, zmax=12, log=None, sea=False):
    """sources: список (путь к GeoJSON, подсказка слоя) или готовых (properties, geometry);
    focus: прямоугольники подробности (focus_boxes) или None: тогда подробно всё."""
    log = log or (lambda s: None)
    feats = []
    for s in sources:
        if isinstance(s, tuple) and isinstance(s[0], str):
            base = os.path.basename(s[0])
            stem = re.sub(r"^auto_", "", re.sub(r"[^a-z0-9_]", "", os.path.splitext(base)[0].lower()))
            hint = FILE_HINTS.get(stem, s[1] or "")
            got = read_features(s[0])
            log("%s: объектов %d" % (base, len(got)))
            keep = base.lower().startswith("auto_")           # базовая карта России: фокус на неё не действует
            feats += [(p, g, hint, keep) for p, g in got]
        else:
            feats.append((s[0], s[1], s[2] if len(s) > 2 else "", False))
    topo = {k: Topo(zmax) for k in POLY_LAYERS}
    items = {k: [] for k in POLY_LAYERS}
    rivers, places, cnt = [], [], {}
    for p, g, hint, keepall in feats:
        t, parts = _parts(g)
        layer, rank = classify(p, {"Polygon": "Polygon", "LineString": "LineString", "Point": "Point"}.get(t, ""), hint)
        if not layer or not parts:
            continue
        name = pick_name(p)
        if layer == "pl":
            if not name:
                continue
            for c in parts:
                q = _quant([c])
                if q and (focus is None or keepall or rank <= 2 or _near((q[0][0], q[0][1], q[0][0], q[0][1]), focus)):
                    places.append([name, rank, q[0][0], q[0][1]])
            continue
        if layer == "riv":
            for c in parts:
                q = _quant(c)
                if len(q) < 2:
                    continue
                if focus is not None and not keepall and rank >= 2 and not _near(_bbox_of([q]), focus):
                    continue
                rivers.append([name, rank, q])
            continue
        for poly in parts:
            rings = [_quant(r[:-1] if len(r) > 1 and r[0] == r[-1] else r) for r in poly]
            rings = [r for r in rings if len(r) >= 3]
            if not rings:
                continue
            bb = _bbox_of(rings[:1])
            if layer in MIN_AREA and _area(rings[0]) < MIN_AREA[layer]:
                continue
            if focus is not None and not keepall and layer in ("res", "for", "wat") and _area(rings[0]) < 4e-5 and not _near(bb, focus):
                continue
            items[layer].append((name, rings))
    pack = {"v": VERSION, "q": Q, "zmax": zmax, "arcs": [], "L": {}, "riv": [], "pl": places}
    if sea:
        pack["sea"] = 1
    for k in POLY_LAYERS:
        lst = items[k]
        if not lst:
            continue
        tp = topo[k]
        rs = tp.add_all([r for _, r in lst])
        base = len(pack["arcs"])
        col = _color(lst, rs) if k in ("reg", "dist") else [0] * len(lst)
        enc = tp.encode()
        pack["arcs"] += enc
        out = []
        for (name, rings), ring_ids, c in zip(lst, rs, col):
            lp = label_point(max(rings, key=_area)) if name and k in ("reg", "dist") else None
            ids = [[(a + base) if a >= 0 else ~((~a) + base) for a in r] for r in ring_ids]
            out.append([name, c, ids] + (list(lp) if lp else []))
        pack["L"][k] = out
        cnt[k] = len(lst)
    arcs_extra = []
    for name, rank, q in rivers:
        w = _weights(q, False)
        flat, px, py = [q[0][0], q[0][1]], q[0][0], q[0][1]
        for i in range(1, len(q)):
            if i == len(q) - 1 or _vis(w[i], zmax) <= 8 * zmax + 4:
                flat += [q[i][0] - px, q[i][1] - py, _vis(w[i], zmax) if i != len(q) - 1 else 0]
                px, py = q[i]
        arcs_extra.append((name, rank, flat))
    for name, rank, flat in arcs_extra:
        pack["riv"].append([name, rank, len(pack["arcs"])])
        pack["arcs"].append(flat)
    pack["pl"].sort(key=lambda r: r[1])
    cnt["riv"], cnt["pl"] = len(rivers), len(places)
    log("слои: " + ", ".join("%s %d" % (k, v) for k, v in cnt.items()) + "; дуг %d; вершин %d" % (len(pack["arcs"]), sum(len(a) // 3 for a in pack["arcs"])))
    return pack


def dumps(pack):
    return json.dumps(pack, ensure_ascii=False, separators=(",", ":"))
