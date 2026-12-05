"""Приватность: определение живых, заглушки, места и источники, GEDCOM для экспорта. Запуск: python -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import gedcom, model, privacy  # noqa: E402

GED = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Иван Сергеевич /Петров/
1 SEX M
1 BIRT
2 DATE 3 MAR 1990
2 PLAC Тверь
1 NOTE Секретная заметка о живом
1 SOUR @S1@
2 PAGE 5
1 FAMS @F1@
0 @I2@ INDI
1 NAME Анна /Рыкова/
1 SEX F
1 BIRT
2 DATE 1850
2 PLAC Тверь
1 DEAT
2 DATE 1920
1 FAMS @F1@
0 @I3@ INDI
1 NAME Пётр /Петров/
1 SEX M
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 1910
2 PLAC Тверь
0 @S1@ SOUR
1 TITL Книга
0 TRLR
"""


def build():
    recs, _e = gedcom.parse(GED)
    return model.build(recs)


class Privacy(unittest.TestCase):
    def test_living(self):
        m = build()
        self.assertEqual(privacy.living(m, 100, now=2026), {"I1"})
        self.assertEqual(privacy.living(m, 100, unknown=True, now=2026), {"I1", "I3"})
        self.assertEqual(privacy.living(m, 100, overrides={"I1": False, "I2": True}, now=2026), {"I2"})

    def test_apply(self):
        m = build()
        info = privacy.apply(m, {"I1"})
        p = next(x for x in m.persons.values() if x.id == "I1")
        self.assertEqual(p.names[0]["given"], "И. С.")
        self.assertEqual(p.names[0]["surname"], "П.")
        self.assertEqual((p.events, p.notes, p.cites), ([], [], []))
        self.assertTrue(p.private)
        self.assertEqual(len(m.places), 1)                                  # Тверь остаётся из-за события умершей
        self.assertFalse(any(o is p for pl in m.places.values() for o, _e in pl.uses))
        self.assertEqual(next(iter(m.families.values())).events, [])                       # брак живого скрыт
        self.assertEqual(next(iter(m.sources.values())).cites, [])
        self.assertIn("@I1@", info["xrefs"])

    def test_sanitize(self):
        m = build()
        info = privacy.apply(m, {"I1"})
        t = privacy.sanitize_gedcom(GED, info)
        for bad in ("1990", "Секретная", "Иван", "1910", "MARR", "SOUR @S1@"):
            self.assertNotIn(bad, t)
        self.assertIn("1 NAME И. С. /П./", t)
        self.assertIn("1 FAMS @F1@", t)
        self.assertIn("1 DEAT", t)                                          # данные умерших остаются
        self.assertIn("1 CHIL @I3@", t)


if __name__ == "__main__":
    unittest.main()
