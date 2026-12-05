"""Служебные имена слоёв («Untitled layer», «Слой без названия») не показываются."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import geo  # noqa: E402

KML = '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Untitled layer</name><Folder><name>Слой без названия</name><Placemark><name>А</name><Point><coordinates>37,55,0</coordinates></Point></Placemark></Folder></Document></kml>'


class Blank(unittest.TestCase):
    def test_names(self):
        for t in ("Untitled layer", "untitled map", "Слой без названия", "Без названия", "Untitled"):
            self.assertTrue(geo.blank_name(t), t)
        self.assertFalse(geo.blank_name("Семья Булах"))

    def test_parse_and_title(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Моя карта.kml")
            open(p, "w", encoding="utf-8").write(KML)
            pts, _ = geo.parse_kml(p)
            self.assertEqual(pts[0]["folder"], "")
            self.assertEqual(geo.geo_title(p), "Моя карта")


if __name__ == "__main__":
    unittest.main()
