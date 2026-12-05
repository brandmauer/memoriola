"""Очередь подтверждения имён: чтение строк name_aliases.csv для дописывания решений. Запуск: python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import faces  # noqa: E402


class RawAliases(unittest.TestCase):
    def test_rows(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.csv")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write("Имя в метке;ID;Коллекция;Статус\nЁжик Иванов;@I5@;;\nСобака;;;отклонено\n;I1;;\nИван;I2;Альбом;нет\n")
        r = faces.raw_aliases(p)
        self.assertEqual(r[0], ["Ёжик Иванов", "I5", "", "подтверждено", "ежик иванов"])
        self.assertEqual(r[1][3], "отклонено")
        self.assertEqual(len(r), 3)
        self.assertEqual(r[2][2], "Альбом")
        self.assertEqual(faces.raw_aliases(os.path.join(d, "none.csv")), [])


if __name__ == "__main__":
    unittest.main()
