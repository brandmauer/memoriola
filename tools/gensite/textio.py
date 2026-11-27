"""Чтение текстовых файлов в любой распространённой кодировке. Внутри всё UTF-8 (str)."""
import re
import unicodedata
import zipfile
from collections import namedtuple

Loaded = namedtuple("Loaded", "text encoding note")

_RU = set("оеаинтсрвлкмдпуяыьгзбчйхжшюцщэфъё")
# Комбинирующие знаки ANSEL (ставятся перед буквой) -> Юникод
_ANSEL = {0xE0: "\u0309", 0xE1: "\u0300", 0xE2: "\u0301", 0xE3: "\u0302", 0xE4: "\u0303",
          0xE5: "\u0304", 0xE6: "\u0306", 0xE7: "\u0307", 0xE8: "\u0308", 0xE9: "\u030C",
          0xEA: "\u030A", 0xF0: "\u0327", 0xF1: "\u0328"}


def _ru_score(text):
    # Считаем только строчные частотные буквы: при неверной кодировке текст получается «капсом» или мусором
    letters = sum(c.isalpha() for c in text) or 1
    return sum(c in _RU for c in text) / letters


def _ansel(data):
    out, pending = [], ""
    for b in data:
        if b in _ANSEL:
            pending += _ANSEL[b]
            continue
        out.append(chr(b) + pending)
        pending = ""
    return "".join(out)


def decode_bytes(data):
    """Возвращает Loaded(text, encoding, note)."""
    if data.startswith(b"\xef\xbb\xbf"):
        return Loaded(data[3:].decode("utf-8"), "utf-8-sig", "")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return Loaded(data.decode("utf-16"), "utf-16", "")
    if len(data) > 3 and data[1:2] == b"\x00" and data[3:4] == b"\x00":
        return Loaded(data.decode("utf-16-le"), "utf-16-le", "")
    head = data[:4000].decode("latin-1")
    m = re.search(r"^\s*1\s+CHAR\s+(\S+)", head, re.M | re.I)
    declared = m.group(1).upper() if m else ""
    try:
        return Loaded(data.decode("utf-8"), "utf-8", "")
    except UnicodeDecodeError:
        pass
    if declared == "ANSEL":
        return Loaded(_ansel(data), "ansel", "ANSEL: поддержка базовая")
    best, best_score = "cp1251", -1.0
    for enc in ("cp1251", "koi8-r", "cp866"):
        s = _ru_score(data.decode(enc, errors="replace"))
        if s > best_score:
            best, best_score = enc, s
    note = ""
    if best_score < 0.25:
        note = "кодировка определена неуверенно (%s), проверьте кириллицу" % best
    return Loaded(data.decode(best, errors="replace"), best, note)


def read_bytes(path):
    """Байты файла. Для .zip (экспорт Webtrees с медиа) берётся первый файл .ged внутри."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".ged")]
            if not names:
                raise OSError("в архиве %s нет файла .ged" % path)
            return z.read(names[0])
    with open(path, "rb") as f:
        return f.read()


def read_text(path):
    """Читает файл, приводит к UTF-8 (NFC) и единым переводам строк."""
    r = decode_bytes(read_bytes(path))
    text = unicodedata.normalize("NFC", r.text.replace("\r\n", "\n").replace("\r", "\n"))
    return Loaded(text, r.encoding, r.note)
