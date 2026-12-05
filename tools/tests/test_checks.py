"""Проверка данных: даты, возраст, дубли, роли, связи. Запуск: python -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import checks  # noqa: E402


class Fake:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def ev(tag, year):
    return Fake(tag=tag, date={"year": year}, label=tag)


def person(pid, sex, b=None, d=None, name=None):
    p = Fake(id=pid, sex=sex, name=name or pid, events=[], fams=[], famc=[], birth=ev("BIRT", b) if b else None, death=ev("DEAT", d) if d else None)
    p.sort_key = lambda: p.id
    p.years = lambda: ""
    return p


def fam(fid, h, w, kids, marr=None):
    f = Fake(id=fid, husb=h, wife=w, children=kids, events=[ev("MARR", marr)] if marr else [])
    for x in (h, w):
        if x:
            x.fams.append(f)
    for c in kids:
        c.famc.append(f)
    return f


class Checks(unittest.TestCase):
    def test_all(self):
        f1, m1 = person("F1", "m", 1900, 1950), person("M1", "f", 1905, 1930)
        c1 = person("C1", "m", 1890)                    # старше отца
        c2 = person("C2", "f", 1935)                    # после смерти матери
        c3 = person("C3", "m", 1910, 1905)              # смерть раньше рождения
        c4 = person("C4", "m", 1930, name="Иван Петров")
        c5 = person("C5", "m", 1930, name="Иван  Петров")
        lone = person("L1", "u")
        fm = fam("FAM1", f1, m1, [c1, c2], marr=1902)
        m = Fake(persons={p.id: p for p in (f1, m1, c1, c2, c3, c4, c5, lone)}, families={"FAM1": fm})
        iss = checks.run(m)
        texts = [i["t"] for i in iss]
        self.assertTrue(any("раньше отца" in t for t in texts))
        self.assertTrue(any("после смерти матери" in t for t in texts))
        self.assertTrue(any("раньше рождения" in t for t in texts))
        self.assertTrue(any(i["c"] == "dup" and len(i["ps"]) == 2 for i in iss))
        self.assertTrue(any(i["c"] == "link" and i["ps"] == [lone] for i in iss))
        self.assertTrue(any(i["c"] == "age" and "Брак" in i["t"] for i in iss))     # брак в 2 года
        n = checks.counts(iss)
        self.assertGreaterEqual(n["dates"], 3)
        self.assertEqual(checks.LEVEL["dates"], "err")


if __name__ == "__main__":
    unittest.main()
