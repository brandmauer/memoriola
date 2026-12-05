import argparse
import configparser
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.isfile(os.path.join(HERE, "gensite", "__init__.py")):   # build.py лежит в tools: корень проекта выше
    TOOLS, ROOT = HERE, os.path.dirname(HERE)
else:                                                              # gensite_onefile.py или build.py рядом с папкой tools
    TOOLS, ROOT = os.path.join(HERE, "tools"), HERE


def _need_package():
    """Находит папку gensite (пакет) рядом со скриптом. Если её нет, объясняет, что делать."""
    if "gensite" in sys.modules:           # запуск из одного файла gensite_onefile.py
        return
    for base in (TOOLS, HERE, ROOT, os.path.join(ROOT, "gensite"), os.getcwd(), os.path.join(os.getcwd(), "gensite")):
        if os.path.isfile(os.path.join(base, "gensite", "__init__.py")):
            sys.path.insert(0, base)
            return
    print("Не найдена папка gensite с модулями программы рядом с build.py.")
    print("Искал в: %s" % HERE)
    print("Распакуйте архив целиком: build.py лежит в папке tools рядом с папкой gensite, а project лежит на уровень выше.")
    print("Или возьмите один файл gensite_onefile.py: он работает без остальных папок.")
    try:
        input("\nНажмите Enter, чтобы закрыть окно...")
    except EOFError:
        pass
    sys.exit(2)


_need_package()

_ST = {"n": 0, "t": None, "t0": time.time()}
STEPS = 12


def step(msg):
    """Заголовок этапа сборки; предыдущий этап закрывается строкой с затраченным временем."""
    step_end()
    _ST["n"] += 1
    _ST["t"] = time.time()
    print("\n[%d/%d] %s" % (_ST["n"], STEPS, msg), flush=True)


def step_end():
    if _ST["t"] is not None:
        print("      готово за %.1f с" % (time.time() - _ST["t"]), flush=True)
        _ST["t"] = None


def note(msg):
    print("      " + msg, flush=True)


def tick(i, n, what, name=""):
    """Прогресс длинного цикла: не чаще десяти строк на цикл."""
    if n <= 10 or i == n or i % max(1, n // 10) == 0:
        note("%s %d из %d%s" % (what, i, n, (": " + name) if name else ""))


from gensite import __version__, privacy, checks, timeline, deploy, docconv, faces, gedcom, geo, geocode, media, mentions, model, plugins, render, textio

DEFAULTS = {"brand": "MEMORIOLA", "title": "Семейный архив", "subtitle": "Люди, документы и фотографии в одном архиве.",
            "theme": "ivory", "font": "literata", "start_person": "", "generations": "4", "carto_key": "", "media_mode": "copy", "media_dir": "", "faces_unconfirmed": "show", "thumbs": "yes", "workers": "auto", "thumb_px": "480", "thumb_min_kb": "160",
            "map_light": "voyager", "map_dark": "cartod", "map_detail_km": "40", "map_fetch_km": "25", "map_offline": "yes", "map_download": "yes", "geocode": "yes", "privacy": "no", "privacy_years": "100", "privacy_unknown": "no", "privacy_names": "initials", "privacy_media": "hide", "timeline": "yes", "admin_checks": "yes", "timeline_history": "yes", "timeline_scope": "region", "deploy": "", "deploy_repo": "", "deploy_branch": "gh-pages", "deploy_project": "", "deploy_domain": "", "deploy_noindex": "yes", "geocode_limit": "900", "map_russia": "yes", "map_crimea": "yes", "map_max_mb": "100", "map_offline_attr": "© OpenStreetMap contributors, Natural Earth"}
# Слои карты по умолчанию (если в config.ini нет раздела [maps]). Формат: id: название | URL | макс. масштаб | авторство | имя ключа из [keys]
DEFAULT_MAPS = [
    ["mt", "Basic (MapTiler)", "https://api.maptiler.com/maps/basic-v2/256/{z}/{x}/{y}.png?key={key}", 19, "© MapTiler, © OpenStreetMap contributors", "maptiler"],
    ["carto", "CARTO светлая", "https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}.png?key={key}", 19, "© OpenStreetMap contributors, © CARTO", "carto"],
    ["voyager", "CARTO цветная", "https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png?key={key}", 19, "© OpenStreetMap contributors, © CARTO", "carto"],
    ["cartod", "CARTO тёмная", "https://basemaps.cartocdn.com/rastertiles/dark_all/{z}/{x}/{y}.png?key={key}", 19, "© OpenStreetMap contributors, © CARTO", "carto"],
    ["sat", "Спутник (Esri)", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", 18, "Esri, Maxar, Earthstar Geographics", ""],
]
THEMES = ("ivory", "graphite", "forest", "sepia", "ocean")
FONTS = ("literata", "inter", "manrope", "ptsans")
MARK = ".gensite"
ENC_HELP = "Если вместо русских букв кракозябры, пришлите файл целиком: программа определяет кодировку сама."


def load_config(path):
    cfg = dict(DEFAULTS)
    if path:
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(textio.read_text(path).text)
        if cp.has_section("site"):
            cfg.update({k: v.strip() for k, v in cp.items("site") if k in DEFAULTS})
    cfg["keys"], cfg["maps"] = {}, [list(x) for x in DEFAULT_MAPS]
    if path and cp.has_section("keys"):
        cfg["keys"] = {k: v.strip() for k, v in cp.items("keys") if v.strip()}
    if cfg["carto_key"] and "carto" not in cfg["keys"]:   # старый параметр carto_key из раздела [site]
        cfg["keys"]["carto"] = cfg["carto_key"]
    if path and cp.has_section("maps"):
        maps = []
        for k, v in cp.items("maps"):
            p = [x.strip() for x in v.split("|")]
            if len(p) >= 2 and p[1]:
                mz = int(p[2]) if len(p) > 2 and p[2].isdigit() else 18
                maps.append([k, p[0], p[1], mz, p[3] if len(p) > 3 else "", p[4] if len(p) > 4 else ""])
        if maps:
            cfg["maps"] = maps
    if cfg["theme"] not in THEMES:
        cfg["theme"] = "ivory"
    if cfg["font"] not in FONTS:
        cfg["font"] = "literata"
    if not cfg["generations"].isdigit():
        cfg["generations"] = "4"
    return cfg


_FONTS = {"literata": "Literata", "inter": "Inter", "manrope": "Manrope", "pt-sans": "PT Sans"}
_RANGE = {"cyrillic": "U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116",
          "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"}


def fonts_css(folder):
    """CSS подключения шрифтов по файлам вида literata-cyrillic-400.woff2 (их скачивает get_assets.py)."""
    out, pat = ["/* создано build.py из файлов в assets/fonts */"], re.compile(r"^([a-z-]+)-(cyrillic|latin)-(\d+)\.woff2$")
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = pat.match(fn)
        if m and m.group(1) in _FONTS:
            out.append('@font-face{font-family:"%s";font-style:normal;font-weight:%s;font-display:swap;src:url("fonts/%s") format("woff2");unicode-range:%s}'
                       % (_FONTS[m.group(1)], m.group(3), fn, _RANGE[m.group(2)]))
    return "\n".join(out) + "\n"


def write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(root, rel, header, rows):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:      # BOM: Excel открывает кириллицу верно
        w = csv.writer(f, delimiter=";")
        w.writerow(header)
        w.writerows(rows)


def pick_start(m, cfg):
    want = cfg["start_person"].strip("@ ")
    for p in m.persons.values():
        if want and want in (p.id, (p.xref or "").strip("@")):
            return p
    return next(iter(m.persons.values()), None)


def ev_text(e):
    return ("%s" % e.date["disp"]) if e else ""


def _ev(e):
    return {"date": e.date["disp"], "year": e.date["year"], "place": e.place.name if e.place else ""} if e else None


def export_data(m, out, items=(), rev=None):
    jp = lambda p: p.id if p else ""
    people = []
    for p in m.persons.values():
        people.append({"id": p.id, "name": p.name, "given": p.given, "surname": p.surname, "sex": p.sex,
                       "birth": _ev(p.birth), "death": _ev(p.death),
                       "famc": [f.id for f in p.famc], "fams": [f.id for f in p.fams],
                       "events": [{"tag": e.tag, "label": e.label, "date": e.date["disp"], "year": e.date["year"],
                                   "place": e.place.name if e.place else "", "note": e.note} for e in p.events],
                       "notes": p.notes, "media": p.media})
    fams = [{"id": f.id, "husb": jp(f.husb), "wife": jp(f.wife), "children": [c.id for c in f.children], "marriage": _ev(f.marriage)}
            for f in m.families.values()]
    places = [{"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon, "uses": len(p.uses)} for p in m.places.values()]
    srcs = [{"id": s.id, "title": s.title, "author": s.author, "cites": len(s.cites)} for s in m.sources.values()]
    write(out, "data/model.json", json.dumps({"schema": 1, "people": people, "families": fams, "places": places, "sources": srcs}, ensure_ascii=False, indent=1))
    write_csv(out, "data/people.csv", ["ID", "Фамилия", "Имя", "Пол", "Рождение", "Место рождения", "Смерть", "Место смерти", "Отец", "Мать"],
              [[p.id, p.surname, p.given, p.sex, ev_text(p.birth), p.birth.place.name if p.birth and p.birth.place else "",
                ev_text(p.death), p.death.place.name if p.death and p.death.place else "",
                jp(model.father(p)), jp(model.mother(p))] for p in m.persons.values()])
    write_csv(out, "data/families.csv", ["ID", "Муж", "Жена", "Дети", "Брак", "Место брака"],
              [[f.id, jp(f.husb), jp(f.wife), " ".join(c.id for c in f.children), ev_text(f.marriage),
                f.marriage.place.name if f.marriage and f.marriage.place else ""] for f in m.families.values()])
    write_csv(out, "data/places.csv", ["ID", "Название", "Широта", "Долгота", "Упоминаний", "Источник координат"],
              [[p.id, p.name, p.lat if p.lat is not None else "", p.lon if p.lon is not None else "", len(p.uses), p.coord_src] for p in m.places.values()])
    write_csv(out, "data/sources.csv", ["ID", "Название", "Автор", "Упоминаний"], [[s.id, s.title, s.author, len(s.cites)] for s in m.sources.values()])
    write(out, "data/search.js", search_js(m, items, rev or {}))


DOC_LIMIT = 30 * 1048576       # DOC, DOCX, RTF крупнее конвертируются не будут
TEXT_EXT = ("txt", "log", "csv", "tsv", "json", "xml", "md", "markdown", "html", "htm", "ini", "yml", "yaml")


DOC_PAIRS = {}      # путь документа -> множество пар соседних слов (для поиска упоминаний людей)


def _pairs(text):
    """Пары и тройки соседних слов; инициал с точкой («И.») получает суффикс init, чтобы не путаться с союзами."""
    text = re.sub(r"(?<![^\W\d_])([^\W\d_])\.", r"\1init ", text or "")
    w = faces.norm(text).split()
    return set(zip(w, w[1:])) | set(zip(w, w[1:], w[2:]))


def snippets(items, media_dir):
    """Первые строки текстовых файлов для миниатюр (до 40 строк, до 2600 знаков)."""
    out = {}

    def one(it):
        if it["ext"] in docconv.EXTS and it["size"] <= DOC_LIMIT:      # Word и RTF: первые строки конвертированного текста
            note("читаю документ %s" % it["path"])
            md = docconv.to_md(os.path.join(media_dir, *it["path"].split("/")))
            DOC_PAIRS[it["path"]] = _pairs(md or "")
            text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|[-*]\s+|\d+\.\s+|\|\s*---.*$)", "", md or "").replace("**", "").replace("|", " ")
            lines = [re.sub(r"[ \t]+", " ", x).strip() for x in text.split("\n")]
            s = "\n".join([x for x in lines if x][:40])[:2600]
            if s:
                out[it["path"]] = s
            return
        if it["ext"] in ("kml", "kmz", "gpx"):          # миниатюра: названия точек
            pts, _ = geo.parse_geo(os.path.join(media_dir, *it["path"].split("/")))
            s = "\n".join("\u2022 " + (p.get("name") or "Без названия") for p in pts[:40])[:2600]
            if s:
                out[it["path"]] = s
            return
        if it["ext"] not in TEXT_EXT or it["size"] > 4000000:
            return
        try:
            with open(os.path.join(media_dir, *it["path"].split("/")), "rb") as f:
                text = textio.decode_bytes(f.read(60000)).text
        except (OSError, ValueError):
            return
        if it["ext"] in ("html", "htm"):
            text = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", text)
            text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", text)
            text = __import__("html").unescape(re.sub(r"<[^>]+>", "", text))
        if it["ext"] in ("txt", "md", "markdown", "html", "htm", "rtf"):
            DOC_PAIRS[it["path"]] = _pairs(text)
        lines = [re.sub(r"[ \t]+", " ", x).strip() for x in text.replace("\r", "").split("\n")]
        s = "\n".join([x for x in lines if x][:40])[:2600]
        if s:
            out[it["path"]] = s

    media.pmap(one, items)
    return out


def _looks_code(text):
    """Похоже ли содержимое на код или разметку (такое остаётся моноширинным текстом без разбивки на абзацы)."""
    lines = [x for x in text.split("\n") if x.strip()]
    if len(lines) < 2:
        return False
    sym = sum(len(re.findall(r"[{}<>;=\[\]\\|$#]", x)) for x in lines)
    ind = sum(1 for x in lines if x[:1] in (" ", "\t"))
    return sym > 0.03 * len(text) or (len(lines) > 3 and ind > 0.5 * len(lines))


def para_html(text):
    """Обычный текст -> абзацы <p>. Пустые строки делят абзацы; текст без пустых строк делится по строкам; жёсткие переносы внутри абзаца склеиваются;
    очень длинный абзац без разрывов режется по предложениям (примерно по 450-650 знаков)."""
    import html as _h
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = [b for b in re.split(r"\n[ \t]*\n+", text) if b.strip()]
    if len(blocks) == 1 and blocks[0].count("\n") >= 1:
        blocks = [x for x in blocks[0].split("\n") if x.strip()]
    paras = []
    for b in blocks:
        lines = [x.strip() for x in b.split("\n") if x.strip()]
        if len(lines) > 1 and sum(len(x) for x in lines) / len(lines) < 50:
            paras.append(lines)                                    # короткие строки (стихи, списки): переносы сохраняются
            continue
        one = re.sub(r"\s+", " ", " ".join(lines))
        if len(one) > 700:
            sent = re.split(r"(?<=[.!?\u2026])\s+(?=[А-ЯЁA-Z\u00ab\"\u201c\u2014(])", one)
            cur = ""
            for x in sent:
                cur = (cur + " " + x).strip()
                if len(cur) >= 450:
                    paras.append([cur])
                    cur = ""
            if cur:
                paras.append([cur])
        else:
            paras.append([one])
    return "".join("<p>%s</p>" % "<br>".join(_h.escape(x) for x in p) for p in paras)


def build_previews(items, media_dir, mark=None):
    """Тексты для предпросмотра (txt, md, kml) в одном файле: работает и при открытии сайта без веб-сервера."""
    import html as _h
    from gensite import richtext
    out, total = {}, 0
    for k, it in enumerate(items, 1):
        ext, full = it["ext"], os.path.join(media_dir, *it["path"].split("/"))
        if ext in ("kml", "kmz", "gpx") or ext in docconv.EXTS:
            note("предпросмотр: %s" % it["path"])
        if ext in ("kml", "kmz", "gpx"):
            pts, perr = geo.parse_geo(full)
            rows = []
            for p in pts[:300]:
                d = re.sub(r"<[^>]+>", "", re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", p.get("desc") or ""))
                d = re.sub(r"\n{3,}", "\n\n", _h.unescape(d).strip())
                rows.append([_h.unescape(p.get("name") or ""), round(p["lat"], 6), round(p["lon"], 6), p.get("folder") or "", d[:600], p.get("line") or []])
            nl = sum(1 for p in pts if p.get("line"))
            rec = {"k": "kml", "p": rows, "n": len(pts), "l": nl}
            if perr:
                rec["e"] = "; ".join(perr[:3])
            if not rows:                       # разобрать не удалось: показываем начало самого файла, окно не остаётся пустым
                try:
                    with open(full, "rb") as f:
                        raw = f.read(60000)
                    if raw[:2] == b"PK":
                        raw = b""
                    rec["t"] = textio.decode_bytes(raw).text[:20000] if raw else ""
                except (OSError, ValueError):
                    pass
            out[it["path"]] = rec
        elif ext in docconv.EXTS and it["size"] <= DOC_LIMIT and total < 8000000:      # DOC, DOCX, RTF -> Markdown -> HTML для окна просмотра
            md = docconv.to_md(full)
            if md:
                total += len(md)
                out[it["path"]] = {"k": "md", "h": mark(richtext.render_md(md[:400000]), it) if mark else richtext.render_md(md[:400000])}
        elif ext in ("txt", "log", "csv", "tsv", "json", "xml", "md", "markdown") and it["size"] <= 400000 and total < 8000000:
            try:
                with open(full, "rb") as f:
                    text = textio.decode_bytes(f.read()).text
            except (OSError, ValueError):
                continue
            total += len(text)
            if ext in ("md", "markdown"):
                out[it["path"]] = {"k": "md", "h": mark(richtext.render(text), it) if mark else richtext.render(text)}
            elif ext == "txt" and not _looks_code(text):          # обычный текст: абзацы и поля, код остаётся как есть
                out[it["path"]] = {"k": "md", "h": mark(para_html(text), it) if mark else para_html(text)}
            else:
                out[it["path"]] = {"k": "txt", "t": text}
    return out


def search_js(m, items, rev=None):
    """Данные для окна поиска: люди (с фильтрами), места, источники, файлы."""
    from urllib.parse import quote
    mb = render.MEDIA_BASE
    people = []
    for p in m.persons.values():
        b, d = p.birth, p.death
        people.append([p.id, p.name, p.years(), "people/%s.html" % p.id, p.sex, b.date["year"] if b else None,
                       d.date["year"] if d else None, b.place.name if b and b.place else "",
                       render.murl("", p.portrait["path"]) if getattr(p, "portrait", None) else "",
                       [render.murl("", p.crop[0])] + list(p.crop[1:]) if getattr(p, "crop", None) else ""])
    data = {"people": people,
            "places": [[x.id, x.name, "places/%s.html" % x.id, len(x.uses)] for x in m.places.values()],
            "sources": [[s.id, s.title, "sources/%s.html" % s.id, len(s.cites)] for s in m.sources.values()],
            "media": [[i["name"], quote(i["play"]) if i.get("play") else mb + quote(i["path"]), i["type"], i["collection"], " ".join(f["name"] for f in i["faces"]), i["path"], i.get("pdfd", ""),
                       # для фильтров: люди файла, число неопознанных лиц, год съёмки (XMP), размер, число привязанных людей
                       " ".join(p.name for p in (rev or {}).get(i["path"], [])), sum(1 for f in i["faces"] if not f.get("pid")),
                       int((re.match(r"\s*(\d{4})", i.get("date") or "") or [0, 0])[1] or 0), i["size"], len((rev or {}).get(i["path"], []))] for i in items]}
    return "window.SEARCH=%s;\n" % json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def readme(cfg, m):
    return ("%s\n%s\n\nЭто сайт-архив родословной. Он открывается без интернета и без программ.\n\n"
            "КАК ОТКРЫТЬ\n  Дважды щёлкните файл index.html. Откроется браузер.\n\n"
            "ЧТО ГДЕ ЛЕЖИТ\n  index.html, people.html, places.html, sources.html, tree.html: главные страницы\n"
            "  people/, families/, places/, sources/: страницы людей, семей, мест, источников\n"
            "  data/: те же данные в виде таблиц (people.csv и другие открываются в Excel) и model.json\n"
            "  assets/: оформление сайта\n  admin.html: сведения о сборке и замечания к исходным данным\n"
            "  manifest.sha256: контрольные суммы файлов, чтобы проверить, что ничего не повредилось\n\n"
            "В АРХИВЕ: %d человек, %d семей, %d мест, %d источников.\n\n"
            "Если когда-нибудь страницы не откроются, таблицы в папке data можно открыть в любой программе для таблиц,\n"
            "а model.json в любом текстовом редакторе.\n") % (cfg["title"], "=" * len(cfg["title"]), len(m.persons), len(m.families), len(m.places), len(m.sources))


def manifest(out):
    note("считаю контрольные суммы файлов сайта")
    lines = []
    for dp, _, fs in os.walk(out):
        for fn in fs:
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, out).replace(os.sep, "/")
            if rel in ("manifest.sha256", MARK):
                continue
            with open(full, "rb") as f:
                lines.append("%s *%s" % (hashlib.sha256(f.read()).hexdigest(), rel))
    write(out, "manifest.sha256", "\n".join(sorted(lines, key=lambda s: s.split("*", 1)[1])) + "\n")


def _is_candidate(path):
    low = path.lower()
    if low.endswith(".ged"):
        return True
    if low.endswith(".zip"):
        try:
            import zipfile
            with zipfile.ZipFile(path) as z:
                return any(n.lower().endswith(".ged") for n in z.namelist())
        except Exception:
            return False
    return False


def _has_files(d):
    return os.path.isdir(d) and any(fs for _, _, fs in os.walk(d))


def _has_media(d):
    """В папке есть настоящие файлы медиа: не пусто и не только служебные (media.lst, Thumbs.db, .ini), папки Temp не считаются."""
    if not os.path.isdir(d):
        return False
    for dp, dn, fs in os.walk(d):
        dn[:] = [x for x in dn if not x.startswith(".") and x.casefold() not in media.SKIP_DIRS]
        for fn in fs:
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if not fn.startswith(".") and fn.lower() not in media.SKIP_NAMES and ext not in media.SKIP_EXT and ext != "lst":
                return True
    return False


def ask_media_dir(tried):
    """Файлы медиа не найдены: спрашивает путь к папке media (если запуск из окна консоли). Пустой ввод: собрать без медиа."""
    if not (sys.stdin and sys.stdin.isatty()):
        return None
    print("\nФайлы медиа не найдены. Искал в: %s" % (", ".join(tried) or "(нигде)"), flush=True)
    for _ in range(3):
        try:
            s = input("Путь к папке с media (Enter: собрать без медиа): ").strip().strip('"').strip("'").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not s:
            return None
        s = os.path.expandvars(os.path.expanduser(s))
        if _has_media(s):
            return s
        print("В этой папке нет файлов медиа или папка не найдена. Попробуйте ещё раз.", flush=True)
    return None


def pick_input():
    """Двойной щелчок по build.py: ищет .ged/.zip рядом, иначе открывает окно выбора файла."""
    found, seen = [], set()
    for base in (os.path.join(ROOT, "project"), ROOT, os.getcwd()):
        if os.path.isdir(base):
            for fn in sorted(os.listdir(base)):
                full = os.path.abspath(os.path.join(base, fn))
                if full not in seen and os.path.isfile(full) and _is_candidate(full):
                    seen.add(full)
                    found.append(full)
    if len(found) == 1:
        return found[0]
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title="Выберите экспорт GEDCOM (.ged или .zip)", initialdir=ROOT,
                                          filetypes=[("GEDCOM или zip", "*.ged *.zip"), ("Все файлы", "*.*")])
        root.destroy()
        if path:
            return path
    except Exception:
        pass
    if found:
        print("Найдены файлы:")
        for i, f in enumerate(found, 1):
            print("  %d. %s" % (i, f))
        s = input("Номер файла или путь к другому: ").strip().strip('"')
        return found[int(s) - 1] if s.isdigit() and 0 < int(s) <= len(found) else s
    return input("Путь к файлу GEDCOM (.ged или .zip): ").strip().strip('"')


def import_summary(m, loaded, problems, path):
    """Сводка импорта для консоли: что прочитано и что вызывает вопросы."""
    lines = ["", "ИМПОРТ GEDCOM", "  Файл: %s" % path,
             "  Кодировка: %s%s" % (loaded.encoding, " (%s)" % loaded.note if loaded.note else ""),
             "  Прочитано: людей %d, семей %d, мест %d, источников %d" % (len(m.persons), len(m.families), len(m.places), len(m.sources))]
    for p in list(m.persons.values())[:5]:
        lines.append("    %s  %s  %s" % (p.id, p.name, p.years()))
    if len(m.persons) > 5:
        lines.append("    ...")
    if problems:
        lines.append("  Замечаний к данным: %d (сборка продолжается)" % len(problems))
        lines += ["    - %s" % x for x in problems[:10]]
        if len(problems) > 10:
            lines.append("    ... остальные в admin.html")
    else:
        lines.append("  Замечаний к данным нет")
    return "\n".join(lines)


def fetch_assets():
    """Запуск из одного файла: скачивает шрифты, значки и PDF.js в папку assets рядом со скриптом. Если всё уже скачано, пропускает (без интернета)."""
    src = globals().get("GET_ASSETS_SRC")
    if not src:
        return
    note("проверяю шрифты, значки и PDF.js (если их нет, скачиваю: нужен интернет, до минуты)")
    try:
        import types
        ga = types.ModuleType("get_assets")
        ga.__file__ = os.path.join(ROOT, "get_assets.py")
        exec(compile(src, "get_assets.py", "exec"), ga.__dict__)
        ga.configure(os.path.join(ROOT, "assets"))
        ga.main(quiet=True)
    except Exception as e:  # noqa: BLE001  (нет интернета и т.п. сборке не мешает)
        print("Шрифты и значки не скачаны (%s: %s), сайт соберётся с запасными вариантами" % (type(e).__name__, e))


def install_assets(out):
    emb = globals().get("EMBEDDED_ASSETS")
    if emb:                                    # запуск из одного файла: ресурсы лежат внутри
        fetch_assets()
        extra = os.path.join(ROOT, "assets")   # можно положить рядом папку assets/fonts и assets/icons (tools/get_assets.py)
        if os.path.isdir(extra):
            shutil.copytree(extra, os.path.join(out, "assets"), dirs_exist_ok=True)
        for rel, data in emb.items():          # встроенные css/js/svg записываются последними: старые копии рядом их не перекроют
            dest = os.path.join(out, "assets", *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
    else:
        shutil.copytree(os.path.join(TOOLS, "gensite", "assets"), os.path.join(out, "assets"), dirs_exist_ok=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Генератор статического сайта родословной")
    ap.add_argument("--gedcom", help="файл GEDCOM (.ged) или .zip из Webtrees; без параметра программа спросит сама")
    ap.add_argument("--out", default=os.path.join(ROOT, "site"), help="папка результата (по умолчанию site рядом со скриптом)")
    ap.add_argument("--config", help="config.ini")
    ap.add_argument("--project", help="папка проекта (CSV и config.ini); по умолчанию папка config.ini или ./project")
    ap.add_argument("--media", help="папка media (нужна модулям медиа)")
    ap.add_argument("--kml", action="append", default=[], help="файл KML, KMZ или GPX с метками мест (можно несколько раз)")
    ap.add_argument("--clean", action="store_true", help="очистить папку результата (только если её создала эта программа)")
    ap.add_argument("--check", action="store_true", help="только прочитать файл и показать сводку, сайт не создавать")
    ap.add_argument("--open", action="store_true", help="открыть сайт в браузере после сборки")
    ap.add_argument("--deploy", nargs="?", const="config", choices=list(deploy.TARGETS) + ["config"], help="после сборки опубликовать сайт: github, netlify или cloudflare (без значения: из deploy в config.ini)")
    ap.add_argument("--no-build", action="store_true", help="не собирать сайт заново, только опубликовать уже собранный (с --deploy)")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    interactive = argv is None and len(sys.argv) == 1
    if a.no_build:
        if not a.deploy:
            print("--no-build работает только вместе с --deploy.")
            return 2
        cfgp = a.config or (os.path.join(ROOT, "project", "config.ini") if os.path.isfile(os.path.join(ROOT, "project", "config.ini")) else None)
        cfg = load_config(cfgp)
        return deploy.run(a.out, cfg["deploy"] if a.deploy == "config" else a.deploy, cfg)
    if not a.gedcom:
        if interactive or sys.stdin.isatty():
            a.gedcom = pick_input()
        if not a.gedcom:
            print("Не указан файл GEDCOM. Пример: python tools/build.py --gedcom project/family.ged")
            return 2
    if interactive:
        a.open, a.clean = True, True
        if not a.config and os.path.isfile(os.path.join(ROOT, "project", "config.ini")):
            a.config = os.path.join(ROOT, "project", "config.ini")
    a.gedcom = a.gedcom.strip().strip('"')
    globals()["STEPS"] = 2 if a.check else 14
    print("Сборка сайта родословной (gensite %s)" % __version__, flush=True)
    step("Чтение настроек и файла GEDCOM")
    note("файл: %s" % a.gedcom)
    try:
        cfg = load_config(a.config)
        note("настройки: %s" % (a.config or "по умолчанию, config.ini не найден"))
        note("потоков для тяжёлых этапов (миниатюры, видео, PDF, документы): %d" % media.set_workers(cfg.get("workers")))
        loaded = textio.read_text(a.gedcom)
    except (OSError, configparser.Error, ValueError) as e:
        print("Ошибка: %s" % e)
        return 2
    step("Разбор записей и построение модели родословной")
    records, perr = gedcom.parse(loaded.text)
    note("записей в файле: %d" % len(records))
    m = model.build(records)
    problems = perr + m.problems
    if loaded.note:
        problems.insert(0, loaded.note)
    print(import_summary(m, loaded, problems, a.gedcom))
    if not m.persons:
        print("\nОшибка: в файле нет людей (записей INDI). Проверьте, что это экспорт GEDCOM, а не другой файл.")
        return 2
    if a.check:
        step_end()
        return 1 if problems else 0
    step("Подготовка папки результата и ресурсов оформления (шрифты, значки, PDF.js)")
    out = a.out
    note("папка: %s%s" % (os.path.abspath(out), " (очистка прежней сборки)" if a.clean and os.path.exists(out) and os.listdir(out) else ""))
    if os.path.exists(out) and os.listdir(out):
        if not os.path.exists(os.path.join(out, MARK)):
            print("Ошибка: папка %r не пуста и не создана этой программой. Укажите другую папку." % out)
            return 2
        if a.clean:
            for n in os.listdir(out):
                if n in ("media", "local"):    # ваши файлы никогда не удаляются
                    continue
                p = os.path.join(out, n)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    os.makedirs(out, exist_ok=True)
    write(out, MARK, "gensite %s\n" % __version__)
    install_assets(out)
    render.reset_nav()
    project_dir = a.project or (os.path.dirname(os.path.abspath(a.config)) if a.config else (os.path.join(ROOT, "project") if os.path.isdir(os.path.join(ROOT, "project")) else None))
    media_dirs = [os.path.join(ROOT, "media"), os.path.join(out, "media")]
    if project_dir:
        media_dirs.append(os.path.join(project_dir, "media"))
    cfg_media = os.path.expandvars(os.path.expanduser((cfg.get("media_dir") or "").strip().strip('"')))
    if cfg_media and not os.path.isabs(cfg_media):          # относительный путь считается от папки config.ini (project)
        cfg_media = os.path.normpath(os.path.join(project_dir or ROOT, cfg_media))
    media_dir = a.media if a.media and _has_media(a.media) else None
    if not media_dir and cfg_media:
        if _has_media(cfg_media):
            media_dir = cfg_media
        else:
            print("Предупреждение: папка media_dir из config.ini не найдена или пуста: %s (ищу в обычных местах)" % cfg_media)
    if not media_dir:
        media_dir = next((d for d in media_dirs if _has_media(d)), None)
    if not media_dir:
        media_dir = ask_media_dir(([a.media] if a.media else []) + ([cfg_media] if cfg_media else []) + media_dirs)
    items, rev, names, dq, dlinks = [], {}, [], [], []
    globals()["STEPS"] = 14 if media_dir else 8
    priv = None
    if str(cfg["privacy"]).strip().lower() in ("yes", "y", "1", "true", "да"):
        step("Приватность: скрытие данных о живых людях")
        try:
            yrs = max(1, int(float(cfg["privacy_years"])))
        except (TypeError, ValueError):
            yrs = 100
            problems.append("config.ini: privacy_years должно быть числом, взято 100")
        lv = privacy.living(m, yrs, str(cfg["privacy_unknown"]).strip().lower() in ("yes", "y", "1", "true", "да"),
                            privacy.read_overrides(os.path.join(project_dir, "privacy.csv") if project_dir else ""))
        pre_idents = faces.idents(m)
        priv = privacy.apply(m, lv, "hidden" if str(cfg["privacy_names"]).strip().lower() == "hidden" else "initials")
        priv["idents"], priv["dropped"], priv["labels"] = pre_idents, [], 0
        note("скрыты данные людей: %d (живыми считаются без даты смерти и моложе %d лет)" % (len(lv), yrs))
    step("Медиафайлы: поиск и копирование")
    if not media_dir:
        note("папка media не найдена или пуста, раздел «Медиа» не создаётся")
    if media_dir:
        note("сканирую папку %s" % media_dir)
        items = media.scan(media_dir, problems)
        note("найдено файлов: %d" % len(items))
        items, skipped = media.drop_cutouts(m, items)
        if skipped:
            note("пропущено фото cutout (не основные фото людей): %d" % skipped)
        if priv:
            before = {it["path"] for it in items}
            items, nd, priv["labels"] = privacy.filter_media(items, priv, priv["idents"], faces, media, "keep" if str(cfg["privacy_media"]).strip().lower() == "keep" else "hide")
            priv["dropped"] = sorted(before - {it["path"] for it in items})
            note("приватность: файлов убрано с сайта %d, меток лиц живых убрано %d" % (nd, priv["labels"]))
        same = os.path.abspath(media_dir) == os.path.abspath(os.path.join(out, "media"))
        link_mode = cfg["media_mode"] == "link" and not same
        if link_mode:
            try:
                render.MEDIA_BASE = os.path.relpath(media_dir, out).replace(os.sep, "/") + "/"
            except ValueError:                 # другой диск: относительный путь невозможен
                link_mode = False
        if not link_mode:
            render.MEDIA_BASE = "media/"
            copied = 0 if same else media.sync(items, media_dir, os.path.join(out, "media"))
            if priv and not same:                  # файлы с живыми людьми, оставшиеся от прежних сборок
                for rel in priv["dropped"]:
                    try:
                        os.remove(os.path.join(out, "media", *rel.split("/")))
                    except OSError:
                        pass
            print("Медиа: %d файлов из %s%s" % (len(items), media_dir, "" if same else " (скопировано новых: %d)" % copied))
        else:
            print("Медиа: %d файлов из %s (без копирования, сайт ссылается на эту папку)" % (len(items), media_dir))
        step("Картинки в форматах TIFF, BMP, HEIC и др.: преобразование в JPEG")
        render.PLAY, pi = media.make_images(items, media_dir, out, problems)
        note("преобразовано: %d" % pi)
        step("Миниатюры фото для сеток (Pillow)")
        if str(cfg.get("thumbs", "yes")).strip().lower() in ("no", "0", "false", "нет"):
            render.THUMBS, tn = {}, 0
            note("миниатюры отключены (thumbs = no): сетки показывают оригиналы")
        else:
            try:
                media.THUMB_PX = max(120, min(2000, int(cfg.get("thumb_px", 480))))
                media.THUMB_MIN = max(0, int(float(cfg.get("thumb_min_kb", 160)) * 1024))
            except (TypeError, ValueError):
                problems.append("config.ini: thumb_px и thumb_min_kb должны быть числами, взяты 480 и 160")
            render.THUMBS, tn = media.make_thumbs(items, media_dir, out, problems)
            note("миниатюр: %d (новых %d)" % (len(render.THUMBS), tn))
        step("Видео и аудио: подготовка для плеера (ffmpeg)")
        pn = media.make_playable(items, media_dir, out, problems)
        note("подготовлено новых копий: %d" % pn)
        step("PDF: данные для окна просмотра")
        media.make_pdf_data(items, media_dir, out)
        step("Миниатюры документов (Word, RTF, текст)")
        render.SNIPS = snippets(items, media_dir) if media_dir else {}
        note("миниатюр: %d" % len(render.SNIPS))
        step("Привязка файлов к людям, метки лиц (XMP)")
        rev, mproblems = media.link(m, items)
        note("файлов, привязанных к людям: %d" % len(rev))
        problems += mproblems
        render.SHOW_UNCONFIRMED = cfg["faces_unconfirmed"] != "hide"
        fmap = faces.folder_map(m, items)
        names = faces.apply(m, items, rev, faces.read_aliases(os.path.join(project_dir, "name_aliases.csv") if project_dir else ""), render.SHOW_UNCONFIRMED, fmap)
        dm, dx = faces.doc_mentions(m, items, DOC_PAIRS, rev)
        if dm or dx:
            note("документов с упоминанием людей: предположений %d, точных (фамилия и все инициалы, тёзок нет) %d" % (dm, dx))
        fg = faces.folder_guess(m, items, rev, fmap)
        if fg:
            note("файлов, привязанных к людям по имени папки (только в карточке файла): %d" % fg)
        nm = faces.name_guess(m, items, rev, faces.name_map(m, items))
        if nm:
            note("привязок файлов к людям по названию файла и ID в названии: %d" % nm)
        dlinks = faces.read_doc_links(os.path.join(project_dir, "doc_links.csv") if project_dir else "")
        if dlinks:
            lok, lout, lmiss = faces.apply_doc_links(m, items, rev, dlinks)
            note("решений из doc_links.csv: подтверждено %d, отклонено %d" % (lok, lout))
            problems += ["doc_links.csv: не найден файл или человек: %s" % x for x in lmiss[:50]]
        dq = faces.doc_queue(m, items)
        if names:
            print("Лица (XMP): имён %d, сопоставлено с родословной %d, ждут подтверждения %d" % (
                len(names), sum(1 for n in names if n["status"] == "подтверждено" or n["pid"]), len(faces.queue_rows(m, names))))
        if any(i["type"] in render.VISUAL for i in items):
            render.enable_media_nav()
    step("Карта: координаты мест (GEDCOM, KML, KMZ, GPX, поиск по названию)")
    project = a.project or (os.path.dirname(os.path.abspath(a.config)) if a.config else (os.path.join(ROOT, "project") if os.path.isdir(os.path.join(ROOT, "project")) else None))
    # карта: координаты из GEDCOM, затем KML/KMZ (в project и рядом с программой) и places_map.csv
    kml_files = list(a.kml)
    for d in dict.fromkeys(x for x in (project, ROOT) if x):
        if os.path.isdir(d):
            kml_files += [os.path.join(d, fn) for fn in sorted(os.listdir(d)) if fn.lower().endswith((".kml", ".kmz", ".gpx"))]
    GEO_EXT = (".kml", ".kmz", ".gpx")
    out_abs = os.path.abspath(out)
    if project and os.path.isdir(project):               # подпапки project (кроме результата и данных карты) читаются так же, как сама папка
        for dp, dn, fs in os.walk(project):
            dn[:] = sorted(d for d in dn if not d.startswith(".") and os.path.abspath(os.path.join(dp, d)) not in (out_abs, os.path.abspath(media_dir or "")) and d.casefold() not in ("mapdata", "site", "__pycache__"))
            if os.path.abspath(dp) != os.path.abspath(project):
                kml_files += [os.path.join(dp, fn) for fn in sorted(fs) if fn.lower().endswith(GEO_EXT)]
    kml_abs = list(dict.fromkeys(os.path.abspath(x) for x in kml_files))
    # файлы KML/KMZ/GPX из папки media (экспорт Webtrees кладёт их туда): привязываются по номеру в имени, на сопоставление мест не влияют
    media_geo = [os.path.abspath(os.path.join(media_dir, *it["path"].split("/"))) for it in items if it["ext"] in ("kml", "kmz", "gpx")] if media_dir else []
    bind_files = list(dict.fromkeys(kml_abs + media_geo))
    fgeo, fam_used, ferr, finfo = geo.bind_families(m, bind_files, geo.read_family_map(os.path.join(project, "families_map.csv") if project else ""))
    problems += ferr
    for line in finfo:
        note("файл семьи: " + line)
    geofiles = []                           # все загруженные файлы с точками: страница «Места» показывает их как папки
    for kf in bind_files:
        gp, gerr = geo.parse_geo(kf)
        problems += [e for e in gerr if e not in problems]
        if gp:
            geofiles.append({"n": os.path.basename(kf), "t": geo.geo_title(kf), "p": [[x["name"], x["lat"], x["lon"], x["folder"], x["desc"]] + ([x["line"]] if x.get("line") else []) for x in gp]})
    points = []
    for kf in kml_abs:
        if kf in fam_used:                  # файл семьи показывается на страницах её членов и не участвует в сопоставлении мест
            continue
        pts, kerr = geo.parse_geo(kf)
        points += pts
        problems += kerr
    overrides = geo.read_overrides(os.path.join(project, "places_map.csv") if project else "")
    matched, ambiguous, left = geo.assign(m, points, overrides)
    problems += ["место «%s»: в KML несколько меток с таким названием (%d), задайте соответствие в places_map.csv" % x for x in ambiguous]
    # ручные координаты (places_coords.csv) главнее всех; затем автопоиск по названию для мест, у которых координат всё ещё нет
    nman = geocode.apply_manual(m, geocode.read_manual(os.path.join(project, "places_coords.csv") if project else ""))
    if nman:
        note("координаты из places_coords.csv: %d" % nman)
    if any(pl.lat is None or pl.lon is None for pl in m.places.values()):
        gon = str(cfg.get("geocode", "yes")).strip().lower() not in ("no", "0", "false", "нет")
        try:
            glim = float(os.environ.get("GENSITE_GEO_LIMIT") or cfg.get("geocode_limit", 900))
        except (TypeError, ValueError):
            glim = geocode.TOTAL_LIMIT
        gst = geocode.run(m, os.path.join(project or ROOT, "geocache.json"), gon, glim, log=lambda s: print("Координаты мест: " + s))
        if not gon:
            note("автопоиск координат отключён (geocode = no)")
        else:
            note("автопоиск координат: найдено %d (из кэша %d, приблизительно %d), не найдено %d%s" % (
                gst["found"], gst["cached"], gst["approx"], gst["missing"],
                "; интернета нет или сервер недоступен, поиск повторится при следующей сборке" if gst["offline"] else ""))
    has_map = any(pl.lat is not None and pl.lon is not None for pl in m.places.values())
    has_map = has_map or bool(fgeo) or bool(geofiles) or any(i["ext"] in ("kml", "kmz", "gpx") or i.get("gps") for i in (items or []))   # KML, KMZ, GPX и фото с GPS открываются на карте внутри сайта
    render.KML_MAP = has_map
    if points or has_map:
        print("Карта: мест с координатами %d из %d (из KML сопоставлено %d, точек в KML %d)" % (
            sum(1 for pl in m.places.values() if pl.lat is not None), len(m.places), matched, len(points)))
    if not (points or has_map):
        note("координат и KML нет, страница карты не создаётся")
    try:
        km = float(cfg.get("map_detail_km", 40))
    except (TypeError, ValueError):
        km = 40.0
    focus = [(pl.lat, pl.lon) for pl in m.places.values() if pl.lat is not None and pl.lon is not None] + [(pt["lat"], pt["lon"]) for pt in points] \
        + [(r[1], r[2]) for f in fgeo.values() for r in f["p"]] + [(r[1], r[2]) for f in geofiles for r in f["p"]]
    try:
        fkm = float(cfg.get("map_fetch_km", 25))
    except (TypeError, ValueError):
        fkm = 25.0
    fetch = bool(project) and str(cfg.get("map_download", "yes")).strip().lower() not in ("no", "0", "false", "нет")
    yes = lambda k, d: str(cfg.get(k, d)).strip().lower() not in ("no", "0", "false", "нет")   # noqa: E731
    try:
        mx = float(cfg.get("map_max_mb", 100))
    except (TypeError, ValueError):
        mx = 100.0
    use_off = yes("map_offline", "yes")      # map_offline = no: офлайн-карты отключены полностью (без загрузки, сборки пакета, данных и кнопки)
    if not use_off:
        note("офлайн-карта отключена (map_offline = no)")
        offline = {"pack": None, "rings": [], "placeholder": False, "source": "", "zmax": 7, "disabled": True}
    else:
        offline = geo.load_offline([project, ROOT], focus, km, fetch=fetch, fetch_km=fkm, russia=yes("map_russia", "yes"), crimea=yes("map_crimea", "yes"), max_mb=mx)
    mapd = geo.map_data(m, cfg, offline)
    render.MAP_CFG = {k: v for k, v in mapd.items() if k != "places"}
    ctx = plugins.Context(cfg, m, out, project, media_dir)
    mods, merr = plugins.discover(os.path.join(TOOLS, "gensite", "modules"))
    for e in merr:
        ctx.problem(e)
    plugins.run(mods, "setup", ctx)
    render.init_icons(os.path.join(out, "assets", "icons"))
    write(out, "assets/fonts.css", fonts_css(os.path.join(out, "assets", "fonts")))
    write(out, "data/config.js", "window.SITECFG=%s;\n" % json.dumps({"keys": cfg["keys"]}))
    start = pick_start(m, cfg)
    render.set_sources_nav(m, items)
    npages = 5 + len(m.persons) + len(m.families) + len(m.places) + len(m.sources) + (1 if items else 0) + (1 if names else 0)
    step("Страницы сайта (всего около %d)" % npages)
    done_pages = [0]

    def page(rel, fn, *args):
        """Одна страница с ошибкой не должна ломать всю сборку."""
        try:
            write(out, rel, fn(m, cfg, *args))
        except Exception as e:  # noqa: BLE001
            problems.append("страница %s не создана: %s: %s" % (rel, type(e).__name__, e))
        done_pages[0] += 1
        if done_pages[0] <= 6 or done_pages[0] == npages or done_pages[0] % max(1, npages // 10) == 0:
            note("создано страниц: %d (последняя: %s)" % (done_pages[0], rel))

    _no = ("no", "0", "false", "нет")
    render.TL = {"on": str(cfg["timeline"]).strip().lower() not in _no, "scope": str(cfg["timeline_scope"]).strip().lower(),
                 "hist": (timeline.DEFAULT_HISTORY if str(cfg["timeline_history"]).strip().lower() not in _no else []) + timeline.read_history(os.path.join(project, "history.csv") if project else "")}
    render.HAS_DOCLINKS = bool(dq or dlinks)
    page("index.html", render.page_index, start, items, rev)
    page("people.html", render.page_people)
    page("places.html", render.page_places, has_map, bool(geofiles))
    if has_map:
        page("places-list.html", render.page_places_list)
    page("sources.html", render.page_sources, items, rev)
    write(out, "data/gedcom.js", "window.GS_GED=%s;\n" % json.dumps({
        "f": os.path.splitext(os.path.basename(a.gedcom))[0], "t": privacy.sanitize_gedcom(loaded.text, priv) if priv else loaded.text, "m": sorted(m.media_missing),
        "p": [[p.xref, p.name, p.years()] for p in sorted(m.persons.values(), key=lambda p: p.sort_key())]}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    write(out, "data/tree.js", "window.GS_TREE=%s;\n" % json.dumps(render.tree_data(m, start, int(cfg["generations"])), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    page("tree.html", render.page_tree, start)
    if any(i["type"] in render.VISUAL for i in items):
        page("media.html", render.page_media, items, rev, len(names))
    if names:
        page("names.html", render.page_names, names, rev, faces.raw_aliases(os.path.join(project_dir, "name_aliases.csv") if project_dir else ""))
    if dq or dlinks:
        page("doclinks.html", render.page_doclinks, dq, rev, dlinks)
        write_csv(out, "data/doc_queue.csv", ["Файл", "Коллекция", "ID", "Человек", "Годы", "Совпадение"],
                  [[d["item"]["path"], d["item"].get("collection") or "", p.id, p.name, p.years(), "имя и фамилия" if k == "doc" else "только инициалы"] for d in dq for p, k in d["cands"]])
    for p in m.persons.values():
        page("people/%s.html" % p.id, render.page_person, p)
        if getattr(p, "media_items", None) or getattr(p, "media_guess", None) or getattr(p, "doc_guess", None) or getattr(p, "media_amb", None):
            page("people/%s_media.html" % p.id, render.page_person_media, p)
    for f in m.families.values():
        page("families/%s.html" % f.id, render.page_family, f)
    for p in m.places.values():
        page("places/%s.html" % p.id, render.page_place, p)
    for s in m.sources.values():
        page("sources/%s.html" % s.id, render.page_source, s)
    step("Данные: таблицы CSV, model.json, поиск, карта, предпросмотры")
    note("таблицы CSV, model.json и данные поиска")
    export_data(m, out, items, rev)
    if has_map:
        note("данные карты")
        if fgeo:
            write(out, "data/fgeo.js", "window.GS_FGEO=%s;\n" % json.dumps(fgeo, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
        if geofiles:
            write(out, "data/geofiles.js", "window.GS_GEOFILES=%s;\n" % json.dumps(geofiles, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
        _js = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        write(out, "data/mapcfg.js", "window.GS_MAPCFG=%s;\n" % _js(render.MAP_CFG))   # общая настройка всех карт: слои, ключи, light/dark
        write(out, "data/map.js", "window.GS_MAP=%s;\n" % _js({"places": mapd["places"]}))
        if use_off:
            write(out, "data/offline.js", "window.GS_OFFLINE=%s;\n" % (
                json.dumps(dict(offline["pack"], placeholder=offline["placeholder"], attr=cfg.get("map_offline_attr", "")), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
        elif os.path.isfile(os.path.join(out, "data", "offline.js")):
            os.remove(os.path.join(out, "data", "offline.js"))
    if m.places:
        write_csv(out, "data/places_unmatched.csv", ["Что", "Название", "Широта", "Долгота", "Упоминаний или папка"], geo.unmatched_rows(m, left))
    if items and media_dir:
        note("тексты для предпросмотра файлов")
        write(out, "data/previews.js", "window.GS_PREVIEW=%s;\n" % json.dumps(build_previews(items, media_dir, mentions.Mentions(m, rev).annotate), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    if items:
        write(out, "data/media_index.json", json.dumps({"schema": 1, "items": [{k: i[k] for k in ("path", "collection", "type", "size", "mtime")} for i in items]}, ensure_ascii=False))
    if mods:
        note("подключённых модулей: %d" % len(mods))
    plugins.run(mods, "build", ctx)
    problems += ctx.problems
    if names:
        write_csv(out, "data/name_queue.csv", ["Имя в метке", "Фото", "Статус", "ID кандидатов", "Кандидаты", "Коллекции", "Пример файла"], faces.queue_rows(m, names))
        write_csv(out, "data/media_faces.csv", ["Путь", "X", "Y", "Ширина", "Высота", "Имя", "ID", "Статус", "Источник метки"],
                  [[it["path"], f["x"], f["y"], f["w"], f["h"], f["name"], f.get("pid") or "", f.get("status", ""), f["src"]] for it in items for f in it["faces"]])
    finfo = {"photos": sum(1 for i in items if i["faces"]), "names": len(names), "matched": sum(1 for n in names if n["pid"]),
             "queue": len(faces.queue_rows(m, names))} if names else None
    step("Служебные файлы: admin.html, README, контрольные суммы")
    issues = checks.run(m)
    write_csv(out, "data/checks.csv", ["Уровень", "Вид", "Описание", "ID", "Люди"],
              [[{"err": "ошибка", "warn": "подозрение", "info": "сведения"}[i["lv"]], dict(checks.CATS)[i["c"]], i["t"], "; ".join(p.id for p in i["ps"]), "; ".join(p.name for p in i["ps"])] for i in issues])
    write(out, "admin.html", render.page_admin(m, cfg, {"file": os.path.basename(a.gedcom), "encoding": loaded.encoding, "note": loaded.note, "problems": problems, "faces": finfo, "checks": issues, "privacy": ({"people": len(priv["ids"]), "files": len(priv["dropped"]), "labels": priv["labels"], "names": str(cfg["privacy_names"]).strip().lower()} if priv else None), "site": deploy.scan(out), "docq": {"docs": len(dq), "pairs": sum(len(d["cands"]) for d in dq), "links": len(dlinks)} if (dq or dlinks) else None}))
    write(out, "README.txt", readme(cfg, m))
    manifest(out)
    index = os.path.abspath(os.path.join(out, "index.html"))
    step_end()
    print("\nГОТОВО за %.1f с. Сайт: %s" % (time.time() - _ST["t0"], index))
    print("Замечаний к данным: %d (подробно в admin.html)" % len(problems) if problems else "Замечаний к данным нет")
    if a.deploy:
        step_end()
        code = deploy.run(out, cfg["deploy"] if a.deploy == "config" else a.deploy, cfg)
        if code:
            return code
    if a.open:
        try:
            import webbrowser
            webbrowser.open("file:///" + index.replace(os.sep, "/"))
        except Exception:
            pass
    return 1 if problems else 0


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        code = 2
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("\nСборка прервана ошибкой выше. Пришлите этот текст целиком, и я исправлю.")
        code = 2
    if len(sys.argv) == 1:                     # двойной щелчок: не закрывать окно сразу
        try:
            input("\nНажмите Enter, чтобы закрыть окно...")
        except EOFError:
            pass
    sys.exit(code)
