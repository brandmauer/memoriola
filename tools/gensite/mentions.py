"""Подсветка персоналий и слов родства в текстах документов (окно просмотра файла).

Имена людей из родословной получают метку <span class="pnm px|pg|pa">: x точное совпадение (фамилия и все инициалы, тёзок нет),
g предположение (один подходящий человек), a неоднозначно (несколько). Слова родства («брат», «свекровь», «золовка») получают
метку <span class="pkn">: в окне показываются родственники из родословной, определённые от людей, к которым привязан документ
(или от точно названных в тексте). При наведении курсора JavaScript показывает окно со ссылками на страницы людей.
Только стандартная библиотека.
"""
import html as _html
import json
import re

from . import faces, kinrules, ruvnames

_WORD = re.compile(r"[^\W\d_]+\.?", re.U)
_TAG = re.compile(r"(<[^>]*>)")
_SKIP = {"a", "code", "pre", "script", "style", "button"}
MAX_CAND = 10          # сколько кандидатов показывает окно
MAX_SURNAME = 12       # одна фамилия без имени подсвечивается, если в родословной с ней не больше стольких людей
MAX_ANCHORS = 3        # документ привязан к большему числу людей: родство от них не определяется


def _alt(*forms):
    return "(?:%s)" % "|".join(forms)


# слово родства -> (подпись, регулярное выражение форм). Падежи и числа задаются окончаниями.
_E = r"(?:а|у|ом|е|ы|ов|ам|ами|ах|я|ей|ям|ями|ях|и|ю|ою|ью|ей|ем|ём)?"
KIN = [
    ("свёкор", r"(?:свёкр|свекр|свёкор|свекор)(?:а|у|ом|е|ы|ов|ам|ами|ах)?"), ("свекровь", r"свёкров\w*|свекров\w*"),
    ("тесть", r"тест(?:ь|я|ю|ем|е)"), ("тёща", r"тёщ\w*|тещ\w*"),
    ("деверь", r"девер\w*"), ("золовка", r"золовк\w*"), ("шурин", r"шурин\w*"), ("свояченица", r"свояченц\w*|свояченниц\w*"), ("свояк", r"свояк\w*"),
    ("зять", r"зят\w*"), ("невестка", r"невестк\w*|сноха\w*|снох\w*"),
    ("двоюродный брат", r"(?:двоюродн|троюродн)\w+\s+брат\w*|братан\w*"), ("двоюродная сестра", r"(?:двоюродн|троюродн)\w+\s+сестр\w*"),
    ("брат", r"брат(?:а|у|ом|е|ья|ьев|ьям|ьями|ьях|ец|ца|цу|цем|ик|ика|ишка|ишки|ишку)?"),
    ("сестра", r"сестр(?:а|ы|е|у|ой|ою|ёнк\w*|енк\w*|ицы|иц|ицу|ицей|ичк\w*)?|сёстр\w*|сестёр|сестрам\w*"),
    ("мать", r"мать|матери|матерью|мама\w*|мамы|маме|маму|мамой|матушк\w*|маменьк\w*"),
    ("отец", r"отец|отца|отцу|отцом|отце|папа\w*|папы|папе|папу|папой|батюшк\w*|батя|бати|бате|батю|батей|тятя|тяти"),
    ("родители", r"родител\w*"),
    ("сын", r"сын(?:а|у|ом|е|ов|ам|ами|ах|ья|ьев|овья|овей)?|сынок|сынка|сынку|сыночек|сыночк\w*"),
    ("дочь", r"дочь|дочери|дочерью|дочк\w*|дочур\w*|дочер\w*"),
    ("дети", r"дет(?:и|ей|ям|ями|ях)|ребёнок|ребенок|ребёнк\w*|ребенк\w*"),
    ("дед", r"дед(?:а|у|ом|е|ушк\w*)?|дед"), ("бабушка", r"бабушк\w*|бабк\w*|баба|бабы|бабе|бабу|бабой"),
    ("прадед", r"прадед\w*"), ("прабабушка", r"прабабк\w*|прабабушк\w*"),
    ("внук", r"внук(?:а|у|ом|е|и|ов|ам|ами|ах)?"), ("внучка", r"внучк\w*|внучат\w*"), ("правнук", r"правнук\w*|правнучк\w*"),
    ("дядя", r"дяд(?:я|е|ю|ей|ёй)|дядь\w*|дядюшк\w*"), ("тётя", r"тёт(?:я|е|ю|ей|ёй|к\w*)|тет(?:я|е|ю|ей|к\w*)|тётушк\w*"),
    ("племянник", r"племянник\w*"), ("племянница", r"племянниц\w*"),
    ("муж", r"муж(?:а|у|ем|е|ья|ей|ьям)?"), ("жена", r"жен(?:а|ы|е|у|ой|ою)|жён(?:ы|ам)|супруг\w*"),
    ("отчим", r"отчим\w*"), ("мачеха", r"мачех\w*"), ("пасынок", r"пасынк\w*|пасынок"), ("падчерица", r"падчериц\w*"),
    ("вдова", r"вдов(?:а|ы|е|у|ой|ою)|вдовец|вдовц\w*"),
    ("сват", r"сват\w*"), ("крёстный", r"крёстн\w*|крестн\w*|кум(?:а|у|ом|е)?|кумов\w*"),
]
_KIN_RX = [(lab, re.compile(r"(?<![^\W\d_])(?:%s)(?![^\W\d_])" % pat, re.I | re.U)) for lab, pat in KIN]


# ---------- родственники из родословной ----------
def _uniq(seq):
    out, seen = [], set()
    for x in seq:
        if x is not None and x.id not in seen:
            seen.add(x.id)
            out.append(x)
    return out


def parents(p):
    return _uniq(x for f in p.famc for x in (f.husb, f.wife))


def siblings(p):
    return _uniq(c for f in p.famc for c in f.children if c is not p)


def kids(p):
    return _uniq(c for f in p.fams for c in f.children)


def spouses(p):
    return _uniq((f.wife if f.husb is p else f.husb) for f in p.fams)


def _sx(lst, sex):
    return [x for x in lst if x.sex == sex]


def _flat(fn, lst):
    return _uniq(y for x in lst for y in fn(x))


def relatives(label, p):
    """Люди из родословной, которых слово родства label называет от человека p. Пустой список: не определено."""
    sx = p.sex
    par, sib, kd, sp = parents(p), siblings(p), kids(p), spouses(p)
    gp = _flat(parents, par)
    if label == "мать":
        return _sx(par, "f")
    if label == "отец":
        return _sx(par, "m")
    if label == "родители":
        return par
    if label == "брат":
        return _sx(sib, "m")
    if label == "сестра":
        return _sx(sib, "f")
    if label == "сын":
        return _sx(kd, "m")
    if label == "дочь":
        return _sx(kd, "f")
    if label == "дети":
        return kd
    if label == "дед":
        return _sx(gp, "m")
    if label == "бабушка":
        return _sx(gp, "f")
    if label == "прадед":
        return _sx(_flat(parents, gp), "m")
    if label == "прабабушка":
        return _sx(_flat(parents, gp), "f")
    gk = _flat(kids, kd)
    if label == "внук":
        return _sx(gk, "m")
    if label == "внучка":
        return _sx(gk, "f")
    if label == "правнук":
        return _flat(kids, gk)
    ps = _flat(siblings, par)
    if label == "дядя":
        return _sx(ps, "m")
    if label == "тётя":
        return _sx(ps, "f")
    nep = _flat(kids, sib)
    if label == "племянник":
        return _sx(nep, "m")
    if label == "племянница":
        return _sx(nep, "f")
    cous = _flat(kids, ps)
    if label == "двоюродный брат":
        return _sx(cous, "m")
    if label == "двоюродная сестра":
        return _sx(cous, "f")
    if label == "муж":
        return _sx(sp, "m")
    if label == "жена":
        return _sx(sp, "f")
    sps = _flat(siblings, sp)
    if label == "свёкор":
        return _sx(_flat(parents, sp), "m") if sx != "m" else []
    if label == "свекровь":
        return _sx(_flat(parents, sp), "f") if sx != "m" else []
    if label == "тесть":
        return _sx(_flat(parents, sp), "m") if sx != "f" else []
    if label == "тёща":
        return _sx(_flat(parents, sp), "f") if sx != "f" else []
    if label == "деверь":
        return _sx(sps, "m") if sx != "m" else []
    if label == "золовка":
        return _sx(sps, "f") if sx != "m" else []
    if label == "шурин":
        return _sx(sps, "m") if sx != "f" else []
    if label == "свояченица":
        return _sx(sps, "f") if sx != "f" else []
    if label == "свояк":
        return _flat(spouses, _sx(sps, "f")) if sx != "f" else []
    if label == "зять":
        return _flat(spouses, _sx(kd, "f"))
    if label == "невестка":
        return _flat(spouses, _sx(kd, "m"))
    if label in ("отчим", "мачеха"):
        own = {x.id for x in par}
        st = [x for x in _flat(spouses, par) if x.id not in own]
        return _sx(st, "m" if label == "отчим" else "f")
    if label in ("пасынок", "падчерица"):
        own = {x.id for x in kd}
        st = [x for x in _flat(kids, sp) if x.id not in own]
        return _sx(st, "m" if label == "пасынок" else "f")
    return []                                           # сват, крёстный, вдова: из родословной не вывести


def kin_label(low):
    """Слово -> подпись родства (одно слово, любой падеж) или None."""
    for lab, rx in _KIN_RX:
        if rx.fullmatch(low):
            return lab
    return None


def eval_chain(steps, owner):
    """Люди, которых называет цепочка steps (от ближнего к владельцу к дальнему) от человека owner."""
    cur = [owner]
    for lab in steps:
        cur = _flat(lambda x, lab=lab: relatives(lab, x), cur)
        if not cur:
            break
    return cur


_COUS = {"брат": "двоюродный брат", "сестра": "двоюродная сестра"}
_SEP = re.compile(r"^\s*(?:[—–\-:,])?\s*$")


def scan_runs(text):
    """Цепочки слов родства в тексте: [{s, e, steps, owner, last}]; steps — от ближнего к владельцу к дальнему («сестра отца» -> [отец, сестра]),
    owner: 'A' (мой, автор), 'P' (её, его) или None; last — номер последнего слова цепочки."""
    toks = []
    for m in _WORD.finditer(text):
        raw = m.group(0).rstrip(".")
        toks.append((m.start(), m.start() + (len(raw) if len(raw) > 1 else len(m.group(0))), raw))        # точка в конце предложения не входит в слово
    kinds = []
    for a, b, raw in toks:
        low = raw.casefold()
        if kin_label(low):
            kinds.append("k")
        elif kinrules.is_poss(low):
            kinds.append("p")
        elif low in kinrules.OWN_A:
            kinds.append("a")
        elif low in kinrules.OWN_P:
            kinds.append("q")
        elif kinrules.COUSIN.match(low):
            kinds.append("c")
        elif low in kinrules.MOD:
            kinds.append("m")
        else:
            kinds.append("")
    runs, i, n = [], 0, len(toks)
    while i < n:
        if not kinds[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and kinds[j + 1] and not text[toks[j][1]:toks[j + 1][0]].strip():
            j += 1
        seg = list(range(i, j + 1))
        i = j + 1
        # притяжательное без слова родства после него — не родство («мамины ковры»); лишнее по краям отбрасывается
        while seg and kinds[seg[-1]] in ("p", "c", "m", "a", "q") and not any(kinds[k] == "k" for k in seg[seg.index(seg[-1]):]):
            if kinds[seg[-1]] in ("a", "q"):
                break
            seg.pop()
        if not any(kinds[k] == "k" for k in seg):
            continue
        ok = True
        for pos, k in enumerate(seg):
            if kinds[k] == "p" and not any(kinds[x] == "k" for x in seg[pos + 1:]):
                ok = False
        if not ok:
            seg = [k for pos, k in enumerate(seg) if not (kinds[k] == "p" and not any(kinds[x] == "k" for x in seg[pos + 1:]))]
            if not any(kinds[k] == "k" for k in seg):
                continue
        owner, items, pend = None, [], False
        for k in seg:
            low = toks[k][2].casefold()
            kd = kinds[k]
            if kd == "a":
                owner = "A"
            elif kd == "q":
                owner = owner or "P"
            elif kd == "c":
                pend = True
            elif kd == "p":
                items.append(("p", kinrules.poss_label(low)))
            elif kd == "k":
                lab = kin_label(low)
                if pend and lab in _COUS:
                    lab = _COUS[lab]
                pend = False
                items.append(("k", lab))
        # слева направо: [poss?] kin [poss?] kin ...; внутреннее звено — правое
        groups, cur = [], []
        for kd, lab in items:
            if kd == "p":
                cur.append(lab)
            else:
                groups.append(cur + [lab])
                cur = []
        steps = []
        for g in reversed(groups):
            steps += g
        first, last = seg[0], seg[-1]
        # край цепочки: служебные слова по краям не входят в подсвечиваемый текст
        while first < last and kinds[first] in ("m",):
            first += 1
        while last > first and kinds[last] in ("m",):
            last -= 1
        runs.append({"s": toks[first][0], "e": toks[last][1], "steps": steps, "owner": owner, "last": last, "toks": toks})
    return runs


def name_after(text, run, firsts, tok_ok):
    """Имя сразу после цепочки («— Володя», «Настя», «Ивана Ивановича»): [(начало, конец, слово)] или []. tok_ok(слово) — имя ли это."""
    toks = run["toks"]
    k = run["last"] + 1
    if k >= len(toks):
        return []
    if not _SEP.match(text[toks[k - 1][1]:toks[k][0]]) or "\n" in text[toks[k - 1][1]:toks[k][0]]:
        return []
    out = []
    a, b, raw = toks[k]
    if not raw[:1].isupper() or not tok_ok(raw):
        return []
    out.append((a, b, raw))
    k += 1
    while k < len(toks) and len(out) < 3 and not text[toks[k - 1][1]:toks[k][0]].strip() and toks[k][2][:1].isupper():
        w = faces.norm(toks[k][2])
        pw = faces.patr_nom(w) if len(w) >= 6 else w
        if faces.is_patr(pw) or len(out) == 2 or len(out) == 1 and len(w) >= 3:
            out.append(toks[k])
            k += 1
        else:
            break
    return out


def _avatar(p):
    """Фото человека для окна: ["p", адрес] (портрет) или ["c", адрес, размер%, x%, y%] (лицо с фото по метке XMP); адреса от корня сайта."""
    from . import render
    it = getattr(p, "portrait", None)
    if it:
        return ["p", _html.unescape(render.turl("", it))]
    c = getattr(p, "crop", None)
    if c:
        return ["c", _html.unescape(render.murl("", c[0])), c[1], c[2], c[3]]
    return None


def _entry(p, status, anchor="", photo=False):
    e = [p.id, p.name, p.years(), status, anchor]
    if photo:
        a = _avatar(p)
        if a:
            e.append(a)
    return e


class Mentions:
    """Подсветка для документов одной родословной. annotate(html, item) -> html."""

    def __init__(self, model, rev=None):
        self.model = model
        self.rev = rev or {}
        self.by_id = {p.id: p for p in model.persons.values()}
        self.ids = faces.idents(model)
        self.bysk, self.byfirst = {}, {}
        for pid, d in self.ids.items():
            for sk, first, patr, _prim, inf in d["vars"]:
                if inf:
                    continue
                self.bysk.setdefault(sk, {})[pid] = d
                self.byfirst.setdefault(first, []).append((pid, patr))
        self.firsts = set(self.byfirst)

    # ---- имена ----
    def _other_given(self, ws, toks, s, joined):
        """Рядом с фамилией стоит имя (из словаря имён, из родословной) или отчество, но полное имя никому не подошло: это другой человек,
        «Клава Салыкина» не превращается в предположение «любой Салыкин». Правило: названное имя исключает людей с другим именем."""
        for k in (s - 1, s + 1):
            if 0 <= k < len(ws) and joined(min(k, s), max(k, s)):
                nw, ini, raw = ws[k]
                if ini or len(nw) < 3 or not raw[:1].isupper():
                    continue
                if faces.is_patr(nw) or ruvnames.is_given(nw) or nw in self.firsts:
                    return True
        return False

    def _close(self, anchors, depth=3):
        """Близкие люди -> [(человек, шагов от якоря)]: сами якоря (0) и родные по связям родители, дети, супруги, до трёх шагов (дядя, тётя — три)."""
        seen = {a.id: (a, 0) for a in anchors}
        front = list(anchors)
        for d in range(1, depth + 1):
            nxt = []
            for p in front:
                for q in parents(p) + kids(p) + spouses(p):
                    if q.id not in seen:
                        seen[q.id] = (q, d)
                        nxt.append(q)
            front = nxt
        return list(seen.values())

    def _bare(self, text, taken, close):
        """Одно имя без фамилии («Миша», «Мишей», «Павлушка»): ищется среди близких людей документа. Один подходящий — предположение, несколько — неоднозначно,
        никого — метки нет. Слова, совпадающие с обычными (Вера, Надежда, Любовь), в начале предложения не берутся."""
        out = []
        for m in _WORD.finditer(text):
            raw = m.group(0).rstrip(".")
            w = faces.norm(raw)
            if len(w) < 3 or not raw[:1].isupper() or faces.is_patr(w) or any(a < m.end() and m.start() < b for a, b, _s, _c in taken):
                continue
            if not ruvnames.is_given(w) and w not in self.firsts:
                continue
            if w in ruvnames.AMBIG_COMMON and not re.search(r"[^\s.!?…«\"(\[]\s+$", text[:m.start()]):
                continue
            best = {}
            for p, dist in close:
                d = self.ids.get(p.id)
                if d and any(not inf and ruvnames.name_eq(w, first) for _sk, first, _pt, _pr, inf in d["vars"]):
                    best.setdefault(dist, []).append(p.id)
            cand = best[min(best)] if best else []                  # берутся самые близкие: «Федя» — сначала родные брат, сын, потом дядя
            if cand:
                out.append((m.start(), m.start() + len(raw), "g" if len(cand) == 1 else "a", cand[:MAX_CAND]))
        return out

    def _names(self, text):
        """-> [(начало, конец, статус, [ID])] для имён людей в тексте."""
        toks = [(m.start(), m.end(), m.group(0)) for m in _WORD.finditer(text)]
        ws = []
        for a, b, raw in toks:
            w = raw.rstrip(".")
            ws.append((faces.norm(w), len(w) == 1 and (raw.endswith(".") or w.isupper()), w))
        n = len(toks)

        def joined(i, j):                                           # слова окна разделены только пробелами
            return all(not text[toks[k][1]:toks[k + 1][0]].strip() and "\n" not in text[toks[k][1]:toks[k + 1][0]] for k in range(i, j))

        spans = []
        for s in range(n):
            nw, ini, w = ws[s]
            sub = self.bysk.get(faces.skey(nw)) if not ini and len(nw) >= 3 and w[:1].isupper() else None       # фамилия пишется с заглавной
            if sub and kinrules.is_poss(w) and not (s > 0 and ws[s - 1][0] and toks[s - 1][2][:1].isupper() and joined(s - 1, s) and ruvnames.is_given(ws[s - 1][0])):
                sub = None                                              # «Мамина сестра», «мамины ковры»: притяжательное слово, не фамилия
            if not sub:
                continue
            best = None
            for i in range(max(0, s - 2), s + 1):
                for j in range(max(s, i + 1), min(n - 1, s + 2) + 1):
                    if j == i or not joined(i, j):
                        continue
                    win = ws[i:j + 1]
                    if any(len(x[2]) == 1 and not x[1] for x in win):
                        continue
                    if i > 0 and joined(i - 1, i) and (ws[i - 1][1] or faces.is_patr(ws[i - 1][0])):
                        continue                                    # рядом с окном остался инициал или отчество
                    if j + 1 < n and joined(j, j + 1) and (ws[j + 1][1] or faces.is_patr(ws[j + 1][0])):
                        continue
                    r = faces.match_all(" ".join(x[2] + ("." if x[1] else "") for x in win), sub)
                    if not r:
                        continue
                    top = max(v[0] for v in r.values())
                    cand = [pid for pid, v in r.items() if v[0] == top]
                    exact = len(r) == 1 and r[cand[0]][1]
                    key = (top, j - i)
                    if best is None or key > best[0]:
                        best = (key, i, j, cand, exact)
            if best:
                _k, i, j, cand, exact = best
                st = "x" if exact else ("g" if len(cand) == 1 else "a")
                spans.append((toks[i][0], toks[j][1], st, cand[:MAX_CAND]))
            elif len(sub) <= MAX_SURNAME and not self._other_given(ws, toks, s, joined):
                spans.append((toks[s][0], toks[s][1], "a", list(sub)[:MAX_CAND]))        # только фамилия
        # имя и отчество без фамилии: «Дмитрий Михайлович», «Мишу Ивановича»
        for k in range(n - 1):
            g, ini, _w = ws[k]
            pw = faces.patr_nom(ws[k + 1][0]) if len(ws[k + 1][0]) >= 6 else ws[k + 1][0]
            if ini or not faces.is_patr(pw) or not joined(k, k + 1) or not ruvnames.is_given(g) and g not in self.firsts:
                continue
            if any(sp[0] < toks[k + 1][1] and toks[k][0] < sp[1] for sp in spans):
                continue
            cand = []
            for pid, d in self.ids.items():
                for _sk, first, patr, _prim, inf in d["vars"]:
                    if inf or not ruvnames.name_eq(g, first):
                        continue
                    if (patr and patr == pw) or (not patr and d["fathers"] and faces.patr_fits_father(pw, d["fathers"])):
                        if pid not in cand:
                            cand.append(pid)
            if cand:
                spans.append((toks[k][0], toks[k + 1][1], "g" if len(cand) == 1 else "a", cand[:MAX_CAND]))
        trimmed = []
        for a, b, st, c in spans:                                    # точка в конце предложения не входит в метку (инициал с точкой остаётся)
            if b - a > 2 and text[b - 1] == "." and text[b - 2].isalpha() and text[b - 3].isalpha():
                b -= 1
            trimmed.append((a, b, st, c))
        spans = trimmed
        return spans

    @staticmethod
    def _flatten(spans):
        """Без пересечений: при пересечении остаётся более длинная метка."""
        out = []
        for sp in sorted(spans, key=lambda x: (x[0], -(x[1] - x[0]))):
            if out and sp[0] < out[-1][1]:
                if sp[1] - sp[0] > out[-1][1] - out[-1][0]:
                    out[-1] = sp
                continue
            out.append(sp)
        return out

    def anchors_for(self, item, mentioned):
        """Люди, от которых считается родство. Сначала названные в имени файла («Салыкина.О.Т.txt»), затем те, к кому документ привязан
        (не больше MAX_ANCHORS), затем предположительно привязанные, затем точно названные в тексте."""
        path = item["path"] if item else ""
        if item is not None:
            stem = item["name"].rsplit(".", 1)[0] if "." in item["name"] else item["name"]
            fa = _uniq(self.by_id[pid] for _a, _b, _st, c in self._names(stem) for pid in c[:MAX_ANCHORS] if pid in self.by_id and len(c) <= MAX_ANCHORS)
            if 0 < len(fa) <= MAX_ANCHORS:
                return fa, "name"
        a = _uniq(self.rev.get(path, []))
        if 0 < len(a) <= MAX_ANCHORS:
            return a, "linked"
        if item is not None:
            g = _uniq(p for p in self.model.persons.values() if item in getattr(p, "doc_guess", []) or item in getattr(p, "media_guess", []) or item in getattr(p, "media_items", []))
            if 0 < len(g) <= MAX_ANCHORS:
                return g, "guess"
        a = _uniq(self.by_id[pid] for pid in mentioned if pid in self.by_id)
        return (a, "text") if 0 < len(a) <= MAX_ANCHORS else ([], "")

    # ---- разметка HTML ----
    def annotate(self, html, item=None):
        parts = _TAG.split(html or "")
        texts = [(i, _html.unescape(x)) for i, x in enumerate(parts) if i % 2 == 0 and x.strip()]
        stack, skip_idx = [], set()
        for i, x in enumerate(parts):                                # какие текстовые узлы лежат внутри a, code, pre
            if i % 2:
                m = re.match(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)", x)
                if m and m.group(2).lower() in _SKIP and not x.endswith("/>"):
                    if m.group(1):
                        if stack and stack[-1] == m.group(2).lower():
                            stack.pop()
                    else:
                        stack.append(m.group(2).lower())
            elif stack:
                skip_idx.add(i)
        node_spans, mentioned = {}, []
        for i, t in texts:
            if i in skip_idx:
                continue
            sp = self._names(t)
            node_spans[i] = sp
            mentioned += [c[0] for s in sp for c in [s[3]] if s[2] == "x" and len(c) == 1]
        anchors, _ = self.anchors_for(item, list(dict.fromkeys(mentioned)))
        close = self._close(anchors) if anchors else []
        recent = []                                                  # названные до этого места по порядку: владельцы связей, если документ ни к кому не привязан
        for i, t in texts:
            if i in skip_idx:
                continue
            runs = scan_runs(t)
            base_sp = [sp for sp in node_spans.get(i, []) if not any(sp[0] < r["e"] and r["s"] < sp[1] for r in runs)]     # слова родства не фамилии
            if close:
                base_sp = base_sp + self._bare(t, base_sp + [(r["s"], r["e"], "k", []) for r in runs], close)
            spans_n, kin_spans, attached = list(base_sp), [], set()
            for r in runs:
                owners = self._owners(r, anchors, spans_n, recent)
                rel = {o.id: eval_chain(r["steps"], o) for o in owners}
                matched = None
                nm = name_after(t, r, self.firsts, lambda w: ruvnames.is_given(w) or faces.norm(w) in self.firsts)
                if nm:
                    allrel = _uniq(x for o in owners for x in rel[o.id])
                    cand = [x for x in allrel if self._name_ok(x, [faces.norm(w[2]) for w in nm])]
                    if cand:
                        spans_n = [sp for sp in spans_n if not (sp[0] < nm[-1][1] and nm[0][0] < sp[1])]
                        spans_n.append((nm[0][0], nm[-1][1], "g" if len(cand) == 1 else "a", [x.id for x in cand][:MAX_CAND]))
                        attached.add(nm[0][0])
                        matched = cand
                if matched is None:                                         # «Жена И.П. Пожалостина Евфросинья Алексеевна»: владелец связи назван после слова родства
                    g = self._gen_ref(t, r, spans_n)
                    if g:
                        gsp, glast = g
                        g_owners = _uniq(self.by_id[x] for x in gsp[3] if x in self.by_id)
                        nm2 = name_after(t, dict(r, last=glast), self.firsts, lambda w: ruvnames.is_given(w) or faces.norm(w) in self.firsts)
                        if nm2 and g_owners:
                            rel2 = {o.id: eval_chain(r["steps"], o) for o in g_owners}
                            cand2 = [x for x in _uniq(y for o in g_owners for y in rel2[o.id]) if self._name_ok(x, [faces.norm(w[2]) for w in nm2])]
                            if cand2:
                                spans_n = [sp for sp in spans_n if not (sp[0] < nm2[-1][1] and nm2[0][0] < sp[1])]
                                spans_n.append((nm2[0][0], nm2[-1][1], "g" if len(cand2) == 1 else "a", [x.id for x in cand2][:MAX_CAND]))
                                attached.add(nm2[0][0])
                                attached.add(gsp[0])
                                matched, owners, rel = cand2, g_owners, rel2
                kin_spans.append((r, owners, rel, matched))
            # даты и связь: названный после слова родства не может быть невозможным по датам («дочь» старше родителя)
            keep = []
            for sp in spans_n:
                a0, b0, st, c = sp
                if a0 in attached or not runs:
                    keep.append(sp)
                    continue
                gov = None
                for r, owners, rel, _m in kin_spans:
                    seg = t[r["e"]:a0]
                    if r["e"] <= a0 and len(seg) <= 90 and not re.search(r"[.!?;\n]", seg):
                        gov = (r, owners)
                if gov is None or not self._nominative(t[a0:b0]) or self._gen_male(t[a0:b0], c):
                    keep.append(sp)
                    continue
                r, owners = gov
                lab = r["steps"][-1]
                if len(r["steps"]) == 1:
                    refs = owners
                else:
                    refs = _uniq(x for o in owners for x in eval_chain(r["steps"][:-1], o))
                if not refs:
                    keep.append(sp)
                    continue
                ok = [pid for pid in c if pid in self.by_id and any(kinrules.plausible(lab, ref, self.by_id[pid]) for ref in refs if ref.id != pid)]
                if ok:
                    keep.append((a0, b0, "g" if len(ok) == 1 and st == "a" else st, ok))
            spans_n = keep
            spans = [(a, b, "n", st, c) for a, b, st, c in spans_n]
            for r, owners, rel, matched in kin_spans:
                spans.append((r["s"], r["e"], "k", r, (owners, rel, matched)))
            spans = self._flatten([(a, b, k, st, c) for a, b, k, st, c in spans])
            for a0, b0, k0, st0, c0 in spans:
                if k0 == "n" and len(c0) == 1:
                    recent.append(c0[0])
            if not spans:
                continue
            out, pos = [], 0
            for a, b, kind, st, c in spans:
                out.append(_html.escape(t[pos:a], quote=False))
                word = _html.escape(t[a:b], quote=False)
                if kind == "n":
                    sup = getattr(self.model, "doc_suppress", None) or ()
                    c = [pid for pid in c if not item or (item["path"], pid) not in sup]
                    data = [_entry(self.by_id[pid], st, photo=len(c) == 1) for pid in c if pid in self.by_id]
                    if not data:
                        out.append(word)
                        pos = b
                        continue
                    out.append('<span class="pnm p%s" tabindex="0" data-m="%s">%s</span>' % (st, _html.escape(json.dumps(data, ensure_ascii=False, separators=(",", ":"))), word))
                else:
                    owners, rel, matched = c
                    data = []
                    for an in owners:
                        lst = rel.get(an.id, [])
                        if matched:
                            lst = [x for x in lst if x in matched]
                        for rr in lst[:MAX_CAND]:
                            data.append(_entry(rr, "k", an.name))
                    lab = " ← ".join(reversed(st["steps"])) if len(st["steps"]) > 1 else st["steps"][0]
                    out.append('<span class="pkn" tabindex="0" data-k="%s" data-m="%s" data-a="%s">%s</span>' % (
                        _html.escape(lab), _html.escape(json.dumps(data, ensure_ascii=False, separators=(",", ":"))), _html.escape("; ".join(a.name for a in owners)), word))
                pos = b
            out.append(_html.escape(t[pos:], quote=False))
            parts[i] = "".join(out)
        return "".join(parts)

    @staticmethod
    def _gen_ref(text, run, spans):
        """Сразу после слова родства названа сама связь («Жена И.П. Пожалостина ...»): метка человека, начинающаяся вплотную к цепочке.
        -> (метка, номер последнего слова метки) или None."""
        toks = run["toks"]
        best = None
        for sp in spans:
            gap = text[run["e"]:sp[0]]
            if sp[0] >= run["e"] and _SEP.match(gap) and "\n" not in gap and (best is None or sp[0] < best[0]):
                best = sp
        if best is None:
            return None
        last = max((k for k, t in enumerate(toks) if t[0] < best[1]), default=None)
        return (best, last) if last is not None and last > run["last"] else None

    def _owners(self, run, anchors, spans, recent):
        """От кого считается цепочка: «её/его» — последний названный человек; иначе владелец документа, а если документ ни к кому не привязан,
        последние названные перед этим местом."""
        if run["owner"] == "P":
            prev = [sp for sp in spans if sp[1] <= run["s"] and len(sp[3]) == 1]
            if prev:
                return [self.by_id[prev[-1][3][0]]]
            if recent:
                return [self.by_id[recent[-1]]]
        if anchors:
            return list(anchors)
        near = [sp for sp in spans if sp[1] <= run["s"] and len(sp[3]) == 1][-2:]
        ids = [sp[3][0] for sp in near] or recent[-2:]
        return _uniq(self.by_id[x] for x in ids if x in self.by_id)

    def _name_ok(self, p, ws):
        """Подходит ли человеку имя из слов ws (имя, отчество, фамилия — в любом падеже, уменьшительные допускаются)."""
        d = self.ids.get(p.id)
        if not d:
            return False
        given = ws[0]
        patr = faces.patr_nom(ws[1]) if len(ws) > 1 and len(ws[1]) >= 6 and faces.is_patr(faces.patr_nom(ws[1])) else ""
        sname = ws[2] if len(ws) > 2 else (ws[1] if len(ws) == 2 and not patr else "")
        for sk, first, pt, _prim, inf in d["vars"]:
            if inf or not ruvnames.name_eq(given, first):
                continue
            if patr and pt and pt != patr:
                continue
            if sname and faces.skey(sname) != sk:
                continue
            return True
        return False

    def _gen_male(self, frag, cands):
        """«жена И.П. Пожалостина»: фамилия мужчины в родительном падеже выглядит как женская; названный — владелец связи, а не её член."""
        ws = _WORD.findall(frag)
        return bool(ws) and ruvnames.surname_gender(ws[-1].rstrip(".")) == "f" and bool(cands) and all(
            pid in self.by_id and self.by_id[pid].sex == "m" for pid in cands)

    @staticmethod
    def _nominative(frag):
        """Имя в тексте стоит в именительном падеже (приложение «дочь Мария»), а не в родительном («жена Дмитрия»: названный — владелец связи)."""
        for m in _WORD.finditer(frag):
            w = faces.norm(m.group(0).rstrip("."))
            if len(w) >= 3 and ruvnames.is_given(w) and not faces.is_patr(w):
                return w in ruvnames.nominative
        return True
