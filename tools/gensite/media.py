"""Папка media: сканирование, копирование в сайт и привязка файлов к людям по ссылкам из GEDCOM.

Это простая версия. Полноценные индексатор, XMP-метки лиц и подтверждение имён делают отдельные модули.
"""
import os
import re
import importlib
import shutil
import subprocess
import sys

from . import xmp

PHOTO = {"jpg", "jpeg", "jfif", "png", "gif", "webp", "bmp", "dib", "svg", "avif", "tif", "tiff", "heic", "heif", "tga", "ppm", "pgm", "pbm", "pnm",
         "pcx", "jp2", "j2k", "jpx", "ico", "psd", "dng", "cr2", "nef", "arw", "orf", "rw2"}
VIEWABLE = {"jpg", "jpeg", "jfif", "png", "gif", "webp", "svg", "avif", "ico"}      # то, что браузер показывает сам (BMP и TIFF несжатые: преобразуются)
AUDIO = {"mp3", "wav", "wave", "ogg", "oga", "flac", "m4a", "aac", "opus", "aif", "aiff", "aifc", "wma", "amr", "ac3", "caf", "au", "snd",
         "ape", "wv", "mka", "3ga", "mp2", "weba"}
VIDEO = {"mp4", "webm", "mov", "avi", "mkv", "m4v", "mpg", "mpeg", "3gp", "3g2", "ogv", "wmv", "flv", "ts", "mts", "m2ts", "vob", "asf", "rm", "rmvb",
         "divx", "mxf", "dv", "f4v", "qt"}
DOC = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "rtf", "odt", "ods", "djvu", "epub", "html", "htm",
       "md", "markdown", "csv", "tsv", "json", "xml", "kml", "kmz", "gpx", "log"}
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", ".picasa.ini", "picasa.ini"}
SKIP_DIRS = {"temp"}          # папки Temp и temp (любой регистр) при сканировании пропускаются; папки с точкой в начале имени (.thumbnails, .git) пропускаются всегда
SKIP_EXT = {"xmp", "ini", "db", "tmp", "bak", "lnk"}
TYPE_LABEL = {"photo": "Фото", "video": "Видео", "audio": "Аудио", "doc": "Документы", "other": "Прочее"}


WORKERS = 4


def set_workers(v):
    """Число потоков для тяжёлых этапов: «auto» (по числу ядер, не больше 32) или число."""
    global WORKERS
    v = str(v or "auto").strip().lower()
    try:
        WORKERS = max(1, min(128, int(v))) if v != "auto" else max(1, min(32, os.cpu_count() or 4))
    except ValueError:
        WORKERS = max(1, min(32, os.cpu_count() or 4))
    return WORKERS


def pmap(fn, seq, workers=None):
    """Параллельный map с сохранением порядка. Исключение в одной задаче не останавливает остальные: на её месте возвращается None."""
    seq = list(seq)
    w = max(1, min(workers or WORKERS, len(seq) or 1))

    def safe(x):
        try:
            return fn(x)
        except Exception:      # noqa: BLE001
            return None
    if w == 1:
        return [safe(x) for x in seq]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=w) as ex:
        return list(ex.map(safe, seq))


def log(msg):
    """Строка хода работы в консоль (с отступом под заголовком этапа)."""
    print("      " + msg, flush=True)


def prog(i, n, what, name):
    """Прогресс по файлам: все строки, если файлов немного, иначе каждый десятый и последний."""
    if n <= 40 or i % 10 == 0 or i == n:
        log("%s %d из %d: %s" % (what, i, n, name))


def kind(ext):
    return "photo" if ext in PHOTO else "audio" if ext in AUDIO else "video" if ext in VIDEO else "doc" if ext in DOC else "other"


def scan(root, problems=None):
    """Список файлов папки media (путь с «/», тип, размер, коллекция = папка верхнего уровня)."""
    items = []
    for dp, dn, fs in os.walk(root):
        for d in dn:
            if d.casefold() in SKIP_DIRS or d.startswith("."):
                log("пропускаю папку %s" % os.path.join(dp, d))
        dn[:] = sorted(d for d in dn if not d.startswith(".") and d.casefold() not in SKIP_DIRS)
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
            it["_full"] = full
            items.append(it)

    def meta(it):          # размеры и метки лиц (только заголовок файла), GPS
        if it["type"] == "photo" and it["ext"] in ("jpg", "jpeg", "png", "tif", "tiff"):
            x = xmp.read(it["_full"])
            it.update({k: x[k] for k in ("w", "h", "faces", "title", "date")})
            if it["ext"] in ("jpg", "jpeg", "tif", "tiff"):
                it["gps"] = xmp.gps(it["_full"])
            if x["err"] and problems is not None:
                problems.append("%s: не прочитаны метаданные (%s)" % (it["path"], x["err"]))
    todo = [i for i in items if i["type"] == "photo" and i["ext"] in ("jpg", "jpeg", "png", "tif", "tiff")]
    if todo:
        log("метаданные XMP и GPS: файлов %d, потоков %d" % (len(todo), min(WORKERS, len(todo))))
    pmap(meta, todo)
    for it in items:
        it.pop("_full", None)
    return sorted(items, key=lambda i: i["path"].lower())


def sync(items, src, dest):
    """Копирует новые и изменённые файлы в dest. Лишние файлы в dest не удаляются. Возвращает число скопированных."""
    import threading
    lk, cnt = threading.Lock(), [0, 0]

    def one(arg):
        k, it = arg
        s, d = os.path.join(src, *it["path"].split("/")), os.path.join(dest, *it["path"].split("/"))
        if os.path.exists(d):
            ds = os.stat(d)
            if ds.st_size == it["size"] and int(ds.st_mtime) >= it["mtime"] - 2:
                return
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
        with lk:
            cnt[0] += 1
            if cnt[0] % 25 == 0:
                log("скопировано %d новых файлов (просмотрено %d из %d)" % (cnt[0], k, len(items)))
    pmap(one, list(enumerate(items, 1)))
    n = cnt[0]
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


def drop_cutouts(model, items):
    """Фото, имя которых начинается с «cutout», пропускаются, если это не основное фото (_PRIM) какого-либо человека.
    Возвращает (оставшиеся файлы, число пропущенных)."""
    by_path = {it["path"].lower(): it for it in items}
    by_name = {}
    for it in items:
        by_name.setdefault(it["name"].lower(), []).append(it)
    prim = set()
    for p in model.persons.values():
        if getattr(p, "media_prim", ""):
            it = resolve(p.media_prim, by_path, by_name)
            if it:
                prim.add(it["path"])
    keep = [it for it in items if not (it["type"] == "photo" and it["name"].casefold().startswith("cutout") and it["path"] not in prim)]
    return keep, len(items) - len(keep)


def link(model, items):
    """Привязывает файлы к людям (person.media_items). Возвращает (обратная карта путь->люди, список замечаний)."""
    by_path = {it["path"].lower(): it for it in items}
    by_name = {}
    for it in items:
        by_name.setdefault(it["name"].lower(), []).append(it)
    rev, problems = {}, []
    for p in model.persons.values():
        p.media_items, p.media_guess, p.doc_guess, p.media_amb, seen = [], [], [], [], set()
        for ref in p.media:
            it = resolve(ref, by_path, by_name)
            if it is None:
                if re.split(r"[\\/]", ref)[-1].casefold().startswith("cutout"):
                    continue                  # пропущенный cutout: не ошибка
                problems.append("%s: файл из GEDCOM не найден в папке media: %s" % (p, ref))
                model.media_missing.add(ref)
            elif it["path"] not in seen:
                seen.add(it["path"])
                p.media_items.append(it)
                rev.setdefault(it["path"], []).append(p)
        # портрет: основное фото (_PRIM) из Webtrees, иначе первое фото, которое показывает браузер
        prim = resolve(p.media_prim, by_path, by_name) if getattr(p, "media_prim", "") else None
        p.portrait = prim if prim and prim["viewable"] and prim["type"] == "photo" else next(
            (i for i in p.media_items if i["type"] == "photo" and i["viewable"]), None)
    return rev, problems


# Что браузер не играет или что не сжато: делаем копию в play/ (оригиналы не меняются).
AUDIO_CONVERT = {"wav", "wave", "aif", "aiff", "aifc", "aac", "wma", "amr", "ac3", "caf", "au", "snd", "ape", "wv", "mka", "3ga", "mp2"}
VIDEO_CONVERT = {"avi", "mkv", "mov", "qt", "mpg", "mpeg", "3gp", "3g2", "wmv", "flv", "ts", "mts", "m2ts", "vob", "asf", "rm", "rmvb", "divx", "mxf", "dv", "f4v"}
IMG_CONVERT = {"tif", "tiff", "bmp", "dib", "heic", "heif", "tga", "ppm", "pgm", "pbm", "pnm", "pcx", "jp2", "j2k", "jpx", "psd", "dng", "cr2", "nef", "arw", "orf", "rw2"}
CONVERT = {**{e: "mp4" for e in VIDEO_CONVERT}, **{e: "m4a" for e in AUDIO_CONVERT}}
CHECK_MP4 = {"mp4", "m4v"}      # контейнеры, которые браузер открывает только при кодеках H.264 и AAC/MP3
RAW_AUDIO = {"wav", "wave", "aif", "aiff", "aifc", "au", "snd", "caf"}   # несжатый звук: всегда пережимаем


def _run(cmd, timeout=3600):
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _probe(s):
    """(видеокодек, аудиокодек, формат пикселей): ffprobe, а без него разбор вывода ffmpeg -i. Пустые строки, если определить нечем."""
    fp = shutil.which("ffprobe")
    v = a = pf = ""
    if fp:
        for k in ("v", "a"):
            try:
                r = subprocess.run([fp, "-v", "error", "-select_streams", k + ":0", "-show_entries", "stream=codec_name,pix_fmt", "-of", "csv=p=0", s],
                                   capture_output=True, text=True, timeout=120)
                parts = r.stdout.strip().split("\n")[0].strip().lower().split(",") if r.returncode == 0 else []
            except (OSError, subprocess.SubprocessError):
                parts = []
            if k == "v":
                v, pf = (parts + ["", ""])[:2]
            else:
                a = (parts + [""])[0]
        return v, a, pf
    ff = shutil.which("ffmpeg")
    if ff:
        try:
            err = subprocess.run([ff, "-hide_banner", "-i", s], capture_output=True, text=True, timeout=120, errors="replace").stderr
        except (OSError, subprocess.SubprocessError):
            return "", "", ""
        m = re.search(r"Video: (\w+)[^\n]*?, (yuvj?4\d\dp\w*|[a-z]+\d*[a-z]*\d*)[ ,(]", err)
        v, pf = (m.group(1).lower(), m.group(2).lower()) if m else ("", "")
        m = re.search(r"Audio: (\w+)", err)
        a = m.group(1).lower() if m else ""
    return v, a, pf


def _codecs(s):
    return _probe(s)[:2]


def _native_ok(path):
    """Годится ли MP4/M4V браузеру: H.264 (8 бит, 4:2:0) и звук AAC или MP3. Если определить нечем, считаем годным."""
    v, a, pf = _probe(path)
    if not v and not a:
        return True
    if v and (v != "h264" or (pf and pf not in ("yuv420p", "yuvj420p"))):
        return False
    return a in ("", "aac", "mp3")


def make_playable(items, src, out, problems):
    """Видео и аудио, которые браузер не играет или которые не сжаты (AVI, MKV, MOV, MPG, WMV, WAV, AIFF, AAC...):
    при наличии ffmpeg создаётся копия play/<путь>.mp4 или .m4a, плеер берёт её. Оригинал не меняется.
    Если кодеки уже подходят (H.264 + AAC/MP3), контейнер только переупаковывается без потери качества.
    Возвращает число созданных копий."""
    todo = [i for i in items if i["ext"] in CONVERT]
    ff = shutil.which("ffmpeg")
    if not ff:
        if todo:
            problems.append("Видео/аудио для преобразования (%d шт.): нужен ffmpeg (ffmpeg.org, должен быть в PATH). Без него файлы можно только скачать" % len(todo))
        if any(i["ext"] in CHECK_MP4 for i in items):
            problems.append("MP4 с кодеками, которые браузер не играет (H.265/HEVC и др.), не проверены: нужен ffmpeg в PATH")
        return 0
    todo += [i for i in items if i["ext"] in CHECK_MP4 and not _native_ok(os.path.join(src, *i["path"].split("/")))]   # MP4 не H.264/AAC: перекодируем
    log("нужно проверить или подготовить файлов: %d (ffmpeg: %s, параллельно: %d)" % (len(todo), ff, max(1, min(WORKERS // 4, 8))))

    def conv(arg):
        k, it = arg
        s = os.path.join(src, *it["path"].split("/"))
        tgt = CONVERT.get(it["ext"], "mp4")
        rel = "play/" + it["path"] + "." + tgt
        d = os.path.join(out, *rel.split("/"))
        if os.path.exists(d) and os.path.getsize(d) > 0 and int(os.stat(d).st_mtime) >= it["mtime"] - 2:
            it["play"] = rel
            log("уже готово (пропускаю) %d из %d: %s" % (k, len(todo), it["path"]))
            return 0
        log("ffmpeg %d из %d: %s -> .%s (большие файлы идут долго, это нормально)" % (k, len(todo), it["path"], tgt))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        base = [ff, "-y", "-loglevel", "error", "-i", s]
        tail = ["-movflags", "+faststart", d]
        if tgt == "mp4":
            vc, ac = _codecs(s)
            enc = base + ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                          "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:a", "aac", "-b:a", "160k"] + tail
            tries = ([base + ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy"] + tail] if vc == "h264" and ac in ("", "aac", "mp3") else []) + [enc]
        else:
            ac = _codecs(s)[1]
            tries = ([base + ["-vn", "-c:a", "copy"] + tail] if ac == "aac" and it["ext"] not in RAW_AUDIO else []) + [
                base + ["-vn", "-c:a", "aac", "-b:a", "192k"] + tail]
        ok = False
        for cmd in tries:
            ok = _run(cmd) and os.path.exists(d) and os.path.getsize(d) > 0
            if ok:
                break
        if ok:
            it["play"] = rel
            log("  готово: %s (%.1f МБ)" % (rel, os.path.getsize(d) / 1048576))
            return 1
        problems.append("%s: не удалось подготовить для воспроизведения (ffmpeg)" % it["path"])
        if os.path.exists(d):
            os.remove(d)
        return 0
    n = sum(r or 0 for r in pmap(conv, list(enumerate(todo, 1)), max(1, min(WORKERS // 4, 8))))
    return n


_PIP_TRIED = set()


def _ensure(pkg, mod):
    """Библиотека для преобразования картинок: если её нет, один раз пробует поставить через pip (нужен интернет)."""
    def have():
        try:
            importlib.import_module(mod)
            return True
        except Exception:
            return False
    if have():
        return True
    if pkg in _PIP_TRIED:
        return False
    _PIP_TRIED.add(pkg)
    log("нет библиотеки %s, пробую установить: pip install %s" % (pkg, pkg))
    try:
        ok = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", pkg],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    importlib.invalidate_caches()
    if ok and have():
        log("  %s установлена" % pkg)
        return True
    log("  не удалось установить %s, поставьте вручную: pip install %s" % (pkg, pkg))
    return False


def _pil_convert(s, d):
    try:                                  # HEIC/HEIF: если установлен pillow-heif
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except Exception:
        pass
    from PIL import Image, ImageOps       # необязательная библиотека Pillow
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(s) as im:
        im.seek(0)
        im = ImageOps.exif_transpose(im) or im
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            im = im.point(lambda p: p / 256).convert("L")
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im.convert("RGBA").save(d[:-4] + ".png", "PNG", optimize=True)
            return d[:-4] + ".png"
        im.convert("RGB" if im.mode not in ("L",) else "L").save(d, "JPEG", quality=90, optimize=True)
        return d


def make_images(items, src, out, problems):
    """Несжатые и неподдерживаемые браузером картинки (TIFF, BMP, HEIC, TGA, PPM, JPEG 2000, RAW...): копия в play/ как JPEG
    (PNG при прозрачности) через Pillow или ffmpeg, страницы и окно просмотра берут её. Оригинал не меняется.
    Возвращает словарь {путь файла: путь копии относительно сайта} и число созданных копий."""
    todo = [i for i in items if i["ext"] in IMG_CONVERT]
    play, n, ff, miss = {}, 0, shutil.which("ffmpeg"), 0
    heif_miss = 0
    if todo:
        log("картинок для преобразования: %d (Pillow или ffmpeg)" % len(todo))
        _ensure("pillow", "PIL")
        if any(i["ext"] in ("heic", "heif") for i in todo):
            _ensure("pillow-heif", "pillow_heif")        # без неё Pillow не читает HEIC/HEIF
    import threading
    lk = threading.Lock()

    def one(arg):
        nonlocal n, miss, heif_miss
        k, it = arg
        s = os.path.join(src, *it["path"].split("/"))
        rel = "play/" + it["path"] + ".jpg"
        d = os.path.join(out, *rel.split("/"))
        done = next((x for x in (d, d[:-4] + ".png") if os.path.exists(x) and os.path.getsize(x) > 0 and int(os.stat(x).st_mtime) >= it["mtime"] - 2), None)
        if not done:
            prog(k, len(todo), "преобразую", it["path"])
            os.makedirs(os.path.dirname(d), exist_ok=True)
            try:
                done = _pil_convert(s, d)
            except Exception:
                done = None
            if not done and ff:
                if _run([ff, "-y", "-loglevel", "error", "-i", s, "-frames:v", "1", "-q:v", "2", d], 600) and os.path.exists(d) and os.path.getsize(d) > 0:
                    done = d
            if not done:
                if os.path.exists(d):
                    os.remove(d)
                try:
                    import PIL  # noqa: F401
                    if it["ext"] in ("heic", "heif"):
                        try:
                            import pillow_heif  # noqa: F401
                            problems.append("%s: не удалось преобразовать в JPEG" % it["path"])
                        except ImportError:
                            with lk:
                                heif_miss += 1
                    else:
                        problems.append("%s: не удалось преобразовать в JPEG" % it["path"])
                except ImportError:
                    with lk:
                        miss += 1
                return
            with lk:
                n += 1
        rel = os.path.relpath(done, out).replace(os.sep, "/")
        it["play"] = rel
        it["viewable"] = True
        play[it["path"]] = rel

    pmap(one, list(enumerate(todo, 1)))
    if heif_miss:
        problems.append("HEIC/HEIF (%d шт.): нужна библиотека pillow-heif (pip install pillow-heif) или ffmpeg с поддержкой HEIC" % heif_miss)
    if miss:
        problems.append("Картинки для преобразования (%d шт.): нужна библиотека Pillow (pip install pillow) или ffmpeg в PATH" % miss)
    return play, n


PDF_LIMIT = 40 * 1048576      # крупнее: PDF открывается только по ссылке (родным просмотром браузера)


def make_pdf_data(items, src, out):
    """Копия каждого PDF в виде скрипта data/pdf/*.js (base64). Нужна, потому что при открытии сайта с диска (file://) браузер
    не даёт странице читать PDF напрямую, а свой просмотр с поиском и темой читает именно данные. Возвращает число созданных файлов."""
    import base64
    import hashlib
    n = 0
    pdfs = [i for i in items if i["ext"] == "pdf" and i["size"] <= PDF_LIMIT]
    big = sum(1 for i in items if i["ext"] == "pdf" and i["size"] > PDF_LIMIT)
    log("PDF: %d шт.%s" % (len(pdfs), (", ещё %d крупнее %d МБ откроются по ссылке" % (big, PDF_LIMIT // 1048576)) if big else ""))
    def one(arg):
        k, it = arg
        rel = "data/pdf/%s.js" % hashlib.sha1(it["path"].encode("utf-8")).hexdigest()[:16]
        d = os.path.join(out, *rel.split("/"))
        it["pdfd"] = rel
        if os.path.exists(d) and int(os.stat(d).st_mtime) >= it["mtime"] - 2:
            return 0
        prog(k, len(pdfs), "кодирую PDF", it["path"])
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(os.path.join(src, *it["path"].split("/")), "rb") as f:
            b = base64.b64encode(f.read()).decode("ascii")
        with open(d, "w", encoding="ascii", newline="\n") as f:
            f.write("window.GS_PDFD=window.GS_PDFD||{};window.GS_PDFD[%s]=\"%s\";\n" % (__import__("json").dumps(it["path"]), b))
        return 1
    n = sum(r or 0 for r in pmap(one, list(enumerate(pdfs, 1))))
    return n


THUMB_PX = 480              # длинная сторона миниатюры (сетка выдерживает экраны с двойной плотностью)
THUMB_MIN = 160 * 1024      # файлы меньше этого размера миниатюры не получают: показываются как есть
THUMB_EXT = {"jpg", "jpeg", "jfif", "png", "webp", "bmp", "dib", "tif", "tiff", "heic", "heif", "avif"}


def _one_thumb(s, d):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(s) as im:
        im.draft("RGB", (THUMB_PX * 2, THUMB_PX * 2))          # JPEG: быстрое чтение уменьшенной версии
        im = ImageOps.exif_transpose(im) or im
        if max(im.size) <= THUMB_PX:
            return False
        im.thumbnail((THUMB_PX, THUMB_PX), Image.LANCZOS)
        alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        if alpha:
            im.convert("RGBA").save(d[:-4] + ".png", "PNG", optimize=True)
        else:
            im.convert("RGB").save(d, "JPEG", quality=82, optimize=True, progressive=True)
    return True


def make_thumbs(items, src, out, problems):
    """Миниатюры фото для сеток (thumbs/<путь>.jpg, до 480 px): страницы грузят их вместо оригиналов, окно просмотра открывает оригинал.
    Нужна библиотека Pillow; без неё сетки показывают оригиналы. Кэш по дате файла. Возвращает ({путь файла: путь миниатюры}, число новых)."""
    todo = [i for i in items if i["type"] == "photo" and i["viewable"] and i["ext"] in THUMB_EXT and i["size"] >= THUMB_MIN]
    if not todo:
        return {}, 0
    try:
        import PIL  # noqa: F401
    except ImportError:
        problems.append("Миниатюры фото (%d шт.): нужна библиотека Pillow (pip install pillow). Без неё сетки показывают оригиналы" % len(todo))
        return {}, 0
    import threading
    res, fresh, lk = {}, [0], threading.Lock()
    stamp = os.path.join(out, "thumbs", ".px")        # размер, с которым сделаны готовые миниатюры
    try:
        with open(stamp, encoding="utf-8") as f:
            force = f.read().strip() != str(THUMB_PX)
    except OSError:
        force = False

    def job(it):
        s = os.path.join(out, *it["play"].split("/")) if it.get("play") else os.path.join(src, *it["path"].split("/"))
        rel = "thumbs/" + it["path"] + ".jpg"
        d = os.path.join(out, *rel.split("/"))
        for x in (d, d[:-4] + ".png"):
            if not force and os.path.exists(x) and os.path.getsize(x) > 0 and int(os.stat(x).st_mtime) >= it["mtime"] - 2:
                return it["path"], os.path.relpath(x, out).replace(os.sep, "/")
        os.makedirs(os.path.dirname(d), exist_ok=True)
        try:
            if not _one_thumb(s, d):
                return it["path"], None
        except Exception:
            problems.append("%s: миниатюра не создана" % it["path"])
            return it["path"], None
        with lk:
            fresh[0] += 1
        x = d if os.path.exists(d) else d[:-4] + ".png"
        return it["path"], os.path.relpath(x, out).replace(os.sep, "/")

    for r in pmap(job, todo):
        if r and r[1]:
            res[r[0]] = r[1]
    try:
        os.makedirs(os.path.dirname(stamp), exist_ok=True)
        with open(stamp, "w", encoding="utf-8") as f:
            f.write(str(THUMB_PX))
    except OSError:
        pass
    return res, fresh[0]
