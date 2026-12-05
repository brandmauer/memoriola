"""Хронология и привязка документов по doc_links.csv. Запуск: python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import faces, timeline  # noqa: E402


class Fake:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def ev(tag, label, year, place=""):
    return Fake(tag=tag, label=label, etype="", value="", date={"year": year, "disp": str(year)}, place=Fake(name=place) if place else None)


def person(pid, sex, b=None, d=None, place=""):
    p = Fake(id=pid, xref="@%s@" % pid, sex=sex, name=pid, events=[], fams=[], famc=[], birth=None, death=None)
    p.years = lambda: ""
    if b:
        p.birth = ev("BIRT", "Рождение", b, place)
        p.events.append(p.birth)
    if d:
        p.death = ev("DEAT", "Смерть", d)
        p.events.append(p.death)
    return p


class Timeline(unittest.TestCase):
    def test_person_items(self):
        p = person("I1", "m", 1887, 1952, "Москва, Россия")
        s = person("I2", "f", 1890, 1948)
        c = person("I3", "m", 1911)
        f = Fake(husb=p, wife=s, children=[c], events=[ev("MARR", "Брак", 1909, "Москва")])
        p.fams.append(f)
        items, by, dy = timeline.person_items(p, timeline.DEFAULT_HISTORY)
        self.assertEqual((by, dy), (1887, 1952))
        kinds = {(o[0], o[2]) for o in items}
        self.assertIn((1909, "p"), kinds)
        self.assertIn((1911, "p"), kinds)
        self.assertIn((1948, "f"), kinds)
        self.assertTrue(any(o[2] == "h" and o[3].startswith("Великая Отечественная") for o in items))
        self.assertEqual([o[0] for o in items], sorted(o[0] for o in items))
        far = person("I9", "m", 1887, 1952, "Берлин, Германия")
        titles = [o[3] for o in timeline.person_items(far, timeline.DEFAULT_HISTORY)[0] if o[2] == "h"]
        self.assertEqual(titles, ["Пандемия гриппа («испанка»)"])     # событие без региона показывается всем
        self.assertTrue(any(o[3].startswith("Великая Отечественная") for o in timeline.person_items(far, timeline.DEFAULT_HISTORY, "all")[0]))

    def test_age_text(self):
        self.assertEqual([timeline.age_text(n) for n in (1, 3, 5, 11, 22, 112)], ["1 год", "3 года", "5 лет", "11 лет", "22 года", "112 лет"])

    def test_history_csv(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "h.csv")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write("Год;Конец;Событие;Регион;Категория;Описание\n1892;1893;Холера;Тамбов;эпидемия;\n1900;;Событие;;;\nабв;;мусор;;;\n")
        r = timeline.read_history(p)
        self.assertEqual(len(r), 2)
        self.assertEqual(r[0][:4], (1892, 1893, "Холера", "Тамбов"))
        self.assertEqual(r[1][:2], (1900, 1900))


class DocLinks(unittest.TestCase):
    def test_apply(self):
        p = Fake(id="I1", xref="@I1@", media_items=[], doc_guess=[], media_amb=[])
        it = {"path": "Папка/Акт.txt", "name": "Акт.txt"}
        p.doc_guess.append(it)
        m = Fake(persons={"I1": p})
        rev = {}
        d = tempfile.mkdtemp()
        f = os.path.join(d, "l.csv")
        with open(f, "w", encoding="utf-8-sig") as fh:
            fh.write("Файл;ID;Статус\nпапка\\акт.txt;I1;подтверждено\nнет.txt;I1;подтверждено\n")
        links = faces.read_doc_links(f)
        ok, out, miss = faces.apply_doc_links(m, [it], rev, links)
        self.assertEqual((ok, out, len(miss)), (1, 0, 1))
        self.assertEqual(p.media_items, [it])
        self.assertEqual(p.doc_guess, [])
        self.assertEqual(rev["Папка/Акт.txt"], [p])
        faces.apply_doc_links(m, [it], rev, [["Папка/Акт.txt", "I1", "отклонено", faces.path_key("Папка/Акт.txt")]])
        self.assertEqual(p.media_items, [])
        p.doc_guess.append(it)
        faces.apply_doc_links(m, [it], rev, [["Папка/Акт.txt", "I1", "удалено", faces.path_key("Папка/Акт.txt")]])
        self.assertEqual(p.doc_guess, [])
        self.assertIn(("Папка/Акт.txt", "I1"), m.doc_suppress)


if __name__ == "__main__":
    unittest.main()
