"""Конвертация документов Word (DOCX, DOC) и RTF в Markdown. Только стандартная библиотека.

to_md(путь) возвращает текст Markdown или None, если файл не удалось прочитать. Оригинал не меняется.
DOC (старый двоичный формат) читается встроенным разборщиком; если он не справился, пробуются antiword, catdoc и LibreOffice (если установлены).
"""
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EXTS = ("docx", "doc", "rtf")
_CACHE = {}


# ---------- общее ----------
def _fmt(segs):
    """[(текст, жирный, курсив)] -> строка Markdown. Пробелы по краям остаются вне маркеров."""
    merged = []
    for t, b, i in segs:
        if not t:
            continue
        if merged and merged[-1][1] == b and merged[-1][2] == i:
            merged[-1][0] += t
        else:
            merged.append([t, b, i])
    out = []
    for t, b, i in merged:
        core = t.strip()
        if not core or not (b or i):
            out.append(t)
            continue
        lead, tail = t[:len(t) - len(t.lstrip())], t[len(t.rstrip()):]
        mk = "***" if b and i else "**" if b else "*"
        out.append("%s%s%s%s%s" % (lead, mk, core, mk, tail))
    return "".join(out)


def _table(rows):
    rows = [[c.replace("|", "\\|").replace("\n", " ").strip() or " " for c in r] for r in rows if r]
    if not rows:
        return ""
    n = max(len(r) for r in rows)
    rows = [r + [" "] * (n - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * n]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _join(blocks):
    """Абзацы через пустую строку; подряд идущие пункты списка одного вида без пустых строк."""
    res, prev = "", None
    for x in blocks:
        if not x:
            continue
        m = re.match(r"^\s*(- |1\. )", x)
        kind = m.group(1) if m else None
        res += (("\n" if kind and kind == prev else "\n\n") if res else "") + x
        prev = kind
    return res


def _tidy(text):
    text = text.replace("\r", "").replace("\x00", "").replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n" if text.strip() else ""


# ---------- DOCX ----------
def _on(el, tag):
    """Переключатель w:b, w:i: включён, если элемент есть и значение не 0/false/off."""
    e = el.find(W + tag) if el is not None else None
    return e is not None and e.get(W + "val", "1").lower() not in ("0", "false", "off", "none")


def docx_to_md(path):
    with zipfile.ZipFile(path) as z:
        body = ET.fromstring(z.read("word/document.xml"))
        styles, nums, rels = {}, {}, {}
        if "word/styles.xml" in z.namelist():
            for s in ET.fromstring(z.read("word/styles.xml")).iter(W + "style"):
                nm = s.find(W + "name")
                styles[s.get(W + "styleId")] = (nm.get(W + "val") if nm is not None else "").lower()
        if "word/numbering.xml" in z.namelist():
            nr = ET.fromstring(z.read("word/numbering.xml"))
            absf = {}
            for a in nr.iter(W + "abstractNum"):
                for lv in a.iter(W + "lvl"):
                    f = lv.find(W + "numFmt")
                    absf[(a.get(W + "abstractNumId"), lv.get(W + "ilvl"))] = f.get(W + "val") if f is not None else ""
            for n in nr.iter(W + "num"):
                a = n.find(W + "abstractNumId")
                if a is not None:
                    nums[n.get(W + "numId")] = (a.get(W + "val"), absf)
        if "word/_rels/document.xml.rels" in z.namelist():
            for r in ET.fromstring(z.read("word/_rels/document.xml.rels")):
                rels[r.get("Id")] = r.get("Target")

    def runs(p, segs, link=None):
        for ch in p:
            tag = ch.tag
            if tag == W + "r":
                rp = ch.find(W + "rPr")
                b, i = _on(rp, "b"), _on(rp, "i")
                txt = ""
                for x in ch:
                    if x.tag == W + "t":
                        txt += x.text or ""
                    elif x.tag == W + "tab":
                        txt += " "
                    elif x.tag in (W + "br", W + "cr"):
                        txt += "\n"
                    elif x.tag == W + "noBreakHyphen":
                        txt += "-"
                if txt:
                    segs.append((txt, b, i))
            elif tag == W + "hyperlink":
                sub = []
                runs(ch, sub)
                url = rels.get(ch.get(R + "id"), "")
                label = _fmt(sub)
                if url.startswith(("http://", "https://", "mailto:")) and label.strip():
                    segs.append(("[%s](%s)" % (label.strip(), url), False, False))
                else:
                    segs.extend(sub)
            elif tag in (W + "ins", W + "smartTag", W + "sdt", W + "sdtContent", W + "fldSimple", W + "customXml"):
                runs(ch, segs)

    def ptext(p):
        segs = []
        runs(p, segs)
        return _fmt(segs).strip()

    def para(p):
        ppr = p.find(W + "pPr")
        sid = ""
        if ppr is not None and ppr.find(W + "pStyle") is not None:
            sid = ppr.find(W + "pStyle").get(W + "val")
        sname = styles.get(sid, sid or "").lower()
        text = ptext(p)
        if not text:
            return ""
        m = re.match(r"^(?:heading|заголовок)\s*(\d)", sname)
        if m:
            return "#" * max(1, min(6, int(m.group(1)))) + " " + text.replace("\n", " ")
        if sname in ("title", "название"):
            return "# " + text.replace("\n", " ")
        if sname == "subtitle":
            return "## " + text.replace("\n", " ")
        npr = ppr.find(W + "numPr") if ppr is not None else None
        if npr is not None and npr.find(W + "numId") is not None and npr.find(W + "numId").get(W + "val") != "0":
            il = npr.find(W + "ilvl")
            lvl = il.get(W + "val") if il is not None else "0"
            ab, absf = nums.get(npr.find(W + "numId").get(W + "val"), (None, {}))
            fmt = absf.get((ab, lvl), "bullet")
            return "  " * min(int(lvl or 0), 4) + ("- " if fmt in ("bullet", "none", "") else "1. ") + text.replace("\n", " ")
        if re.search(r"list|список", sname):
            return "- " + text.replace("\n", " ")
        return text

    def table(t):
        rows = []
        for tr in t.findall(W + "tr"):
            row = []
            for tc in tr.findall(W + "tc"):
                row.append(" ".join(x for x in (ptext(p) for p in tc.findall(W + "p")) if x))
            rows.append(row)
        return _table(rows)

    out = []

    def walk(parent):
        for el in parent:
            if el.tag == W + "p":
                out.append(para(el))
            elif el.tag == W + "tbl":
                out.append(table(el))
            elif el.tag in (W + "sdt", W + "sdtContent", W + "body"):
                walk(el)

    walk(body.find(W + "body") if body.find(W + "body") is not None else body)
    return _tidy(_join(out))


# ---------- RTF ----------
_RTF_SKIP = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "headerl", "headerr", "headerf", "footerl", "footerr",
             "footerf", "footnote", "filetbl", "listtable", "listoverridetable", "rsidtbl", "generator", "datastore", "themedata",
             "colorschememapping", "latentstyles", "xmlnstbl", "fldinst", "pntext", "pntxta", "pntxtb", "listtext", "object", "bkmkstart",
             "bkmkend", "revtbl", "private", "mmathPr", "wgrffmtfilter", "factoidname", "userprops", "nonshppict", "shpinst", "annotation"}
_RTF_CH = {"emdash": "\u2014", "endash": "\u2013", "lquote": "\u2018", "rquote": "\u2019", "ldblquote": "\u201c", "rdblquote": "\u201d",
           "bullet": "\u2022", "emspace": " ", "enspace": " ", "qmspace": " "}


def rtf_to_md(data):
    s = data.decode("latin-1")
    m = re.search(r"\\ansicpg(\d+)", s)
    cp = "cp" + m.group(1) if m else "cp1251"
    try:
        "".encode(cp)
    except LookupError:
        cp = "cp1251"
    out, cur, cells, trows = [], [], [], []
    st = {"b": False, "i": False, "intbl": False, "list": False, "head": 0}
    stack, skip, uc, ucs, pend = [], False, 1, 0, bytearray()
    i, n = 0, len(s)

    def text(t):
        if not skip and t:
            cur.append((t, st["b"], st["i"]))

    def flushb():
        nonlocal pend
        if pend:
            t = bytes(pend).decode(cp, errors="replace")
            pend = bytearray()
            text(t)

    def endtable():
        if trows:
            out.append(_table(trows[:]))
            del trows[:]

    def endpar():
        t = _fmt(cur).strip()
        del cur[:]
        if t:
            endtable()
            pre = "#" * st["head"] + " " if st["head"] else ("- " if st["list"] else "")
            out.append(pre + t.replace("\n", " ") if pre else t)
        st["list"], st["head"] = False, 0

    while i < n:
        c = s[i]
        if c == "{":
            flushb()
            stack.append((skip, dict(st), uc))
            i += 1
        elif c == "}":
            flushb()
            if stack:
                skip, st, uc = stack.pop()
            i += 1
        elif c == "\\":
            i += 1
            if i >= n:
                break
            d = s[i]
            if d in "\\{}":
                flushb()
                if ucs:
                    ucs -= 1
                else:
                    text(d)
                i += 1
            elif d == "'":
                h = s[i + 1:i + 3]
                i += 3
                if ucs:
                    ucs -= 1
                    continue
                try:
                    pend.append(int(h, 16))
                except ValueError:
                    pass
            elif d == "*":
                skip = True
                i += 1
            elif d in "\r\n":
                flushb()
                if not skip:
                    endpar() if not st["intbl"] else text(" ")
                i += 1
            elif d == "~":
                flushb()
                text(" ")
                i += 1
            elif d == "_":
                flushb()
                text("-")
                i += 1
            elif d.isalpha():
                flushb()
                j = i
                while j < n and s[j].isalpha():
                    j += 1
                w = s[i:j]
                k = j
                if k < n and (s[k] == "-" or s[k].isdigit()):
                    k += 1
                    while k < n and s[k].isdigit():
                        k += 1
                arg = s[j:k]
                if k < n and s[k] == " ":
                    k += 1
                i = k
                p = int(arg) if arg not in ("", "-") else None
                if w in _RTF_SKIP:
                    skip = True
                elif w == "par" or w == "sect" or w == "page":
                    if not skip:
                        endpar() if not st["intbl"] else text(" ")
                elif w == "line":
                    text("\n")
                elif w == "tab":
                    text(" ")
                elif w == "pard" or w == "plain":
                    if w == "pard":
                        st["intbl"] = False
                    else:
                        st["b"] = st["i"] = False
                elif w == "intbl":
                    st["intbl"] = True
                elif w == "cell":
                    if not skip:
                        cells.append(_fmt(cur).replace("\n", " ").strip())
                        del cur[:]
                elif w == "row":
                    if not skip:
                        if cells:
                            trows.append(cells[:])
                        del cells[:]
                elif w == "b":
                    st["b"] = p != 0
                elif w == "i":
                    st["i"] = p != 0
                elif w in ("ls", "ilvl"):
                    st["list"] = True
                elif w == "outlinelevel" and p is not None and 0 <= p <= 5:
                    st["head"] = p + 1
                elif w == "uc" and p is not None:
                    uc = p
                elif w == "u" and p is not None:
                    if not skip:
                        text(chr(p + 65536 if p < 0 else p))
                    ucs = uc
                elif w in _RTF_CH:
                    text(_RTF_CH[w])
            else:
                i += 1          # \- и другие одиночные управляющие знаки
        elif c in "\r\n":
            i += 1
        else:
            j = i
            while j < n and s[j] not in "\\{}\r\n":
                j += 1
            chunk = s[i:j]
            i = j
            if ucs:
                skipn = min(ucs, len(chunk))
                ucs -= skipn
                chunk = chunk[skipn:]
            if chunk and not skip:
                flushb()
                text(chunk.encode("latin-1", errors="replace").decode(cp, errors="replace"))
    flushb()
    if cells:
        trows.append(cells[:])
    endpar()
    endtable()
    return _tidy(_join(out))


# ---------- DOC (Word 97-2003, двоичный) ----------
def _ole(data):
    """Читает файл OLE: возвращает {имя потока: байты}."""
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("не OLE")
    ssz, mssz = 1 << struct.unpack_from("<H", data, 0x1E)[0], 1 << struct.unpack_from("<H", data, 0x20)[0]
    nfat, dirst = struct.unpack_from("<I", data, 0x2C)[0], struct.unpack_from("<I", data, 0x30)[0]
    cutoff, mfst, nmf = struct.unpack_from("<III", data, 0x38)
    difst, ndif = struct.unpack_from("<II", data, 0x44)
    sec = lambda k: data[(k + 1) * ssz:(k + 2) * ssz]
    fatids = [x for x in struct.unpack_from("<109I", data, 0x4C) if x < 0xFFFFFFFA]
    k = difst
    for _ in range(ndif):
        if k >= 0xFFFFFFFA:
            break
        b = sec(k)
        ids = struct.unpack("<%dI" % (ssz // 4), b)
        fatids += [x for x in ids[:-1] if x < 0xFFFFFFFA]
        k = ids[-1]
    fat = []
    for f in fatids[:nfat or None]:
        fat += struct.unpack("<%dI" % (ssz // 4), sec(f).ljust(ssz, b"\0"))

    def chain(start, table=None, rd=None):
        out, seen, t = [], set(), fat if table is None else table
        while start < 0xFFFFFFFA and start not in seen and start < len(t):
            seen.add(start)
            out.append((rd or sec)(start))
            start = t[start]
        return b"".join(out)

    dr = chain(dirst)
    ents = []
    for o in range(0, len(dr) - 127, 128):
        nl = struct.unpack_from("<H", dr, o + 0x40)[0]
        name = dr[o:o + max(0, nl - 2)].decode("utf-16-le", errors="ignore")
        ents.append((name, dr[o + 0x42], struct.unpack_from("<I", dr, o + 0x74)[0], struct.unpack_from("<I", dr, o + 0x78)[0]))
    root = next((e for e in ents if e[1] == 5), None)
    mini = chain(root[2]) if root else b""
    mfat = list(struct.unpack("<%dI" % (len(chain(mfst)) // 4), chain(mfst))) if nmf else []
    out = {}
    for name, typ, st0, size in ents:
        if typ != 2:
            continue
        if size < cutoff:
            out[name] = chain(st0, mfat, rd=lambda k: mini[k * mssz:(k + 1) * mssz])[:size]
        else:
            out[name] = chain(st0)[:size]
    return out


def doc_to_text(data):
    """Текст основной части документа Word 97-2003 через таблицу фрагментов (piece table)."""
    st = _ole(data)
    wd = st["WordDocument"]
    nfib, flags = struct.unpack_from("<HH", wd, 2)[0], struct.unpack_from("<H", wd, 0x0A)[0]
    if nfib < 0xC0:             # Word 6/95: текст подряд, 8 бит
        fmin, fmac = struct.unpack_from("<II", wd, 0x18)
        return wd[fmin:fmac].decode("cp1251", errors="replace")
    tbl = st.get("1Table" if flags & 0x0200 else "0Table", b"")
    ccp = struct.unpack_from("<I", wd, 0x4C)[0]
    fc, lcb = struct.unpack_from("<II", wd, 0x1A2)
    clx = tbl[fc:fc + lcb]
    i = 0
    while i < len(clx) and clx[i] == 1:
        i += 3 + struct.unpack_from("<H", clx, i + 1)[0]
    if i >= len(clx) or clx[i] != 2:
        raise ValueError("нет таблицы фрагментов")
    plc = clx[i + 5:i + 5 + struct.unpack_from("<I", clx, i + 1)[0]]
    cnt = (len(plc) - 4) // 12
    cps = struct.unpack_from("<%dI" % (cnt + 1), plc, 0)
    parts, total = [], 0
    for k in range(cnt):
        pfc = struct.unpack_from("<I", plc, 4 * (cnt + 1) + 8 * k + 2)[0]
        length = cps[k + 1] - cps[k]
        if pfc & 0x40000000:
            o = (pfc & 0x3FFFFFFF) // 2
            parts.append(wd[o:o + length].decode("cp1252", errors="replace"))
        else:
            parts.append(wd[pfc:pfc + 2 * length].decode("utf-16-le", errors="replace"))
        total += length
        if total >= ccp:
            break
    return "".join(parts)[:ccp]


def _doc_plain_to_md(t):
    """Управляющие знаки Word: \\r абзац, \\x07 конец ячейки или строки, \\x0b разрыв строки, поля \\x13 код \\x14 значение \\x15."""
    out, cell, cells, rows, buf, depth, hide = [], [], [], [], [], 0, []
    para = []

    def endtable():
        if rows:
            out.append(_table(rows[:]))
            del rows[:]

    for ch in t:
        if ch == "\x13":
            hide.append(True)
            continue
        if ch == "\x14":
            if hide:
                hide[-1] = False
            continue
        if ch == "\x15":
            if hide:
                hide.pop()
            continue
        if any(hide):
            continue
        if ch == "\r":
            s = "".join(para).strip()
            para = []
            if s:
                endtable()
                out.append(s)
        elif ch == "\x07":
            s = "".join(para).strip()
            para = []
            if not s and cells:
                rows.append(cells[:])
                cells = []
            else:
                cells.append(s)
        elif ch in "\x0b\x0c":
            para.append(" ")
        elif ch == "\t":
            para.append(" ")
        elif ch in "\x1e\x1f":
            para.append("-")
        elif ch >= " ":
            para.append(ch)
    s = "".join(para).strip()
    if s:
        endtable()
        out.append(s)
    endtable()
    return _tidy("\n\n".join(out))


import threading
_LO_LOCK = threading.Lock()


def _external_doc(path):
    """Запасные способы для DOC: antiword, catdoc, LibreOffice. Возвращает Markdown или None."""
    for exe, args in (("antiword", ["-m", "cp1251.txt"]), ("catdoc", ["-d", "utf-8"])):
        p = shutil.which(exe)
        if p:
            try:
                r = subprocess.run([p] + args + [path], capture_output=True, timeout=60)
                if r.returncode == 0 and r.stdout.strip():
                    return _tidy(r.stdout.decode("utf-8", errors="replace"))
            except (OSError, subprocess.SubprocessError):
                pass
    lo = shutil.which("soffice") or shutil.which("libreoffice")
    if lo:
        with _LO_LOCK, tempfile.TemporaryDirectory() as td:      # два экземпляра LibreOffice с одним профилем мешают друг другу
            try:
                subprocess.run([lo, "--headless", "--convert-to", "docx", "--outdir", td, path], capture_output=True, timeout=120)
                f = os.path.join(td, os.path.splitext(os.path.basename(path))[0] + ".docx")
                if os.path.isfile(f):
                    return docx_to_md(f)
            except (OSError, subprocess.SubprocessError, zipfile.BadZipFile, ET.ParseError, KeyError):
                pass
    return None


def to_md(path):
    """Markdown из файла DOCX, DOC или RTF по содержимому (расширение не решает). None, если не получилось."""
    try:
        key = (path, os.path.getmtime(path), os.path.getsize(path))
    except OSError:
        return None
    if key in _CACHE:
        return _CACHE[key]
    res = None
    try:
        with open(path, "rb") as f:
            data = f.read()
        head = data[:8]
        if head[:4] == b"PK\x03\x04":
            res = docx_to_md(path)
        elif data.lstrip()[:5] == b"{\\rtf":
            res = rtf_to_md(data)
        elif head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            try:
                res = _doc_plain_to_md(doc_to_text(data))
            except (ValueError, KeyError, struct.error, IndexError):
                res = None
            if not res:
                res = _external_doc(path)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, struct.error, RecursionError):
        res = None
    res = res or None
    _CACHE[key] = res
    return res
