"""Папка media: сканирование, копирование в сайт и привязка файлов к людям по ссылкам из GEDCOM.

Это простая версия. Полноценные индексатор, XMP-метки лиц и подтверждение имён делают отдельные модули.
"""
import os
import shutil

from . import xmp

PHOTO = {"jpg", "jpeg", "png", "gif", "webp", "bmp", "svg", "avif", "tif", "tiff", "heic", "heif"}
VIEWABLE = {"jpg", "jpeg", "png", "gif", "webp", "bmp", "svg", "avif"}      # то, что браузер показывает сам
AUDIO = {"mp3", "wav", "ogg", "oga", "flac", "m4a", "aac", "opus"}
VIDEO = {"mp4", "webm", "mov", "avi", "mkv", "m4v", "mpg", "mpeg", "3gp", "ogv"}
DOC = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "rtf", "odt", "ods", "djvu", "epub", "html", "htm",
       "md", "markdown", "csv", "tsv", "json", "xml", "kml", "kmz", "gpx", "log"}
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", ".picasa.ini", "picasa.ini"}
SKIP_EXT = {"xmp", "ini", "db", "tmp", "bak", "lnk"}
TYPE_LABEL = {"photo": "Фото", "video": "Видео", "audio": "Аудио", "doc": "Документы", "other": "Прочее"}


def kind(ext):
    return "photo" if ext in PHOTO else "audio" if ext in AUDIO else "video" if ext in VIDEO else "doc" if ext in DOC else "other"


def scan(root, problems=None):
    """Список файлов папки media (путь с «/», тип, размер, коллекция = папка верхнего уровня)."""
    items = []
    for dp, dn, fs in os.walk(root):
        dn[:] = sorted(d for d in dn if not d.startswith("."))
        for fn in sorted(fs):
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if fn.startswith(".") or fn.lower() in SKIP_NAMES or ext in SKIP_EXT:
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            try:
                st = os.stat(full)
            except OSError:
                continue
            it = {"path": rel, "name": fn, "ext": ext, "type": kind(ext), "viewable": ext in VIEWABLE,
                  "size": st.st_size, "mtime": int(st.st_mtime), "collection": rel.split("/")[0] if "/" in rel else "",
                  "w": 0, "h": 0, "faces": [], "title": "", "date": "", "gps": None}
            if it["type"] == "photo" and ext in ("jpg", "jpeg", "png", "tif", "tiff"):
                x = xmp.read(full)                       # размеры и метки лиц (только заголовок файла)
                it.update({k: x[k] for k in ("w", "h", "faces", "title", "date")})
                if ext in ("jpg", "jpeg", "tif", "tiff"):
                    it["gps"] = xmp.gps(full)
                if x["err"] and problems is not None:
                    problems.append("%s: не прочитаны метаданные (%s)" % (rel, x["err"]))
            items.append(it)
    return sorted(items, key=lambda i: i["path"].lower())


def sync(items, src, dest):
    """Копирует новые и изменённые файлы в dest. Лишние файлы в dest не удаляются. Возвращает число скопированных."""
    n = 0
    for it in items:
        s, d = os.path.join(src, *it["path"].split("/")), os.path.join(dest, *it["path"].split("/"))
        if os.path.exists(d):
            ds = os.stat(d)
            if ds.st_size == it["size"] and int(ds.st_mtime) >= it["mtime"] - 2:
                continue
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
        n += 1
    return n


def _norm(p):
    p = p.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def resolve(ref, by_path, by_name):
    """Ссылка из GEDCOM -> файл в media. Пути Webtrees отсчитываются от его папки media."""
    n = _norm(ref).lower()
    if not n:
        return None
    if n in by_path:
        return by_path[n]
    if n.startswith("media/") and n[6:] in by_path:
        return by_path[n[6:]]
    tail = [it for lp, it in by_path.items() if lp.endswith("/" + n)]
    if len(tail) == 1:
        return tail[0]
    cand = by_name.get(n.rsplit("/", 1)[-1], [])
    return cand[0] if len(cand) == 1 else None


def link(model, items):
    """Привязывает файлы к людям (person.media_items). Возвращает (обратная карта путь->люди, список замечаний)."""
    by_path = {it["path"].lower(): it for it in items}
    by_name = {}
    for it in items:
        by_name.setdefault(it["name"].lower(), []).append(it)
    rev, problems = {}, []
    for p in model.persons.values():
        p.media_items, seen = [], set()
        for ref in p.media:
            it = resolve(ref, by_path, by_name)
            if it is None:
                problems.append("%s: файл из GEDCOM не найден в папке media: %s" % (p, ref))
            elif it["path"] not in seen:
                seen.add(it["path"])
                p.media_items.append(it)
                rev.setdefault(it["path"], []).append(p)
        # портрет: основное фото (_PRIM) из Webtrees, иначе первое фото, которое показывает браузер
        prim = resolve(p.media_prim, by_path, by_name) if getattr(p, "media_prim", "") else None
        p.portrait = prim if prim and prim["viewable"] and prim["type"] == "photo" else next(
            (i for i in p.media_items if i["type"] == "photo" and i["viewable"]), None)
    return rev, problems
