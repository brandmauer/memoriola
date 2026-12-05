"""Публикация: проверки размера, служебные файлы, загрузка в git-репозиторий. Запуск: python -m unittest discover -s tests -v"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
from gensite import deploy  # noqa: E402


def mk():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write("<html></html>")
    return d


class Deploy(unittest.TestCase):
    def test_scan_big(self):
        d = mk()
        with open(os.path.join(d, "big.bin"), "wb") as f:
            f.truncate(26 * 1048576)
        s = deploy.scan(d)
        self.assertEqual(s["files"], 2)
        self.assertTrue(s["big"]["cloudflare"])
        self.assertFalse(s["big"]["github"])
        self.assertEqual(deploy.run(d, "cloudflare", {"deploy_project": "x"}), 3)
        shutil.rmtree(d)

    def test_prepare(self):
        d = mk()
        deploy.prepare(d, "github", {"deploy_domain": "family.example.org"})
        self.assertTrue(os.path.isfile(os.path.join(d, ".nojekyll")))
        self.assertEqual(open(os.path.join(d, "CNAME")).read().strip(), "family.example.org")
        self.assertIn("Disallow: /", open(os.path.join(d, "robots.txt")).read())
        deploy.prepare(d, "netlify", {"deploy_noindex": "no"})
        self.assertNotIn("noindex", open(os.path.join(d, "_headers")).read())
        shutil.rmtree(d)

    def test_pages_url(self):
        self.assertEqual(deploy.pages_url("https://github.com/ivan/family.git"), "https://ivan.github.io/family/")
        self.assertEqual(deploy.pages_url("git@github.com:ivan/ivan.github.io.git"), "https://ivan.github.io/")
        self.assertEqual(deploy.pages_url("/tmp/x"), "")

    def test_missing_settings(self):
        d = mk()
        self.assertEqual(deploy.run(d, "github", {}), 2)
        self.assertEqual(deploy.run(d, "cloudflare", {}), 2)
        self.assertEqual(deploy.run(d, "ftp", {}), 2)
        shutil.rmtree(d)

    @unittest.skipUnless(shutil.which("git"), "нужен git")
    def test_github_push_local(self):
        d, r = mk(), tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", "--bare", r], check=True)
        self.assertEqual(deploy.run(d, "github", {"deploy_repo": r, "deploy_branch": "gh-pages"}), 0)
        out = subprocess.run(["git", "--git-dir", r, "ls-tree", "-r", "--name-only", "gh-pages"], capture_output=True, text=True, check=True).stdout.split()
        self.assertIn("index.html", out)
        self.assertIn(".nojekyll", out)
        shutil.rmtree(d)
        shutil.rmtree(r, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
