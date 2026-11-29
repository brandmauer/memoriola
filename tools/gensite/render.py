"""Генерация HTML-страниц. Каждая страница читается без JavaScript."""
import html
import json
import os
import random
import re
import urllib.parse
from . import faces, geo, media
from .model import father, mother, _all_cites
from .richtext import render as rich

E = html.escape

NAV = [("main", "index.html", "house", "Главная"), ("tree", "tree.html", "tree", "Древо"),
       ("people", "people.html", "users", "Люди"), ("places", "places.html", "pin", "Места"),
       ("sources", "sources.html", "books", "Источники")]

NAV_DEFAULT = list(NAV)


def reset_nav():
    NAV[:] = NAV_DEFAULT


SHOW_UNCONFIRMED = True        # показывать ли ссылки по неподтверждённым совпадениям имён из XMP
SNIPS = {}                     # путь файла -> первые строки текстового документа (заполняет build.py)
MAP_CFG = {}                    # слои, ключи, категории карты: встраиваются в страницу человека (data/map.js ей не нужен)
KML_MAP = False                # есть ли страница с картой: тогда у KML/KMZ появляется ссылка «Открыть на карте»
THUMBS = {}                # путь файла -> миниатюра для сеток (thumbs/...), заполняет build
PLAY = {}                   # путь файла -> копия для браузера (TIFF и BMP в JPEG), заполняет build.py
MEDIA_BASE = "media/"          # откуда страницы берут файлы (build.py может заменить на относительный путь к исходной папке)


def enable_media_nav():
    if not any(i[0] == "media" for i in NAV):
        NAV.insert(3, ("media", "media.html", "images", "Медиа"))


_ICONS = {
    "house": '<path d="M3 11l9-8 9 8M5 10v10h14V10M10 20v-6h4v6"/>',
    "tree": '<circle cx="12" cy="5" r="2"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/><path d="M12 7v4M12 11H6v5M12 11h6v5"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3 19c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.5"/><path d="M17 14c2.5 0 4 2 4 5"/>',
    "pin": '<path d="M12 21s-7-6-7-11a7 7 0 0114 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
    "books": '<rect x="4" y="4" width="4" height="16" rx="1"/><rect x="9" y="4" width="4" height="16" rx="1"/><path d="M15 6l4-1 2 14-4 1z"/>',
    "birth": '<path d="M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>',
    "heart": '<path d="M12 20s-8-5-8-11a4.5 4.5 0 018-2.5A4.5 4.5 0 0120 9c0 6-8 11-8 11z"/>',
    "cross": '<path d="M12 3v18M6 9h12"/>',
    "church": '<path d="M12 2v4M10 4h4M7 21V11l5-4 5 4v10M4 21h16M10 21v-5h4v5"/>',
    "doc": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    "images": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="M4 18l5-5 4 4 3-3 4 4"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "eyeoff": '<path d="M3 3l18 18M10.6 6.2A9.6 9.6 0 0112 6c6 0 10 6 10 6a17 17 0 01-3.2 3.7M6.5 6.9C3.8 8.7 2 12 2 12s4 7 10 7a9.5 9.5 0 004.5-1.2"/>',
    "sliders": '<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
}
# Имена значков Phosphor (MIT). Если файлы скачаны (get_assets.py), используются они, иначе встроенные
PHOSPHOR = {"house": "house", "tree": "tree-structure", "users": "users-three", "pin": "map-pin", "books": "books",
            "birth": "baby", "heart": "heart", "cross": "cross", "church": "church", "doc": "file-text",
            "search": "magnifying-glass", "images": "images", "eye": "eye", "eyeoff": "eye-slash", "sliders": "sliders-horizontal", "shield": "shield-check"}
SPRITE = ""


def init_icons(folder=None):
    """Собирает встроенный SVG-спрайт. Возвращает число значков Phosphor, найденных в папке."""
    global SPRITE
    syms, found = [], 0
    for name, body in _ICONS.items():
        sym = None
        path = os.path.join(folder, PHOSPHOR[name] + ".svg") if folder else ""
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                m = re.search(r'<svg[^>]*viewBox="([^"]+)"[^>]*>(.*)</svg>', f.read(), re.S)
            if m:
                inner = re.sub(r'<rect[^>]*fill="none"[^>]*/>', "", m.group(2))
                sym = '<symbol id="i-%s" viewBox="%s"><g fill="currentColor">%s</g></symbol>' % (name, m.group(1), inner)
                found += 1
        if sym is None:
            sym = ('<symbol id="i-%s" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.6" '
                   'stroke-linecap="round" stroke-linejoin="round">%s</g></symbol>') % (name, body)
        syms.append(sym)
    SPRITE = '<svg width="0" height="0" style="position:absolute" aria-hidden="true">%s</svg>' % "".join(syms)
    return found


init_icons()
EVENT_ICON = {"BIRT": "birth", "CHR": "church", "BAPM": "church", "MARR": "heart", "DEAT": "cross",
              "BURI": "cross", "RESI": "house", "CENS": "doc"}


def ic(n):
    return '<svg class="ic" viewBox="0 0 24 24"><use href="#i-%s"/></svg>' % n


def murl(r, path):
    if path in PLAY:
        return E(r + urllib.parse.quote(PLAY[path]))
    return E(r + MEDIA_BASE + urllib.parse.quote(path))


def turl(r, it):
    """Адрес миниатюры для сеток и аватаров; нет миниатюры: сам файл."""
    return E(r + urllib.parse.quote(THUMBS[it["path"]])) if it["path"] in THUMBS else murl(r, it["path"])


def murl_play(r, it):
    """Адрес для плеера: копия из play/ (AVI, AAC через ffmpeg), иначе сам файл."""
    return E(r + urllib.parse.quote(it["play"])) if it.get("play") else murl(r, it["path"])


def _size(n):
    return "%.1f МБ" % (n / 1048576) if n >= 1048576 else "%d КБ" % max(1, n // 1024)


def _mattrs(r, it, rev, group):
    ppl = [[p.name, "people/%s.html" % p.id] for p in (rev or {}).get(it["path"], [])]
    faces = [[f["name"], round(f["x"], 4), round(f["y"], 4), round(f["w"], 4), round(f["h"], 4),
              "people/%s.html" % f["pid"] if f.get("pid") and (f.get("status") == "подтверждено" or SHOW_UNCONFIRMED) else "", f.get("status", "")]
             for f in it.get("faces", []) if f.get("x") is not None]
    return ' data-m="1" data-g="%s" data-n="%s" data-t="%s" data-s="%s" data-people="%s" data-faces="%s" data-gps="%s" data-ext="%s" data-p="%s"%s' % (
        E(group), E(it["name"]), it["type"], _size(it["size"]), E(json.dumps(ppl, ensure_ascii=False)), E(json.dumps(faces, ensure_ascii=False)),
        E(",".join(str(x) for x in it["gps"]) if it.get("gps") else ""), E(it["ext"]), E(it["path"]),
        (' data-map=\"1\"' if KML_MAP and it["ext"] in ("kml", "kmz", "gpx") else "") + (' data-pdf="%s"' % E(it["pdfd"]) if it.get("pdfd") else ""))


def _name_link(r, it, rev, group, main=False, label=None):
    """Имя файла как ссылка: открывает карточку файла (то же окно просмотра, что и по миниатюре). main: единственная ссылка на файл в блоке (видео, аудио)."""
    a = _mattrs(r, it, rev, group)
    if not main:
        a += ' data-nm="1"'
    return '<a class="nl" href="%s"%s>%s</a>' % (murl_play(r, it), a, E(label or it["name"]))


def _file_row(r, it, rev=None, group=""):
    u = murl(r, it["path"])
    pu = murl_play(r, it)
    if it["type"] == "audio":
        return '<div class="fr"><div class="gr"><div>%s</div><audio controls preload="none" src="%s" style="width:100%%"></audio></div></div>' % (_name_link(r, it, rev, group, True), pu)
    if it["type"] == "video":
        return '<div class="fr"><div class="gr"><div>%s</div><video class="vd" controls preload="metadata" src="%s"></video></div></div>' % (_name_link(r, it, rev, group, True), pu)
    note = " · формат не показывается браузером" if it["type"] == "photo" and not it["viewable"] else ""
    return '<div class="fr">%s<a class="gr" href="%s"%s>%s</a><span class="mu sm">%s%s</span></div>' % (ic("doc"), u, _mattrs(r, it, rev, group), E(it["name"]), _size(it["size"]), note)


def _av_card(r, it, rev=None, group=""):
    """Видео: плеер 16:9. Аудио: панель управления той же высоты стиля (рисуется скриптом, без скрипта родной плеер). Подпись у обоих: название и размер."""
    u = murl_play(r, it)
    if it["type"] == "audio":
        return '<div class="vc au"><audio controls preload="metadata" src="%s"></audio><div class="cap">%s <span class="mu sm">· %s</span></div></div>' % (
            u, _name_link(r, it, rev, group, True), _size(it["size"]))
    return '<div class="vc"><video class="vd" controls preload="metadata" src="%s"></video><div class="cap">%s <span class="mu sm">· %s</span></div></div>' % (
        u, _name_link(r, it, rev, group, True), _size(it["size"]))


def _doc_card(r, it, rev=None, group=""):
    note = "<br>формат не показывается браузером" if it["type"] == "photo" else ""
    sn = SNIPS.get(it["path"])
    thumb = ('<span class="sn">%s</span><span class="tb">%s</span>' % (E(sn), E(it["ext"][:5].upper())) if sn
             else '<span class="de">%s</span>' % E(it["ext"][:5].upper() or "ФАЙЛ"))
    return '<div class="dc"><a class="th dk%s" href="%s" title="%s"%s>%s</a><div class="cap">%s<span class="mu sm"><br>%s%s</span></div></div>' % (
        " tx" if sn else "", murl(r, it["path"]), E(it["name"]), _mattrs(r, it, rev, group), thumb, _name_link(r, it, rev, group), _size(it["size"]), note)


def _media_block(r, items, rev=None, group="g", pp=()):
    photos = [i for i in items if i["type"] == "photo" and i["viewable"]]
    rest = [i for i in items if i not in photos]
    out = ""
    if photos:
        out += '<div class="mg">%s</div>' % "".join(
            '<div%s><a class="th" href="%s" title="%s"%s><img loading="lazy" alt="" src="%s"></a><div class="cap">%s</div></div>' % (
                ' data-pp="1"' if i["path"] in pp else "", murl(r, i["path"]), E(i["name"]), _mattrs(r, i, rev, group), turl(r, i), _name_link(r, i, rev, group, False, i["name"].rsplit(".", 1)[0])) for i in photos)
    av = [i for i in rest if i["type"] in ("audio", "video")]
    docs = [i for i in rest if i not in av]
    for kind, cls in (("video", "avg vg"), ("audio", "avg vg")):
        lst = [i for i in av if i["type"] == kind]
        if lst:
            out += '<div class="%s">%s</div>' % (cls, "".join(_av_card(r, i, rev, group) for i in lst))
    if docs:
        out += '<div class="mg">%s</div>' % "".join(_doc_card(r, i, rev, group) for i in docs)
    return out


def avatar(r, p, cls="s40"):
    """Фото персоны, если оно есть в media, иначе силуэт."""
    it = getattr(p, "portrait", None)
    if it:
        return '<img class="sil pf %s" loading="lazy" src="%s" alt="">' % (cls, turl(r, it))
    c = getattr(p, "crop", None)          # лицо с фото, размеченного в XMP
    if c:
        return '<div class="sil pf fc %s" style="background-image:url(%s);background-size:%s%% auto;background-position:%s%% %s%%"></div>' % (cls, murl(r, c[0]), c[1], c[2], c[3])
    return sil(r, p.sex, cls)


def sil(r, sex, cls="s40"):
    return '<img class="sil %s" src="%sassets/silhouette_%s.svg" alt="">' % (cls, r, {"m": "male", "f": "female"}.get(sex, "man"))


BOOT = ("<script>(function(){try{var s={},w={},u={};try{s=JSON.parse(localStorage.getItem('gensite.view')||'{}')||{}}catch(e){}"
        "try{if((window.name||'').indexOf('gensite:')===0)w=JSON.parse(window.name.slice(8))||{}}catch(e){}"
        "try{var m=/[?&]gv=([^&#]*)/.exec(location.search);if(m){var p=decodeURIComponent(m[1]).split(',');u={theme:p[0]||undefined,font:p[1]||undefined,t:+p[2]||0}}}catch(e){}"
        "if((w.t||0)>(s.t||0))s=w;if((u.t||0)>(s.t||0))s=u;var b=document.body,h=document.documentElement;if(s.theme){b.setAttribute('data-theme',s.theme);h.setAttribute('data-theme',s.theme)}"
        "if(s.font)b.setAttribute('data-font',s.font)}catch(e){}})();</script>")


def page(cfg, title, body, depth=0, active="", extra=""):
    r = "../" * depth
    nav = "".join('<a href="%s%s" class="%s">%s<span>%s</span></a>' % (r, h, "on" if k == active else "", ic(i), t) for k, h, i, t in NAV)
    # «Поиск» это пункт меню. Без JavaScript он ведёт на список людей, с JavaScript открывает окно поиска
    nav += '<a href="%speople.html" class="sr" id="qb">%s<span>Поиск</span></a>' % (r, ic("search"))
    return ('<!doctype html>\n<html lang="ru" data-theme="%s"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            '<title>%s · %s</title><link rel="stylesheet" href="%sassets/fonts.css"><link rel="stylesheet" href="%sassets/site.css"></head>'
            '<body data-theme="%s" data-font="%s">%s%s<header class="hd"><a class="lg" href="%sindex.html">%s</a>%s</header>'
            '<main class="wrap">%s</main>'
            '<script src="%sdata/search.js"></script><script src="%sassets/site.js"></script>%s</body></html>\n') % (
        cfg["theme"], E(title), E(cfg["title"]), r, r, cfg["theme"], cfg["font"], BOOT, SPRITE, r, E(cfg.get("brand") or "MEMORIOLA"), nav, body, r, r, extra)


def plink(r, p, with_years=False):
    s = '<a href="%speople/%s.html">%s</a>' % (r, p.id, E(p.name))
    return s + (' <span class="mu">%s</span>' % p.years() if with_years else "")


def place_link(r, pl):
    return '<a href="%splaces/%s.html">%s</a>' % (r, pl.id, E(pl.name)) if pl else ""


def _text(s):
    return E(s).replace("\n", "<br>")


def row_person(r, p):
    b = p.birth
    return ('<a class="ls" href="%speople/%s.html">%s<div class="gr"><div class="nm">%s</div><div class="mu sm">%s</div></div>'
            '<div class="mu sm pl">%s</div></a>') % (r, p.id, avatar(r, p), E(p.name), p.years(), E(b.place.name) if b and b.place else "")


def card_person(r, p, extra=""):
    b = p.birth
    return ('<a class="pc" href="%speople/%s.html"><div class="th">%s</div><div class="cap"><div class="nm">%s</div>'
            '<div class="mu">%s</div><div class="mu">%s</div>%s</div></a>') % (
        r, p.id, avatar(r, p, "sf"), E(p.name), p.years(), E(b.place.name) if b and b.place else "",
        ('<div class="mu sm cpg">%s</div>' % E(extra)) if extra else "")


def _top(counter, n=8):
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def _rows(pairs):
    return "".join('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (a, E(str(b))) for a, b in pairs) or '<div class="mu sm">Нет данных</div>'


def page_index(m, cfg, start, items=(), rev=None):
    stats = [(len(m.persons), "человек"), (len(m.families), "семей"), (len(m.places), "мест"), (len(m.sources), "источников")]
    cards = "".join('<div class="pn"><h2 class="big">%d</h2><div class="mu sm">%s</div></div>' % s for s in stats)
    surn, giv = {}, {}
    for p in m.persons.values():
        if p.surname:
            surn[p.surname] = surn.get(p.surname, 0) + 1
        g = (p.given or "").split()
        if g:
            giv[g[0]] = giv.get(g[0], 0) + 1
    # медиа: файлы по видам, места и источники, с количеством
    cnt = {}
    for it in items or ():
        k = it["type"] if it["type"] in ("photo", "video", "audio") else "doc"
        cnt[k] = cnt.get(k, 0) + 1
    mrow = lambda href, name, n: '<a class="sp" href="%s"><span>%s</span><span class="mu">%d</span></a>' % (href, name, n)
    mh = "media.html" if items else "people.html"
    media_rows = "".join((mrow(mh, "Фото", cnt.get("photo", 0)), mrow(mh, "Видео", cnt.get("video", 0)), mrow(mh, "Аудио", cnt.get("audio", 0)),
                          mrow(mh, "Документы", cnt.get("doc", 0)), mrow("places.html", "Места", len(m.places)), mrow("sources.html", "Источники", len(m.sources))))
    media_head = ('<a href="media.html">Медиа</a>') if items else "Медиа"
    # случайные: пул из 24 людей с наибольшим числом фото и источников, 8 из них показывает скрипт (без скрипта первые 8)
    scored = []
    for p in m.persons.values():
        n = len(getattr(p, "media_items", [])) + sum(1 for _ in _all_cites(p))
        scored.append((-n, random.random(), p))
    scored.sort(key=lambda x: (x[0], x[1]))
    pool = [x[2] for x in scored[:24]]
    random.shuffle(pool)
    rnd = "".join('<a class="sp" href="people/%s.html"%s><span>%s</span><span class="mu">%s</span></a>' % (
        p.id, " hidden" if k >= 8 else "", E(p.name), E(p.years())) for k, p in enumerate(pool))
    blocks = ('<div class="g4 gb">'
              '<div class="pn"><div class="k">Случайные</div><div id="rnd">%s</div></div>'
              '<div class="pn"><div class="k">Фамилии</div>%s</div>'
              '<div class="pn"><div class="k">Имена</div>%s</div>'
              '<div class="pn"><div class="k">%s</div>%s</div></div>') % (
        rnd or '<div class="mu sm">Нет данных</div>', _rows(_top(surn)), _rows(_top(giv)), media_head, media_rows)
    st = ""
    if start:
        st = ('<a class="bx row sti" href="people/%s.html">%s<div><div class="k">Начать с</div><div class="nm2">%s</div>'
              '<div class="mu sm">%s</div></div></a>') % (start.id, avatar("", start, "s84"), E(start.name), start.years())
    stp = st.replace('bx row sti', 'pn row stp')   # в портретном режиме «Начать с» отдельным блоком
    body = ('<div class="pn hero"><div style="flex:1"><div class="k">Родословная</div><h1 class="h1">%s</h1><p class="mu lead">%s</p>'
            '<div class="bts"><a class="bt" href="tree.html">%s Открыть древо</a><a class="bt o" href="people.html">Все люди</a></div></div>%s</div>%s'
            '<div class="g4">%s</div>%s') % (
        E(cfg["title"]), E(cfg["subtitle"]), ic("tree"), st, stp, cards, blocks)
    return page(cfg, "Главная", body, 0, "main")


def page_people(m, cfg):
    ppl = sorted(m.persons.values(), key=lambda p: p.sort_key())
    groups = {}
    for p in ppl:
        s = (p.surname or "").strip()
        k = s[:1].upper() if s else "…"
        groups.setdefault(k, []).append(p)
    jump = "".join('<a class="ch" href="#g-%d">%s</a>' % (i, E(k)) for i, k in enumerate(groups))
    blocks = "".join('<h2 class="gh" id="g-%d">%s</h2>%s' % (i, E(k), '<div class="mg">%s</div>' % "".join(card_person("", p) for p in lst))
                     for i, (k, lst) in enumerate(groups.items()))
    return page(cfg, "Люди", '<div class="pn"><h1 class="h2">Люди <span class="mu sm">%d</span></h1><div class="jp">%s</div>%s</div>' % (len(ppl), jump, blocks), 0, "people")


LONG_NOTE = 20      # заметка к событию длиннее стольких слов уходит в блок «Заметки», в таблице остаётся ссылка «Заметка»


def _words(html):
    return len(re.sub(r"<[^>]+>", " ", html or "").split())


def _events_table(r, evs, long_notes=None):
    """Таблица событий. long_notes: список, в который уходят длинные заметки [(якорь, заголовок, html)]; в таблице вместо них ссылка «Заметка»."""
    if not evs:
        return ""
    rows = ""
    for e in evs:
        note = ""
        if e.note:
            nh = rich(e.note)
            if long_notes is not None and len(re.sub(r"<[^>]+>", " ", e.note).split()) > LONG_NOTE:
                aid = "evn-%d" % (len(long_notes) + 1)
                long_notes.append((aid, " · ".join(x for x in (e.label, e.date["disp"]) if x), nh))
                note = '<a href="#%s">Заметка</a>' % aid
            else:
                note = '<div class="rt">%s</div>' % nh
        det = "<br>".join(x for x in (E(e.etype), E(e.value), note) if x)
        rows += '<tr><td class="lb"><div>%s %s</div>%s</td><td>%s</td><td class="mu">%s</td></tr>' % (
            ic(EVENT_ICON[e.tag]) if e.tag in EVENT_ICON else "", E(e.label), ('<div class="evd">%s</div>' % E(e.date["disp"])) if e.date["disp"] else "", place_link(r, e.place), det)
    return '<table class="ev ev4">%s</table>' % rows


def _event_notes(own, long_notes):
    """Блок «Заметки»: заметки человека (семьи) и длинные заметки к событиям с якорями, на которые ведут ссылки «Заметка»."""
    body = "".join('<div class="rt">%s</div>' % rich(n) for n in own)
    body += "".join('<div class="rt" id="%s" style="scroll-margin-top:84px;margin-top:10px"><div class="k">%s</div>%s</div>' % (a, E(t), h) for a, t, h in long_notes)
    return '<div class="bx"><div class="k">Заметки</div>%s</div>' % body if body else ""


def _kids(p):
    seen, out = set(), []
    for f in p.fams:
        for c in f.children:
            if c.id not in seen:
                seen.add(c.id); out.append(c)
    return out


def _parents(p):
    """Родители из одной семьи (первой, где есть хотя бы один родитель): так же, как в интерактивном древе."""
    for f in p.famc:
        par = [x for x in (f.husb, f.wife) if x]
        if par:
            return par
    return []


def _ped(r, p, n):
    par = _parents(p) if n > 0 else []
    box = '<a class="pb %s%s" href="%speople/%s.html"><span>%s</span><span class="mu">%s</span></a>' % (p.sex, " hs" if par else "", r, p.id, E(p.name), p.years())
    if not par:
        return '<div class="pd">%s</div>' % box
    return '<div class="pd">%s<div class="ps has">%s</div></div>' % (box, "".join(_ped(r, x, n - 1) for x in par))


PT_W, PT_H, PT_GX, PT_VG = 240, 36, 32, 8      # блок «Предки и потомки»: ширина и высота карточки, зазор между поколениями, зазор между строками


def _pt_lay(p, n, nxt, depth):
    """Поддерево со своими координатами: h высота слота, c центр карточки в слоте, kids со смещением top внутри слота."""
    kids = [_pt_lay(x, n - 1, nxt, depth + 1) for x in nxt(p)] if n > 0 else []
    tot = sum(k["h"] for k in kids)
    h = max(PT_H + PT_VG, tot)
    y = (h - tot) // 2
    for k in kids:
        k["top"] = y
        y += k["h"]
    c = (kids[0]["top"] + kids[0]["c"] + kids[-1]["top"] + kids[-1]["c"]) // 2 if kids else h // 2     # центр между первым и последним ребёнком: одиночная связь всегда прямая
    return {"p": p, "d": depth, "h": h, "c": c, "kids": kids, "top": 0}


def _pt_flat(n, top, sign, out):
    n["cy"], n["sx"] = top + n["c"], sign
    out.append(n)
    for k in n["kids"]:
        _pt_flat(k, top + k["top"], sign, out)


def _pedd(r, p, na, nd):
    """Предки (вправо) и потомки (влево) одного человека. Координаты считаются здесь, линии рисует SVG: без пустых отростков, лишних изломов и сдвигов."""
    anc = _pt_lay(p, na, _parents, 0)
    des = _pt_lay(p, nd, _kids, 0)
    ta, td = max(0, des["c"] - anc["c"]), max(0, anc["c"] - des["c"])
    nodes = []
    _pt_flat(anc, ta, 1, nodes)
    _pt_flat(des, td, -1, nodes)
    H = max(ta + anc["h"], td + des["h"])
    step = PT_W + PT_GX
    dmax = max([n["d"] for n in nodes if n["sx"] < 0] + [0])
    amax = max([n["d"] for n in nodes if n["sx"] > 0] + [0])
    W = (dmax + amax) * step + PT_W
    X = lambda n: (dmax + n["sx"] * n["d"]) * step
    boxes, path = "", []
    for n in nodes:
        q = n["p"]
        x, y = X(n), n["cy"] - PT_H // 2
        if not (n["sx"] < 0 and n["d"] == 0):          # корень потомков совпадает с корнем предков
            boxes += '<a class="pb %s%s" style="left:%dpx;top:%dpx" href="%speople/%s.html"><span>%s</span><span class="mu">%s</span></a>' % (
                q.sex, " rt0" if n["d"] == 0 else "", x, y, r, q.id, E(q.name), q.years())
        if not n["kids"]:
            continue
        xe = x + PT_W if n["sx"] > 0 else x                 # край карточки, от которого идёт связь
        xm = xe + n["sx"] * (PT_GX // 2)
        xk = xe + n["sx"] * PT_GX                           # край карточки ребёнка, к которому идёт связь
        ys = [k["cy"] for k in n["kids"]]
        path.append("M%d.5 %d.5H%d.5" % (xe, n["cy"], xm))
        if min(ys) != max(ys):
            path.append("M%d.5 %d.5V%d.5" % (xm, min(ys), max(ys)))
        path += ["M%d.5 %d.5H%d.5" % (xm, y2, xk) for y2 in ys]
    svg = '<svg class="ptl" width="%d" height="%d" viewBox="0 0 %d %d" aria-hidden="true"><path d="%s"/></svg>' % (W, H, W, H, "".join(path))
    return '<div class="pt" style="width:%dpx;height:%dpx">%s%s</div>' % (W, H, svg, boxes)


def _embed_map(r, pls, gk, gf):
    """Мини-карта: места с координатами (список мест) и файлы KML/KMZ/GPX, привязанные к человеку или семье. -> (html, scripts)."""
    pl = [x for x in pls if x.lat is not None and x.lon is not None]
    if not (KML_MAP and (pl or gk)):
        return "", ""
    emb = '<div id="mapbox" class="emb" data-base="%s"><div id="mp"></div><div class="attr" id="attr"></div></div>' % r
    if gf:
        emb += '<div class="mu sm" style="margin-bottom:10px">Файлы на карте: %s</div>' % E(", ".join(gf))
    mc = dict(MAP_CFG, places=[geo.place_entry(x) for x in pl])
    scripts = '<script>window.GS_MAP=%s;window.GS_PM=%s;</script>%s<script src="%sassets/map.js"></script>' % (
        json.dumps(mc, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"),
        json.dumps({"p": [x.id for x in pl], "g": gk}, separators=(",", ":")).replace("</", "<\\/"),
        ('<script src="%sdata/fgeo.js"></script>' % r) if gk else "", r)
    return emb, scripts


def _weight(html):
    """Грубая оценка высоты блоков колонки: строки таблиц и списков, текст, миниатюры."""
    txt = len(re.sub(r"<[^>]+>", "", html))
    return 34 * (html.count("<tr") + html.count('class="sp"')) + 22 * (txt // 60) + 90 * (html.count('class="pc"') // 3) + 60 * html.count('class="bx"')


def page_person(m, cfg, p):
    r = "../"
    b = p.birth
    sub = " · ".join(x for x in (p.years(), b.place.name if b and b.place else "") if x)
    head = '<div class="row ph" style="gap:20px">%s<div style="flex:1"><div class="k">Карточка человека · %s</div><h1 class="h1 s">%s</h1><div class="mu">%s</div></div><a class="bt o" href="%stree.html#%s">%s Показать в древе</a></div>' % (
        avatar(r, p, "s96"), E(p.id), E(p.name), E(sub), r, E(p.id), ic("tree"))
    other = "".join('<div class="mu sm">%s%s</div>' % (E(n["disp"]), " (%s)" % E(n["type"]) if n["type"] else "") for n in p.names[1:])
    lnotes = []
    left = '<div class="bx"><div class="k">События</div>%s%s</div>' % (_events_table(r, p.events, lnotes) or '<div class="mu sm">Нет данных</div>', "")
    left += _event_notes(p.notes, lnotes)
    fam = ""
    for f in p.famc:
        fam += '<div class="k">Родители</div>' + "".join('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (plink(r, x), x.years()) for x in (f.husb, f.wife) if x)
    for f in p.fams:
        sp = f.wife if f.husb is p else f.husb
        mar = f.marriage
        head2 = '<div class="k" style="margin-top:14px">Семья <a href="%sfamilies/%s.html">%s</a></div>' % (r, f.id, E(f.id))
        line = ('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (plink(r, sp), sp.years())) if sp else '<div class="mu sm">Супруг(а) не указан(а)</div>'
        if mar and (mar.date["disp"] or mar.place):
            line += '<div class="mu sm">Брак: %s %s</div>' % (E(mar.date["disp"]), place_link(r, mar.place))
        kids = "".join('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (plink(r, c), c.years()) for c in f.children)
        fam += head2 + line + (('<div class="k sm2">Дети</div>' + kids) if kids else "")
    right = '<div class="bx">%s</div>' % (fam or '<div class="mu sm">Семейные связи не указаны</div>')
    cites = [(c, p) for c in p.cites] + [(c, p) for e in p.events for c in e.cites]
    srcs = ""
    seen = set()
    for c, _ in cites:
        s = m.sources.get(c["src"]) if c["src"] else None
        if s and (s.id, c["page"]) not in seen:
            seen.add((s.id, c["page"]))
            srcs += '<div class="sp"><span><a href="%ssources/%s.html">%s</a></span><span class="mu">%s</span></div>' % (r, s.id, E(s.title), E(c["page"]))
    if srcs:
        right += '<div class="bx"><div class="k">Источники</div>%s</div>' % srcs
    mi, gs, am = getattr(p, "media_items", []), _guess_all(p), _amb_all(p)
    if mi or gs or am:
        ph = [i for i in mi if i["type"] == "photo" and i["viewable"]]
        dc = [i for i in mi if i not in ph]
        shown = ph[:16] + dc[:12]                                     # на странице: 16 фото и 12 документов, остальное на отдельной странице
        # не хватает подтверждённых фото и документов: добираем предположениями, затем неоднозначными (с подписью)
        free_p, free_d = 16 - len(ph[:16]), 12 - len(dc[:12])
        fill = {}
        for key, lst in (("g", gs), ("a", am)):
            fp = [i for i in lst if i["type"] == "photo" and i["viewable"]][:max(free_p, 0)]
            fd = [i for i in lst if i not in fp and not (i["type"] == "photo" and i["viewable"])][:max(free_d, 0)]
            free_p, free_d = free_p - len(fp), free_d - len(fd)
            fill[key] = fp + fd
        href = "%s_media.html" % p.id
        more = len(mi) - len(shown)
        extra = len(gs) + len(am) - len(fill["g"]) - len(fill["a"])
        tail = ""
        if more > 0 or extra > 0:
            tail = '<div style="margin-top:10px"><a class="mu sm" href="%s">%s</a></div>' % (href, E(" · ".join(x for x in (
                ("ещё файлов: %d" % more) if more > 0 else "", ("ещё предположений и неоднозначных: %d" % extra) if extra > 0 else "") if x)) + " ›")
        fills = ""
        for key, title in (("g", "Предположение"), ("a", "Неоднозначно")):
            if fill[key]:
                fills += '<div class="k fk">%s</div>%s' % (title, _media_block(r, fill[key], None, "pf" + key))
        right += ('<div class="bx"><div class="row" style="align-items:center;margin-bottom:10px"><div class="k" style="flex:1">Фото и документы (%d)</div>'
                  '<a class="ib" href="%s" aria-label="Все фото и документы" title="Все фото и документы">%s</a></div>%s%s%s</div>') % (
            len(mi), href, CHEV, _media_block(r, shown) if shown else "", fills, tail)
    pls = {}                                    # места человека: события и браки, по порядку, с перечнем событий
    for e in list(p.events) + [e for f in p.fams for e in f.events]:
        if e.place:
            lst = pls.setdefault(e.place.id, [e.place, []])[1]
            if e.label not in lst:
                lst.append(e.label)
    emb, scripts = _embed_map(r, [pl for pl, _ in pls.values()], getattr(p, "geo_keys", []), getattr(p, "geo_files", []))
    mapblk = ""
    if pls or emb:
        mapblk = '<div class="bx"><div class="k" style="margin-bottom:10px">Места%s</div>%s%s</div>' % (" (%d)" % len(pls) if pls else "", emb, "".join(
            '<div class="sp"><span>%s</span><span class="mu sm">%s</span></div>' % (place_link(r, pl), E(", ".join(labs))) for pl, labs in pls.values()))
    # на широком экране карта и места уходят в колонку, где под них больше места (в другой колонке меньше содержимого)
    if mapblk:
        if _weight(left) < _weight(right):
            left += mapblk
        else:
            right += mapblk
    ped = '<div class="bx ped"><div class="k" style="margin-bottom:10px">Предки и потомки</div><div class="pw pw3">%s</div></div>' % _pedd(r, p, 2, 2)
    body = '<div class="pn">%s%s<div class="cols"><div>%s</div><div>%s</div></div>%s</div>' % (head, other, left, right, ped)
    return page(cfg, p.name, body, 1, "people", scripts)


def _uniq(*lists):
    out = []
    for lst in lists:
        for i in lst:
            if i not in out:
                out.append(i)
    return out


def _guess_all(p):
    """Предположения: метки XMP, имя папки, упоминания в документах (без повторов, без подтверждённых)."""
    mi = getattr(p, "media_items", [])
    return [i for i in _uniq(getattr(p, "media_guess", []), getattr(p, "doc_guess", [])) if i not in mi]


def _amb_all(p):
    """Неоднозначно: тёзки в метках, только инициалы; файлы, которые уже есть в других списках, не повторяются."""
    seen = getattr(p, "media_items", []) + _guess_all(p)
    return [i for i in _uniq(getattr(p, "media_amb", [])) if i not in seen]


def page_person_media(m, cfg, p):
    """Все фото и документы человека; «Предположение» и «Неоднозначно» отдельными разделами с карточками фото и документов."""
    r = "../"
    mi, gs, am = getattr(p, "media_items", []), _guess_all(p), _amb_all(p)
    ph = [i for i in mi if i["type"] == "photo" and i["viewable"]]
    rest = [i for i in mi if i not in ph]
    secs = ""

    def sec(title, lst, grp, note=""):
        return '<div class="bx"><div class="k" style="margin-bottom:10px">%s (%d)</div>%s%s</div>' % (
            E(title), len(lst), ('<div class="mu sm" style="margin-bottom:10px">%s</div>' % E(note)) if note else "", _media_block(r, lst, None, grp))

    def split(lst):
        a = [i for i in lst if i["type"] == "photo" and i["viewable"]]
        return a, [i for i in lst if i not in a]

    if ph:
        secs += sec("Фото", ph, "pa")
    if rest:
        secs += sec("Документы и другие файлы", rest, "pb")
    for title, lst, g, note in (
            ("Предположение", gs, "pc", "Совпали фамилия, имя, инициалы или отчество (в том числе по имени отца в родословной), либо имя папки: метка лица XMP, текст документа или папка файла. Не подтверждено."),
            ("Неоднозначно", am, "pe", "Подходят несколько людей (тёзки) или в тексте только инициалы. Файл показан у каждого кандидата.")):
        pp, dd = split(lst)
        if pp:
            secs += sec("%s: фото" % title, pp, g + "p", note)
            note = ""
        if dd:
            secs += sec("%s: документы и другие файлы" % title, dd, g + "d", note)
    head = '<div class="row" style="align-items:center;gap:12px"><a class="ib" href="%s.html" aria-label="Назад к карточке" title="Назад к карточке"><span style="display:inline-flex;transform:rotate(180deg)">%s</span></a><div style="flex:1"><div class="k">Фото и документы</div><h1 class="h1 s">%s</h1></div></div>' % (
        E(p.id), CHEV, E(p.name))
    return page(cfg, "%s: фото и документы" % p.name, '<div class="pn">%s%s</div>' % (head, secs or '<div class="mu" style="margin-top:12px">Нет файлов</div>'), 1, "people")


def page_family(m, cfg, f):
    r = "../"
    parts = [x for x in (f.husb, f.wife) if x]
    title = " и ".join(x.name for x in parts) or f.id
    pl = "".join('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (plink(r, x), x.years()) for x in parts)
    kids = "".join('<div class="sp"><span>%s</span><span class="mu">%s</span></div>' % (plink(r, c), c.years()) for c in f.children)
    lnotes = []
    evt = _events_table(r, f.events, lnotes) or '<div class="mu sm">Нет данных</div>'
    body = '<div class="pn"><div class="k">Семья · %s</div><h1 class="h1 s">%s</h1><div class="cols"><div><div class="bx"><div class="k">Супруги</div>%s</div><div class="bx"><div class="k">События</div>%s</div>%s</div><div class="bx"><div class="k">Дети</div>%s</div></div></div>' % (
        E(f.id), E(title), pl, evt, _event_notes(f.notes, lnotes),
        kids or '<div class="mu sm">Нет данных</div>')
    pls = {}
    for e in f.events:
        if e.place:
            pls[e.place.id] = e.place
    emb, scripts = _embed_map(r, list(pls.values()), getattr(f, "geo_keys", []), getattr(f, "geo_files", []))
    if emb:
        body = body.replace('<div class="bx"><div class="k">Дети</div>', '<div><div class="bx"><div class="k">Дети</div>', 1)[:-len("</div></div>")] + \
            '<div class="bx"><div class="k" style="margin-bottom:10px">Места</div>%s</div></div></div></div>' % emb
    return page(cfg, title, body, 1, "people", scripts)


CHEV = '<svg class="ic chv" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg>'


def page_media(m, cfg, items, rev, nfaces=0):
    items = [i for i in items if i["type"] in VISUAL]
    pp = {p.portrait["path"] for p in m.persons.values() if getattr(p, "portrait", None)}    # фото персон: основные портреты людей
    isp = lambda i: i["type"] == "photo" and i["path"] in pp
    groups = [(k, [i for i in items if i["type"] == k]) for k in ("photo", "video", "audio")]
    groups = [(k, g) for k, g in groups if g]
    cnt = lambda lst: (len([i for i in lst if not isp(i)]), len(lst))      # без фото персон / со всеми
    cc = lambda c: '<span class="mu sm" data-c0="%d" data-c1="%d">%d</span>' % (c[0], c[1], c[0])
    chips = ""
    if pp & {i["path"] for i in items}:
        chips += '<button type="button" class="ch" id="ppt" aria-pressed="false">Отображать фото персон</button>'
    for k, g in groups:
        chips += '<a class="ch" href="#t-%s" data-g="%s">%s %s</a>' % (k, k, TYPE_NAMES[k], cc(cnt(g)).replace('<span class="mu sm"', '<span', 1))
    if nfaces:
        chips += '<a class="ch" href="faces.html">Люди на фото %s %d</a>' % (ic("users"), nfaces)
    blocks = ""
    for k, g in groups:
        by = {}
        for i in g:
            by.setdefault(i["collection"] or "Корень папки media", []).append(i)
        blocks += '<h2 class="gh" id="t-%s" data-g="%s">%s %s</h2>' % (k, k, TYPE_NAMES[k], cc(cnt(g)))
        for col, lst in sorted(by.items(), key=lambda kv: kv[0].lower()):
            c = cnt(lst)
            blocks += ('<div class="cg" data-c0="%d" data-c1="%d" data-col="%s"><div class="k cgh" role="button" tabindex="0" aria-expanded="true">%s<span>%s · <span data-c0="%d" data-c1="%d">%d</span></span></div>'
                       '<div class="cgb">%s</div></div>') % (c[0], c[1], E(col), CHEV, E(col), c[0], c[1], c[0], _media_block("", lst, rev, "g", pp))
    fb = ('<button type="button" class="ib" data-fb aria-label="Список папок" title="Список папок"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">'
          '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg></button>') if any(True for _ in blocks.split('class="cg"')[1:]) else ""
    return page(cfg, "Медиа", '<div class="pn" id="mpn"><div class="row" style="align-items:center"><h1 class="h2" style="flex:1;margin:0">Медиа %s</h1>%s</div><div class="jp">%s</div>%s</div>' % (cc(cnt(items)), fb, chips, blocks), 0, "media")


VISUAL = ("photo", "video", "audio")
TYPE_NAMES = {"photo": "Фото", "video": "Видео", "audio": "Аудио", "doc": "Документы", "other": "Прочее"}


def _thumb_style(r, it, f):
    if f.get("x") is not None and it.get("w") and it.get("h"):
        from .faces import crop
        c = crop(f, it["w"], it["h"])
        if c:
            return "background-image:url(%s);background-size:%s%% auto;background-position:%s%% %s%%" % (murl(r, it["path"]), c[0], c[1], c[2])
    return "background-image:url(%s);background-size:cover;background-position:center" % murl(r, it["path"])


def _plink_full(p):
    """Ссылка на человека с отчеством: из записи или по имени отца в родословной."""
    return '<a href="people/%s.html">%s</a>' % (p.id, E(faces.full_name(p)))


def page_faces(m, cfg, names, rev):
    """Люди на фото по меткам XMP: кто есть в родословной, кто нет."""
    pm = {p.id: p for p in m.persons.values()}
    secs = [("Есть в родословной", [n for n in names if n["pid"]]),
            ("Неоднозначные совпадения", [n for n in names if not n["pid"] and n["status"] == "неоднозначно"]),
            ("Нет в родословной", [n for n in names if not n["pid"] and n["status"] != "неоднозначно"])]
    body, idx = "", 0
    for title, lst in secs:
        if not lst:
            continue
        body += '<h2 class="gh">%s <span class="mu sm">%d</span></h2>' % (title, len(lst))
        for n in lst:
            idx += 1
            who = _plink_full(pm[n["pid"]]) if n["pid"] in pm else ""
            if not who and n["cand"]:
                who = "кандидаты: " + ", ".join(_plink_full(pm[c]) for c in n["cand"] if c in pm)
            th = ""
            for k, (it, f) in enumerate(n["items"]):
                th += '<a class="fth fc" href="%s" title="%s" style="%s"%s%s></a>' % (
                    murl("", it["path"]), E(it["name"]), _thumb_style("", it, f), _mattrs("", it, rev, "fn%d" % idx), " hidden" if k >= 10 else "")
            body += ('<div class="bx"><div class="row" style="gap:10px;flex-wrap:wrap"><b>%s</b><span class="mu sm">%d фото</span>'
                     '<span class="ch" style="margin:0;cursor:default">%s</span><span class="sm">%s</span></div><div class="fths">%s</div></div>') % (
                E(n["name"]), len(n["items"]), E(n["status"]), who, th)
    return page(cfg, "Люди на фото", '<div class="pn"><h1 class="h2">Люди на фото <span class="mu sm">%d</span></h1>'
                '<p class="mu sm">Имена из меток XMP (Picasa, Windows и др.). «Предположение»: имя совпало с человеком из родословной, но не подтверждено. '
                'Подтвердить или отклонить можно в project/name_aliases.csv (образец в data/name_queue.csv).</p>%s</div>' % (len(names), body or '<div class="mu">Меток лиц не найдено.</div>'), 0, "media")


def page_places(m, cfg, has_map=False, has_geo=False):
    pls = sorted(m.places.values(), key=lambda p: p.name.casefold())
    rows = "".join('<a class="ls" href="places/%s.html"><div class="gr"><div class="nm">%s</div></div><div class="mu sm">%d</div></a>' % (p.id, E(p.name), len(p.uses)) for p in pls)
    if not has_map:
        return page(cfg, "Места", '<div class="pn"><h1 class="h2">Места <span class="mu sm">%d</span></h1>%s</div>' % (len(pls), rows or '<div class="mu">Нет данных</div>'), 0, "places")
    body = ('<div class="pn mpg" style="padding:12px"><div class="row" style="padding:8px 0 4px"><h1 class="h2" style="margin:0;flex:1">Места <span class="mu sm">%d</span></h1>'
            '<div class="mhb"><button class="ib" data-lb aria-label="Выбор карты" title="Выбор карты"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5"/></svg></button>'
            '<button class="ib" data-pb aria-label="Список мест" title="Список мест"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg></button></div></div>'
            '<div id="lyr"></div>'
            '<div id="mapbox"><div id="mp"></div><div class="mapb"><button class="ib mtg" data-mt aria-label="Управление картой" title="Управление картой">\u2630</button><button class="ib" data-z="1" aria-label="Приблизить">+</button><button class="ib" data-z="-1" aria-label="Отдалить">\u2212</button>'
            '<button class="ib" data-z="fit" aria-label="Показать все места" title="Показать все места">\u25ce</button></div>'
            '<aside class="tpanel mpanel" id="mpanel"><div class="phd"><div class="k">Места</div><button class="x" data-px type="button" aria-label="Закрыть">\u00d7</button></div><div id="pc">%s</div></aside><div class="mapb mapr"><button class="ib" data-pb aria-label="Список мест" title="Список мест"><svg class=\"ic\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\"><path d=\"M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01\"/></svg></button></div><div class="attr" id="attr"></div></div></div>') % (len(pls), rows)
    return page(cfg, "Места", body, 0, "places", ('<script src="data/geofiles.js"></script>' if has_geo else '') + '<script src="data/map.js"></script><script src="assets/map.js"></script>')


def page_place(m, cfg, pl):
    r = "../"
    rows = ""
    for owner, ev in pl.uses:
        who = plink(r, owner) if hasattr(owner, "sex") else '<a href="%sfamilies/%s.html">семья %s</a>' % (r, owner.id, E(owner.id))
        rows += '<tr><td>%s</td><td class="lb">%s</td><td>%s</td></tr>' % (who, E(ev.label), E(ev.date["disp"]))
    co = ('<div class="mu sm">Координаты: %s, %s%s · <a href="../places.html#%s" style="color:var(--ac)">показать на карте</a></div>' % (
        pl.lat, pl.lon, (" (%s)" % E(pl.coord_src)) if getattr(pl, "coord_src", "") else "", E(pl.id))) if pl.lat is not None and pl.lon is not None else ""
    if getattr(pl, "coord_approx", False):
        co += '<div class="mu sm">Точное место не найдено, показан более крупный пункт. Уточнить: строка «%s; широта; долгота» в project/places_coords.csv.</div>' % E(pl.name)
    return page(cfg, pl.name, '<div class="pn"><div class="k">Место · %s</div><h1 class="h1 s">%s</h1>%s<table class="ev">%s</table></div>' % (E(pl.id), E(pl.name), co, rows), 1, "places")


def page_sources(m, cfg, items=None, rev=None):
    ss = sorted(m.sources.values(), key=lambda s: s.title.casefold())
    docs = [i for i in (items or []) if i["type"] not in VISUAL and i["ext"] not in media.PHOTO | media.VIDEO | media.AUDIO]
    dsec = ""
    if docs:
        dsec = '<h2 class="gh" id="docs">Документы <span class="mu sm">%d</span></h2><div class="mg">%s</div>' % (
            len(docs), "".join(_doc_card("", i, rev, "docs") for i in docs))
    rows = "".join('<a class="sc" href="sources/%s.html">%s<div class="nm">%s</div><div class="mu sm">%s</div><div class="ft"><span>%s</span><span>%d упом.</span></div></a>' % (
        s.id, ic("books"), E(s.title), E(s.author), E(s.publ or ""), len(s.cites)) for s in ss)
    rows = '<div class="sg">%s</div>' % rows if rows else ""
    return page(cfg, "Источники", '<div class="pn"><h1 class="h2">Источники <span class="mu sm">%d</span></h1>%s%s</div>' % (len(ss), rows or '<div class="mu">Нет данных</div>', dsec), 0, "sources")


def page_source(m, cfg, s):
    r = "../"
    meta = "".join('<div class="sp"><span class="mu">%s</span><span>%s</span></div>' % (k, _text(v)) for k, v in (("Автор", s.author), ("Издание", s.publ), ("Хранение", s.repo)) if v)
    pcards = "".join(card_person(r, o, pg) for o, pg in s.cites if hasattr(o, "sex"))
    fams = "".join('<div class="sp"><span><a href="%sfamilies/%s.html">семья %s</a></span><span class="mu">%s</span></div>' % (r, o.id, E(o.id), E(pg))
                   for o, pg in s.cites if not hasattr(o, "sex"))
    cites = ('<div class="mg">%s</div>' % pcards if pcards else "") + fams
    txt = '<div class="bx"><div class="k">Текст</div><div class="rt">%s</div></div>' % rich(s.text) if s.text else ""
    return page(cfg, s.title, '<div class="pn"><div class="top"><div class="k">Источник · %s</div><a class="x xb" href="../sources.html" onclick="if(history.length>1){history.back();return false}" aria-label="Назад">&times;</a></div><h1 class="h1 s">%s</h1>%s%s<div class="bx"><div class="k">Упоминания</div>%s</div></div>' % (
        E(s.id), E(s.title), meta, txt, cites or '<div class="mu sm">Нет упоминаний</div>'), 1, "sources")


def tree_data(m, start, gens):
    """Компактные данные для интерактивного древа: люди [имя, пол, год рождения, год смерти, фото, ID семьи родителей, ID семей, место рождения, место смерти]."""
    people = {}
    for x in m.persons.values():
        b, d = x.birth, x.death
        people[x.id] = [x.name, x.sex, b.date["year"] if b else None, d.date["year"] if d else None,
                        murl("", x.portrait["path"]) if getattr(x, "portrait", None) else "",
                        x.famc[0].id if x.famc else "", [f.id for f in x.fams],
                        b.place.name if b and b.place else "", d.place.name if d and d.place else "",
                        [murl("", x.crop[0])] + list(x.crop[1:]) if getattr(x, "crop", None) else ""]
    fams = {f.id: [f.husb.id if f.husb else "", f.wife.id if f.wife else "", [c.id for c in f.children]] for f in m.families.values()}
    return {"p": people, "f": fams, "start": start.id if start else "", "gens": gens}


def page_tree(m, cfg, start):
    if not start:
        return page(cfg, "Древо", '<div class="pn">Нет данных</div>', 0, "tree")
    n = int(cfg["generations"])
    static = ('<div class="pn" id="tstatic"><h1 class="h2">Древо предков: %s</h1><p class="mu sm">Простая версия без JavaScript. '
              'Интерактивное древо открывается при включённом JavaScript.</p><div class="pw">%s</div></div>') % (E(start.name), _ped("", start, n))
    body = static + '<div id="treebox" class="treebox" hidden></div>'
    return page(cfg, "Древо", body, 0, "tree", '<script src="data/tree.js"></script><script src="assets/tree.js"></script>')


def page_admin(m, cfg, info):
    fi = info.get("faces")
    faces_html = ('<div class="bx"><div class="k">Метки лиц (XMP)</div>Фото с метками: %d · имён: %d · сопоставлено с родословной: %d · ждут подтверждения: %d'
                  '<div style="margin-top:8px"><a class="ch" href="faces.html">Люди на фото</a><a class="ch" href="data/name_queue.csv">name_queue.csv</a>'
                  '<a class="ch" href="data/media_faces.csv">media_faces.csv</a></div></div>' % (fi["photos"], fi["names"], fi["matched"], fi["queue"])) if fi else ""
    li = "".join("<li>%s</li>" % E(x) for x in info["problems"]) or "<li>Проблем не найдено</li>"
    files = "".join('<a class="ch" href="data/%s">%s</a>' % (f, f) for f in ("people.csv", "families.csv", "places.csv", "sources.csv", "model.json"))
    body = ('<div class="pn"><h1 class="h2">Администрирование</h1>'
            '<div class="bx"><div class="k">Сборка</div>Файл: %s<br>Кодировка: %s %s<br>Людей: %d · семей: %d · мест: %d · источников: %d</div>'
            '<div class="bx"><div class="k">Замечания к исходным данным (%d)</div><ul>%s</ul></div>'
            '<div class="bx"><div class="k">Данные</div><div style="margin-top:8px">%s</div></div>%s'
            '<p class="mu sm">Очередь подтверждения имён, загрузка и привязка медиа и конвертер появятся в локальной программе на следующих этапах.</p></div>') % (
        E(info["file"]), E(info["encoding"]), E(info["note"]), len(m.persons), len(m.families), len(m.places), len(m.sources), len(info["problems"]), li, files, faces_html)
    return page(cfg, "Администрирование", body, 0, "")
