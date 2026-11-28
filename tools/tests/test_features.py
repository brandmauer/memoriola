"""Карта и KML, заметки (Markdown и HTML), русские даты, перевод типов, порядок медиа, портрет, данные поиска."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, geo, model, richtext  # noqa: E402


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


    def test_broken_file(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.kml")
        with open(p, "w") as f:
            f.write("не xml")
        pts, errs = geo.parse_kml(p)
        self.assertEqual((pts, len(errs)), ([], 1))


    def test_gpx(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.gpx")
        with open(p, "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><wpt lat="55.75" lon="37.61"><name>Дом</name><ele>150</ele></wpt>'
                    '<trk><name>Путь</name><trkseg><trkpt lat="55.0" lon="37.0"/><trkpt lat="55.1" lon="37.1"/><trkpt lat="55.2" lon="37.3"/></trkseg></trk>'
                    '<wpt lat="999" lon="1"><name>Плохая</name></wpt></gpx>')
        pts, errs = geo.parse_geo(p)
        self.assertEqual([x["name"] for x in pts], ["Дом", "Путь"])
        self.assertEqual(len(pts[1]["line"]), 3)
        self.assertIn("Высота", pts[0]["desc"])
        self.assertEqual(len(errs), 1)

    def test_kml_line(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.kml")
        with open(p, "w", encoding="utf-8") as f:
            f.write('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Дорога</name><LineString><coordinates>37,55,0 37.1,55.1,0</coordinates></LineString></Placemark></Document></kml>')
        pts, _ = geo.parse_geo(p)
        self.assertEqual((len(pts), len(pts[0]["line"])), (1, 2))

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




class Convert(unittest.TestCase):
    def test_kinds(self):
        from gensite import media
        for ext, k in (("wmv", "video"), ("flv", "video"), ("aiff", "audio"), ("wma", "audio"), ("heic", "photo"), ("tga", "photo")):
            self.assertEqual(media.kind(ext), k)
        self.assertFalse(media.kind("bmp") == "doc")
        self.assertNotIn("bmp", media.VIEWABLE)

    def test_convert_files(self):
        import shutil
        import subprocess
        from gensite import media
        ff = shutil.which("ffmpeg")
        if not ff:
            self.skipTest("нет ffmpeg")
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as out:
            subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=0.3", os.path.join(src, "a.wav")], check=True)
            subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=0.3:s=64x48", os.path.join(src, "v.mkv")], check=True)
            subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=0.1:s=32x32", "-frames:v", "1", os.path.join(src, "p.bmp")], check=True)
            items = media.scan(src)
            problems = []
            self.assertEqual(media.make_playable(items, src, out, problems), 2)
            play, n = media.make_images(items, src, out, problems)
            self.assertEqual(n, 1)
            self.assertEqual(problems, [])
            by = {i["name"]: i for i in items}
            self.assertTrue(by["a.wav"]["play"].endswith(".m4a"))
            self.assertTrue(by["v.mkv"]["play"].endswith(".mp4"))
            self.assertTrue(by["p.bmp"]["viewable"])


class DocConv(unittest.TestCase):
    def test_rtf_and_table(self):
        from gensite import docconv
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "a.rtf")
            with open(p, "wb") as f:
                f.write(rb"{\rtf1\ansi\ansicpg1251 {\fonttbl{\f0 Arial;}}\pard \b \'cf\'f0\'e8\'e2\'e5\'f2\b0  \i \'ec\'e8\'f0\i0\par \u1055?\u1086?\u1082?\u1072?\par}")
            md = docconv.to_md(p)
        self.assertIn("**Привет**", md)
        self.assertIn("*мир*", md)
        self.assertIn("Пока", md)

    def test_md_table(self):
        h = richtext.render_md("| А | Б |\n| --- | --- |\n| 1 | 2 |")
        self.assertIn("<th>А</th>", h)
        self.assertIn("<td>2</td>", h)


class GeoRobust(unittest.TestCase):
    def _parse(self, name, data):
        d = tempfile.mkdtemp()
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data)
        return geo.parse_geo(p)

    def test_kml_noname_spaces_gxtrack_bom(self):
        kml = ("\n \ufeff<?xml version=\"1.0\" encoding=\"UTF-8\"?><kml xmlns=\"http://www.opengis.net/kml/2.2\" xmlns:gx=\"http://www.google.com/kml/ext/2.2\"><Document>"
               "<Placemark><Point><coordinates>37.6, 55.7, 0</coordinates></Point></Placemark>"
               "<Placemark><name>Трек &amp; AT&T</name><gx:Track><gx:coord>37.1 55.1 0</gx:coord><gx:coord>37.2 55.2 0</gx:coord></gx:Track></Placemark>"
               "</Document></kml>").encode("utf-8")
        pts, _ = self._parse("a.kml", kml)
        self.assertEqual(len(pts), 2)
        self.assertEqual(pts[0]["name"], "Без названия")
        self.assertAlmostEqual(pts[0]["lat"], 55.7)
        self.assertEqual(len(pts[1]["line"]), 2)

    def test_gpx_cp1251_and_broken_kml(self):
        gpx = "<?xml version=\"1.0\" encoding=\"windows-1251\"?><gpx><wpt lat=\"55\" lon=\"37\"><name>Тёст</name></wpt></gpx>".encode("cp1251")
        pts, _ = self._parse("a.gpx", gpx)
        self.assertEqual(pts[0]["name"], "Тёст")
        pts, err = self._parse("b.kml", "<kml><Placemark><name>Ок</name><Point><coordinates>30,50</coordinates></Point></Placemark><Placemark><name>x</kml>".encode("utf-8"))
        self.assertEqual(pts[0]["name"], "Ок")
        self.assertTrue(err)

    def test_est_date(self):
        self.assertEqual(model.parse_date("EST 1850")["disp"], "1850 (?)")


class DotFolders(unittest.TestCase):
    def test_scan_skips_dot_folders(self):
        from gensite import media
        d = tempfile.mkdtemp()
        for rel in ("a.txt", ".hid/b.txt", "x/.cache/c.txt", "x/d.txt", ".hid/deep/e.txt"):
            full = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w").write("1")
        self.assertEqual([i["path"] for i in media.scan(d)], ["a.txt", "x/d.txt"])


if __name__ == "__main__":
    unittest.main()


class Thumbs(unittest.TestCase):
    def test_make_thumbs(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("нет Pillow")
        from gensite import media
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as out:
            import random
            r = random.Random(1)
            im = Image.new("RGB", (1600, 1200))
            im.putdata([(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(1600 * 1200)])
            im.save(os.path.join(src, "big.jpg"), quality=95)
            Image.new("RGB", (50, 50)).save(os.path.join(src, "small.jpg"))
            items = media.scan(src)
            problems = []
            th, n = media.make_thumbs(items, src, out, problems)
            self.assertEqual(n, 1)
            self.assertEqual(list(th), ["big.jpg"])
            with Image.open(os.path.join(out, *th["big.jpg"].split("/"))) as t:
                self.assertEqual(max(t.size), media.THUMB_PX)
            th2, n2 = media.make_thumbs(items, src, out, problems)
            self.assertEqual((n2, list(th2)), (0, ["big.jpg"]))            # кэш: второй запуск ничего не пересоздаёт
            self.assertEqual(problems, [])
