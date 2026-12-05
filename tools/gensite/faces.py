"""Метки лиц из XMP: сопоставление имён с людьми, подтверждение, обрезка лиц для аватаров, очередь имён."""
import csv
import io
import os
import re
from collections import Counter

from . import model as _model, ruvnames, textio

ASPECT = 0.774            # соотношение сторон аватаров (ширина к высоте)
OK = {"подтверждено", "подтвердить", "ok", "да", "confirmed", "yes"}
OUT = {"отклонено", "нет", "вне родословной", "reject", "rejected", "no"}


def norm(s):
    s = (s or "").casefold().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def read_aliases(path):
    """name_aliases.csv: Имя в метке; ID; Коллекция; Статус (подтверждено или отклонено)."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    first = True
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("имя" in r[0].lower() or "name" in r[0].lower()):
            first = False
            continue
        first = False
        r = [x.strip() for x in r] + [""] * 4
        st = r[3].lower() or ("подтверждено" if r[1] else "отклонено")
        status = "ok" if st in OK else "out" if st in OUT else ""
        if status and r[0]:
            rows.append((norm(r[0]), r[1].strip("@ "), r[2], status))
    return rows


def raw_aliases(path):
    """Те же строки name_aliases.csv без разбора: [имя, ID, коллекция, статус словами, ключ имени]. Нужны очереди подтверждения, чтобы дописать решения к имеющимся."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    first = True
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("имя" in r[0].lower() or "name" in r[0].lower()):
            first = False
            continue
        first = False
        r = [x.strip() for x in r] + [""] * 4
        st = r[3].lower() or ("подтверждено" if r[1] else "отклонено")
        if r[0] and (st in OK or st in OUT):
            rows.append([r[0], r[1].strip("@ "), r[2], "подтверждено" if st in OK else "отклонено", norm(r[0])])
    return rows


RM = {"удалено", "удалить", "удален", "удалён", "delete", "remove", "rm"}


def path_key(s):
    return (s or "").replace("\\", "/").strip().strip("/").casefold()


def read_doc_links(path):
    """doc_links.csv: Файл; ID; Статус (подтверждено, отклонено или удалено). Возвращает [[файл, ID, статус словами, ключ пути]]."""
    rows = []
    if not path or not os.path.isfile(path):
        return rows
    first = True
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        if not r or not any(x.strip() for x in r):
            continue
        if first and ("файл" in r[0].lower() or "file" in r[0].lower()):
            first = False
            continue
        first = False
        r = [x.strip() for x in r] + [""] * 3
        st = r[2].lower() or "подтверждено"
        if r[0] and r[1] and (st in OK or st in OUT or st in RM):
            rows.append([r[0], r[1].strip("@ "), "подтверждено" if st in OK else "удалено" if st in RM else "отклонено", path_key(r[0])])
    return rows


def apply_doc_links(model, items, rev, links):
    """Решения из doc_links.csv: подтверждённый документ становится файлом человека, отклонённый убирается из предположений и привязок,
    удалённый ещё и теряет подчёркивание в тексте (model.doc_suppress: пары путь файла, ID человека).
    Возвращает (подтверждено, отклонено или удалено, список строк, для которых не найден файл или человек)."""
    by_id = {p.id: p for p in model.persons.values()}
    by_xref = {(p.xref or "").strip("@"): p for p in model.persons.values()}
    byk, byname = {}, {}
    for it in items:
        byk[path_key(it["path"])] = it
        byname.setdefault(it["name"].casefold(), []).append(it)
    ok = out = 0
    miss = []
    model.doc_suppress = set()
    for file, pid, st, key in links:
        it = byk.get(key)
        if it is None and len(byname.get(os.path.basename(file.replace("\\", "/")).casefold(), [])) == 1:
            it = byname[os.path.basename(file.replace("\\", "/")).casefold()][0]
        p = by_id.get(pid) or by_xref.get(pid)
        if not it or not p:
            miss.append("%s; %s" % (file, pid))
            continue
        for attr in ("doc_guess", "media_amb", "media_guess"):
            lst = getattr(p, attr, None)
            if lst and it in lst:
                lst.remove(it)
        if not hasattr(p, "media_items"):
            p.media_items = []
        r = rev.setdefault(it["path"], [])
        if st == "подтверждено":
            if it not in p.media_items:
                p.media_items.append(it)
            if p not in r:
                r.append(p)
            ok += 1
        else:
            if it in p.media_items:
                p.media_items.remove(it)
            if p in r:
                r.remove(p)
            if st == "удалено":
                model.doc_suppress.add((it["path"], p.id))
            out += 1
    return ok, out, miss


def doc_queue(model, items):
    """Документы, где имя человека найдено в тексте, но привязка не подтверждена: [{item, cands: [(человек, 'doc' или 'ini')]}].
    doc: имя и фамилия (предположение), ini: только инициалы (неоднозначно)."""
    q = {}
    for p in model.persons.values():
        mi = getattr(p, "media_items", [])
        for it in getattr(p, "doc_guess", []):
            if it not in mi:
                q.setdefault(it["path"], {"item": it, "cands": {}})["cands"][p.id] = (p, "doc")
        for it in getattr(p, "media_amb", []):
            if it not in mi:
                q.setdefault(it["path"], {"item": it, "cands": {}})["cands"].setdefault(p.id, (p, "ini"))
    rows = []
    for k in sorted(q, key=lambda x: (q[x]["item"].get("collection") or "", x.casefold())):
        c = sorted(q[k]["cands"].values(), key=lambda t: (t[1] != "doc", t[0].sort_key()))
        rows.append({"item": q[k]["item"], "cands": c})
    return rows


def _tokens(model):
    out = {}
    for p in model.persons.values():
        sets = []
        for n in p.names:
            s = set(norm("%s %s" % (n["given"], n["surname"])).split())
            if s:
                sets.append(s)
        out[p.id] = sets
    return out


# ---------- сопоставление имён: фамилия, имя, инициалы, отчество, имя отца по родословной ----------
_PATR_END = re.compile(r"(инична|ична|овна|евна|ович|евич|ьич|ич)$")
_SURN_END = (("ская", "ский"), ("цкая", "цкий"), ("ова", "ов"), ("ева", "ев"), ("ина", "ин"), ("ына", "ын"))
_TOK = re.compile(r"[^\W\d_]+\.?", re.U)


_SURN_CASE_OV = re.compile(r"^(.{2,}(?:ов|ев|ин|ын))(?:ой|ую|ым|ых|ом|у|е|ы)$")
_SURN_CASE_SK = re.compile(r"^(.{1,}ск)(?:ого|ому|им|ом|ой|ую|ие|их)$")


def skey(w):
    """Ключ фамилии: мужская и женская формы дают один ключ (Иванова -> иванов, Тверская -> тверской)."""
    w = norm(w).replace(" ", "")
    for f, m in _SURN_END:
        if w.endswith(f) and len(w) > len(f):
            return w[:-len(f)] + m
    m = _SURN_CASE_OV.match(w)                                 # падежи: Рыкову, Рыковым, Рыкове, Рыковой -> рыков
    if m:
        return m.group(1)
    m = _SURN_CASE_SK.match(w)                                 # Тверского, Тверскому, Тверским -> тверской
    if m:
        return m.group(1) + "ий"
    return w


_SURN_NOISE = re.compile(r"(?i)(?<![^\W\d_])(урожд(?:ённая|енная)?|рожд(?:ённая|енная)?|в\s+замужестве|дев(?:ичья)?)\.?(?![^\W\d_])")


def _forms_p(s):
    """Фамилии из записи -> [(форма, основная?)]. Основная: первая фамилия вне скобок («Рыкова» в «Рыкова (Петрова)»);
    девичья, фамилия из скобок, вторая запись NAME и части двойной фамилии неосновные."""
    s = _SURN_NOISE.sub(" ", s or "")
    parts = re.findall(r"\(([^)]*)\)", s)
    res, first = {}, True
    for chunk in [re.sub(r"\([^)]*\)", " ", s)] + parts:
        for f in re.split(r"[;,/]", chunk):
            f = re.sub(r"\s+", " ", f).strip(" .-")
            if f:
                res[f] = res.get(f, False) or first
                first = False
                for x in (f.split("-") if "-" in f else []):
                    if len(x) >= 2:
                        res.setdefault(x, False)
    return list(res.items())


def surname_forms(s):
    """Все фамилии из записи: «Рыкова (Петрова)» -> [Рыкова, Петрова] (в замужестве и девичья), «Иванова-Петрова» -> и по частям,
    пометки «урожд.», «в замужестве» отбрасываются."""
    return [f for f, _p in _forms_p(s)]


def is_patr(w):
    return len(w) >= 5 and bool(_PATR_END.search(w))


def patr_base(w):
    return _PATR_END.sub("", w)


def _pstem(x):
    return re.sub(r"[йьяаие]+$", "", norm(x).replace(" ", ""))


def _pstem(x):
    return re.sub(r"[йьяаие]+$", "", norm(x).replace(" ", ""))


def _near(a, b):
    """Слова различаются не больше чем на одну букву (замена, вставка, пропуск)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]


def patr_fits_father(patr, fathers):
    """Совпадает ли отчество с именем отца: по правилам образования (Михаил -> Михайлович, Юрий -> Юрьевич, Павел -> Павлович,
    Илья -> Ильич) и по основе слова с допуском в одну букву (Алексеевич -> Алексей, Васильевич -> Василий, Михайловна -> Михайло)."""
    pn = norm(patr).replace(" ", "")
    b = patr_base(pn)
    for f in fathers:
        f = norm(f)
        if not f:
            continue
        if pn in {x for sx in ("m", "f") for x in make_patrs(f, sx)}:
            return True
        sb, sf = _pstem(b), _pstem(f)
        if len(sf) >= 2 and sb == sf:
            return True
        if len(sb) >= 5 and len(sf) >= 5 and _near(sb, sf):
            return True
        st = re.sub(r"[йьяа]$", "", f)
        st2 = re.sub(r"е(?=[^аеёиоуыэюя]$)", "", st)
        for x in {st, st2}:
            if x and (b == x or (len(x) >= 3 and abs(len(b) - len(x)) <= 3 and (b.startswith(x) or x.startswith(b)))):
                return True
    return False


_PATR_SPECIAL = {"павел": ["павлович"], "лев": ["львович"], "михаил": ["михайлович"], "яков": ["яковлевич"], "пётр": ["петрович"], "петр": ["петрович"],
                 "дмитрий": ["дмитриевич", "дмитревич"], "георгий": ["георгиевич"], "геннадий": ["геннадиевич"], "василий": ["васильевич"], "юрий": ["юрьевич"],
                 "григорий": ["григорьевич"], "анатолий": ["анатольевич"], "виталий": ["витальевич"], "евгений": ["евгеньевич"], "аркадий": ["аркадьевич"],
                 "арсений": ["арсеньевич"], "валерий": ["валерьевич", "валериевич"], "игорь": ["игоревич"], "тимофей": ["тимофеевич"],
                 "гавриил": ["гаврилович"], "гаврила": ["гаврилович"], "даниил": ["данилович", "даниилович"], "данила": ["данилович"],
                 "терентий": ["терентьевич"], "мефодий": ["мефодьевич"], "леонтий": ["леонтьевич"], "прокофий": ["прокофьевич"]}


def make_patrs(fname, sex, keep_yo=False):
    """Отчества по имени отца (все употребительные написания): Юрий -> Юрьевич, Павел -> Павлович, Пётр -> Петрович.
    sex f: женские формы. keep_yo: оставить «ё» (для показа), иначе «е» (для поиска в текстах)."""
    f = ((fname or "").split() or [""])[0].casefold()
    if not keep_yo:
        f = norm(f)
    if not f:
        return []
    if f in _PATR_SPECIAL:
        res = list(_PATR_SPECIAL[f])
    elif f.endswith("ий"):
        res = [f[:-2] + "ьевич", f[:-2] + "иевич"]
    elif f.endswith(("ей", "ай", "ой", "уй", "ый")):
        res = [f[:-1] + "евич"]
    elif f.endswith(("й", "ь")):
        res = [f[:-1] + "евич"]
    elif f.endswith("я"):
        res = [f[:-1] + "ич"]
    elif f.endswith("а"):
        res = [f[:-1] + "ич"]
    elif f[-1] in "жчшщц":
        res = [f + "евич"]
    else:
        res = [f + "ович"]
    if sex == "f":
        fem = []
        for p in res:
            if p.endswith("ович"):
                fem.append(p[:-4] + "овна")
            elif p.endswith("евич"):
                fem.append(p[:-4] + "евна")
            elif p.endswith("ич"):
                fem += [p[:-2] + "ична", p[:-2] + "инична"]
        res = fem
    return list(dict.fromkeys(res))


def make_patr(fname, sex):
    """Основное отчество по имени отца (Пётр -> Петрович/Петровна)."""
    r = make_patrs(fname, sex)
    return r[0] if r else ""


def idents(model):
    """Для каждого человека: варианты имени (ключ фамилии, имя, отчество, основная фамилия?, выведенная?) и имена отцов (из родословной).
    Выведенные варианты (только для женщин): фамилия отца (девичья) и фамилии мужей (в замужестве), если их нет в записи;
    по ним привязка бывает только предположением."""
    out = {}
    for p in model.persons.values():
        fa = _model.father(p)
        fathers = []
        if fa:
            fathers = [norm(n["given"]).split()[0] for n in fa.names if norm(n["given"]).split()]
        vs, known = [], set()
        for ni, n in enumerate(p.names):
            g = norm(n["given"]).split()
            if not g:
                continue
            patr = g[1] if len(g) > 1 and is_patr(g[1]) else ""
            for sf, prim in _forms_p(n["surname"]):             # фамилия в замужестве и девичья: каждая даёт вариант имени
                sk = skey(sf)
                v = (sk, g[0], patr, bool(prim and ni == 0), False)
                known.add(sk)
                if sk and v not in vs:
                    vs.append(v)
        if p.sex == "f" and p.names:
            g = norm(p.names[0]["given"]).split()
            patr = g[1] if len(g) > 1 and is_patr(g[1]) else ""
            rel = [fa] if fa else []
            rel += [f.husb for f in p.fams if f.husb is not None and f.husb is not p]
            for r in rel:
                for rn in r.names:
                    for sf, _pr in _forms_p(rn["surname"]):
                        sk = skey(sf)
                        if g and sk and sk not in known:
                            known.add(sk)
                            vs.append((sk, g[0], patr, False, True))
        out[p.id] = {"vars": vs, "fathers": fathers, "sex": p.sex}
    return out


_PATR_OBL = ((re.compile(r"(ович|евич|ьич)(?:а|у|ем|е)$"), r"\1"), (re.compile(r"((?:ов|ев|ич)н)(?:ы|е|у|ой|ою)$"), r"\1а"))


def patr_nom(w):
    """Отчество в любом падеже -> именительный: «Михайловичу» -> михайлович, «Петровны» -> петровна. Остальные слова без изменений."""
    for rx, rep in _PATR_OBL:
        if rx.search(w):
            return rx.sub(rep, w)
    return w


def toks(text):
    """Строка -> [(слово, инициал?)]. «И. И. Иванов», «Иванов И.И.», «Иван Петрович Иванов»."""
    res = []
    for t in _TOK.findall((text or "").replace("_", " ")):
        w = norm(t.rstrip("."))
        if w:
            if len(w) >= 6:
                w = patr_nom(w)
            res.append((w, len(w) == 1))
    return res


def _match(tk, idn):
    """Насколько имя из токенов подходит человеку -> (балл, точно?). Балл: полное имя 3, отчество 2 (по записи или по имени отца), инициал 1;
    0: не подходит (несовпавшее полное имя или отчество исключает человека). ibest: балл по выведенной фамилии (отец, муж; не точно). pbest, pexact: то же только по основной фамилии (первая в записи, не девичья). Точно: совпали фамилия и ВСЕ инициалы человека
    (имя и, если оно известно по записи или по отцу, отчество), лишних слов нет."""
    best, exact, pbest, pexact, ibest = 0, False, 0, False, 0
    for sk, first, patr, prim, inf in idn["vars"]:
        si = next((i for i, (w, ini) in enumerate(tk) if not ini and skey(w) == sk), None)
        if si is None:
            continue
        rest = [t for i, t in enumerate(tk) if i != si]
        if not rest:
            continue
        sc, got_first, got_patr, bad, full_first, soft = 0, False, False, False, False, False
        sg = ruvnames.surname_gender(tk[si][0])
        pinit = {patr[0]} if patr else {f[0] for f in idn["fathers"] if f}
        for w, ini in rest:
            if ini:
                if not got_first and w == first[0]:
                    sc, got_first = sc + 1, True
                elif not got_patr and got_first and pinit and w in pinit:
                    sc, got_patr = sc + 1, True
                else:
                    bad = True
            elif is_patr(w):
                if got_patr:
                    bad = True
                elif patr:
                    bad, sc, got_patr = (w != patr), sc + 2, True
                elif idn["fathers"]:
                    if patr_fits_father(w, idn["fathers"]):
                        sc, got_patr = sc + 2, True
                    else:
                        bad = True
                else:
                    got_patr = True                                 # отчество проверить не с чем: не повышает и не исключает
            elif not got_first and ruvnames.name_eq(w, first):
                ne = ruvnames.name_eq(w, first)
                if ne == 1 and sg and w in ruvnames.nominative and idn.get("sex") in ("m", "f") and sg != idn["sex"]:
                    bad = True                                      # «Саша Иванова» не Александр Иванов: форма фамилии женская
                else:
                    sc, got_first, full_first, soft = sc + 3, True, ne == 2, soft or ne == 1
            else:
                bad = True
            if bad:
                break
        if inf:                                                     # выведенная фамилия: только полное имя, только предположение
            if not bad and full_first:
                ibest = max(ibest, sc)
            continue
        if not bad and got_first:
            best = max(best, sc)
            # все инициалы: отчество названо в тексте либо проверять нечего; либо имя названо полностью, а отчество известно и не противоречит отцу
            ex = got_patr or not (patr or idn["fathers"]) or (full_first and (not patr or not idn["fathers"] or patr_fits_father(patr, idn["fathers"])))
            ex = ex and not soft                                    # уменьшительное имя («Миша» для Михаила): только предположение
            exact = exact or bool(ex)
            if prim:
                pbest = max(pbest, sc)
                pexact = pexact or bool(ex)
    return best, exact, pbest, pexact, ibest


def score(tk, idn):
    return _match(tk, idn)[0]


def _is_surname_like(w):
    return w.casefold().endswith(("ов", "ова", "ев", "ева", "ёв", "ёва", "ин", "ина", "ын", "ына", "ский", "ская", "цкий", "цкая", "ой", "ая", "ых", "их", "ян", "ко", "ук", "юк"))


_PAREN = re.compile(r"([^\W\d_]+(?:-[^\W\d_]+)*)\s*\(([^)]*)\)", re.U)
_HYPH = re.compile(r"([^\W\d_]{2,})-([^\W\d_]{2,})", re.U)


def label_variants(text):
    """Варианты написания метки: «Рыкова (Петрова) Ольга Владимировна» -> «Рыкова Ольга Владимировна» и «Петрова Ольга Владимировна»;
    «Иванова-Петрова Мария» -> слитно, «Иванова Мария», «Петрова Мария»; пометки «урожд.» убираются."""
    t = _SURN_NOISE.sub(" ", (text or "").replace("_", " "))
    vs = [t]
    for _ in range(3):
        nxt = []
        for v in vs:
            mm = _PAREN.search(v)
            if not mm:
                nxt.append(v)
                continue
            nxt.append(v[:mm.start()] + mm.group(1) + v[mm.end():])
            for inner in re.split(r"[;,/]", mm.group(2)):
                if inner.strip():
                    nxt.append(v[:mm.start()] + inner.strip() + v[mm.end():])
        vs = nxt
    out = []
    for v in (re.sub(r"\([^)]*\)", " ", x) for x in vs):
        mm = _HYPH.search(v)
        if mm and _is_surname_like(mm.group(1)) and _is_surname_like(mm.group(2)):
            for rep in (mm.group(1) + mm.group(2), mm.group(1), mm.group(2)):
                out.append(v[:mm.start()] + rep + v[mm.end():])
        else:
            out.append(v)
    return list(dict.fromkeys(out))[:12]


def _scores(text, ids):
    """{ID: [балл, точно?, балл по основной фамилии, точно по основной?, число совпавших написаний метки, балл по выведенной фамилии]}.
    Если в метке две фамилии, выигрывают те, кому подошли обе. Если есть люди, у которых имя и фамилия совпали по основной
    фамилии, люди, подошедшие только по другой (девичьей, из скобок) фамилии, отбрасываются."""
    res = {}
    for t in label_variants(text):
        tk = toks(t)
        if len(tk) < 2:
            continue
        for pid, idn in ids.items():
            b, e, pb, pe, ib = _match(tk, idn)
            if not (b or ib):
                continue
            o = res.get(pid)
            if o is None:
                res[pid] = [b, e, pb, pe, 1, ib]
            else:
                o[0], o[1], o[2], o[3], o[4], o[5] = max(o[0], b), o[1] or e, max(o[2], pb), o[3] or pe, o[4] + 1, max(o[5], ib)
    if any(v[0] for v in res.values()):                       # есть совпадения по записанным фамилиям: выведенные не предлагаются
        res = {k: v for k, v in res.items() if v[0]}
    else:                                                     # только по фамилии отца или мужа: предположение
        res = {k: [v[5], False, 0, False, v[4], v[5]] for k, v in res.items()}
    if res:
        mx = max(v[4] for v in res.values())
        if mx > 1:
            res = {k: v for k, v in res.items() if v[4] == mx}
        if any(v[2] for v in res.values()):
            res = {k: [v[2], v[3], v[2], v[3], v[4], 0] for k, v in res.items() if v[2]}
    return res


def match_all(text, ids):
    """Все люди, которым подходит имя text -> ({ID: (балл, точно?)}); только с баллом больше 0."""
    return {pid: (v[0], v[1]) for pid, v in _scores(text, ids).items()}


def exact_person(text, ids):
    """ID человека, если имя text подходит ему точно: совпали фамилия и все инициалы, и в родословной нет никого,
    кому это имя подошло бы тоже (тёзки, в том числе по одним инициалам). Иначе None."""
    r = match_all(text, ids)
    if len(r) == 1:
        pid, (_sc, ex) = next(iter(r.items()))
        if ex:
            return pid
    return None


def best_persons(text, ids):
    """Люди, которым лучше всего подходит имя text -> (ID с наибольшим баллом, балл)."""
    r = _scores(text, ids)
    if not r:
        return [], 0
    top = max(v[0] for v in r.values())
    return [pid for pid, v in r.items() if v[0] == top], top


def folder_map(model, items, ids=None):
    """Имя папки = архив человека. Для каждого файла: люди, чьё имя совпало с именем любой папки на пути.
    -> {путь файла: [(ID, однозначно?, точно?)]}. Точно: фамилия и все инициалы совпали, тёзок нет (exact_person)."""
    ids = ids or idents(model)
    cache, out = {}, {}
    for it in items:
        parts = it["path"].split("/")[:-1]
        found = []
        for d in parts:
            if d not in cache:
                pids, top = best_persons(d, ids)
                cache[d] = (pids, top, exact_person(d, ids))
            pids, top, ex = cache[d]
            for pid in pids:
                if not any(x[0] == pid for x in found):
                    found.append((pid, len(pids) == 1, ex == pid))
        if found:
            out[it["path"]] = found
    return out


def crop(face, W, H):
    """Прямоугольник аватара вокруг лица -> (масштаб %, смещение x %, смещение y %) для CSS background."""
    if not (W and H and face.get("w")):
        return None
    fw, fh = face["w"] * W, face["h"] * H
    cx, cy = (face["x"] + face["w"] / 2) * W, (face["y"] + face["h"] / 2) * H
    ch = max(fh * 2.6, fw * 1.9 / ASPECT)
    cw = ch * ASPECT
    if cw > W:
        cw, ch = W, W / ASPECT
    if ch > H:
        ch, cw = H, H * ASPECT
    x0 = min(max(cx - cw / 2, 0), W - cw)
    y0 = min(max(cy + 0.12 * ch - ch / 2, 0), H - ch)
    return (round(W / cw * 100, 2), round(x0 / (W - cw) * 100, 2) if W > cw else 0, round(y0 / (H - ch) * 100, 2) if H > ch else 0)


def apply(model, items, rev, aliases, show_unconfirmed=True, folders=None):
    """Сопоставляет имена из меток с людьми. Возвращает список имён (для страницы и очереди подтверждения).
    folders: результат folder_map: если имя в метке подходит нескольким людям, а один из них назван именем папки файла, выбирается он."""
    by_id = {p.id: p for p in model.persons.values()}
    by_xref = {(p.xref or "").strip("@"): p for p in model.persons.values()}
    ids = idents(model)
    folders = folders or {}
    names, cache = {}, {}

    def resolve(name, coll, path=""):
        n = norm(name)
        for an, pid, col, st in aliases:
            if an == n and (not col or col.casefold() == coll.casefold()):
                p = by_id.get(pid) or by_xref.get(pid)
                return (p.id, "подтверждено", []) if st == "ok" and p else (None, "вне родословной", [])
        key = (n, coll, path if path in folders else "")
        if key in cache:
            return cache[key]
        cand, _top = best_persons(name, ids)
        res = (None, "не сопоставлено", [])
        if len(cand) > 1:                                   # тёзки: подсказка от имени папки
            fp = [x[0] for x in folders.get(path, []) if x[0] in cand]
            if len(fp) == 1:
                cand = fp
        if len(cand) == 1:
            res = (cand[0], "подтверждено" if exact_person(name, ids) == cand[0] else "предположение", cand)   # точно: фамилия и все инициалы, тёзок нет
        elif cand:
            res = (None, "неоднозначно", cand)
        cache[key] = res
        return res

    for it in items:
        for f in it["faces"]:
            pid, status, cand = resolve(f["name"], it["collection"], it["path"])
            f["pid"], f["status"], f["cand"] = pid, status, cand
            n = names.setdefault(norm(f["name"]), {"name": f["name"], "variants": Counter(), "items": [], "pid": pid, "status": status, "cand": cand, "colls": set()})
            n["variants"][f["name"]] += 1
            n["items"].append((it, f))
            n["colls"].add(it["collection"])
            if pid and (status == "подтверждено" or show_unconfirmed):
                p = by_id[pid]
                if not hasattr(p, "media_guess"):
                    p.media_guess = []
                lst = p.media_items if status == "подтверждено" else p.media_guess     # предположения: отдельный раздел
                if it not in p.media_items and it not in p.media_guess:
                    lst.append(it)
                    rev.setdefault(it["path"], []).append(p)
            elif status == "неоднозначно" and show_unconfirmed:                         # тёзки: файл в разделе «Неоднозначно» у каждого кандидата
                for c in cand:
                    p = by_id.get(c)
                    if p is not None:
                        if not hasattr(p, "media_amb"):
                            p.media_amb = []
                        if it not in p.media_items and it not in p.media_amb:
                            p.media_amb.append(it)
    for n in names.values():
        n["name"] = n["variants"].most_common(1)[0][0]
    # аватар из лица для тех, у кого нет фото в GEDCOM
    best = {}
    for n in names.values():
        for it, f in n["items"]:
            if f.get("pid") and f["x"] is not None and it["w"] and it["h"] and (f["status"] == "подтверждено" or show_unconfirmed):
                score = (f["status"] == "подтверждено", f["w"] * f["h"])
                if f["pid"] not in best or score > best[f["pid"]][0]:
                    best[f["pid"]] = (score, it, f)
    for pid, (_, it, f) in best.items():
        p = by_id[pid]
        if not getattr(p, "portrait", None):
            c = crop(f, it["w"], it["h"])
            if c:
                p.crop = (it["path"],) + c
    return sorted(names.values(), key=lambda n: (-len(n["items"]), n["name"].casefold()))


def _ext_initial(pr, sf, ini):
    """В тексте после пары «фамилия + инициал» (в любом порядке) есть ещё инициал или отчество: проверить его не с чем."""
    for t in pr:
        if len(t) != 3:
            continue
        for pair, extra in (((t[0], t[1]), t[2]), ((t[1], t[2]), t[0])):
            if pair in ((sf, ini), (ini, sf)) and (extra.endswith("init") or is_patr(extra)):
                return True
    return False


def doc_mentions(model, items, pairs, rev=None):
    """Документы, где встречается имя человека рядом с фамилией (в любом порядке): p.doc_guess.
    Полное имя, имя с отчеством (в записи или по имени отца в родословной): предположение. Только инициалы («Иванов И. И.»): p.media_amb.
    Точно: совпали фамилия и все инициалы человека (имя и известное отчество), и в родословной нет тёзки с теми же инициалами:
    файл становится подтверждённым (p.media_items, rev).
    pairs: путь файла -> множество пар и троек соседних слов (нормализованных, инициалы с суффиксом init).
    Возвращает (число предположений и неоднозначных, число точных привязок)."""
    n = ne = 0
    byp = {it["path"]: it for it in items}
    # человек -> (ключи фамилий, инициал имени, инициалы известных отчеств, отчества известны?)
    info, bucket = {}, {}
    for p in model.persons.values():
        fa = _model.father(p)
        fnames = [norm(x["given"]).split()[0] for x in fa.names if norm(x["given"]).split()] if fa else []
        sks, fin, pin, pk = set(), set(), set(), False
        for nm in p.names:
            g = norm(nm["given"]).split()
            if not g:
                continue
            for sfn in surname_forms(nm["surname"]):
                sn = norm(sfn)
                if sn:
                    sks.add(skey(sn))
            fin.add(g[0][0])
            pts = {g[1]} if len(g) > 1 and is_patr(g[1]) else {x for f in fnames if f for x in make_patrs(f, p.sex)}
            for pt in pts:
                if pt:
                    pin.add(pt[0])
                    pk = True
        info[p.id] = (sks, fin, pin, pk)
        for sk in sks:
            for fi in fin:
                bucket.setdefault((sk, fi), []).append(p.id)

    def has_namesake(pid, strict=False):
        """Другой человек с той же фамилией (любой из форм) и тем же инициалом имени, у которого отчество совпадает по инициалу или неизвестно;
        strict: любой с такой фамилией и инициалом имени (текст без отчества их не различает)."""
        sks, fin, pin, pk = info[pid]
        for sk in sks:
            for fi in fin:
                for q in bucket.get((sk, fi), ()):
                    if q != pid and (strict or not pk or not info[q][3] or pin & info[q][2]):
                        return True
        return False

    for p in model.persons.values():
        strong, weak, ex_s, ex_w, rx_s = set(), set(), set(), set(), set()
        pknown = info[p.id][3]
        if not hasattr(p, "media_items"):
            p.media_items = []
        fa = _model.father(p)
        fnames = [norm(x["given"]).split()[0] for x in fa.names if norm(x["given"]).split()] if fa else []
        for nm in p.names:
            g = norm(nm["given"]).split()
            patr_rec = g[1] if len(g) > 1 and is_patr(g[1]) else ""
            for sfn in surname_forms(nm["surname"]):
                sn = norm(sfn)
                if not g or not sn or len(g[0]) < 2 or len(sn) < 2 or " " in sn:
                    continue
                forms = {sn, skey(sn)}
                if sn.endswith(("ов", "ев", "ин", "ын", "ский", "цкий")) or sn.endswith(("ова", "ева", "ина", "ына", "ская", "цкая")):
                    forms |= {sn + "а", sn[:-1] if sn.endswith("а") else sn}
                patrs = {patr_rec} if patr_rec else {x for f in fnames if f for x in make_patrs(f, p.sex)}
                consist = bool(patrs) and (not patr_rec or not fnames or patr_fits_father(patr_rec, fnames))
                ini = g[0][0] + "init"
                for sf in forms:
                    strong |= {(g[0], sf), (sf, g[0])}
                    weak |= {(sf, ini), (ini, sf)}
                    if not pknown:
                        ex_s |= {(g[0], sf), (sf, g[0])}
                        ex_w |= {(sf, ini), (ini, sf)}
                    elif consist:                                   # полное имя и фамилия без отчества: отчество известно и не противоречит отцу
                        rx_s |= {(g[0], sf), (sf, g[0])}
                    for pt in patrs:
                        if pt:
                            strong |= {(g[0], pt, sf), (sf, g[0], pt)}
                            weak |= {(sf, ini, pt[0] + "init"), (ini, pt[0] + "init", sf)}      # порядок строгий: инициал имени, затем отчества («М.Д.» не то же, что «Д.М.»)
                            ex_s |= {(g[0], pt, sf), (sf, g[0], pt)}
                            ex_w |= {(sf, ini, pt[0] + "init"), (ini, pt[0] + "init", sf)}
        if not (strong or weak):
            continue
        strict = None
        sure = None                                   # есть ли тёзка: считаем лениво, только если нашлось точное совпадение
        for path, pr in pairs.items():
            it = byp.get(path)
            if not it or it in p.media_items:
                continue
            hit_s, hit_w = not ex_s.isdisjoint(pr), not ex_w.isdisjoint(pr)
            hit_r = not hit_s and not rx_s.isdisjoint(pr)
            if hit_s or hit_w or hit_r:
                if sure is None:
                    sure = not has_namesake(p.id)
                if hit_r and strict is None:
                    strict = not has_namesake(p.id, True)
                ok = strict if hit_r else sure
                if ok and not hit_s and not hit_r and not pknown:   # только инициал имени, а в тексте есть ещё инициал: все инициалы не проверить
                    ok = not any(_ext_initial(pr, a, b) for a, b in ex_w)
                if ok:
                    p.media_items.append(it)
                    if rev is not None and p not in rev.setdefault(path, []):
                        rev[path].append(p)
                    ne += 1
                    continue
            if not hasattr(p, "doc_guess"):
                p.doc_guess = []
            if not hasattr(p, "media_amb"):
                p.media_amb = []
            if not strong.isdisjoint(pr):
                if it not in p.doc_guess:
                    p.doc_guess.append(it)
                    n += 1
            elif not weak.isdisjoint(pr) and it not in p.media_amb:
                p.media_amb.append(it)
                n += 1
    return n, ne


def folder_guess(model, items, rev, folders):
    """Имя папки = архив человека: человек добавляется к персонам файла, но только в карточке файла (rev), даже при точном совпадении.
    На страницы медиа и в блоки «Фото и документы» людей такие файлы не попадают. Только однозначные совпадения."""
    by_id = {p.id: p for p in model.persons.values()}
    n = 0
    for path, found in folders.items():
        for pid, sure, _exact in found:
            p = by_id.get(pid)
            if sure and p is not None and p not in rev.setdefault(path, []):
                rev[path].append(p)
                n += 1
    return n


def full_name(p):
    """Имя человека с отчеством: из записи, а если его там нет, но в родословной есть отец, то по имени отца (Юрий -> Юрьевич)."""
    n = p.names[0]
    g = (n["given"] or "").split()
    if not g or any(is_patr(norm(w)) for w in g[1:]) or p.sex not in ("m", "f"):
        return p.name
    fa = _model.father(p)
    fn = next((x["given"].split()[0] for x in (fa.names if fa else []) if (x["given"] or "").split()), "")
    pt = (make_patrs(fn, p.sex, True) or [""])[0]
    if not pt:
        return p.name
    g.insert(1, pt.capitalize())
    return " ".join(x.strip() for x in (n["prefix"], " ".join(g), n["surname"], n["suffix"]) if x and x.strip())


def queue_rows(model, names):
    by_id = {p.id: p for p in model.persons.values()}
    rows = []
    for n in names:
        if n["status"] == "подтверждено":
            continue
        cand = [by_id[c] for c in n["cand"] if c in by_id]
        rows.append([n["name"], len(n["items"]), n["status"], " ".join(c.id for c in cand),
                     "; ".join("%s (%s)" % (c.name, c.years()) for c in cand), ", ".join(sorted(x for x in n["colls"] if x)),
                     n["items"][0][0]["path"]])
    return rows


# ---------- Привязка файлов к людям по названию файла и по идентификатору в названии ----------
_IDTOK = re.compile(r"(?<![A-Za-z0-9])@?([A-Za-z]{1,3})_?0*(\d{1,9})@?(?![A-Za-z0-9])")


def _id_index(model):
    per, fam = {}, {}
    for d, store in ((per, model.persons), (fam, model.families)):
        for o in store.values():
            m = re.match(r"^([A-Za-z]+)_?0*(\d+)$", o.id)
            if m:
                d[(m.group(1).lower(), int(m.group(2)))] = o
    return per, fam


def _name_hits(stem, bysk, cache):
    """Имена людей внутри названия файла («О М.Д.Рыков», «Статья о Салыкина.О.Т»): окна из 2–4 слов вокруг фамилии, сначала самые длинные.
    -> ({ID: балл} точные совпадения, {ID: балл} остальные)"""
    words = _TOK.findall(stem.replace("_", " "))
    exact, weak = {}, {}
    for k, w in enumerate(words):
        sk = skey(norm(w.rstrip(".")))
        sub = bysk.get(sk)
        if not sub or len(norm(w.rstrip("."))) < 3:
            continue
        for ln in (4, 3, 2):
            hit = False
            for i in range(max(0, k - ln + 1), min(k, len(words) - ln) + 1):
                text = " ".join(words[i:i + ln])
                if (text, sk) not in cache:
                    cache[(text, sk)] = match_all(text, sub)
                for pid, (sc, ex) in cache[(text, sk)].items():
                    if ex:
                        exact[pid] = max(exact.get(pid, 0), sc)
                        hit = True
                    else:
                        weak[pid] = max(weak.get(pid, 0), sc)
            if hit:
                break
    return exact, weak


def name_map(model, items, ids=None):
    """Название файла (без расширения) -> люди. Фото не трогаем.
    conf: идентификатор персоны или семьи в названии («Семья Петровы.F0002.kml»: муж, жена и дети) и имя, подошедшее точно
    (фамилия и все инициалы, «О М.Д.Рыков.txt»). card: единственный лучший кандидат без точного совпадения: только в карточке файла.
    -> {путь файла: {"conf": [ID], "card": [ID]}}"""
    ids = ids or idents(model)
    per, fam = _id_index(model)
    bysk, cache, out = {}, {}, {}
    for pid, d in ids.items():
        for v in d["vars"]:
            bysk.setdefault(v[0], {})[pid] = d
    for it in items:
        if it["type"] == "photo":
            continue
        stem = os.path.splitext(it["name"])[0]
        conf, card = [], []
        for m in _IDTOK.finditer(stem):
            k = (m.group(1).lower(), int(m.group(2)))
            for o in ([per[k]] if k in per else [x for x in [fam[k].husb, fam[k].wife] + list(fam[k].children) if x] if k in fam else []):
                if o.id not in conf:
                    conf.append(o.id)
        exact, weak = _name_hits(stem, bysk, cache)
        for pid in exact:
            if pid not in conf:
                conf.append(pid)
        if not exact and weak:
            top = max(weak.values())
            best = [pid for pid, v in weak.items() if v == top]
            if len(best) == 1 and best[0] not in conf:
                card.append(best[0])
        if conf or card:
            out[it["path"]] = {"conf": conf, "card": card}
    return out


def name_guess(model, items, rev, nmap):
    """Применяет name_map: conf попадают в p.media_items и rev, card только в rev (карточка файла). Возвращает число новых привязок."""
    by_id = {p.id: p for p in model.persons.values()}
    byp = {it["path"]: it for it in items}
    n = 0
    for path, e in nmap.items():
        it = byp.get(path)
        for key in ("conf", "card"):
            for pid in e[key]:
                p = by_id.get(pid)
                if p is None or it is None:
                    continue
                lst = rev.setdefault(path, [])
                if p not in lst:
                    lst.append(p)
                    n += 1
                if key == "conf":
                    if not hasattr(p, "media_items"):
                        p.media_items = []
                    if it not in p.media_items:
                        p.media_items.append(it)
    return n
