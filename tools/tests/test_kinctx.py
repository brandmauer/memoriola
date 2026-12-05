"""Цепочки родства, даты и регистр в текстах документов."""
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, kinrules, mentions, model  # noqa: E402


def indi(i, name, sex, year, famc="", fams=()):
    s = "0 @I%d@ INDI\n1 NAME %s\n1 SEX %s\n1 BIRT\n2 DATE %d\n" % (i, name, sex, year)
    if famc:
        s += "1 FAMC @F%s@\n" % famc
    for f in fams:
        s += "1 FAMS @F%s@\n" % f
    return s


def fam(i, h, w, kids):
    return "0 @F%s@ FAM\n%s%s%s" % (i, ("1 HUSB @I%d@\n" % h) if h else "", ("1 WIFE @I%d@\n" % w) if w else "", "".join("1 CHIL @I%d@\n" % k for k in kids))


GED = "0 HEAD\n" + "".join([
    indi(1, "Пётр Иванович /Булах/", "M", 1905, "4", ["1"]), indi(2, "Мария Петровна /Булах/", "F", 1908, "3", ["1"]),
    indi(3, "Сергей Петрович /Булах/", "M", 1935, "1", ["2"]), indi(4, "Татьяна /Булах/", "F", 1938, "", ["2"]),
    indi(5, "Фёдор Иванович /Булах/", "M", 1910, "4"), indi(6, "Иван /Булах/", "M", 1880, "", ["4"]), indi(7, "Анна /Булах/", "F", 1882, "", ["4"]),
    indi(8, "Елена Ивановна /Булах/", "F", 1912, "4", ["5"]), indi(9, "Анастасия /Попова/", "F", 1940, "5"),
    indi(10, "Василий /Попов/", "M", 1910, "", ["5"]),
    indi(11, "Николай /Сидоров/", "M", 1880, "", ["3"]), indi(12, "Вера /Сидорова/", "F", 1884, "", ["3"]),
    indi(13, "Елена Николаевна /Сидорова/", "F", 1912, "3"),
    indi(16, "Иван Петрович /Булах/", "M", 1938, "1"), indi(18, "Мария Сергеевна /Булах/", "F", 1962, "2"),
]) + fam("1", 1, 2, [3, 16]) + fam("4", 6, 7, [1, 5, 8]) + fam("3", 11, 12, [2, 13]) + fam("2", 3, 4, [18]) + fam("5", 10, 8, [9])


class Kin(unittest.TestCase):
    def setUp(self):
        recs, _ = gedcom.parse(GED)
        self.m = model.build(recs)
        self.mn = mentions.Mentions(self.m, {})
        self.author = {"name": "Булах.С.П.txt", "path": "Булах.С.П.txt", "type": "doc"}
        self.wife = {"name": "Булах.Т.txt", "path": "Булах.Т.txt", "type": "doc"}

    def spans(self, html, item=None):
        out = self.mn.annotate("<p>%s</p>" % html, item or self.author)
        res = []
        for mm in re.finditer(r'<span class="(pnm p(\w)|pkn)"[^>]*data-m="([^"]*)"[^>]*>([^<]*)</span>', out):
            import html as h
            data = json.loads(h.unescape(mm.group(3)))
            res.append((mm.group(2) or "k", [d[0] for d in data], mm.group(4)))
        return res

    def test_runs(self):
        r = mentions.scan_runs("Мамина сестра Алёна приехала. Видели мамины старинные ковры, родной сестрой отца автора")
        self.assertEqual([x["steps"] for x in r], [["мать", "сестра"], ["отец", "сестра"]])

    def test_cousin_name(self):
        sp = self.spans("Моя двоюродная сестра Настя жила рядом.")
        self.assertIn(("g", ["I9"], "Настя"), sp)

    def test_mothers_sister(self):
        sp = self.spans("Мамина сестра Алёна приехала.")
        self.assertIn(("g", ["I13"], "Алёна"), sp)

    def test_lowercase_possessive_not_surname(self):
        self.assertEqual(self.spans("мамины старинные ковры"), [])
        self.assertEqual(self.spans("Мамина кухня была тёплой"), [])

    def test_uncle_fedya_and_bare_fedor(self):
        self.assertIn(("g", ["I5"], "Федя"), self.spans("Приехал дядя Федя."))
        self.assertIn(("g", ["I5"], "Федор"), self.spans("Потом. Федор уехал."))

    def test_fathers_sister(self):
        sp = self.spans("Она была родной сестрой отца автора.")
        self.assertIn(("k", ["I8"], "сестрой отца автора"), sp)

    def test_brother_of_husband_and_house(self):
        sp = self.spans("Брат мужа жил рядом.", self.wife)
        self.assertEqual([x for x in sp if x[0] == "k"][0][1], ["I16"])
        self.assertIn(("g", ["I16"], "Ивана Петровича"), self.spans("Это было у дома Ивана Петровича."))

    def test_her_husband(self):
        sp = self.spans("Мария Петровна Булах. Её мужа Петра Ивановича знали все.")
        self.assertIn(("g", ["I1"], "Петра Ивановича"), sp)

    def test_daughter_birth_date(self):
        sp = self.spans("Дети: две дочери, Мария Булах и другие.")
        marias = [x for x in sp if x[2].startswith("Мария")]
        self.assertEqual([x[1] for x in marias], [["I18"]])
        self.assertEqual([x[1] for x in self.spans("Мать: Мария Булах.") if x[2].startswith("Мария")], [["I2"]])

    def test_plausible(self):
        s3, s18, s2 = (self.mn.by_id[k] for k in ("I3", "I18", "I2"))
        self.assertTrue(kinrules.plausible("дочь", s3, s18))
        self.assertFalse(kinrules.plausible("дочь", s3, s2))
        self.assertTrue(kinrules.plausible("мать", s3, s2))
        self.assertFalse(kinrules.plausible("мать", s18, self.mn.by_id["I1"]))


if __name__ == "__main__":
    unittest.main()
