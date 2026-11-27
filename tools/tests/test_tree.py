"""Интерактивное древо: данные и раскладка (раскладка проверяется на заглушке DOM, нужен node)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
import build  # noqa: E402

FAM = os.path.join(ROOT, "project", "sample.ged")


class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.out = os.path.join(cls.d, "site")
        build.main(["--gedcom", FAM, "--out", cls.out])

    def read(self, rel):
        with open(os.path.join(self.out, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_data(self):
        d = json.loads(self.read("data/tree.js")[len("window.GS_TREE="):-2])
        self.assertEqual((len(d["p"]), len(d["f"]), d["start"]), (13, 8, "I1"))
        self.assertEqual(d["f"]["F4"], ["I1", "I2", ["I7"]])
        self.assertEqual(d["p"]["I1"][5], "F2")

    def test_page_has_container_and_static_fallback(self):
        html = self.read("tree.html")
        self.assertIn('id="treebox"', html)
        self.assertIn('id="tstatic"', html)
        self.assertIn("assets/tree.js", html)
        self.assertIn("tree.html#I1", self.read("people/I1.html"))

    @unittest.skipUnless(shutil.which("node"), "node не установлен")
    def test_layout_in_stub_dom(self):
        r = subprocess.run(["node", os.path.join(ROOT, "tools", "tests", "tree_stub.js"), os.path.join(self.out, "data", "tree.js"),
                            os.path.join(self.out, "assets", "tree.js")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)
        self.assertEqual((res["I1"]["cards"], res["I1"]["rows"], res["I1"]["paths"]), (4, 8, 3))
        self.assertEqual((res["#I7"]["cards"], res["#I7"]["rows"], res["#I7"]["paths"]), (5, 9, 4))
        self.assertTrue(res["I1"]["panel"])


if __name__ == "__main__":
    unittest.main()
