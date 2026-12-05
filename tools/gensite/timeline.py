"""Хронология человека и семьи: личные события, события близких и исторические события за годы жизни.

Исторические события: встроенный набор (Россия и СССР) и project/history.csv (Год; Конец; Событие; Регион; Категория; Описание).
Регион: слова через «|»; событие показывается человеку, если одно из слов встречается в названии любого его места. Пусто: всем."""
import csv
import datetime
import io
from . import textio

SAME_REGION = ("росси", "ссср", "советск", "губерни", "област", "уезд", "волост", "край", "республик", "москв", "петроград", "петербург", "ленинград")
RU = "|".join(SAME_REGION)

# (год, конец, событие, регион, категория, описание)
DEFAULT_HISTORY = [
    (1812, 1812, "Отечественная война 1812 года", RU, "война", ""),
    (1853, 1856, "Крымская война", RU, "война", ""),
    (1861, 1861, "Отмена крепостного права", RU, "реформы", "Манифест 19 февраля (3 марта) 1861 года"),
    (1877, 1878, "Русско-турецкая война", RU, "война", ""),
    (1891, 1892, "Голод в Поволжье и Чернозёмье", RU, "голод", ""),
    (1904, 1905, "Русско-японская война", RU, "война", ""),
    (1905, 1907, "Первая русская революция", RU, "политика", ""),
    (1914, 1918, "Первая мировая война", RU, "война", ""),
    (1917, 1917, "Февральская и Октябрьская революции", RU, "политика", ""),
    (1918, 1922, "Гражданская война", RU, "война", ""),
    (1918, 1920, "Пандемия гриппа («испанка»)", "", "эпидемия", ""),
    (1921, 1922, "Голод в Поволжье и на юге Украины", RU, "голод", ""),
    (1929, 1933, "Коллективизация", RU, "политика", ""),
    (1932, 1933, "Голод в СССР", RU, "голод", ""),
    (1937, 1938, "Массовые репрессии", RU, "политика", ""),
    (1939, 1940, "Советско-финская война", RU, "война", ""),
    (1941, 1945, "Великая Отечественная война", RU, "война", ""),
    (1946, 1947, "Послевоенный голод в СССР", RU, "голод", ""),
    (1953, 1953, "Смерть Сталина", RU, "политика", ""),
    (1961, 1961, "Первый полёт человека в космос", RU, "наука", "Ю. А. Гагарин, 12 апреля 1961 года"),
    (1979, 1989, "Война в Афганистане", RU, "война", ""),
    (1986, 1986, "Авария на Чернобыльской АЭС", RU, "катастрофа", "26 апреля 1986 года"),
    (1991, 1991, "Распад СССР", RU, "политика", ""),
]


def read_history(path):
    """project/history.csv: Год; Конец; Событие; Регион; Категория; Описание. Конец, регион, категория и описание необязательны."""
    rows = []
    if not path:
        return rows
    try:
        text = textio.read_text(path).text
    except OSError:
        return rows
    first = True
    for r in csv.reader(io.StringIO(text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        r = [x.strip() for x in r] + [""] * 6
        if first and not r[0].isdigit():
            first = False
            continue
        first = False
        if not r[0].isdigit() or not r[2]:
            continue
        y1 = int(r[0])
        y2 = int(r[1]) if r[1].isdigit() else y1
        rows.append((y1, max(y1, y2), r[2], r[3], r[4], r[5]))
    return rows


def _year(d):
    try:
        return int(d["year"]) if d and d.get("year") else None
    except (TypeError, ValueError):
        return None


def _places(p):
    out = set()
    for e in list(p.events) + [e for f in p.fams for e in f.events]:
        if e.place and e.place.name:
            out.add(e.place.name.casefold())
    return out


def _matches(region, places, scope):
    if scope == "all" or not region.strip():
        return True
    keys = [k.strip().casefold() for k in region.split("|") if k.strip()]
    return any(k in pl for k in keys for pl in places)


def _kin(rel_m, rel_f, x, rel_u=""):
    return rel_m if x.sex == "m" else rel_f if x.sex == "f" else (rel_u or rel_m)


def person_items(p, hist, scope="region"):
    """[(год, конец или None, вид 'p'|'f'|'h', заголовок, подпись, ссылка на человека или '', категория)] по возрасту. Без дат: пусто."""
    by, dy = _year(p.birth.date) if p.birth else None, None
    d = p.death if hasattr(p, "death") else None
    dy = _year(d.date) if d else None
    out = []

    def add(y, kind, title, sub="", who=None, cat="", y2=None):
        if y is not None:
            out.append([y, y2, kind, title, sub, who, cat])

    for e in p.events:
        add(_year(e.date), "p", e.label + (" · " + e.etype if e.etype else ""), " · ".join(x for x in ((e.place.name if e.place else ""), e.value) if x), None)
    for f in p.fams:
        sp = f.wife if f.husb is p else f.husb
        for e in f.events:
            t = e.label + (" с " if e.tag == "MARR" and sp else "")
            add(_year(e.date), "p", t, (e.place.name if e.place else ""), sp if e.tag == "MARR" and sp else None)
        for c in f.children:
            cb = c.birth
            add(_year(cb.date) if cb else None, "p", "Рождение " + _kin("сына", "дочери", c, "ребёнка") + " ", "", c)
            cd = getattr(c, "death", None)
            if cd:
                add(_year(cd.date), "f", _kin("Умер", "Умерла", c) + " " + _kin("сын", "дочь", c, "ребёнок") + " ", "", c)
        if sp and getattr(sp, "death", None):
            add(_year(sp.death.date), "f", _kin("Умер муж", "Умерла жена", sp, "Умер(ла) супруг(а)") + " ", "", sp)
    for f in p.famc:
        for x in (f.husb, f.wife):
            if x and getattr(x, "death", None):
                add(_year(x.death.date), "f", _kin("Умер отец", "Умерла мать", x, "Умер(ла) родитель") + " ", "", x)
        for c in f.children:
            if c is p:
                continue
            if c.birth:
                add(_year(c.birth.date), "f", _kin("Родился брат", "Родилась сестра", c, "Родился(лась) брат/сестра") + " ", "", c)
            if getattr(c, "death", None):
                add(_year(c.death.date), "f", _kin("Умер брат", "Умерла сестра", c, "Умер(ла) брат/сестра") + " ", "", c)
    lo = by - 1 if by is not None else None
    hi = dy + 1 if dy is not None else None
    out = [o for o in out if o[2] == "p" or ((lo is None or o[0] >= lo) and (hi is None or o[0] <= hi))]
    if not out:
        return out, by, dy
    ys = [o[0] for o in out if o[2] == "p"] or [o[0] for o in out]
    a = by if by is not None else min(ys)
    b = dy if dy is not None else (min(max(ys), a + 100) if by is None else min(a + 100, datetime.date.today().year))
    pl = _places(p)
    for y1, y2, title, region, cat, note in hist:
        if y2 >= a and y1 <= b and _matches(region, pl, scope):
            out.append([y1, y2 if y2 != y1 else None, "h", title, note, None, cat])
    out.sort(key=lambda o: (o[0], {"p": 0, "f": 1, "h": 2}[o[2]]))
    return out, by, dy


def family_items(f, hist, scope="region"):
    """Хронология семьи: брак, дети по порядку, смерти, события эпохи. Возраст колонки: годы в браке."""
    out = []
    my = None
    for e in f.events:
        y = _year(e.date)
        if y is not None:
            out.append([y, None, "p", e.label, e.place.name if e.place else "", None, ""])
            if e.tag == "MARR":
                my = y
    parts = [x for x in (f.husb, f.wife) if x]
    for x in parts:
        if x.birth and _year(x.birth.date) is not None:
            out.append([_year(x.birth.date), None, "f", "Родился(лась) " if x.sex == "u" else _kin("Родился", "Родилась", x) + " ", "", x, ""])
        if getattr(x, "death", None) and _year(x.death.date) is not None:
            out.append([_year(x.death.date), None, "f", _kin("Умер", "Умерла", x, "Умер(ла)") + " ", "", x, ""])
    for i, c in enumerate(f.children, 1):
        if c.birth and _year(c.birth.date) is not None:
            out.append([_year(c.birth.date), None, "p", "%d-й ребёнок: %s " % (i, _kin("сын", "дочь", c, "ребёнок")), "", c, ""])
        if getattr(c, "death", None) and _year(c.death.date) is not None:
            out.append([_year(c.death.date), None, "f", _kin("Умер", "Умерла", c) + " " + _kin("сын", "дочь", c, "ребёнок") + " ", "", c, ""])
    if not out:
        return out, my, None
    ys = [o[0] for o in out]
    a, b = min(ys), max(ys)
    pl = set()
    for e in f.events:
        if e.place and e.place.name:
            pl.add(e.place.name.casefold())
    for x in parts:
        pl |= _places(x)
    for y1, y2, title, region, cat, note in hist:
        if y2 >= a and y1 <= b and _matches(region, pl, scope):
            out.append([y1, y2 if y2 != y1 else None, "h", title, note, None, cat])
    out.sort(key=lambda o: (o[0], {"p": 0, "f": 1, "h": 2}[o[2]]))
    return out, my, None


def age_text(n):
    if n is None or n < 0:
        return ""
    k = n % 100
    w = "год" if n % 10 == 1 and k != 11 else "года" if 2 <= n % 10 <= 4 and not 12 <= k <= 14 else "лет"
    return "%d %s" % (n, w)


def period(age):
    return "Детство · 0–15" if age <= 15 else "Юность · 16–25" if age <= 25 else "Зрелость · 26–60" if age <= 60 else "Старость · 61+"
