"""Проверка данных родословной: невозможные даты, подозрительный возраст, возможные дубли, роли и связи.

run(model) -> [{"c": код, "lv": "err" | "warn" | "info", "t": описание, "ps": [люди]}]. Сравниваются только годы, поэтому допуски небольшие."""
import datetime

CATS = [("dates", "Ошибки в датах"), ("age", "Подозрительный возраст"), ("dup", "Возможные дубли"), ("roles", "Пол и роли"),
        ("link", "Без связей"), ("nodate", "Без дат")]
LEVEL = {"dates": "err", "age": "warn", "dup": "warn", "roles": "warn", "link": "info", "nodate": "info"}
NOW = datetime.date.today().year


def _y(ev):
    try:
        d = getattr(ev, "date", None)
        return int(d["year"]) if d and d.get("year") else None
    except (TypeError, ValueError, AttributeError):
        return None


def _by(p):
    return _y(p.birth) if p.birth else None


def _dy(p):
    return _y(p.death) if p.death else None


def _key(p):
    return " ".join((p.name or "").casefold().replace("ё", "е").split())


def run(model):
    out = []

    def add(c, t, *ps):
        out.append({"c": c, "lv": LEVEL[c], "t": t, "ps": list(ps)})

    persons = sorted(model.persons.values(), key=lambda p: p.sort_key())
    for p in persons:
        b, d = _by(p), _dy(p)
        if b is not None and d is not None:
            if d < b:
                add("dates", "Смерть (%d) раньше рождения (%d)" % (d, b), p)
            elif d - b > 110:
                add("age", "Возраст на момент смерти %d лет" % (d - b), p)
        elif b is not None and d is None and NOW - b > 120:
            add("age", "Рождение в %d без даты смерти: возраст больше 120 лет" % b, p)
        if b is None and d is None and not any(_y(e) is not None for e in p.events):
            add("nodate", "Нет ни одной даты", p)
        if not p.famc and not p.fams:
            add("link", "Не связан ни с одной семьёй", p)
        for f in p.fams:
            sp = f.wife if f.husb is p else f.husb
            if (f.husb is p and p.sex == "f") or (f.wife is p and p.sex == "m"):
                add("roles", "Пол не совпадает с ролью в семье %s" % f.id, p)
            for e in f.events:
                my = _y(e)
                if my is None or e.tag != "MARR":
                    continue
                if b is not None and my - b < 14:
                    add("age", "Брак в %d: возраст %d лет" % (my, my - b), p)
                if d is not None and my > d:
                    add("dates", "Брак (%d) после смерти (%d)" % (my, d), p)
                if sp is not None and _dy(sp) is not None and my > _dy(sp) and sp.id > p.id:
                    add("dates", "Брак (%d) после смерти супруга (%d)" % (my, _dy(sp)), p, sp)
    for f in sorted(model.families.values(), key=lambda x: x.id):
        for c in f.children:
            cb = _by(c)
            if cb is None:
                continue
            for par, who, lo, hi in ((f.wife, "матери", 13, 55), (f.husb, "отца", 14, 80)):
                if par is None:
                    continue
                pb, pd = _by(par), _dy(par)
                if pb is not None:
                    if cb < pb:
                        add("dates", "Ребёнок (%d) родился раньше %s (%d)" % (cb, who, pb), c, par)
                    elif cb - pb < lo:
                        add("age", "Возраст %s при рождении ребёнка (%d): %d лет" % (who, cb, cb - pb), c, par)
                    elif cb - pb > hi:
                        add("age", "Возраст %s при рождении ребёнка (%d): %d лет" % (who, cb, cb - pb), c, par)
                if pd is not None and cb > pd + (0 if par is f.wife else 1):
                    add("dates", "Ребёнок (%d) родился после смерти %s (%d)" % (cb, who, pd), c, par)
    groups = {}
    for p in persons:
        if _by(p) is not None and len(_key(p).split()) >= 2:
            groups.setdefault((_key(p), _by(p)), []).append(p)
    for (k, y), ps in sorted(groups.items()):
        if len(ps) > 1:
            add("dup", "Одинаковые имя и год рождения (%d): %d записи" % (y, len(ps)), *ps)
    return out


def counts(issues):
    n = {c: 0 for c, _t in CATS}
    for i in issues:
        n[i["c"]] += 1
    return n
