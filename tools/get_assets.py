#!/usr/bin/env python3
"""Скачивает шрифты (woff2) и значки (SVG) в gensite/assets. Нужен интернет, остальное работает и без него.

Шрифты: Fontsource через jsDelivr (лицензия OFL). Значки: Phosphor Icons, набор «regular» (лицензия MIT).
Повторный запуск докачивает недостающее. Ключ --force скачивает заново.
"""
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PDF_DIR = os.path.join(HERE, "gensite", "assets", "pdfjs")
PDF_VER = "3.11.174"
PDF_FILES = {"pdf.min.js": ["https://cdnjs.cloudflare.com/ajax/libs/pdf.js/%s/pdf.min.js", "https://cdn.jsdelivr.net/npm/pdfjs-dist@%s/build/pdf.min.js"],
             "pdf.worker.min.js": ["https://cdnjs.cloudflare.com/ajax/libs/pdf.js/%s/pdf.worker.min.js", "https://cdn.jsdelivr.net/npm/pdfjs-dist@%s/build/pdf.worker.min.js"]}
FONT_DIR = os.path.join(HERE, "gensite", "assets", "fonts")
ICON_DIR = os.path.join(HERE, "gensite", "assets", "icons")

FONTS = {"literata": (400, 500, 600), "inter": (400, 500, 600), "manrope": (400, 500, 700), "pt-sans": (400, 700)}
SUBSETS = ("cyrillic", "latin")
FONT_URL = "https://cdn.jsdelivr.net/fontsource/fonts/%(id)s@latest/%(subset)s-%(w)d-normal.woff2"

ICONS = ["house", "tree-structure", "users-three", "map-pin", "books", "baby", "heart", "cross", "church",
         "file-text", "magnifying-glass", "sliders-horizontal", "shield-check", "images", "eye", "eye-slash"]
ICON_URLS = ["https://raw.githubusercontent.com/phosphor-icons/core/main/assets/regular/%s.svg",
             "https://cdn.jsdelivr.net/npm/@phosphor-icons/core@2/assets/regular/%s.svg"]
LICENSE_URL = "https://raw.githubusercontent.com/phosphor-icons/core/main/LICENSE"


def configure(base):
    """Куда складывать файлы: base/fonts, base/icons, base/pdfjs (по умолчанию gensite/assets рядом со скриптом)."""
    global FONT_DIR, ICON_DIR, PDF_DIR
    FONT_DIR, ICON_DIR, PDF_DIR = (os.path.join(base, n) for n in ("fonts", "icons", "pdfjs"))


def wanted():
    """Все файлы, которые нужны: [(папка, имя файла)]."""
    w = [(FONT_DIR, "%s-%s-%d.woff2" % (fid, sub, x)) for fid, ws in FONTS.items() for sub in SUBSETS for x in ws]
    return w + [(ICON_DIR, n + ".svg") for n in ICONS] + [(PDF_DIR, fn) for fn in PDF_FILES]


def all_present():
    return all(os.path.exists(os.path.join(d, fn)) for d, fn in wanted())


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "gensite-get-assets/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


_OFF = [False]       # после первой ошибки соединения остальные файлы не пробуем: не ждать таймаут на каждом


def get(urls, dest, check, force):
    if os.path.exists(dest) and not force:
        return "есть"
    if _OFF[0]:
        return "ОШИБКА: нет соединения"
    last = ""
    for u in urls:
        try:
            data = fetch(u)
            if not check(data):
                last = "неожиданное содержимое"
                continue
            with open(dest, "wb") as f:
                f.write(data)
            return "ок"
        except (urllib.error.URLError, OSError) as e:
            last = str(e)
            if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
                _OFF[0] = True
                break
    return "ОШИБКА: %s" % last


def main(force=None, quiet=False):
    force = ("--force" in sys.argv) if force is None else force
    if quiet and not force and all_present():
        return 0
    say = (lambda *a, **k: None) if quiet else print
    os.makedirs(FONT_DIR, exist_ok=True)
    os.makedirs(ICON_DIR, exist_ok=True)
    bad = 0
    say("Шрифты (woff2):")
    for fid, weights in FONTS.items():
        for sub in SUBSETS:
            for w in weights:
                dest = os.path.join(FONT_DIR, "%s-%s-%d.woff2" % (fid, sub, w))
                st = get([FONT_URL % {"id": fid, "subset": sub, "w": w}], dest, lambda d: d[:4] == b"wOF2", force)
                bad += st.startswith("ОШИБКА")
                say("  %-26s %s" % (os.path.basename(dest), st))
    say("Значки Phosphor (SVG):")
    for n in ICONS:
        st = get([u % n for u in ICON_URLS], os.path.join(ICON_DIR, n + ".svg"), lambda d: b"<svg" in d[:400], force)
        bad += st.startswith("ОШИБКА")
        say("  %-26s %s" % (n + ".svg", st))
    say("PDF.js (просмотр PDF, Apache-2.0):")
    os.makedirs(PDF_DIR, exist_ok=True)
    for fn, urls in PDF_FILES.items():
        st = get([u % PDF_VER for u in urls], os.path.join(PDF_DIR, fn), lambda d: len(d) > 100000, force)
        bad += st.startswith("ОШИБКА")
        say("  %-26s %s" % (fn, st))
    st = get([LICENSE_URL], os.path.join(ICON_DIR, "LICENSE.txt"), lambda d: len(d) > 100, force)
    say("  LICENSE.txt                %s" % st)
    say("\nГотово." if not bad else "\nНе скачано файлов: %d. Проверьте интернет и запустите ещё раз." % bad)
    say("Теперь пересоберите сайт: build_site.bat")
    if quiet:
        print("Шрифты, значки и PDF.js: %s" % ("скачано" if not bad else "не скачано файлов: %d (нет интернета?), сайт соберётся с запасными вариантами" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
