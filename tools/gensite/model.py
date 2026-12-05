"""Модель данных: люди, семьи, места, источники. Строится из дерева узлов GEDCOM."""
import re
from . import gedcom

MON = {m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}
MON_GEN = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
MON_EN = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
MON_NOM = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()

EVENTS = {
    "BIRT": "Рождение", "CHR": "Крещение", "BAPM": "Крещение", "DEAT": "Смерть", "BURI": "Погребение",
    "CREM": "Кремация", "MARR": "Брак", "MARB": "Оглашение брака", "ENGA": "Помолвка", "DIV": "Развод",
    "ANUL": "Аннулирование брака", "RESI": "Жительство", "OCCU": "Занятие", "EDUC": "Образование",
    "GRAD": "Окончание учёбы", "IMMI": "Иммиграция", "EMIG": "Эмиграция", "NATU": "Натурализация",
    "ADOP": "Усыновление", "CENS": "Перепись", "PROB": "Утверждение завещания", "WILL": "Завещание",
    "RETI": "Выход на пенсию", "ORDN": "Рукоположение", "CONF": "Конфирмация", "FCOM": "Первое причастие",
    "BLES": "Благословение", "TITL": "Титул", "RELI": "Вероисповедание", "NATI": "Национальность",
    "PROP": "Имущество", "DSCR": "Описание", "FACT": "Факт", "EVEN": "Событие", "_MILT": "Военная служба",
}
TYPE_RU = {
    "marriage": "Брак", "birth": "Рождение", "death": "Смерть", "burial": "Погребение", "baptism": "Крещение",
    "christening": "Крещение", "residence": "Жительство", "occupation": "Занятие", "education": "Образование",
    "immigration": "Иммиграция", "emigration": "Эмиграция", "military service": "Воинская служба", "military": "Воинская служба",
    "divorce": "Развод", "engagement": "Помолвка", "census": "Перепись", "graduation": "Окончание учёбы",
    "retirement": "Выход на пенсию", "naturalization": "Натурализация", "will": "Завещание", "probate": "Утверждение завещания",
    "cremation": "Кремация", "adoption": "Усыновление", "confirmation": "Конфирмация", "first communion": "Первое причастие",
    "ordination": "Посвящение в сан", "title": "Титул", "religion": "Вероисповедание", "nationality": "Национальность",
    "property": "Имущество", "physical description": "Внешность", "description": "Описание", "fact": "Факт", "event": "Событие",
    "arrest": "Арест", "conviction": "Осуждение", "deportation": "Депортация", "exile": "Ссылка", "illness": "Болезнь",
    "marriage license": "Разрешение на брак", "marriage banns": "Оглашение брака", "marriage contract": "Брачный контракт",
    "marriage settlement": "Брачное соглашение", "separation": "Раздельное проживание", "annulment": "Аннулирование брака",
    "civil marriage": "Гражданский брак", "religious marriage": "Церковный брак", "church marriage": "Церковный брак",
    "civil": "гражданский", "religious": "церковный", "birth certificate": "Свидетельство о рождении",
    "death certificate": "Свидетельство о смерти", "marriage certificate": "Свидетельство о браке", "passport": "Паспорт",
    "awards": "Награды", "award": "Награда", "medal": "Медаль", "reward": "Награда", "rank": "Звание",
}


def ru_type(s):
    s = (s or "").strip()
    return TYPE_RU.get(re.sub(r"\s+", " ", s).lower(), s)


_ORDER_FIRST = {"BIRT", "CHR", "BAPM"}
_ORDER_LAST = {"DEAT", "CREM", "BURI"}
_PREFIX = [("INT", ""), ("ABT", "около "), ("CAL", "вычислено: "), ("EST", ""), ("BEF", "до "), ("AFT", "после ")]
_ONE = re.compile(r"^(?:(\d{1,2})\s+)?(?:([A-Za-z]{3})\s+)?(\d{3,4})(?:/\d{1,4})?$")


def _one(s):
    m = _ONE.match(s.strip())
    if not m:
        return None
    d, mon, y = m.group(1), m.group(2), int(m.group(3))
    mi = MON.get(mon.upper()) if mon else 0
    if mon and not mi:
        return None
    di = int(d) if d else 0
    if di and not mi:
        return None
    if mi and di:
        disp = "%d %s %d" % (di, MON_GEN[mi - 1], y)
    elif mi:
        disp = "%s %d" % (MON_NOM[mi - 1], y)
    else:
        disp = str(y)
    return disp, (y, mi, di)


def _parse_en(raw):
    """Дата в формате GEDCOM -> dict(disp, key, year, raw). key=(г,м,д) или None."""
    raw = (raw or "").strip()
    out = {"raw": raw, "disp": raw, "key": None, "year": None}
    if not raw:
        return out
    s, cal = raw, ""
    m = re.match(r"^@#D(\w+)@\s*(.*)$", s)
    if m:
        cal = " (юлианский)" if m.group(1).upper() == "JULIAN" else ""
        s = m.group(2)
    u = s.upper()
    m = re.match(r"^BET\s+(.+?)\s+AND\s+(.+)$", u)
    if m:
        a, b = _one(m.group(1)), _one(m.group(2))
        if a and b:
            return {"raw": raw, "disp": "между %s и %s%s" % (a[0], b[0], cal), "key": a[1], "year": a[1][0]}
    m = re.match(r"^FROM\s+(.+?)(?:\s+TO\s+(.+))?$", u)
    if m:
        a = _one(m.group(1))
        b = _one(m.group(2)) if m.group(2) else None
        if a and (b or not m.group(2)):
            disp = "с %s" % a[0] + (" по %s" % b[0] if b else "")
            return {"raw": raw, "disp": disp + cal, "key": a[1], "year": a[1][0]}
    m = re.match(r"^TO\s+(.+)$", u)
    if m and _one(m.group(1)):
        a = _one(m.group(1))
        return {"raw": raw, "disp": "по %s%s" % (a[0], cal), "key": a[1], "year": a[1][0]}
    pre, est = "", False
    for tag, word in _PREFIX:
        if u.startswith(tag + " "):
            pre, u, est = word, u[len(tag) + 1:], tag == "EST"
            break
    a = _one(u)
    if a:
        return {"raw": raw, "disp": pre + a[0] + cal + (" (?)" if est else ""), "key": a[1], "year": a[1][0]}
    return out


_RU_MON = {}
for _i, (_g, _n) in enumerate(zip(MON_GEN, MON_NOM), 1):
    _RU_MON[_g], _RU_MON[_n], _RU_MON[_n[:3]] = _i, _i, _i
_RU_PRE = (("около", "ABT"), ("примерно", "ABT"), ("ок.", "ABT"), ("ок", "ABT"), ("до", "BEF"), ("после", "AFT"), ("c", "ABT"))


def _prepare(raw):
    """Русская запись даты -> (запись в формате GEDCOM, признак «(?)»)."""
    s = raw.strip()
    unc = bool(re.search(r"\(\s*\?\s*\)|\?\s*$", s))
    s = re.sub(r"\(\s*\?\s*\)", " ", s).replace("?", " ")
    s = re.sub(r"(?<![\w])(?:года|год|г)\.?(?![\w])", " ", s, flags=re.I)
    s = re.sub(r"(\d{1,2})[./](\d{1,2})[./](\d{3,4})", lambda m: "%s %s %s" % (m.group(1), MON_EN[int(m.group(2)) - 1] if 1 <= int(m.group(2)) <= 12 else "?", m.group(3)), s)
    s = s.replace("~", " ABT ")
    words, out, pre = s.split(), [], ""
    for k, w in enumerate(words):
        lw = w.lower().strip(",;")
        if k == 0 and not pre:
            hit = [en for ru, en in _RU_PRE if lw == ru]
            if hit:
                pre = hit[0]
                continue
        if lw in _RU_MON:
            out.append(MON_EN[_RU_MON[lw] - 1])
        else:
            out.append(w.strip(",;"))
    return ((pre + " " if pre else "") + " ".join(out)).strip(), unc


def parse_date(raw):
    """-> dict(disp, key, year, raw). Понимает формат GEDCOM и русские записи (12 марта 1790 г., ок. 1850, 1929 (?) г.)."""
    ph = re.search(r"\s*\(([^()?]*[^()?\s][^()]*)\)\s*$", raw or "")   # «INT 8 JUN 1947 (по документу)»: пояснение в скобках
    if ph and (raw[:ph.start()]).strip():
        c = parse_date(raw[:ph.start()])
        if c["key"]:
            c["raw"], c["disp"] = raw.strip(), "%s (%s)" % (c["disp"], ph.group(1).strip())
            return c
    r = _parse_en(raw)
    if r["key"] or not (raw or "").strip():
        return r
    prep, unc = _prepare(raw)
    if prep and prep != raw.strip():
        r2 = _parse_en(prep)
        if r2["key"]:
            r2["raw"] = raw.strip()
            if unc:
                r2["disp"] += " (?)"
            return r2
    return r


def parse_name(node):
    v = node.value
    m = re.match(r"^(.*?)\s*/(.*?)/\s*(.*)$", v)
    given, surname, suffix = (m.group(1), m.group(2), m.group(3)) if m else (v, "", "")
    given = node.val("GIVN") or given
    surname = node.val("SURN") or surname
    suffix = node.val("NSFX") or suffix
    prefix = node.val("NPFX")
    disp = " ".join(x.strip() for x in (prefix, given, surname, suffix) if x.strip())
    return {"given": given.strip(), "surname": surname.strip(), "prefix": prefix, "suffix": suffix.strip(),
            "nick": node.val("NICK"), "type": node.val("TYPE"), "disp": disp or "(без имени)"}


def _prim(node):
    """Основное фото: _PRIM Y у ссылки или у файла внутри записи."""
    return node.val("_PRIM").upper() == "Y" or any(c.val("_PRIM").upper() == "Y" for c in node.children)


def _is_sort(node):
    """Служебная запись Webtrees «1 EVEN @M1@ / 2 TYPE _WT_OBJE_SORT»: порядок медиа, а не событие."""
    return node.tag == "EVEN" and node.val("TYPE").strip().upper() == "_WT_OBJE_SORT"


def _notes(node):
    return [c for c in node.children if c.tag in ("NOTE", "SNOTE")]


def _sort_name(s):
    return s.casefold().replace("ё", "е")


class Event:
    def __init__(self, tag, node, model, owner):
        self.tag = tag
        typ = node.val("TYPE")
        self.label = ru_type(typ) if (tag in ("EVEN", "FACT") and typ) else EVENTS.get(tag, tag)
        self.etype = "" if (tag in ("EVEN", "FACT") or ru_type(typ) == EVENTS.get(tag)) else ru_type(typ)
        self.value = node.value if not node.is_ref() and node.value.upper() != "Y" else ""
        self.date = parse_date(node.val("DATE"))
        self.place = model.place_for(node.val("PLAC"), node, owner, self)
        self.note = " ".join(model.note_text(n) for n in _notes(node) if model.note_text(n))
        self.cites = [model.cite(c, owner) for c in node.all("SOUR")]
        if self.date["raw"] and not self.date["key"]:
            model.problem("нераспознанная дата %r (%s)" % (self.date["raw"], owner))


class Person:
    def __init__(self, node, model):
        self.xref = node.xref
        self.id = model.make_id(node.xref)
        self.names = [parse_name(n) for n in node.all("NAME")] or [parse_name(gedcom.Node(1, None, "NAME", "", node.line))]
        if not node.all("NAME"):
            model.problem("человек %s без имени (строка %d)" % (self.id, node.line))
        self.sex = {"M": "m", "F": "f"}.get(node.val("SEX").upper()[:1], "u")
        self.famc, self.fams = [], []
        self.famc_x = [n.value for n in node.all("FAMC")]
        self.fams_x = [n.value for n in node.all("FAMS")]
        self.notes = [t for t in (model.note_text(n) for n in _notes(node)) if t]
        self.cites = [model.cite(c, self) for c in node.all("SOUR")]
        refs = []
        for n in node.all("OBJE"):
            f = model.objects.get(n.value) if n.is_ref() else n.val("FILE")
            refs.append((n.value if n.is_ref() else "", f, _prim(n) or (n.is_ref() and n.value in model.obj_prim)))
        order = [n.value for n in node.children if n.is_ref() and (n.tag == "_WT_OBJE_SORT" or _is_sort(n))]   # порядок, заданный в Webtrees
        refs.sort(key=lambda r: order.index(r[0]) if r[0] in order else len(order))
        self.media = [f for _, f, _p in refs if f]
        self.media_prim = next((f for _, f, pr in refs if f and pr), "")
        self.events = []
        for ch in node.children:
            if ch.tag in EVENTS and not _is_sort(ch):
                self.events.append(Event(ch.tag, ch, model, self))
        self.events.sort(key=lambda e: (0 if e.tag in _ORDER_FIRST else 2 if e.tag in _ORDER_LAST else 1,
                                        e.date["key"] or (9999, 0, 0)))

    def __str__(self):
        return "%s %s" % (self.id, self.name)

    @property
    def name(self):
        return self.names[0]["disp"]

    @property
    def surname(self):
        return self.names[0]["surname"]

    @property
    def given(self):
        return self.names[0]["given"]

    def event(self, *tags):
        for t in tags:
            for e in self.events:
                if e.tag == t:
                    return e
        return None

    @property
    def birth(self):
        return self.event("BIRT", "CHR", "BAPM")

    @property
    def death(self):
        return self.event("DEAT", "BURI", "CREM")

    def years(self):
        b, d = self.birth, self.death
        by = b.date["year"] if b and b.date["year"] else None
        dy = d.date["year"] if d and d.date["year"] else None
        return "%s–%s" % (by or "…", dy or "…")

    def sort_key(self):
        return (_sort_name(self.surname) or "я" * 3, _sort_name(self.given), self.id)


class Family:
    def __init__(self, node, model):
        self.xref = node.xref
        self.id = model.make_id(node.xref)
        self.husb_x, self.wife_x = node.val("HUSB"), node.val("WIFE")
        self.chil_x = [n.value for n in node.all("CHIL")]
        self.husb = self.wife = None
        self.children = []
        self.notes = [t for t in (model.note_text(n) for n in _notes(node)) if t]
        self.cites = [model.cite(c, self) for c in node.all("SOUR")]
        self.events = [Event(ch.tag, ch, model, self) for ch in node.children if ch.tag in EVENTS and not _is_sort(ch)]

    def __str__(self):
        return self.id

    @property
    def marriage(self):
        for e in self.events:
            if e.tag == "MARR":
                return e
        return None


class Place:
    def __init__(self, name, pid):
        self.name, self.id = name, pid
        self.uses = []          # (владелец, событие)
        self.lat = self.lon = None
        self.coord_src, self.coord_approx, self.coord_label = "", False, ""


class Source:
    def __init__(self, node, model):
        self.xref = node.xref
        self.id = model.make_id(node.xref)
        self.title = node.val("TITL") or node.val("ABBR") or "(без названия)"
        self.author, self.publ, self.text = node.val("AUTH"), node.val("PUBL"), node.val("TEXT")
        repo = node.get("REPO")
        self.repo = repo.val("CALN") or (repo.value if repo and not repo.is_ref() else "") if repo else ""
        self.cites = []         # (владелец, страница)


class Model:
    def __init__(self):
        self.persons, self.families, self.sources = {}, {}, {}
        self.places, self.problems, self.notes, self.objects = {}, [], {}, {}
        self.obj_prim = set()
        self.media_missing = set()      # ссылки на файлы из GEDCOM, которых нет в папке media
        self._xref, self._used, self._place_nodes = {}, set(), {}
        self._pkeys = {}        # название без регистра, ё и лишних пробелов -> место: «Москва» и «москва  » одно место

    def problem(self, text):
        self.problems.append(text)

    def make_id(self, xref):
        base = re.sub(r"[^A-Za-z0-9_-]", "_", (xref or "X").strip("@")) or "X"
        i, n = base, 2
        while i.lower() in self._used:
            i, n = "%s_%d" % (base, n), n + 1
        self._used.add(i.lower())
        return i

    def note_text(self, node):
        if node.is_ref():
            if node.value not in self.notes:
                self.problem("ссылка на несуществующую заметку %s" % node.value)
            return self.notes.get(node.value, "")
        return node.value.strip()

    def place_for(self, name, node, owner, event):
        name = " ".join(name.split())
        if not name:
            return None
        key = name.casefold().replace("ё", "е")
        p = self._pkeys.get(key)
        if p is None:
            p = self._pkeys[key] = self.places[name] = Place(name, "")
        pn = node.get("PLAC")
        mp = pn.get("MAP") if pn else None
        if mp and p.lat is None:
            p.lat, p.lon = _coord(mp.val("LATI")), _coord(mp.val("LONG"))
        p.uses.append((owner, event))
        return p

    def cite(self, node, owner):
        c = {"src": None, "page": node.val("PAGE"), "text": "" if node.is_ref() else node.value}
        if node.is_ref():
            c["src"] = node.value
        return c


def _coord(v):
    m = re.match(r"^([NSEW])?\s*(-?\d+(?:\.\d+)?)$", (v or "").strip(), re.I)
    if not m:
        return None
    x = float(m.group(2))
    return -x if (m.group(1) or "").upper() in ("S", "W") else x


def build(records):
    m = Model()
    for r in records:
        if r.tag in ("NOTE", "SNOTE") and r.xref:
            m.notes[r.xref] = r.value.strip()
        elif r.tag == "OBJE" and r.xref:
            m.objects[r.xref] = r.val("FILE")
            if _prim(r):
                m.obj_prim.add(r.xref)
    for r in records:
        if r.tag == "SOUR" and r.xref:
            s = Source(r, m)
            m.sources[r.xref] = s
    for r in records:
        if r.tag == "INDI" and r.xref:
            p = Person(r, m)
            m.persons[r.xref] = p
        elif r.tag == "FAM" and r.xref:
            m.families[r.xref] = Family(r, m)
    _link(m)
    ids = sorted(m.places.values(), key=lambda p: _sort_name(p.name))
    for i, p in enumerate(ids, 1):
        p.id = "P%d" % i
    return m


def _link(m):
    for p in m.persons.values():
        for x in p.famc_x:
            f = m.families.get(x)
            (p.famc.append(f) if f else m.problem("%s: FAMC ссылается на несуществующую семью %s" % (p, x)))
        for x in p.fams_x:
            f = m.families.get(x)
            (p.fams.append(f) if f else m.problem("%s: FAMS ссылается на несуществующую семью %s" % (p, x)))
    for f in m.families.values():
        f.husb = m.persons.get(f.husb_x) if f.husb_x else None
        f.wife = m.persons.get(f.wife_x) if f.wife_x else None
        for x, who in ((f.husb_x, "HUSB"), (f.wife_x, "WIFE")):
            if x and x not in m.persons:
                m.problem("%s: %s ссылается на несуществующего человека %s" % (f, who, x))
        for x in f.chil_x:
            c = m.persons.get(x)
            (f.children.append(c) if c else m.problem("%s: CHIL ссылается на несуществующего человека %s" % (f, x)))
    # GEDCOM часто хранит связь только с одной стороны (CHIL без FAMC, HUSB без FAMS): достраиваем вторую сторону, иначе человек пропадает из древа
    for f in m.families.values():
        for sp in (f.husb, f.wife):
            if sp and f not in sp.fams:
                sp.fams.append(f)
        for c in f.children:
            if f not in c.famc:
                c.famc.append(f)
    for p in m.persons.values():
        for f in p.famc:
            if p not in f.children:
                f.children.append(p)
    for owner in list(m.persons.values()) + list(m.families.values()):
        for c in _all_cites(owner):
            if c["src"]:
                s = m.sources.get(c["src"])
                if s:
                    s.cites.append((owner, c["page"]))
                else:
                    m.problem("%s: ссылка на несуществующий источник %s" % (owner, c["src"]))


def _all_cites(owner):
    yield from owner.cites
    for e in owner.events:
        yield from e.cites


def father(p):
    for f in p.famc:
        if f.husb:
            return f.husb
    return None


def mother(p):
    for f in p.famc:
        if f.wife:
            return f.wife
    return None
