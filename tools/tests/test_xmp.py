"""Метки лиц XMP: чтение (MWG, Microsoft, PNG, sidecar), сопоставление имён, подтверждение, аватар из лица."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import faces, gedcom, model, xmp  # noqa: E402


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
        m, items = prep(GED, ["Анна Петрова", "Иван Петров", "Петров И.", "Иван Сидоров", "Мама", "Кто-то Чужой"])
        names = {n["name"]: n for n in faces.apply(m, items, {}, [])}
        self.assertEqual((names["Анна Петрова"]["pid"], names["Анна Петрова"]["status"]), ("I4", "подтверждено"))   # фамилия и все инициалы, тёзок нет: точно
        self.assertEqual((names["Иван Петров"]["pid"], names["Иван Петров"]["status"]), ("I1", "подтверждено"))   # полное имя, отчество известно, тёзок нет
        self.assertEqual((names["Петров И."]["pid"], names["Петров И."]["status"]), ("I1", "предположение"))      # один инициал, отчество в тексте не названо
        self.assertEqual(names["Иван Сидоров"]["status"], "неоднозначно")   # двое тёзок: не угадываем
        self.assertIsNone(names["Иван Сидоров"]["pid"])
        self.assertEqual(names["Мама"]["status"], "не сопоставлено")
        self.assertEqual(names["Кто-то Чужой"]["status"], "не сопоставлено")

    def test_aliases_confirm_and_reject(self):
        m, items = prep(GED, ["Иван Сидоров", "Анна Петрова"])
        al = [(faces.norm("Иван Сидоров"), "I3", "", "ok"), (faces.norm("Анна Петрова"), "", "", "out")]
        names = {n["name"]: n for n in faces.apply(m, items, {}, al)}
        self.assertEqual((names["Иван Сидоров"]["pid"], names["Иван Сидоров"]["status"]), ("I3", "подтверждено"))
        self.assertEqual((names["Анна Петрова"]["pid"], names["Анна Петрова"]["status"]), (None, "вне родословной"))

    def test_hide_unconfirmed_keeps_photo_out_of_person(self):
        m, items = prep(GED, ["Петров И."])
        faces.apply(m, items, {}, [], show_unconfirmed=False)
        self.assertEqual(m.persons["@I1@"].media_items, [])
        m, items = prep(GED, ["Петров И."])
        faces.apply(m, items, {}, [], show_unconfirmed=True)
        self.assertEqual(m.persons["@I1@"].media_items, [])           # предположение: в отдельном разделе
        self.assertEqual(len(m.persons["@I1@"].media_guess), 1)
        self.assertEqual(m.persons["@I1@"].crop[0], "a.jpg")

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


GED2 = ("0 @I1@ INDI\n1 NAME Пётр /Иванов/\n1 SEX M\n1 FAMS @F1@\n"
        "0 @I2@ INDI\n1 NAME Иван Петрович /Иванов/\n1 SEX M\n1 FAMC @F1@\n"
        "0 @I3@ INDI\n1 NAME Иван Сергеевич /Иванов/\n1 SEX M\n"
        "0 @I4@ INDI\n1 NAME Анна Петровна /Иванова/\n1 SEX F\n1 FAMC @F1@\n"
        "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n1 CHIL @I4@\n0 TRLR\n")


class NameLogic(unittest.TestCase):
    def setUp(self):
        recs, _ = gedcom.parse(GED2)
        self.m = model.build(recs)
        self.ids = faces.idents(self.m)

    def best(self, text):
        return faces.best_persons(text, self.ids)[0]

    def test_patronymic_by_record_and_by_father(self):
        self.assertEqual(self.best("Иван Сергеевич Иванов"), ["I3"])
        self.assertEqual(self.best("Иванов Иван Петрович"), ["I2"])      # отчество совпало с именем отца Пётр
        self.assertEqual(self.best("Иван Павлович Иванов"), [])          # отчество не подходит никому

    def test_initials(self):
        self.assertEqual(self.best("И. П. Иванов"), ["I2"])               # П. = Петрович по отцу
        self.assertEqual(sorted(self.best("Иванов И.")), ["I2", "I3"])    # только инициал: неоднозначно
        self.assertEqual(self.best("А.П. Иванова"), ["I4"])
        self.assertEqual(self.best("И. С. Иванов"), ["I3"])

    def test_folder_name(self):
        items = [{"path": "Иванов_Иван_Петрович/a.jpg"}, {"path": "Прочее/b.jpg"}]
        fm = faces.folder_map(self.m, items)
        self.assertEqual(fm["Иванов_Иван_Петрович/a.jpg"], [("I2", True, True)])
        self.assertNotIn("Прочее/b.jpg", fm)

    def test_folder_person_only_in_file_card(self):
        for p in self.m.persons.values():
            p.media_items, p.media_guess, p.doc_guess, p.media_amb = [], [], [], []
        it = {"path": "Иванов Иван Петрович/a.txt"}
        rev = {}
        faces.folder_guess(self.m, [it], rev, faces.folder_map(self.m, [it]))
        self.assertEqual([p.id for p in rev[it["path"]]], ["I2"])
        self.assertEqual(self.m.persons["@I2@"].media_guess, [])
        self.assertEqual(self.m.persons["@I2@"].media_amb, [])

    def test_folder_breaks_tie_for_face(self):
        recs, _ = gedcom.parse(GED2)
        m = model.build(recs)
        for p in m.persons.values():
            p.media_items = []
        it = {"path": "Иванов Иван Сергеевич/a.jpg", "name": "a.jpg", "collection": "Иванов Иван Сергеевич", "w": 800, "h": 600,
              "faces": [{"name": "Иван Иванов", "x": .4, "y": .3, "w": .1, "h": .2, "src": "mwg"}]}
        fm = faces.folder_map(m, [it])
        faces.apply(m, [it], {}, [], True, fm)
        self.assertEqual(it["faces"][0]["pid"], "I3")

    def test_doc_mentions_initials_weak(self):
        recs, _ = gedcom.parse(GED2)
        m = model.build(recs)
        for p in m.persons.values():
            p.media_items = []
        items = [{"path": "d1.txt"}, {"path": "d2.txt"}]
        pairs = {"d1.txt": {("иван", "петрович", "иванов"), ("петрович", "иванов")}, "d2.txt": {("иванов", "иinit")}}
        faces.doc_mentions(m, items, pairs)
        self.assertEqual([i["path"] for i in m.persons["@I2@"].media_items], ["d1.txt"])      # имя, отчество и фамилия, тёзки по отчеству нет: точно
        self.assertEqual([i["path"] for i in m.persons["@I2@"].media_amb], ["d2.txt"])
        self.assertEqual([i["path"] for i in m.persons["@I3@"].media_amb], ["d2.txt"])

    def test_exact_initials(self):
        self.assertEqual(faces.exact_person("И. П. Иванов", self.ids), "I2")
        self.assertEqual(faces.exact_person("А.П. Иванова", self.ids), "I4")
        self.assertEqual(faces.exact_person("Иванов И. С.", self.ids), "I3")
        self.assertIsNone(faces.exact_person("Иванов И.", self.ids))          # два Ивана: тёзки по инициалам
        self.assertEqual(faces.exact_person("Иванов П.", self.ids), "I1")      # единственный Иванов на П. (отчество «П» без имени подходит только как имя)

    def test_exact_blocked_by_namesake(self):
        recs, _ = gedcom.parse("0 @I1@ INDI\n1 NAME Иван Иванович /Сидоров/\n0 @I2@ INDI\n1 NAME Игорь Иванович /Сидоров/\n0 @I3@ INDI\n1 NAME Иван Иванович /Сидоров/\n0 TRLR\n")
        m = model.build(recs)
        ids = faces.idents(m)
        self.assertIsNone(faces.exact_person("Сидоров И. И.", ids))
        self.assertIsNone(faces.exact_person("Иван Иванович Сидоров", ids))      # полный тёзка в родословной

    def test_folder_exact_stays_in_file_card(self):
        for p in self.m.persons.values():
            p.media_items, p.media_guess, p.doc_guess, p.media_amb = [], [], [], []
        it = {"path": "Иванов И. П./a.txt"}
        rev = {}
        self.assertEqual(faces.folder_guess(self.m, [it], rev, faces.folder_map(self.m, [it])), 1)
        self.assertEqual([p.id for p in rev[it["path"]]], ["I2"])
        self.assertEqual(self.m.persons["@I2@"].media_items, [])           # по папке файл не попадает в «Фото» и «Документы» человека

    def test_doc_initials_exact_and_blocked(self):
        for p in self.m.persons.values():
            p.media_items = []
        items = [{"path": "d1.txt"}, {"path": "d2.txt"}]
        pairs = {"d1.txt": {("иванова", "аinit"), ("аinit", "пinit"), ("иванова", "аinit", "пinit"), ("аinit", "пinit", "иванова")}, "d2.txt": {("иванов", "иinit")}}
        rev = {}
        faces.doc_mentions(self.m, items, pairs, rev)
        self.assertEqual([i["path"] for i in self.m.persons["@I4@"].media_items], ["d1.txt"])
        self.assertEqual([p.id for p in rev["d1.txt"]], ["I4"])
        self.assertEqual(self.m.persons["@I2@"].media_items, [])           # «Иванов И.»: есть тёзка по инициалам

    def test_maiden_and_married_surname(self):
        ged = ("0 @I1@ INDI\n1 NAME Иван /Анциферов/\n1 SEX M\n1 FAMS @F1@\n"
               "0 @I2@ INDI\n1 NAME Мария Ивановна /Рыкова (Анциферова)/\n1 SEX F\n1 FAMC @F1@\n"
               "0 @I3@ INDI\n1 NAME Ольга Петровна /Сидорова/\n1 SEX F\n"
               "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 TRLR\n")
        recs, _ = gedcom.parse(ged)
        m = model.build(recs)
        ids = faces.idents(m)
        self.assertEqual(faces.surname_forms("Рыкова (Анциферова)"), ["Рыкова", "Анциферова"])
        self.assertEqual(faces.surname_forms("Анциферова (урожд. Рыкова)"), ["Анциферова", "Рыкова"])
        for t in ("Мария Рыкова", "Мария Анциферова", "Рыкова М. И.", "Анциферова М.И.", "Мария Ивановна Анциферова"):
            self.assertEqual(faces.exact_person(t, ids), "I2", t)
        self.assertIsNone(faces.exact_person("Мария Петрова", ids))
        # другая Рыкова М. И. в родословной: тёзка, точности нет
        recs, _ = gedcom.parse(ged.replace("0 TRLR\n", "0 @I9@ INDI\n1 NAME Мария Ивановна /Рыкова/\n1 SEX F\n0 TRLR\n"))
        m2 = model.build(recs)
        self.assertIsNone(faces.exact_person("Мария Рыкова", faces.idents(m2)))
        # документ: упоминание по любой из фамилий
        for p in m.persons.values():
            p.media_items = []
        items = [{"path": "d1.txt"}]
        faces.doc_mentions(m, items, {"d1.txt": {("мария", "анциферова")}}, {})
        self.assertEqual([i["path"] for i in m.persons["@I2@"].media_items], ["d1.txt"])


class LabelForms(unittest.TestCase):
    """Метки с двумя фамилиями, отчество по имени отца, приоритет основной фамилии."""

    def _m(self, ged):
        recs, _ = gedcom.parse(ged + "0 TRLR\n")
        return model.build(recs)

    def test_double_surname_label(self):
        m = self._m("0 @I1@ INDI\n1 NAME Ольга Владимировна /Рыкова (Петрова)/\n1 SEX F\n0 @I2@ INDI\n1 NAME Иван /Сидоров/\n1 SEX M\n")
        ids = faces.idents(m)
        for t in ("Рыкова (Петрова) Ольга Владимировна", "Ольга Рыкова (Петрова)", "Петрова (Рыкова) Ольга", "Рыкова (урожд. Петрова) Ольга Владимировна",
                  "Рыкова Ольга", "Петрова Ольга Владимировна"):
            self.assertEqual(faces.exact_person(t, ids), "I1", t)

    def test_double_label_prefers_person_with_both(self):
        m = self._m("0 @I1@ INDI\n1 NAME Ольга /Рыкова (Петрова)/\n1 SEX F\n0 @I2@ INDI\n1 NAME Ольга /Петрова/\n1 SEX F\n")
        ids = faces.idents(m)
        self.assertEqual(faces.best_persons("Рыкова (Петрова) Ольга", ids)[0], ["I1"])

    def test_hyphen_label(self):
        m = self._m("0 @I1@ INDI\n1 NAME Мария /Иванова-Петрова/\n1 SEX F\n")
        ids = faces.idents(m)
        for t in ("Мария Иванова-Петрова", "Мария Иванова", "Мария Петрова"):
            self.assertEqual(faces.exact_person(t, ids), "I1", t)

    def test_patronymic_from_father(self):
        for father, patr, sex_line in (("Юрий", "Юрьевич", "M"), ("Василий", "Васильевич", "M"), ("Дмитрий", "Дмитриевич", "M"), ("Сергей", "Сергеевич", "M"),
                                       ("Павел", "Павлович", "M"), ("Пётр", "Петрович", "M"), ("Илья", "Ильич", "M"), ("Игорь", "Игоревич", "M"), ("Николай", "Николаевич", "M")):
            m = self._m("0 @I1@ INDI\n1 NAME %s /Рыков/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Андрей /Рыков/\n1 SEX M\n1 FAMC @F1@\n"
                        "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n" % father)
            ids = faces.idents(m)
            self.assertEqual(faces.exact_person("Рыков Андрей %s" % patr, ids), "I2", patr)
            self.assertEqual(faces.exact_person("Рыков А. %s." % patr[0], ids), "I2", patr)
            self.assertEqual(faces.full_name(m.persons["@I2@"]), "Андрей %s Рыков" % patr)
        self.assertIn("юрьевич", faces.make_patrs("Юрий", "m"))
        self.assertIn("павлович", faces.make_patrs("Павел", "m"))
        self.assertIn("юрьевна", faces.make_patrs("Юрий", "f"))
        m = self._m("0 @I1@ INDI\n1 NAME Юрий /Рыков/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Андрей /Рыков/\n1 SEX M\n1 FAMC @F1@\n"
                    "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n")
        self.assertIsNone(faces.exact_person("Рыков Андрей Петрович", faces.idents(m)))      # отчество противоречит отцу

    def test_other_surname_not_offered_when_main_matches(self):
        m = self._m("0 @I1@ INDI\n1 NAME Клавдия Ивановна /Салыкина/\n1 SEX F\n0 @I2@ INDI\n1 NAME Клавдия /Каминская (Салыкина)/\n1 SEX F\n")
        ids = faces.idents(m)
        self.assertEqual(faces.best_persons("Салыкина Клавдия", ids)[0], ["I1"])
        self.assertEqual(faces.exact_person("Салыкина Клавдия", ids), "I1")
        for p in m.persons.values():
            p.media_items = []
        names = faces.apply(m, [{"path": "a.jpg", "collection": "", "w": 0, "h": 0, "faces": [{"name": "Салыкина Клавдия", "x": None, "y": None, "w": None, "h": None}]}], {}, [])
        self.assertEqual(names[0]["cand"], ["I1"])
        # без основной Салыкиной остаётся Каминская (по девичьей фамилии)
        m2 = self._m("0 @I2@ INDI\n1 NAME Клавдия /Каминская (Салыкина)/\n1 SEX F\n")
        self.assertEqual(faces.exact_person("Салыкина Клавдия", faces.idents(m2)), "I2")

    def test_two_main_still_ambiguous(self):
        m = self._m("0 @I1@ INDI\n1 NAME Клавдия Ивановна /Салыкина/\n1 SEX F\n0 @I2@ INDI\n1 NAME Клавдия Петровна /Салыкина/\n1 SEX F\n"
                    "0 @I3@ INDI\n1 NAME Клавдия /Каминская (Салыкина)/\n1 SEX F\n")
        self.assertEqual(sorted(faces.best_persons("Салыкина Клавдия", faces.idents(m))[0]), ["I1", "I2"])


class FatherAndMaiden(unittest.TestCase):
    """Отчество по имени отца (Михаил -> Михайлович) и фамилии, которых нет в записи человека (отец, муж)."""

    def _m(self, ged):
        recs, _ = gedcom.parse(ged + "0 TRLR\n")
        return model.build(recs)

    def _son(self, father, son, surname):
        return self._m("0 @I1@ INDI\n1 NAME %s /%s/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME %s /%s/\n1 SEX M\n1 FAMC @F1@\n"
                       "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n" % (father, surname, son, surname))

    def test_mikhail_mikhailovich(self):
        for son, sur, label in (("Алексей", "Рыков", "Рыков Алексей Михайлович"), ("Терентий", "Салыкин", "Салыкин Терентий Михайлович"),
                                ("Терентий", "Салыкин", "Терентий Михайлович Салыкин"), ("Терентий", "Салыкин", "Салыкин Т. М.")):
            m = self._son("Михаил", son, sur)
            ids = faces.idents(m)
            self.assertEqual(faces.exact_person(label, ids), "I2", label)
        m = self._son("Михаил", "Алексей", "Рыков")
        self.assertIsNone(faces.exact_person("Рыков Алексей Иванович", faces.idents(m)))     # отчество противоречит отцу
        self.assertEqual(faces.best_persons("Рыков Алексей Иванович", faces.idents(m))[0], [])
        for father, patr in (("Гавриил", "Гаврилович"), ("Даниил", "Данилович"), ("Михайло", "Михайлович"), ("Терентий", "Терентьевич"), ("Фёдор", "Фёдорович")):
            self.assertTrue(faces.patr_fits_father(faces.norm(patr), [faces.norm(father)]), (father, patr))

    def test_no_father_in_tree(self):
        m = self._m("0 @I2@ INDI\n1 NAME Терентий /Салыкин/\n1 SEX M\n")
        self.assertEqual(faces.exact_person("Салыкин Терентий Михайлович", faces.idents(m)), "I2")

    def test_maiden_from_father_is_guess(self):
        ged = ("0 @I1@ INDI\n1 NAME Михаил /Лошкарев/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Алевтина /Фетчина/\n1 SEX F\n1 FAMC @F1@\n"
               "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n")
        m = self._m(ged)
        ids = faces.idents(m)
        for label in ("Булах (Лошкарева) Алевтина Михайловна", "Лошкарева Алевтина Михайловна", "Лошкарева (Булах) Алевтина Михайловна"):
            self.assertEqual(faces.best_persons(label, ids)[0], ["I2"], label)
            self.assertIsNone(faces.exact_person(label, ids), label)                         # только предположение
        self.assertEqual(faces.best_persons("Булах (Лошкарева) Алевтина Ивановна", ids)[0], [])   # отчество не от Михаила
        for p in m.persons.values():
            p.media_items = []
        it = {"path": "a.jpg", "collection": "", "w": 0, "h": 0, "faces": [{"name": "Булах (Лошкарева) Алевтина Михайловна", "x": None, "y": None, "w": None, "h": None}]}
        n = faces.apply(m, [it], {}, [])[0]
        self.assertEqual((n["pid"], n["status"]), ("I2", "предположение"))
        # настоящая Лошкарева в записи важнее выведенной
        m2 = self._m(ged + "0 @I3@ INDI\n1 NAME Алевтина Михайловна /Булах (Лошкарева)/\n1 SEX F\n")
        ids2 = faces.idents(m2)
        self.assertEqual(faces.best_persons("Булах (Лошкарева) Алевтина Михайловна", ids2)[0], ["I3"])
        self.assertEqual(faces.exact_person("Лошкарева Алевтина", ids2), "I3")

    def test_married_surname_from_husband_is_guess(self):
        m = self._m("0 @I1@ INDI\n1 NAME Иван /Булах/\n1 SEX M\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Алевтина /Лошкарева/\n1 SEX F\n1 FAMS @F1@\n"
                    "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n")
        ids = faces.idents(m)
        self.assertEqual(faces.best_persons("Булах Алевтина", ids)[0], ["I2"])
        self.assertIsNone(faces.exact_person("Булах Алевтина", ids))
        self.assertEqual(faces.exact_person("Лошкарева Алевтина", ids), "I2")
        self.assertEqual(faces.best_persons("Булах А.", ids)[0], [])                         # по выведенной фамилии только полное имя


if __name__ == "__main__":
    unittest.main()
