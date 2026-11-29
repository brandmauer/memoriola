"""Офлайн-карта: топология, уровни видимости, классификация, фокус, кэш. Запуск: python -m unittest discover -s tests -v"""
import json
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import geo, mapfetch, offmap  # noqa: E402


def zig(a, b, n, seed):
    rnd = random.Random(seed)
    return [[a[0] + (b[0] - a[0]) * i / n + rnd.uniform(-.002, .002), a[1] + (b[1] - a[1]) * i / n + rnd.uniform(-.002, .002)] for i in range(n + 1)]


def two_districts():
    bl = zig((30.5, 50), (30.5, 51), 500, 1)
    r1 = [[30, 50]] + bl + [[30, 51]]
    r2 = [[31, 50], [31, 51]] + bl[::-1]
    for r in (r1, r2):
        r.append(r[0])
    return [({"admin_level": "6", "name": "А"}, {"type": "Polygon", "coordinates": [r1]}, ""),
            ({"admin_level": "6", "name": "Б"}, {"type": "Polygon", "coordinates": [r2]}, "")]


class Topology(unittest.TestCase):
    def test_shared_border_is_one_arc_and_colors_differ(self):
        pk = offmap.build_pack(two_districts(), None, 12)
        d = pk["L"]["dist"]
        ids = lambda f: {a if a >= 0 else ~a for r in f[2] for a in r}  # noqa: E731
        self.assertEqual(len(ids(d[0]) & ids(d[1])), 1)
        self.assertNotEqual(d[0][1], d[1][1])
        signs = {(a >= 0) for f in d for r in f[2] for a in r if (a if a >= 0 else ~a) in ids(d[0]) & ids(d[1])}
        self.assertEqual(signs, {True, False})          # соседи проходят общую дугу в разных направлениях

    def test_visibility_grows_with_zoom(self):
        pk = offmap.build_pack(two_districts(), None, 12)
        cnt = [sum(1 + sum(1 for i in range(4, len(a), 3) if a[i] <= 8 * z) for a in pk["arcs"]) for z in (4, 8, 10, 12)]
        self.assertEqual(cnt, sorted(cnt))
        self.assertLess(cnt[0], cnt[-1] // 5)

    def test_label_point_inside(self):
        ring = [(0, 0), (100, 0), (100, 10), (10, 10), (10, 100), (0, 100)]     # буква Г
        x, y = offmap.label_point(ring)
        self.assertTrue(offmap._inside((x, y), [(float(a), float(b)) for a, b in ring]))


class Classify(unittest.TestCase):
    def test_osm_tags(self):
        c = offmap.classify
        self.assertEqual(c({"landuse": "forest"}, "Polygon")[0], "for")
        self.assertEqual(c({"natural": "water"}, "Polygon")[0], "wat")
        self.assertEqual(c({"boundary": "administrative", "admin_level": "4"}, "Polygon")[0], "reg")
        self.assertEqual(c({"boundary": "administrative", "admin_level": "6"}, "Polygon")[0], "dist")
        self.assertEqual(c({"boundary": "administrative", "admin_level": "2"}, "Polygon")[0], None)
        self.assertEqual(c({"waterway": "river"}, "LineString"), ("riv", 1))
        self.assertEqual(c({"waterway": "stream"}, "LineString"), ("riv", 3))
        self.assertEqual(c({"building": "yes"}, "Polygon")[0], None)
        self.assertEqual(c({"place": "village"}, "Point"), ("pl", 4))
        self.assertEqual(c({"place": "town", "population": "250000"}, "Point"), ("pl", 1))
        self.assertEqual(c({"featurecla": "Populated place", "pop_max": "40000"}, "Point"), ("pl", 3))
        self.assertEqual(c({"place": "isolated_dwelling"}, "Point")[0], None)


class Focus(unittest.TestCase):
    def test_far_small_objects_dropped_near_kept(self):
        f = [({"place": "village", "name": "Близко"}, {"type": "Point", "coordinates": [30.2, 50.2]}, ""),
             ({"place": "village", "name": "Далеко"}, {"type": "Point", "coordinates": [45, 60]}, ""),
             ({"place": "city", "name": "Город", "population": "900000"}, {"type": "Point", "coordinates": [45, 60]}, ""),
             ({"waterway": "stream", "name": "Ручей"}, {"type": "LineString", "coordinates": [[45, 60], [45.1, 60.1]]}, ""),
             ({"waterway": "river", "name": "Река"}, {"type": "LineString", "coordinates": [[45, 60], [45.5, 60.5]]}, "")]
        pk = offmap.build_pack(f, offmap.focus_boxes([(50.2, 30.2)], 30), 12)
        self.assertEqual(sorted(p[0] for p in pk["pl"]), ["Близко", "Город"])
        self.assertEqual([r[0] for r in pk["riv"]], ["Река"])

    def test_file_hint_by_name_and_geojsonseq(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "forests.geojson"), "w", encoding="utf-8") as fh:
            fh.write("\x1e" + json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[30, 50], [30.2, 50], [30.2, 50.2], [30, 50.2], [30, 50]]]}}) + "\n")
        pk = offmap.build_pack([(os.path.join(d, "forests.geojson"), "")], None, 12)
        self.assertEqual(len(pk["L"]["for"]), 1)


class Loader(unittest.TestCase):
    def test_mapdata_cache_and_placeholder(self):
        d = tempfile.mkdtemp()
        md = os.path.join(d, "mapdata")
        os.makedirs(md)
        with open(os.path.join(md, "districts.geojson"), "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "А"}, "geometry": g["geometry"]} for g in
                       [{"geometry": {"type": "Polygon", "coordinates": [[[30, 50], [31, 50], [31, 51], [30, 51], [30, 50]]]}}]]}, fh)
        a = geo.load_offline([d], [(50.5, 30.5)], 40)
        self.assertFalse(a["placeholder"])
        self.assertEqual(a["source"], "mapdata")
        self.assertTrue(os.path.isfile(os.path.join(md, ".offline_pack.cache")))
        b = geo.load_offline([d], [(50.5, 30.5)], 40)
        self.assertEqual(a["pack"], b["pack"])
        ph = geo.load_offline([None])
        self.assertTrue(ph["placeholder"])
        self.assertEqual(ph["pack"]["v"], 2)

    def test_prepared_pack(self):
        d = tempfile.mkdtemp()
        pk = offmap.build_pack(two_districts(), None, 12)
        with open(os.path.join(d, "offline_map.pack.json"), "w", encoding="utf-8") as fh:
            fh.write(offmap.dumps(pk))
        self.assertEqual(geo.load_offline([d])["pack"], json.loads(offmap.dumps(pk)))


def way(i, pts, **tags):
    return {"type": "way", "id": i, "tags": tags, "geometry": [{"lon": x, "lat": y} for x, y in pts]}


class Fetch(unittest.TestCase):
    def fake(self, url, data):
        import urllib.parse
        q = urllib.parse.parse_qs(data.decode())["data"][0]
        sq = [[30, 50], [31, 50], [31, 51], [30, 51]]
        if "boundary" in q:   # район из двух кусков границы (кольцо собирается из частей)
            els = [{"type": "relation", "id": 7, "tags": {"boundary": "administrative", "admin_level": "6", "name": "Район"},
                    "members": [{"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq[:3]]},
                                {"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq[2:] + sq[:1]]},
                                {"type": "relation", "role": "subarea"}]}]
        elif "landuse" in q:
            els = [way(1, sq + sq[:1], landuse="forest")]
        elif "waterway" in q:
            els = [way(2, [(30, 50), (30.5, 50.5), (31, 50.9)], waterway="river", name="Тихая")]
        else:
            els = [{"type": "node", "id": 3, "lat": 50.2, "lon": 30.2, "tags": {"place": "village", "name": "Тихая"}}]
        return json.dumps({"elements": els}).encode()

    def test_assemble_ring(self):
        r = mapfetch.assemble([[(0, 0), (1, 0), (1, 1)], [(1, 1), (0, 1), (0, 0)]])
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][0], r[0][-1])
        self.assertEqual(len(r[0]), 5)

    def test_fetch_incremental_and_pack(self):
        d = tempfile.mkdtemp()
        dest = os.path.join(d, "mapdata", "osm_auto.geojson")
        self.assertTrue(mapfetch.fetch(dest, [(50.2, 30.2)], 10, opener=self.fake))
        data = json.load(open(dest, encoding="utf-8"))
        self.assertEqual(len(data["features"]), 4)
        calls = []
        self.assertTrue(mapfetch.fetch(dest, [(50.21, 30.21)], 10, opener=lambda u, b: calls.append(1)))
        self.assertEqual(calls, [])                       # место уже покрыто: интернет не нужен
        pk = offmap.build_pack([(dest, "")], offmap.focus_boxes([(50.2, 30.2)], 20), 12)
        self.assertEqual({k: len(v) for k, v in pk["L"].items()}, {"dist": 1, "for": 1})
        self.assertEqual((len(pk["riv"]), [p[0] for p in pk["pl"]]), (1, ["Тихая"]))

    def test_load_offline_without_network_falls_back(self):
        d = tempfile.mkdtemp()
        old = mapfetch.ENDPOINTS, mapfetch.time.sleep
        mapfetch.ENDPOINTS, mapfetch.time.sleep = ("http://127.0.0.1:9/x",), lambda s: None
        try:
            off = geo.load_offline([d], [(50.2, 30.2)], 40, fetch=True)
        finally:
            mapfetch.ENDPOINTS, mapfetch.time.sleep = old
        self.assertTrue(off["placeholder"])


def _poly(cx, cy, r=0.5):
    return {"type": "Polygon", "coordinates": [[[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r], [cx - r, cy - r]]]}


def _fc(items):
    return json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": p, "geometry": g} for p, g in items]}).encode()


class Country(unittest.TestCase):
    NE = {
        "ne_10m_admin_1_states_provinces.geojson": [({"admin": "Russia", "name": "Tula", "name_ru": "Тульская область"}, _poly(37, 54)),
                                                    ({"admin": "Ukraine", "name": "Kyiv", "name_ru": "Киев"}, _poly(30.5, 50.4)),
                                                    ({"admin": "Ukraine", "name": "Crimea", "name_ru": "Автономная Республика Крым"}, _poly(34, 45.2))],
        "ne_10m_rivers_lake_centerlines.geojson": [({"name": "Oka", "name_ru": "Ока", "scalerank": 3}, {"type": "LineString", "coordinates": [[37, 54], [38, 55]]}),
                                                   ({"name": "Rhine"}, {"type": "LineString", "coordinates": [[7, 47], [8, 50]]})],
        "ne_10m_lakes.geojson": [({"name": "Onega", "name_ru": "Онежское озеро"}, _poly(35, 61.5)), ({"name": "Geneva"}, _poly(6.5, 46.4))],
        "ne_10m_populated_places.geojson": [({"name_ru": "Тула", "adm0_a3": "RUS", "featurecla": "Populated place", "pop_max": 480000}, {"type": "Point", "coordinates": [37.6, 54.2]}),
                                            ({"name_ru": "Киев", "adm0_a3": "UKR", "featurecla": "Admin-0 capital", "pop_max": 2900000}, {"type": "Point", "coordinates": [30.5, 50.4]}),
                                            ({"name_ru": "Симферополь", "adm0_a3": "UKR", "featurecla": "Admin-1 capital", "pop_max": 340000}, {"type": "Point", "coordinates": [34.1, 44.95]}),
                                            ({"name_ru": "Малый", "adm0_a3": "RUS", "featurecla": "Populated place", "pop_max": 5000}, {"type": "Point", "coordinates": [140, 60]})],
    }

    def opener(self, url, data):
        return _fc(self.NE[url.rsplit("/", 1)[1]])

    def test_russia_download_filters_and_keeps_everything_outside_focus(self):
        d = tempfile.mkdtemp()
        self.assertTrue(mapfetch.fetch_country(d, True, opener=self.opener))
        rd = lambda n: json.load(open(os.path.join(d, n), encoding="utf-8"))["features"]  # noqa: E731
        reg = rd("auto_regions.geojson")
        self.assertEqual(sorted(f["properties"]["name_ru"] for f in reg), ["Республика Крым", "Тульская область"])
        self.assertEqual((len(rd("auto_rivers.geojson")), len(rd("auto_lakes.geojson")), len(rd("auto_places.geojson"))), (1, 1, 3))
        calls = []
        self.assertTrue(mapfetch.fetch_country(d, True, opener=lambda u, b: calls.append(1)))
        self.assertEqual(calls, [])                         # повторно ничего не качается
        files = [os.path.join(d, n) for n in sorted(os.listdir(d))]
        pk = offmap.build_pack([(f, "") for f in files], offmap.focus_boxes([(50.2, 30.2)], 10), 12)
        self.assertEqual(sorted(p[0] for p in pk["pl"]), ["Малый", "Симферополь", "Тула"])   # «Малый» далеко от фокуса, но это база России
        self.assertEqual(len(pk["L"]["reg"]), 2)
        self.assertFalse(mapfetch.fetch_country(tempfile.mkdtemp(), True, opener=lambda u, b: (_ for _ in ()).throw(OSError("нет сети"))))

    def test_size_limit_lowers_detail(self):
        d = tempfile.mkdtemp()
        rnd = random.Random(3)
        ring = [[30 + i / 3000.0 + rnd.uniform(-.002, .002), 50 + rnd.uniform(-.002, .002)] for i in range(3000)] + [[31, 51], [30, 51]]
        ring.append(ring[0])
        with open(os.path.join(d, "districts.geojson"), "wb") as fh:
            fh.write(_fc([({"name": "Д"}, {"type": "Polygon", "coordinates": [ring]})]))
        big = geo._from_mapdata(d, None, 40, 12, 100.0)
        os.remove(os.path.join(d, ".offline_pack.cache"))
        small = geo._from_mapdata(d, None, 40, 12, 0.0005)
        self.assertEqual((big["zmax"], small["zmax"]), (12, 8))
        self.assertLess(len(offmap.dumps(small)), len(offmap.dumps(big)))


if __name__ == "__main__":
    unittest.main()
