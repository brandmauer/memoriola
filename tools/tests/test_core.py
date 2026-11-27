"""Запуск: python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from gensite import gedcom, model, textio  # noqa: E402
import build  # noqa: E402

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "project", "sample.ged")
TEXT = "0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Иван /Петров/\n1 SEX M\n0 TRLR\n"


class Encodings(unittest.TestCase):
    def test_utf8_bom(self):
        self.assertEqual(textio.decode_bytes(b"\xef\xbb\xbf" + TEXT.encode("utf-8")).text, TEXT)

    def test_utf16(self):
        r = textio.decode_bytes(TEXT.encode("utf-16"))
        self.assertEqual(r.text, TEXT)

    def test_cp1251(self):
        data = ("0 HEAD\n1 CHAR ANSI\n0 @I1@ INDI\n1 NAME Андрей /Максутов/ Семёнович, крестьянин села\n").encode("cp1251")
        r = textio.decode_bytes(data)
        self.assertEqual(r.encoding, "cp1251")
        self.assertIn("Максутов", r.text)

    def test_koi8(self):
        data = ("Андрей Максутов родился в селе Зверяевка Тамбовской губернии в семье крестьян").encode("koi8-r")
        self.assertEqual(textio.decode_bytes(data).encoding, "koi8-r")


class Parsing(unittest.TestCase):
    def test_conc_cont(self):
        recs, probs = gedcom.parse("0 @N1@ NOTE Один\n1 CONC  два\n1 CONT три\n0 TRLR\n")
        self.assertEqual(recs[0].value, "Один два\nтри")
        self.assertEqual(probs, [])

    def test_bad_line(self):
        _, probs = gedcom.parse("0 HEAD\nмусор\n")
        self.assertEqual(len(probs), 1)

    def test_dates(self):
        d = model.parse_date
        self.assertEqual(d("30 JAN 1812")["disp"], "30 января 1812")
        self.assertEqual(d("ABT 1850")["disp"], "около 1850")
        self.assertEqual(d("BET 1700 AND 1710")["disp"], "между 1700 и 1710")
        self.assertEqual(d("FROM 1900 TO 1910")["year"], 1900)
        self.assertEqual(d("MAR 1790")["disp"], "март 1790")
        self.assertIsNone(d("около весны")["key"])

    def test_names(self):
        n = gedcom.Node(1, None, "NAME", "Анна /Иванова/ мл.", 1)
        r = model.parse_name(n)
        self.assertEqual((r["given"], r["surname"], r["suffix"]), ("Анна", "Иванова", "мл."))


class Sample(unittest.TestCase):
    def test_model(self):
        recs, _ = gedcom.parse(textio.read_text(SAMPLE).text)
        m = model.build(recs)
        self.assertEqual((len(m.persons), len(m.families)), (13, 8))
        p = m.persons["@I1@"]
        self.assertEqual(p.years(), "1812 — 1886")
        self.assertEqual(model.father(p).name, "Николай Максутов")
        self.assertEqual(len(m.problems), 2)

    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "site")
            self.assertEqual(build.main(["--gedcom", SAMPLE, "--out", out]), 1)
            for f in ("index.html", "people/I1.html", "tree.html", "data/people.csv", "manifest.sha256", "assets/site.css"):
                self.assertTrue(os.path.exists(os.path.join(out, f)), f)
            self.assertEqual(build.main(["--gedcom", SAMPLE, "--out", out, "--clean"]), 1)  # повторная сборка
            with open(os.path.join(d, "x.txt"), "w") as f:
                f.write("x")
            self.assertEqual(build.main(["--gedcom", SAMPLE, "--out", d]), 2)   # чужая непустая папка


if __name__ == "__main__":
    unittest.main()
