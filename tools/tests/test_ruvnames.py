"""Русские имена: падежи, уменьшительные, запреты («Юра» не Галина, «Клава» не Ксения)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import faces, gedcom, mentions, model, ruvnames  # noqa: E402

GED = """0 HEAD
0 @I1@ INDI
1 NAME Михаил Иванович /Рыков/
1 SEX M
1 FAMS @F1@
0 @I2@ INDI
1 NAME Мария Петровна /Рыкова/
1 SEX F
1 FAMS @F1@
0 @I3@ INDI
1 NAME Павел Михайлович /Рыков/
1 SEX M
1 FAMC @F1@
0 @I4@ INDI
1 NAME Клавдия /Салыкина/
1 SEX F
0 @I5@ INDI
1 NAME Ксения /Салыкина/
1 SEX F
0 @I6@ INDI
1 NAME Юрий /Крючков/
1 SEX M
0 @I7@ INDI
1 NAME Галина /Крючкова/
1 SEX F
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
"""


def ids_of(text, m, mn):
    sp = mn._names(text)
    return [(t[2], t[3]) for t in sp]


class Names(unittest.TestCase):
    def test_cases_and_diminutives(self):
        eq = ruvnames.name_eq
        self.assertEqual(eq("Михаила", "Михаил"), 2)
        for w in ("Миша", "Мишей", "Мишке", "Михаил"):
            self.assertTrue(eq(w, "Михаил"), w)
        for w in ("Юра", "Юру", "Юрой"):
            self.assertTrue(eq(w, "Юрий"), w)
            self.assertTrue(eq(w, "Георгий"), w)
        for w in ("Павлушка", "Павлуше", "Павлушу", "Паша", "Павла"):
            self.assertTrue(eq(w, "Павел"), w)
        self.assertEqual(eq("Галину", "Галина"), 2)
        self.assertTrue(eq("Галя", "Галина"))

    def test_forbidden(self):
        eq = ruvnames.name_eq
        self.assertFalse(eq("Юра", "Галина"))
        self.assertFalse(eq("Клава", "Ксения"))
        self.assertFalse(eq("Клава", "Клара"))
        self.assertFalse(eq("Миша", "Мария"))

    def test_surname_and_patronymic_cases(self):
        self.assertEqual(faces.skey("Рыкову"), faces.skey("Рыков"))
        self.assertEqual(faces.skey("Рыковой"), faces.skey("Рыкова"))
        self.assertEqual(faces.patr_nom("михайловичу"), "михайлович")
        self.assertEqual(faces.patr_nom("петровны"), "петровна")


class InText(unittest.TestCase):
    def setUp(self):
        recs, _ = gedcom.parse(GED)
        self.m = model.build(recs)
        self.mn = mentions.Mentions(self.m, {})

    def test_diminutive_full_name(self):
        sp = self.mn._names("Видел Мишу Рыкова вчера")
        self.assertEqual(len(sp), 1)
        self.assertEqual(sp[0][2], "g")
        self.assertEqual(sp[0][3], ["I1"])

    def test_yura_is_not_galina(self):
        sp = self.mn._names("Юра Крючков приехал")
        self.assertEqual([c for _a, _b, _s, c in sp], [["I6"]])
        self.assertNotIn("I7", sp[0][3])

    def test_klava_is_not_ksenia(self):
        sp = self.mn._names("сестры (Клава Салыкина)")
        self.assertEqual([c for _a, _b, _s, c in sp], [["I4"]])
        self.assertNotIn("I5", sp[0][3])

    def test_unknown_given_name_blocks_surname_guess(self):
        sp = self.mn._names("приходила Клара Салыкина")
        self.assertEqual(sp, [])

    def test_name_patronymic_oblique(self):
        sp = self.mn._names("пришёл к Михаилу Ивановичу")
        self.assertEqual([c for _a, _b, _s, c in sp], [["I1"]])

    def test_bare_name_near_anchor(self):
        item = {"name": "Рыков.П.М.txt", "path": "Рыков.П.М.txt", "type": "doc"}
        h = self.mn.annotate("<p>Приезжал Миша, потом Павлушка, а Мишей гордились.</p>", item)
        self.assertEqual(h.count("pnm"), 3)

    def test_bare_name_not_in_family_ignored(self):
        item = {"name": "Салыкина.К.txt", "path": "Салыкина.К.txt", "type": "doc"}
        h = self.mn.annotate("<p>Приезжал Миша.</p>", item)
        self.assertNotIn("pnm", h)


if __name__ == "__main__":
    unittest.main()
