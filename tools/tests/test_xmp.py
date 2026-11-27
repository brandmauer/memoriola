"""Метки лиц XMP: чтение (MWG, Microsoft, PNG, sidecar), сопоставление имён, подтверждение, аватар из лица."""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import faces, gedcom, media, model, textio, xmp  # noqa: E402
import build  # noqa: E402

MEDIA = os.path.join(ROOT, "project", "media")
FAM = os.path.join(ROOT, "project", "sample.ged")
WT = os.path.join(ROOT, "sample", "webtrees_style.ged")

MWG = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
       'xmlns:mwg-rs="http://www.metadataworkinggroup.com/schemas/regions/" xmlns:stArea="http://ns.adobe.com/xap/1.0/sType/Area#">'
       '<mwg-rs:Regions rdf:parseType="Resource"><mwg-rs:RegionList><rdf:Bag>'
       '<rdf:li rdf:parseType="Resource"><mwg-rs:Name>Иван Петров</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type><mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.4" stArea:unit="normalized"/></rdf:li>'
       '<rdf:li rdf:parseType="Resource"><mwg-rs:Name>Мария Петрова</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type><mwg-rs:Area stArea:x="0.1" stArea:y="0.2" stArea:w="0.1" stArea:h="0.2" stArea:unit="normalized"/></rdf:li>'
       '<rdf:li rdf:parseType="Resource"><mwg-rs:Name>Собака</mwg-rs:Name><mwg-rs:Type>Pet</mwg-rs:Type><mwg-rs:Area stArea:x="0.9" stArea:y="0.9" stArea:w="0.1" stArea:h="0.1" stArea:unit="normalized"/></rdf:li>'
       '</rdf:Bag></mwg-rs:RegionList></mwg-rs:Regions></rdf:Description></rdf:RDF></x:xmpmeta>').encode("utf-8")
MS = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
      'xmlns:MP="http://ns.microsoft.com/photo/1.2/" xmlns:MPRI="http://ns.microsoft.com/photo/1.2/t/RegionInfo#" xmlns:MPReg="http://ns.microsoft.com/photo/1.2/t/Region#">'
      '<MP:RegionInfo rdf:parseType="Resource"><MPRI:Regions><rdf:Bag><rdf:li><rdf:Description MPReg:PersonDisplayName="Анна Иванова" MPReg:Rectangle="0.1, 0.2, 0.3, 0.4"/></rdf:li></rdf:Bag></MPRI:Regions></MP:RegionInfo>'
      '</rdf:Description></rdf:RDF></x:xmpmeta>').encode("utf-8")


def jpeg(packet, w=800, h=600):
    seg = xmp.XMP_HEAD + packet
    sof = b"\xff\xc0" + struct.pack(">H", 11) + b"\x08" + struct.pack(">HH", h, w) + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(seg) + 2) + seg + sof + b"\xff\xda\x00\x02" + b"\xff\xd9"


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return path


class Reading(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_mwg_two_faces_pet_ignored_center_converted(self):
        r = xmp.read(write(os.path.join(self.d, "a.jpg"), jpeg(MWG)))
        self.assertEqual((r["w"], r["h"]), (800, 600))
        self.assertEqual([f["name"] for f in r["faces"]], ["Иван Петров", "Мария Петрова"])
        f = r["faces"][0]
        self.assertAlmostEqual(f["x"], 0.4)
        self.assertAlmostEqual(f["y"], 0.3)

    def test_microsoft_rectangle(self):
        r = xmp.read(write(os.path.join(self.d, "b.jpg"), jpeg(MS)))
        f = r["faces"][0]
        self.assertEqual((f["name"], f["x"], f["y"], f["w"], f["h"], f["src"]), ("Анна Иванова", 0.1, 0.2, 0.3, 0.4, "ms"))

    def test_sidecar_xmp(self):
        p = write(os.path.join(self.d, "c.jpg"), b"\xff\xd8\xff\xd9")
        write(p + ".xmp", MS)
        self.assertEqual(xmp.read(p)["faces"][0]["name"], "Анна Иванова")

    def test_png_itxt(self):
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + b"\0\0\0\0"
        itxt = b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + MS
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II", 300, 200) + b"\x08\x02\x00\x00\x00") + chunk(b"iTXt", itxt) + chunk(b"IEND", b"")
        r = xmp.read(write(os.path.join(self.d, "d.png"), png))
        self.assertEqual((r["w"], r["h"], len(r["faces"])), (300, 200, 1))

    def test_broken_files_do_not_raise(self):
        for name, data in (("e.jpg", b"not a jpeg"), ("f.jpg", b"\xff\xd8\xff\xe1\x00\x10garbage"), ("g.png", b"xx")):
            r = xmp.read(write(os.path.join(self.d, name), data))
            self.assertEqual(r["faces"], [])


def prep(ged_text, faces_by_item):
    recs, _ = gedcom.parse(ged_text)
    m = model.build(recs)
    items = [{"path": "a.jpg", "name": "a.jpg", "collection": "", "w": 800, "h": 600, "faces": [
        {"name": n, "x": 0.4, "y": 0.3, "w": 0.1, "h": 0.2, "src": "mwg"} for n in faces_by_item]}]
    for p in m.persons.values():
        p.media_items = []
    return m, items


GED = ("0 @I1@ INDI\n1 NAME Иван Иванович /Петров/\n0 @I2@ INDI\n1 NAME Иван /Сидоров/\n0 @I3@ INDI\n1 NAME Иван /Сидоров/\n0 @I4@ INDI\n1 NAME Анна /Петрова/\n0 TRLR\n")


class Matching(unittest.TestCase):
    def test_exact_partial_ambiguous_none(self):
        m, items = prep(GED, ["Анна Петрова", "Иван Петров", "Иван Сидоров", "Мама", "Кто-то Чужой"])
        names = {n["name"]: n for n in faces.apply(m, items, {}, [])}
        self.assertEqual((names["Анна Петрова"]["pid"], names["Анна Петрова"]["status"]), ("I4", "предположение"))
        self.assertEqual(names["Иван Петров"]["pid"], "I1")                  # без отчества: частичное совпадение
        self.assertEqual(names["Иван Сидоров"]["status"], "неоднозначно")   # двое тёзок: не угадываем
        self.assertIsNone(names["Иван Сидоров"]["pid"])
        self.assertEqual(names["Мама"]["status"], "нет")
        self.assertEqual(names["Кто-то Чужой"]["status"], "нет")

    def test_aliases_confirm_and_reject(self):
        m, items = prep(GED, ["Иван Сидоров", "Анна Петрова"])
        al = [(faces.norm("Иван Сидоров"), "I3", "", "ok"), (faces.norm("Анна Петрова"), "", "", "out")]
        names = {n["name"]: n for n in faces.apply(m, items, {}, al)}
        self.assertEqual((names["Иван Сидоров"]["pid"], names["Иван Сидоров"]["status"]), ("I3", "подтверждено"))
        self.assertEqual((names["Анна Петрова"]["pid"], names["Анна Петрова"]["status"]), (None, "вне родословной"))

    def test_hide_unconfirmed_keeps_photo_out_of_person(self):
        m, items = prep(GED, ["Анна Петрова"])
        faces.apply(m, items, {}, [], show_unconfirmed=False)
        self.assertEqual(m.persons["@I4@"].media_items, [])
        m, items = prep(GED, ["Анна Петрова"])
        faces.apply(m, items, {}, [], show_unconfirmed=True)
        self.assertEqual(len(m.persons["@I4@"].media_items), 1)
        self.assertEqual(m.persons["@I4@"].crop[0], "a.jpg")

    def test_crop_stays_inside_image(self):
        for box in ({"x": 0.0, "y": 0.0, "w": 0.1, "h": 0.1}, {"x": 0.9, "y": 0.9, "w": 0.1, "h": 0.1}, {"x": 0.2, "y": 0.2, "w": 0.9, "h": 0.9}):
            s, px, py = faces.crop(box, 800, 600)
            self.assertTrue(100 <= s <= 5000 and 0 <= px <= 100 and 0 <= py <= 100, (s, px, py))

    def test_read_aliases_file(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "name_aliases.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            f.write("Имя в метке;ID;Коллекция;Статус\r\nХавронья;I12;;подтверждено\r\nГость;;;отклонено\r\n")
        rows = faces.read_aliases(p)
        self.assertEqual(rows[0], ("хавронья", "I12", "", "ok"))
        self.assertEqual(rows[1][3], "out")


class Site(unittest.TestCase):
    def read(self, out, rel):
        with open(os.path.join(out, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_build_with_faces(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "s")
        build.main(["--gedcom", WT, "--out", out, "--media", MEDIA])
        faces_html = self.read(out, "faces.html")
        self.assertIn("Неизвестный Гость", faces_html)
        self.assertIn("Есть в родословной", faces_html)
        self.assertIn("Домна Семёнова", self.read(out, "data/name_queue.csv"))
        self.assertIn("data-faces=", self.read(out, "media.html"))
        self.assertIn("faces.html", self.read(out, "media.html"))
        self.assertIn('class="sil pf fc', self.read(out, "people/I3.html"))      # Домна без фото в GEDCOM: аватар из лица
        self.assertIn("Метки лиц (XMP)", self.read(out, "admin.html"))
        search = json.loads(self.read(out, "data/search.js")[len("window.SEARCH="):-2])
        self.assertTrue(any("Неизвестный Гость" in x[4] for x in search["media"]))

    def test_alias_confirmation_from_project_folder(self):
        d = tempfile.mkdtemp()
        proj = os.path.join(d, "project")
        os.makedirs(proj)
        with open(os.path.join(proj, "name_aliases.csv"), "w", encoding="utf-8-sig", newline="") as f:
            f.write("Имя в метке;ID;Коллекция;Статус\r\nХавронья;I12;;подтверждено\r\n")
        out = os.path.join(d, "s")
        build.main(["--gedcom", FAM, "--out", out, "--media", MEDIA, "--project", proj])
        page = self.read(out, "faces.html")
        i = page.index("Хавронья")
        self.assertIn("подтверждено", page[i:i + 600])


if __name__ == "__main__":
    unittest.main()
