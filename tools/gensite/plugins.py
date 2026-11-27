"""Подключаемые модули: gensite/modules/<имя>/module.py. Подробности в gensite/modules/README.md."""
import importlib.util
import json
import os
import shutil

from . import render


class Context:
    """То, что получает модуль: данные сборки и безопасные способы записи файлов сайта."""

    def __init__(self, cfg, model, out, project=None, media_dir=None):
        self.cfg, self.model, self.out = cfg, model, out
        self.project, self.media_dir = project, media_dir
        self.problems, self.messages = [], []

    def write(self, rel, text):
        p = os.path.join(self.out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def copy(self, src, rel):
        p = os.path.join(self.out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.isdir(src):
            shutil.copytree(src, p, dirs_exist_ok=True)
        else:
            shutil.copyfile(src, p)

    def data_js(self, name, obj):
        """Пишет data/<name>.js как window.GS_<NAME>=...; (читается тегом <script src>, работает с file://)."""
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        self.write("data/%s.js" % name, "window.GS_%s=%s;\n" % (name.upper(), text))

    def add_nav(self, key, href, icon, label):
        """Добавляет пункт верхнего меню (или заменяет существующий с тем же key)."""
        item = (key, href, icon, label)
        for i, it in enumerate(render.NAV):
            if it[0] == key:
                render.NAV[i] = item
                return
        render.NAV.append(item)

    def page(self, title, body, depth=0, active=""):
        return render.page(self.cfg, title, body, depth, active)

    def log(self, text):
        self.messages.append(text)

    def problem(self, text):
        self.problems.append(text)


def discover(root):
    """Находит модули. Папки, начинающиеся с «_», пропускаются (шаблоны). Ошибка импорта не ломает сборку."""
    mods, errors = [], []
    if not os.path.isdir(root):
        return mods, errors
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, "module.py")
        if name.startswith("_") or not os.path.isfile(path):
            continue
        try:
            spec = importlib.util.spec_from_file_location("gensite_mod_" + name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.NAME = getattr(mod, "NAME", name)
            mod.ORDER = getattr(mod, "ORDER", 100)
            mods.append(mod)
        except Exception as e:  # noqa: BLE001: модуль чужой, сборка должна продолжиться
            errors.append("модуль %s не загружен: %s: %s" % (name, type(e).__name__, e))
    return sorted(mods, key=lambda m: (m.ORDER, m.NAME)), errors


def run(mods, hook, ctx):
    for m in mods:
        fn = getattr(m, hook, None)
        if fn:
            try:
                fn(ctx)
            except Exception as e:  # noqa: BLE001
                ctx.problem("модуль %s, %s: %s: %s" % (m.NAME, hook, type(e).__name__, e))
