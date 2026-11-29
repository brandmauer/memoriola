"""Привязка файлов к людям по названию файла и по ID в названии."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gensite import faces, gedcom, model  # noqa: E402

GED = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Михаил Дмитриевич /Рыков/
1 SEX M
1 FAMS @F0002@
0 @I2@ INDI
1 NAME Дмитрий /Рыков/
1 SEX M
0 @I3@ INDI
1 NAME Ольга Тимофеевна /Салыкина/
1 SEX F
1 FAMS @F0002@
0 @I4@ INDI
1 NAME Борис /Лебедев/
0 @I5@ INDI
1 NAME Олег /Лебедев/
0 @I6@ INDI
1 NAME Пётр /Рыков/
1 FAMC @F0002@
0 @F0002@ FAM
1 HUSB @I1@
1 WIFE @I3@
1 CHIL @I6@
0 TRLR
"""


def _run(names):
    recs, _ = gedcom.parse(GED)
    m = model.build(recs)
    items = [{"name": n, "path": n, "type": "doc"} for n in names]
    return faces.name_map(m, items)


class NameMatch(unittest.TestCase):
    def test_initials_in_name(self):
        r = _run(["О М.Д.Рыков.txt", "Статья о Салыкина.О.Т.txt"])
        self.assertEqual(r["О М.Д.Рыков.txt"]["conf"], ["I1"])
        self.assertEqual(r["Статья о Салыкина.О.Т.txt"]["conf"], ["I3"])

    def test_family_and_person_id(self):
        r = _run(["Семья Петровы.F0002.kml", "Заметка I2.txt", "карта.F2.kmz"])
        self.assertEqual(sorted(r["Семья Петровы.F0002.kml"]["conf"]), ["I1", "I3", "I6"])
        self.assertEqual(r["Заметка I2.txt"]["conf"], ["I2"])
        self.assertEqual(sorted(r["карта.F2.kmz"]["conf"]), ["I1", "I3", "I6"])

    def test_namesakes_and_photos_skipped(self):
        recs, _ = gedcom.parse(GED)
        m = model.build(recs)
        items = [{"name": "Лебедев.txt", "path": "a", "type": "doc"}, {"name": "М.Д.Рыков.jpg", "path": "b", "type": "photo"}]
        self.assertEqual(faces.name_map(m, items), {})


if __name__ == "__main__":
    unittest.main()
