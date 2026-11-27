"""Карта и KML, заметки (Markdown и HTML), русские даты, перевод типов, порядок медиа, портрет, данные поиска."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, geo, model, richtext, textio  # noqa: E402
import build  # noqa: E402

FAM = os.path.join(ROOT, "project", "sample.ged")
KML = os.path.join(ROOT, "sample", "places.kml")
MEDIA = os.path.join(ROOT, "project", "media")


def load(text):
    recs, _ = gedcom.parse(text)
    return model.build(recs)


class Dates(unittest.TestCase):
    def test_russian_forms(self):
        d = model.parse_date
        self.assertEqual(d("1929 (?) г.")["disp"], "1929 (?)")
        self.assertEqual(d("12 марта 1790 г.")["disp"], "12 марта 1790")
        self.assertEqual(d("ок. 1850")["disp"], "около 1850")
        self.assertEqual(d("12.03.1790")["year"], 1790)
        self.assertIsNone(d("около весны 1880")["key"])

    def test_event_type_translation(self):
        m = load("0 @I1@ INDI\n1 NAME А /Б/\n1 FACT x\n2 TYPE Marriage\n1 EVEN\n2 TYPE Military service\n1 FACT y\n2 TYPE Особый\n0 TRLR\n")
        labels = [e.label for e in m.persons["@I1@"].events]
        self.assertEqual(sorted(labels), ["Брак", "Воинская служба", "Особый"])


class Media(unittest.TestCase):
    def test_wt_obje_sort_and_prim(self):
        m = load("0 @M1@ OBJE\n1 FILE a.jpg\n0 @M2@ OBJE\n1 FILE b.jpg\n0 @M3@ OBJE\n1 FILE c.jpg\n2 _PRIM Y\n"
                 "0 @I1@ INDI\n1 NAME А /Б/\n1 OBJE @M1@\n1 OBJE @M2@\n1 OBJE @M3@\n1 _WT_OBJE_SORT @M3@\n1 _WT_OBJE_SORT @M2@\n0 TRLR\n")
        p = m.persons["@I1@"]
        self.assertEqual(p.media, ["c.jpg", "b.jpg", "a.jpg"])
        self.assertEqual(p.media_prim, "c.jpg")

    def test_portrait_on_page(self):
        d = tempfile.mkdtemp()
        g = os.path.join(d, "t.ged")
        with open(g, "w", encoding="utf-8") as f:
            f.write("0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME А /Б/\n1 OBJE\n2 FILE photos/1953_свадьба.jpg\n0 TRLR\n")
        out = os.path.join(d, "s")
        build.main(["--gedcom", g, "--out", out, "--media", MEDIA])
        with open(os.path.join(out, "people", "I1.html"), encoding="utf-8") as f:
            self.assertIn('class="sil pf s96"', f.read())
        with open(os.path.join(out, "data", "search.js"), encoding="utf-8") as f:
            data = json.loads(f.read()[len("window.SEARCH="):-2])
        self.assertTrue(data["people"][0][8].startswith("media/photos/"))
        self.assertEqual(len(data["media"]), 4)


class Notes(unittest.TestCase):
    def test_markdown(self):
        h = richtext.render("# Заголовок\n\n**жирный** и *курсив*\n\n- один\n- два")
        self.assertIn("<h1>Заголовок</h1>", h)
        self.assertIn("<strong>жирный</strong>", h)
        self.assertIn("<ul><li>один</li><li>два</li></ul>", h)

    def test_html_is_sanitized(self):
        h = richtext.render('<p onclick="x()">Привет <b>мир</b><script>alert(1)</script><a href="javascript:alert(1)">x</a></p>')
        self.assertNotIn("script", h)
        self.assertNotIn("onclick", h)
        self.assertNotIn("javascript", h)
        self.assertIn("<b>мир</b>", h)

    def test_plain_text_escaped(self):
        self.assertIn("&lt;не тег&gt;", richtext.render("строка <не тег>"))


class Kml(unittest.TestCase):
    def test_parse_namespace_and_folders(self):
        pts, errs = geo.parse_kml(KML)
        self.assertEqual(errs, [])
        self.assertEqual([p["name"] for p in pts], ["Тамбов", "Тамбовская губерния", "Козлов"])
        self.assertEqual(pts[0]["folder"], "Тамбовская губерния")
        self.assertAlmostEqual(pts[0]["lat"], 52.721)
        self.assertAlmostEqual(pts[0]["lon"], 41.452)

    def test_kmz(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.kmz")
        with zipfile.ZipFile(p, "w") as z:
            z.write(KML, "doc.kml")
        self.assertEqual(len(geo.parse_kml(p)[0]), 3)

    def test_broken_file(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.kml")
        with open(p, "w") as f:
            f.write("не xml")
        pts, errs = geo.parse_kml(p)
        self.assertEqual((pts, len(errs)), ([], 1))

    def test_assign_segments_and_overrides(self):
        m = load("0 @I1@ INDI\n1 NAME А /Б/\n1 BIRT\n2 PLAC Тамбов, Тамбовская губерния\n1 DEAT\n2 PLAC Селёдкино\n0 TRLR\n")
        pts, _ = geo.parse_kml(KML)
        matched, amb, left = geo.assign(m, pts, [("Козлов", "Селёдкино", "add")])
        self.assertEqual((matched, amb), (2, []))
        self.assertEqual({p.name: p.coord_src for p in m.places.values()}["Селёдкино"], "places_map.csv")
        self.assertEqual(left, [pts[1]])

    def test_ambiguous_point_not_guessed(self):
        m = load("0 @I1@ INDI\n1 NAME А /Б/\n1 BIRT\n2 PLAC Заря\n0 TRLR\n")
        pts = [{"name": "Заря", "lat": 1, "lon": 1, "folder": "", "desc": ""}, {"name": "заря", "lat": 2, "lon": 2, "folder": "", "desc": ""}]
        matched, amb, _ = geo.assign(m, pts)
        self.assertEqual((matched, amb), (0, [("Заря", 2)]))

    def test_geojson_offline(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "offline_map.geojson"), "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": [[[[30, 50], [40, 50], [40, 60], [30, 50]]]]}}]}, f)
        off = geo.load_offline([d])
        self.assertFalse(off["placeholder"])
        self.assertEqual(len(off["rings"]), 1)
        self.assertTrue(geo.load_offline([None])["placeholder"])

    def test_map_page_built(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "s")
        build.main(["--gedcom", FAM, "--out", out, "--kml", KML])
        with open(os.path.join(out, "places.html"), encoding="utf-8") as f:
            self.assertIn('id="mapbox"', f.read())
        with open(os.path.join(out, "data", "map.js"), encoding="utf-8") as f:
            txt = f.read()
        data = json.loads(txt.split("\n")[0][len("window.GS_MAP="):-1])
        self.assertEqual(len(data["places"]), 3)
        self.assertEqual(data["places"][0]["cat"] in "brmdo", True)
        self.assertTrue(os.path.exists(os.path.join(out, "data", "places_unmatched.csv")))


if __name__ == "__main__":
    unittest.main()
