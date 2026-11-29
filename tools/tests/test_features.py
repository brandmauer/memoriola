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


class FamilyGeo(unittest.TestCase):
    GED = ("0 @I1@ INDI\n1 NAME Пётр /Иванов/\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Мария /Иванова/\n1 FAMS @F1@\n"
           "0 @I3@ INDI\n1 NAME Анна /Иванова/\n1 FAMC @F1@\n0 @I4@ INDI\n1 NAME Чужой /Человек/\n"
           "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n0 TRLR\n")
    KML = '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Дорога</name><LineString><coordinates>37,55,0 37.1,55.1,0</coordinates></LineString></Placemark></Document></kml>'

    def _files(self, names):
        d = tempfile.mkdtemp()
        out = []
        for n in names:
            p = os.path.join(d, n)
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.KML)
            out.append(p)
        return d, out

    def test_by_id_in_csv_goes_to_all_members(self):
        m = load(self.GED)
        d, files = self._files(["trip.kml"])
        fgeo, used, errs, _ = geo.bind_families(m, files, [("trip.kml", "F1", "")])
        self.assertEqual(errs, [])
        self.assertEqual(used, set(files))
        self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I1", "I2", "I3"})
        self.assertEqual(fgeo["f0"]["n"], "trip.kml")
        self.assertEqual(len(fgeo["f0"]["p"][0]), 6)

    def test_children_only_and_by_names(self):
        m = load(self.GED)
        d, files = self._files(["a.kml"])
        geo.bind_families(m, files, [("a.kml", "Мария Иванова", "дети")])
        self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I3"})

    def test_file_name_prefix(self):
        m = load(self.GED)
        d, files = self._files(["F1 поездка.kml", "other.kml"])
        _, used, errs, _ = geo.bind_families(m, files, [])
        self.assertEqual(used, {files[0]})
        self.assertEqual(errs, [])

    def test_several_families_in_file_name(self):
        ged = self.GED.replace("0 TRLR\n", "0 @I5@ INDI\n1 NAME Иван /Петров/\n1 FAMS @F2@\n0 @F2@ FAM\n1 HUSB @I5@\n0 TRLR\n")
        for name in ("F1 F2 маршрут.kml", "F1_F2_маршрут.kml", "F1,F2 маршрут.kml"):
            m = load(ged)
            d, files = self._files([name])
            _, used, errs, info = geo.bind_families(m, files, [])
            self.assertEqual(used, set(files), name)
            self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I1", "I2", "I3", "I5"}, name)
            self.assertEqual(len(info), 2)

    def test_unknown_family_and_file_reported(self):
        m = load(self.GED)
        d, files = self._files(["a.kml"])
        _, used, errs, _ = geo.bind_families(m, files, [("a.kml", "F99", ""), ("нет.kml", "F1", "")])
        self.assertEqual(used, set())
        self.assertEqual(len(errs), 2)

    def test_person_page_has_embedded_map(self):
        from gensite import render
        m = load(self.GED + "")
        d, files = self._files(["F1_trip.kml"])
        geo.bind_families(m, files, [])
        render.KML_MAP = True
        try:
            cfg = {"theme": "light", "font": "sans", "title": "T"}
            html = render.page_person(m, cfg, m.persons["@I3@"])
            self.assertIn('id="mapbox" class="emb"', html)
            self.assertIn("GS_PM", html)
            self.assertIn("fgeo.js", html)
            self.assertNotIn("data/map.js", html)
            self.assertNotIn("offline.js", html)
            self.assertNotIn("data-z=", html)
            self.assertNotIn('id="mapbox"', render.page_person(m, cfg, m.persons["@I4@"]))
        finally:
            render.KML_MAP = False


class IdAnywhereInName(unittest.TestCase):
    GED = FamilyGeo.GED.replace("@I1@", "@I0007@").replace("@I2@", "@I0008@").replace("@I3@", "@I0009@").replace("@F1@", "@F0060@")

    def _files(self, names):
        return FamilyGeo._files(self, names)

    KML = FamilyGeo.KML

    def test_person_id_in_middle_of_name(self):
        m = load(self.GED)
        d, files = self._files(["Д.Д.Рыков.I0007.kml"])
        fgeo, used, errs, info = geo.bind_families(m, files, [])
        self.assertEqual((used, errs), (set(files), []))
        self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I0007"})
        self.assertEqual(len(info), 1)

    def test_family_id_in_middle_of_name(self):
        m = load(self.GED)
        d, files = self._files(["Семья Булах.F0060.kml"])
        _, used, errs, _ = geo.bind_families(m, files, [])
        self.assertEqual(errs, [])
        self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I0007", "I0008", "I0009"})
        self.assertTrue(getattr(m.families["@F0060@"], "geo_keys", None))

    def test_short_and_padded_ids_match(self):
        m = load(self.GED)
        d, files = self._files(["trip I7.kml"])
        geo.bind_families(m, files, [])
        self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {"I0007"})

    def test_person_in_csv_by_id_and_name(self):
        for key, who in (("I0007", "I0007"), ("Анна Иванова", "I0009")):
            m = load(self.GED)
            d, files = self._files(["a.kml"])
            _, _, errs, _ = geo.bind_families(m, files, [("a.kml", key, "")])
            self.assertEqual(errs, [], key)
            self.assertEqual({p.id for p in m.persons.values() if getattr(p, "geo_keys", None)}, {who}, key)

    def test_pages_have_map(self):
        from gensite import render
        m = load(self.GED)
        d, files = self._files(["Семья Булах.F0060.kml", "Д.Д.Рыков.I0007.kml"])
        geo.bind_families(m, files, [])
        render.KML_MAP = True
        try:
            cfg = {"theme": "light", "font": "sans", "title": "T"}
            self.assertIn('id="mapbox"', render.page_person(m, cfg, m.persons["@I0007@"]))
            self.assertIn('id="mapbox"', render.page_person(m, cfg, m.persons["@I0009@"]))
            self.assertIn('id="mapbox"', render.page_family(m, cfg, m.families["@F0060@"]))
        finally:
            render.KML_MAP = False


class OfflineOff(unittest.TestCase):
    def test_flag_in_map_data(self):
        m = load("0 @I1@ INDI\n1 NAME А /Б/\n0 TRLR\n")
        off = {"pack": None, "placeholder": False, "zmax": 7, "disabled": True}
        self.assertTrue(geo.map_data(m, {}, off)["nooff"])
        self.assertFalse(geo.map_data(m, {}, {"pack": {}, "placeholder": False, "zmax": 7})["nooff"])


class PedLayout(unittest.TestCase):
    GED = ("0 @I1@ INDI\n1 NAME Юрий /Рыков/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Павел /Рыков/\n1 SEX M\n1 FAMC @F1@\n1 FAMS @F2@\n"
           "0 @I3@ INDI\n1 NAME Полина /Рыкова/\n1 FAMC @F2@\n0 @I4@ INDI\n1 NAME Иван /Рыков/\n1 FAMC @F2@\n0 @I5@ INDI\n1 NAME Одинокий /Рыков/\n1 FAMC @F3@\n"
           "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 @F2@ FAM\n1 HUSB @I2@\n1 CHIL @I3@\n1 CHIL @I4@\n0 @F3@ FAM\n1 CHIL @I5@\n0 TRLR\n")

    def _boxes(self, html):
        import re
        return {n: (int(x), int(y)) for x, y, n in re.findall(r'left:(\d+)px;top:(\d+)px[^>]*><span>([^<]*)', html)}

    def test_single_child_chain_is_straight_and_fork_is_centered(self):
        from gensite import render
        m = load(self.GED)
        b = self._boxes(render._pedd("../", m.persons["@I1@"], 2, 2))
        self.assertEqual(b["Юрий Рыков"][1], b["Павел Рыков"][1])                     # Юрий и Павел на одной линии
        mid = (b["Полина Рыкова"][1] + b["Иван Рыков"][1]) / 2
        self.assertEqual(b["Павел Рыков"][1], mid)                                    # родитель по центру между детьми
        self.assertEqual(len(b), 4)

    def test_no_stub_without_relatives(self):
        from gensite import render
        m = load(self.GED)
        h = render._pedd("../", m.persons["@I5@"], 2, 2)
        self.assertIn('d=""', h)


class OneSidedLinks(unittest.TestCase):
    def test_missing_famc_fams_are_restored(self):
        ged = ("0 @I1@ INDI\n1 NAME Дмитрий /Рыков/\n0 @I2@ INDI\n1 NAME Сын1 /Рыков/\n0 @I3@ INDI\n1 NAME Сын2 /Рыков/\n1 FAMC @F1@\n"
               "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 TRLR\n")
        m = load(ged)
        p = m.persons["@I1@"]
        self.assertEqual([c.id for f in p.fams for c in f.children], ["I2", "I3"])      # I1 без FAMS, I3 без CHIL в семье, I2 без FAMC
        self.assertEqual(model.father(m.persons["@I2@"]).id, "I1")


class PedigreeAndTreeKids(unittest.TestCase):
    GED = ("0 @I1@ INDI\n1 NAME Дмитрий /Рыков/\n1 SEX M\n1 FAMS @F1@\n1 FAMS @F2@\n0 @I2@ INDI\n1 NAME Мария /Рыкова/\n1 SEX F\n1 FAMS @F1@\n"
           "0 @I3@ INDI\n1 NAME Юрий /Рыков/\n1 SEX M\n1 FAMC @F1@\n0 @I4@ INDI\n1 NAME Михаил /Рыков/\n1 SEX M\n1 FAMC @F1@\n"
           "0 @I5@ INDI\n1 NAME Борис /Рыков/\n1 SEX M\n1 FAMC @F1@\n0 @I6@ INDI\n1 NAME Анатолий /Рыков/\n1 SEX M\n1 FAMC @F1@\n"
           "0 @I7@ INDI\n1 NAME Пётр /Рыков/\n1 SEX M\n1 FAMC @F2@\n"
           "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n1 CHIL @I4@\n1 CHIL @I5@\n1 CHIL @I6@\n0 @F2@ FAM\n1 HUSB @I1@\n1 CHIL @I7@\n0 TRLR\n")

    def test_pedigree_has_all_children_of_all_marriages(self):
        from gensite import render
        m = load(self.GED)
        h = render._pedd("", m.persons["@I1@"], 2, 2)
        for name in ("Юрий", "Михаил", "Борис", "Анатолий", "Пётр"):
            self.assertIn("<span>%s Рыков</span>" % name, h)

    def test_single_link_is_straight(self):
        import re
        from gensite import render
        m = load(self.GED)
        h = render._pedd("", m.persons["@I7@"], 2, 2)          # у Петра один родитель: линия без излома
        self.assertNotIn("V", re.search(r'<path d="([^"]*)"', h).group(1))

    def test_tree_js_shows_children_of_all_marriages(self):
        js = open(os.path.join(ROOT, "tools", "gensite", "assets", "tree.js"), encoding="utf-8").read()
        self.assertIn("function kidsOf", js)
        self.assertIn("function measureD", js)


class IdExactBeatsNumeric(unittest.TestCase):
    def test_i0007_and_i7_are_different(self):
        ged = ("0 @I0007@ INDI\n1 NAME А /Б/\n0 @I7@ INDI\n1 NAME В /Г/\n0 TRLR\n")
        m = load(ged)
        got = [o.id for k, o in geo._name_targets(m, "Х.I0007.kml")]
        self.assertEqual(got, ["I0007"])


class PlacesFolders(unittest.TestCase):
    def test_places_page_loads_all_geo_files(self):
        from gensite import render
        m = load("0 @I1@ INDI\n1 NAME А /Б/\n0 TRLR\n")
        cfg = {"theme": "light", "font": "sans", "title": "T"}
        self.assertIn("data/geofiles.js", render.page_places(m, cfg, True, True))
        self.assertNotIn("data/geofiles.js", render.page_places(m, cfg, True, False))


if __name__ == "__main__":
    unittest.main()
