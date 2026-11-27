"""Импорт GEDCOM из разных источников и подключаемые модули."""
import os
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from gensite import gedcom, model, plugins, textio  # noqa: E402
import build  # noqa: E402

WT = os.path.join(ROOT, "sample", "webtrees_style.ged")
FAM = os.path.join(ROOT, "project", "sample.ged")


def built(path, **kw):
    d = tempfile.mkdtemp()
    out = os.path.join(d, "site")
    code = build.main(["--gedcom", path, "--out", out] + kw.get("extra", []))
    return d, out, code


class WebtreesStyle(unittest.TestCase):
    def test_no_problems(self):
        d, out, code = built(WT)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(os.path.join(out, "people", "I1.html")))

    def test_media_and_notes(self):
        recs, probs = gedcom.parse(textio.read_text(WT).text)
        m = model.build(recs)
        p = m.persons["@I1@"]
        self.assertEqual(p.media, ["photos/1953_свадьба.jpg"])
        self.assertIn("Вторая строка", p.notes[0])
        self.assertEqual(m.persons["@I2@"].events[0].date["disp"], "12 марта 1775 (юлианский)")
        self.assertEqual(probs, [])


class Containers(unittest.TestCase):
    def test_zip(self):
        d = tempfile.mkdtemp()
        zp = os.path.join(d, "export.zip")
        with zipfile.ZipFile(zp, "w") as z:
            z.write(WT, "tree/family.ged")
            z.writestr("media/photo.jpg", b"x")
        _, out, code = built(zp)
        self.assertEqual(code, 0)

    def test_cp1251_file(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "old.ged")
        with open(WT, encoding="utf-8", newline="") as f:
            txt = f.read().replace("1 CHAR UTF-8", "1 CHAR ANSI")
        with open(p, "wb") as f:
            f.write(txt.encode("cp1251", errors="replace"))
        r = textio.read_text(p)
        self.assertEqual(r.encoding, "cp1251")
        self.assertIn("Максутов", r.text)

    def test_utf8_with_bom_and_lf(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "bom.ged")
        with open(FAM, "rb") as f:
            data = f.read()
        with open(p, "wb") as f:
            f.write(b"\xef\xbb\xbf" + data)
        _, out, code = built(p)
        self.assertEqual(code, 1)   # в примере два намеренных замечания
        self.assertTrue(os.path.exists(os.path.join(out, "admin.html")))


class Plugins(unittest.TestCase):
    def test_module_runs_and_failure_is_isolated(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "good"))
        os.makedirs(os.path.join(root, "bad"))
        os.makedirs(os.path.join(root, "_skip"))
        with open(os.path.join(root, "good", "module.py"), "w", encoding="utf-8") as f:
            f.write("ORDER=1\ndef setup(ctx): ctx.add_nav('x','x.html','doc','Икс')\n"
                    "def build(ctx): ctx.write('x.html', ctx.page('Икс','<p>ok</p>')); ctx.data_js('x', {'n': len(ctx.model.persons)})\n")
        with open(os.path.join(root, "bad", "module.py"), "w", encoding="utf-8") as f:
            f.write("def build(ctx): raise ValueError('сломан')\n")
        with open(os.path.join(root, "_skip", "module.py"), "w", encoding="utf-8") as f:
            f.write("raise SystemExit\n")
        mods, errs = plugins.discover(root)
        self.assertEqual([m.NAME for m in mods], ["good", "bad"])
        self.assertEqual(errs, [])
        recs, _ = gedcom.parse(textio.read_text(WT).text)
        m = model.build(recs)
        out = tempfile.mkdtemp()
        ctx = plugins.Context(dict(build.DEFAULTS), m, out)
        plugins.run(mods, "setup", ctx)
        plugins.run(mods, "build", ctx)
        self.assertTrue(os.path.exists(os.path.join(out, "x.html")))
        with open(os.path.join(out, "data", "x.js"), encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), 'window.GS_X={"n":4};')
        self.assertEqual(len(ctx.problems), 1)
        self.assertIn("сломан", ctx.problems[0])
        from gensite import render
        render.reset_nav()


if __name__ == "__main__":
    unittest.main()


class Robustness(unittest.TestCase):
    def test_ids_case_insensitive(self):
        m = model.Model()
        a, b = m.make_id("@I1@"), m.make_id("@i1@")
        self.assertNotEqual(a.lower(), b.lower())

    def test_check_only(self):
        self.assertEqual(build.main(["--gedcom", WT, "--check"]), 0)
        self.assertEqual(build.main(["--gedcom", FAM, "--check"]), 1)

    def test_not_a_gedcom(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.ged")
        with open(p, "w", encoding="utf-8") as f:
            f.write("просто текст, не GEDCOM\n")
        self.assertEqual(build.main(["--gedcom", p, "--out", os.path.join(d, "s")]), 2)


MEDIA = os.path.join(ROOT, "project", "media")


def ged_with(refs):
    body = "0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Иван /Петров/\n1 SEX M\n"
    for i, r in enumerate(refs, 1):
        body += "1 OBJE\n2 FILE %s\n" % r
    return body + "0 TRLR\n"


class MediaFolder(unittest.TestCase):
    def _run(self, text, media=MEDIA, extra=None):
        d = tempfile.mkdtemp()
        g = os.path.join(d, "t.ged")
        with open(g, "w", encoding="utf-8") as f:
            f.write(text)
        out = os.path.join(d, "site")
        code = build.main(["--gedcom", g, "--out", out, "--media", media] + (extra or []))
        return d, out, code

    def read(self, out, rel):
        with open(os.path.join(out, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_copy_and_pages(self):
        d, out, code = self._run(ged_with(["photos/1953_свадьба.jpg"]))
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(os.path.join(out, "media", "photos", "1953_свадьба.jpg")))
        self.assertIn("%D1%81%D0%B2%D0%B0%D0%B4%D1%8C%D0%B1%D0%B0", self.read(out, "people/I1.html"))
        self.assertIn("media.html", self.read(out, "index.html"))
        self.assertIn("Дом_в_Зверяевке", self.read(out, "media.html"))

    def test_loose_matching(self):
        # обратные слэши, другой регистр, только имя файла
        d, out, code = self._run(ged_with(["PHOTOS\\1953_СВАДЬБА.JPG", "Дом_в_Зверяевке.jpg"]))
        self.assertEqual(code, 0)
        self.assertEqual(self.read(out, "people/I1.html").count('class="th"'), 2)

    def test_missing_reference_is_reported(self):
        d, out, code = self._run(ged_with(["нет/такого.jpg"]))
        self.assertEqual(code, 1)
        self.assertIn("не найден в папке media", self.read(out, "admin.html"))

    def test_clean_keeps_site_media(self):
        d, out, code = self._run(ged_with(["photos/1953_свадьба.jpg"]))
        g = os.path.join(d, "t.ged")
        # второй запуск без --media: берётся site/media, а --clean его не трогает
        self.assertEqual(build.main(["--gedcom", g, "--out", out, "--clean"]), 0)
        self.assertTrue(os.path.exists(os.path.join(out, "media", "photos", "1953_свадьба.jpg")))
        self.assertIn("1953_", self.read(out, "people/I1.html"))

    def test_link_mode(self):
        d = tempfile.mkdtemp()
        cfg = os.path.join(d, "c.ini")
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("[site]\nmedia_mode = link\n")
        _, out, code = self._run(ged_with(["photos/1953_свадьба.jpg"]), extra=["--config", cfg])
        self.assertFalse(os.path.exists(os.path.join(out, "media")))
        self.assertIn("project/media/photos", self.read(out, "people/I1.html").replace("%2F", "/"))
        from gensite import render
        render.MEDIA_BASE = "media/"
