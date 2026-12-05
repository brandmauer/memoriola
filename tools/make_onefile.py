#!/usr/bin/env python3
"""Собирает один самодостаточный файл gensite_onefile.py (программа + ресурсы внутри).

Запуск из корня проекта:  python tools/make_onefile.py
Результат работает без папок gensite и project: достаточно положить файл куда угодно и запустить.
"""
import base64
import json
import os
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "tools", "gensite")
ORDER = ["textio", "gedcom", "richtext", "docconv", "xmp", "model", "media", "ruvnames", "faces", "kinrules", "mentions", "offmap", "mapfetch", "geocode", "geo", "deploy", "timeline", "checks", "privacy", "render", "plugins"]


def rd(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main():
    data = {"init": rd(os.path.join(PKG, "__init__.py")), "build": rd(os.path.join(ROOT, "tools", "build.py")),
            "src": {n: rd(os.path.join(PKG, n + ".py")) for n in ORDER}, "assets": {}, "getassets": rd(os.path.join(ROOT, "tools", "get_assets.py"))}
    base = os.path.join(PKG, "assets")
    for dp, dn, fs in os.walk(base):
        dn[:] = [d for d in dn if d not in ("fonts", "icons", "pdfjs", "__pycache__")]
        for fn in fs:
            if fn.lower().endswith((".css", ".js", ".svg")):
                full = os.path.join(dp, fn)
                with open(full, "rb") as f:
                    data["assets"][os.path.relpath(full, base).replace(os.sep, "/")] = base64.b64encode(f.read()).decode()
    blob = base64.b64encode(zlib.compress(json.dumps(data, ensure_ascii=False).encode("utf-8"), 9)).decode()
    chunks = "\n".join(blob[i:i + 110] for i in range(0, len(blob), 110))
    loader = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gensite_onefile.py: генератор статического сайта родословной в одном файле.

Двойной щелчок: программа найдёт .ged или .zip рядом (или откроет окно выбора файла) и соберёт сайт в папку site.
Командная строка: python gensite_onefile.py --gedcom family.ged [--out site] [--check]
Создан tools/make_onefile.py. Не редактируйте вручную: правьте исходники и пересоберите.
"""
import base64
import json
import os
import sys
import types
import zlib

BLOB = """
%s
"""

D = json.loads(zlib.decompress(base64.b64decode("".join(BLOB.split()))).decode("utf-8"))
_pkg = types.ModuleType("gensite")
_pkg.__path__ = []
exec(compile(D["init"], "gensite/__init__.py", "exec"), _pkg.__dict__)
sys.modules["gensite"] = _pkg
for _n in %r:
    _m = types.ModuleType("gensite." + _n)
    _m.__package__ = "gensite"
    sys.modules["gensite." + _n] = _m
    setattr(_pkg, _n, _m)
    exec(compile(D["src"][_n], "gensite/%%s.py" %% _n, "exec"), _m.__dict__)
_g = {"__name__": "__main__", "__file__": os.path.abspath(__file__),
      "EMBEDDED_ASSETS": {k: base64.b64decode(v) for k, v in D["assets"].items()}, "GET_ASSETS_SRC": D["getassets"]}
exec(compile(D["build"], "build.py", "exec"), _g)
''' % (chunks, ORDER)
    out = os.path.join(ROOT, "gensite_onefile.py")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(loader)
    print("Создан %s (%d КБ)" % (out, os.path.getsize(out) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
