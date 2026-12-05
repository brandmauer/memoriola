"""Слово родства + владелец связи в родительном падеже + имя родственника. Запуск: python -m unittest discover -s tests -v"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import gedcom, mentions, model, ruvnames  # noqa: E402

GED = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Иван Петрович /Пожалостин/
1 SEX M
1 FAMS @F1@
0 @I2@ INDI
1 NAME Евфросиния Алексеевна /Иванова/
1 SEX F
1 FAMS @F1@
0 @I3@ INDI
1 NAME Пётр /Пожалостин/
1 SEX M
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
0 TRLR
"""


def spans(html):
    return re.findall(r'<span class="pnm p(\w)"[^>]*>([^<]*)</span>', html)


class KinRef(unittest.TestCase):
    def setUp(self):
        recs, _e = gedcom.parse(GED)
        self.mm = mentions.Mentions(model.build(recs))

    def test_wife_after_genitive(self):
        h = self.mm.annotate("<p>Жена И.П. Пожалостина Евфросинья Алексеевна</p>")
        self.assertEqual([t for _s, t in spans(h)], ["И.П. Пожалостина", "Евфросинья Алексеевна"])

    def test_owner_without_name_after(self):
        h = self.mm.annotate("<p>Мать Евфросинья Алексеевна, жена И.П. Пожалостина</p>")
        self.assertIn("И.П. Пожалостина", [t for _s, t in spans(h)])

    def test_son_and_widow(self):
        h = self.mm.annotate("<p>Сын И.П. Пожалостина Пётр. Вдова Ивана Петровича Пожалостина — Евфросинья Алексеевна</p>")
        self.assertEqual([t for _s, t in spans(h)].count("Евфросинья Алексеевна"), 1)
        self.assertIn("Пётр", [t for _s, t in spans(h)])

    def test_name_variants(self):
        self.assertTrue(ruvnames.name_eq("Евфросинья", "Евфросиния"))
        self.assertTrue(ruvnames.is_given("Акулина") and ruvnames.is_given("Аграфена") and ruvnames.is_given("Евлампий"))


if __name__ == "__main__":
    unittest.main()
