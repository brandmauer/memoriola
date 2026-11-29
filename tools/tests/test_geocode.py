"""Автопоиск координат мест: варианты запросов, кэш, приблизительные точки, нет интернета, places_coords.csv, слияние одинаковых названий."""
import json
import os
import sys
import tempfile
import unittest
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, geocode, model  # noqa: E402

GED = """0 HEAD
0 @I1@ INDI
1 NAME Иван /Рыков/
1 BIRT
2 DATE 1900
2 PLAC д. Иваново, Ленинский р-н, Тульская обл., Россия
1 DEAT
2 PLAC Москва
0 @I2@ INDI
1 NAME Пётр /Рыков/
1 BIRT
2 PLAC москва
1 RESI
2 PLAC Неизвестно
0 @I3@ INDI
1 NAME Анна /Рыкова/
1 BIRT
2 PLAC Тульская область
0 TRLR
"""


def load():
    recs, _ = gedcom.parse(GED)
    return model.build(recs)


def fake(table, calls):
    """opener для geocode: table {подстрока запроса: (lat, lon)}; всё остальное «не найдено»."""
    def opener(url):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        q = qs["q"][0]
        calls.append(q)
        for k, (la, lo) in table.items():
            if q == k:
                if "photon" in url:
                    return json.dumps({"features": [{"geometry": {"coordinates": [lo, la]}, "properties": {"name": q}}]}).encode()
                return json.dumps([{"lat": str(la), "lon": str(lo), "display_name": q}]).encode()
        return b"{\"features\": []}" if "photon" in url else b"[]"
    return opener


def down(url):
    raise OSError("нет сети")


class Variants(unittest.TestCase):
    def test_abbreviations_and_empire_removed(self):
        v = geocode.variants("д. Иваново, Ленинский р-н, Тульская обл., Россия")
        self.assertEqual(v[0], ("Иваново, Ленинский район, Тульская область, Россия", 0))
        self.assertIn(("Иваново, Тульская область, Россия", 0), v)
        self.assertEqual(v[-1][1] > 0, True)
        self.assertTrue(all("Империя" not in q for q, _ in geocode.variants("с. Х, Нижегородская губ., Российская империя")))

    def test_no_namesake_guess_without_region(self):
        for q, k in geocode.variants("д. Иваново, Ленинский р-н, Тульская обл., Россия"):
            self.assertNotEqual(q, "Иваново, Россия")

    def test_noise(self):
        self.assertEqual(geocode.variants("?"), [])
        self.assertEqual(geocode.variants("Неизвестно"), [])


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cache = os.path.join(self.tmp, "geocache.json")
        self.noslp = lambda s: None

    def test_same_name_is_one_place(self):
        m = load()
        self.assertEqual(len([p for p in m.places.values() if p.name.casefold() == "москва"]), 1)

    def test_exact_then_cache_without_network(self):
        m, calls = load(), []
        t = {"Иваново, Ленинский район, Тульская область, Россия": (54.1, 37.5), "Москва": (55.75, 37.62), "Тульская область": (54.0, 37.6)}
        st = geocode.run(m, self.cache, True, 600, log=lambda s: None, opener=fake(t, calls), sleep=self.noslp)
        self.assertEqual((st["found"], st["approx"], st["missing"], st["skipped"]), (3, 0, 0, 1))
        ivan = next(p for p in m.places.values() if p.name.startswith("д. Иваново"))
        self.assertEqual((ivan.lat, ivan.lon), (54.1, 37.5))
        self.assertTrue(ivan.coord_src.startswith("OpenStreetMap"))
        n0 = len(calls)
        m2 = load()                                           # вторая сборка: всё из кэша, интернет не нужен
        st2 = geocode.run(m2, self.cache, True, 600, log=lambda s: None, opener=down, sleep=self.noslp)
        self.assertEqual((st2["found"], st2["cached"], st2["offline"]), (3, 3, False))
        self.assertEqual(len(calls), n0)

    def test_approximate_fallback_is_flagged(self):
        m, calls = load(), []
        t = {"Ленинский район, Тульская область, Россия": (54.2, 37.4)}
        geocode.run(m, self.cache, True, 600, log=lambda s: None, opener=fake(t, calls), sleep=self.noslp)
        ivan = next(p for p in m.places.values() if p.name.startswith("д. Иваново"))
        self.assertTrue(ivan.coord_approx)
        self.assertIn("приблизительно", ivan.coord_src)

    def test_offline_stops_quickly_and_does_not_cache_failures(self):
        m, calls = load(), []
        def opener(url):
            calls.append(url)
            raise OSError("нет сети")
        st = geocode.run(m, self.cache, True, 600, log=lambda s: None, opener=opener, sleep=self.noslp)
        self.assertTrue(st["offline"])
        self.assertEqual(st["found"], 0)
        self.assertLessEqual(len(calls), 2 * geocode.FAIL_LIMIT + 2)
        self.assertFalse(geocode.load_cache(self.cache)["q"])
        self.assertTrue(all(p.lat is None for p in m.places.values()))

    def test_disabled_makes_no_requests(self):
        m, calls = load(), []
        geocode.run(m, self.cache, False, 600, log=lambda s: None, opener=fake({}, calls), sleep=self.noslp)
        self.assertEqual(calls, [])

    def test_photon_fallback(self):
        m = load()
        def opener(url):
            if "nominatim" in url:
                raise OSError("Nominatim недоступен")
            return fake({"Москва": (55.7, 37.6)}, [])(url)
        geocode.run(m, self.cache, True, 600, log=lambda s: None, opener=opener, sleep=self.noslp)
        msk = next(p for p in m.places.values() if p.name.casefold() == "москва")
        self.assertEqual(msk.lat, 55.7)

    def test_gedcom_coords_not_overwritten(self):
        m = load()
        pl = next(p for p in m.places.values() if p.name.casefold() == "москва")
        pl.lat, pl.lon = 1.0, 2.0
        calls = []
        geocode.run(m, self.cache, True, 600, log=lambda s: None, opener=fake({"Москва": (55.7, 37.6)}, calls), sleep=self.noslp)
        self.assertEqual((pl.lat, pl.lon), (1.0, 2.0))
        self.assertNotIn("Москва", calls)

    def test_manual_csv_wins(self):
        m = load()
        pl = next(p for p in m.places.values() if p.name.casefold() == "москва")
        pl.lat, pl.lon = 1.0, 2.0
        path = os.path.join(self.tmp, "places_coords.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write("Место;Широта;Долгота\nМосква;55,75;37,62\nТульская область; 54.0, 37.6\nПлохое;999;1\n")
        n = geocode.apply_manual(m, geocode.read_manual(path))
        self.assertEqual(n, 2)
        self.assertEqual((pl.lat, pl.lon, pl.coord_src), (55.75, 37.62, "places_coords.csv"))


if __name__ == "__main__":
    unittest.main()


class Pick(unittest.TestCase):
    def test_city_not_admin_boundary(self):
        items = [{"category": "boundary", "type": "administrative", "lat": "55.7098", "lon": "37.0537", "display_name": "Москва"},
                 {"category": "place", "type": "city", "lat": "55.7506", "lon": "37.6175", "display_name": "Москва"}]
        got = geocode.lookup("Москва", lambda url: json.dumps(items).encode())
        self.assertEqual((got["lat"], got["lon"]), (55.7506, 37.6175))

    def test_federal_city_ignores_foreign_oblast(self):
        self.assertEqual(geocode.variants("г. Москва, Московская обл., Россия"), [("Москва", 0)])

    def test_old_cache_version_dropped(self):
        path = os.path.join(tempfile.mkdtemp(), "c.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "q": {"Москва": {"lat": 1, "lon": 2}}}, f)
        self.assertEqual(geocode.load_cache(path)["q"], {})
