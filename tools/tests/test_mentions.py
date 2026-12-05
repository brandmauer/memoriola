"""Подсветка персон и слов родства в текстах."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, mentions, model  # noqa: E402

GED = """0 HEAD
0 @I1@ INDI
1 NAME Михаил Иванович /Рыков/
1 SEX M
1 FAMS @F1@
0 @I2@ INDI
1 NAME Дмитрий Михайлович /Рыков/
1 SEX M
1 FAMC @F1@
1 FAMS @F2@
0 @I3@ INDI
1 NAME Мария Петровна /Рыкова/
1 SEX F
1 FAMS @F1@
0 @I4@ INDI
1 NAME Ольга Тимофеевна /Салыкина/
1 SEX F
1 FAMS @F2@
0 @I5@ INDI
1 NAME Алексей Михайлович /Рыков/
1 SEX M
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I3@
1 CHIL @I2@
1 CHIL @I5@
0 @F2@ FAM
1 HUSB @I2@
1 WIFE @I4@
"""


class Ment(unittest.TestCase):
    def setUp(self):
        recs, _ = gedcom.parse(GED)
        self.m = model.build(recs)
        self.mn = mentions.Mentions(self.m, {})
        self.item = {"name": "Салыкина.О.Т.txt", "path": "Салыкина.О.Т.txt", "type": "doc"}

    def test_exact_and_initials(self):
        h = self.mn.annotate("<p>Д.М.Рыков работал.</p>", self.item)
        self.assertIn("pnm", h)
        self.assertIn("I2", h)

    def test_surname_only_ambiguous(self):
        h = self.mn.annotate("<p>Видели Рыкова.</p>", self.item)
        self.assertIn("pnm pa", h)

    def test_kin_words(self):
        h = self.mn.annotate("<p>Моя свекровь и деверь, золовка.</p>", self.item)
        self.assertEqual(h.count("pkn"), 3)

    def test_mother_in_law_not_father(self):
        h = self.mn.annotate("<p>свекровь</p>", self.item)
        self.assertIn("Мария Петровна", h)
        self.assertNotIn("Михаил Иванович", h)

    def test_anchor_from_filename(self):
        a, how = self.mn.anchors_for(self.item, [])
        self.assertEqual([p.id for p in a], ["I4"])

    def test_no_markup_inside_links(self):
        h = self.mn.annotate('<a href="x">Д.М.Рыков</a>', self.item)
        self.assertNotIn("pnm", h)


if __name__ == "__main__":
    unittest.main()
