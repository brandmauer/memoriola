"""Чтение XMP из фото: метки лиц (MWG и Microsoft, как у Picasa и Windows), имена людей, подпись, дата, размеры снимка.

Читаются только заголовки файла, поэтому быстро. Ошибки не прерывают работу: возвращается то, что удалось прочитать.
"""
import os
import re
import struct
import xml.etree.ElementTree as ET

XMP_HEAD = b"http://ns.adobe.com/xap/1.0/\x00"
SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg(f):
    """-> (w, h, xmp bytes или None). Идёт по маркерам до начала данных изображения."""
    w = h = 0
    xmp = None
    if f.read(2) != b"\xff\xd8":
        return 0, 0, None
    while True:
        b = f.read(1)
        while b and b != b"\xff":
            b = f.read(1)
        m = f.read(1)
        while m == b"\xff":
            m = f.read(1)
        if not m:
            break
        mk = m[0]
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            continue
        if mk in (0xD9, 0xDA):
            break
        ln = f.read(2)
        if len(ln) < 2:
            break
        n = struct.unpack(">H", ln)[0] - 2
        if mk == 0xE1 and n >= len(XMP_HEAD):
            data = f.read(n)
            if data.startswith(XMP_HEAD) and xmp is None:
                xmp = data[len(XMP_HEAD):]
        elif mk in SOF and n >= 5:
            data = f.read(n)
            h, w = struct.unpack(">HH", data[1:5])
        else:
            f.seek(n, 1)
        if xmp is not None and w:
            break
    return w, h, xmp


def _png(f):
    w = h = 0
    xmp = None
    if f.read(8) != b"\x89PNG\r\n\x1a\n":
        return 0, 0, None
    while True:
        hd = f.read(8)
        if len(hd) < 8:
            break
        n, typ = struct.unpack(">I4s", hd)
        if typ == b"IHDR":
            w, h = struct.unpack(">II", f.read(8))
            f.seek(n - 8 + 4, 1)
            continue
        if typ == b"iTXt" and n < 4_000_000:
            data = f.read(n)
            f.seek(4, 1)
            if data.startswith(b"XML:com.adobe.xmp\x00"):
                rest = data[len(b"XML:com.adobe.xmp\x00"):]
                comp, rest = rest[0], rest[2:]
                parts = rest.split(b"\x00", 2)
                if len(parts) == 3 and not comp:
                    xmp = parts[2]
            continue
        if typ in (b"IDAT", b"IEND"):
            break
        f.seek(n + 4, 1)
    return w, h, xmp


def _ln(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _props(el):
    """Все атрибуты и простые вложенные тексты элемента по локальным именам (без пространств имён)."""
    d = {}
    for node in el.iter():
        for k, v in node.attrib.items():
            d.setdefault(_ln(k), v)
        if node is not el and len(node) == 0 and node.text and node.text.strip():
            d.setdefault(_ln(node.tag), node.text.strip())
    return d


def _f(v):
    try:
        return float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _clamp(v):
    return max(0.0, min(1.0, v))


def _texts(el):
    return [li.text.strip() for li in el.iter() if _ln(li.tag) == "li" and li.text and li.text.strip()]


def parse_packet(raw):
    """XMP-пакет -> {faces, title, desc, date}. faces: [{name, x, y, w, h, src}] (доли 0..1 от левого верхнего угла)."""
    out = {"faces": [], "title": "", "desc": "", "date": ""}
    try:
        text = raw.decode("utf-8-sig", errors="replace")
        m = re.search(r"<(?:\w+:)?xmpmeta.*?</(?:\w+:)?xmpmeta>", text, re.S)
        root = ET.fromstring((m.group(0) if m else text).encode("utf-8"))
    except (ET.ParseError, ValueError):
        return out
    for el in root.iter():
        t = _ln(el.tag)
        if t == "RegionList":                     # стандарт MWG: Area хранит центр рамки
            for li in el.iter():
                if _ln(li.tag) != "li":
                    continue
                p = _props(li)
                name = (p.get("Name") or "").strip()
                if not name or (p.get("Type") and p["Type"].lower() != "face"):
                    continue
                x, y, w, h = (_f(p.get(k)) for k in ("x", "y", "w", "h"))
                box = None
                if None not in (x, y, w, h) and (p.get("unit") or "normalized").lower() == "normalized":
                    box = (_clamp(x - w / 2), _clamp(y - h / 2), _clamp(w), _clamp(h))
                out["faces"].append({"name": name, "x": box[0] if box else None, "y": box[1] if box else None,
                                     "w": box[2] if box else None, "h": box[3] if box else None, "src": "mwg"})
        elif t == "RegionInfo":                   # Microsoft (Windows Photo Gallery, Picasa): Rectangle = левый верх, ширина, высота
            for li in el.iter():
                if _ln(li.tag) != "li":
                    continue
                p = _props(li)
                name = (p.get("PersonDisplayName") or "").strip()
                if not name:
                    continue
                rect = [_f(v) for v in re.split(r"[\s,;]+", (p.get("Rectangle") or "").strip()) if v != ""]
                box = tuple(_clamp(v) for v in rect[:4]) if len(rect) == 4 and None not in rect else None
                out["faces"].append({"name": name, "x": box[0] if box else None, "y": box[1] if box else None,
                                     "w": box[2] if box else None, "h": box[3] if box else None, "src": "ms"})
        elif t == "title" and not out["title"]:
            out["title"] = (_texts(el) or [""])[0]
        elif t == "description" and not out["desc"]:
            out["desc"] = (_texts(el) or [""])[0]
        elif t in ("DateTimeOriginal", "CreateDate") and not out["date"]:
            out["date"] = (el.text or "").strip()
        elif t == "PersonInImage":
            for n in _texts(el):
                if not any(f["name"].casefold() == n.casefold() for f in out["faces"]):
                    out["faces"].append({"name": n, "x": None, "y": None, "w": None, "h": None, "src": "iptc"})
        for k, v in el.attrib.items():
            if _ln(k) in ("DateTimeOriginal", "CreateDate") and not out["date"]:
                out["date"] = v
    # одно имя могло прийти и из MWG, и из MS: оставляем вариант с рамкой
    seen, uniq = {}, []
    for f in out["faces"]:
        key = (f["name"].casefold(), None if f["x"] is None else round(f["x"], 2), None if f["y"] is None else round(f["y"], 2))
        if f["x"] is None and any(u["name"].casefold() == f["name"].casefold() and u["x"] is not None for u in out["faces"]):
            continue
        if key not in seen:
            seen[key] = 1
            uniq.append(f)
    out["faces"] = uniq
    return out


def read(path):
    """Читает снимок. Возвращает {w, h, faces, title, desc, date, err}."""
    res = {"w": 0, "h": 0, "faces": [], "title": "", "desc": "", "date": "", "err": ""}
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    raw = None
    try:
        with open(path, "rb") as f:
            if ext in ("jpg", "jpeg"):
                res["w"], res["h"], raw = _jpeg(f)
            elif ext == "png":
                res["w"], res["h"], raw = _png(f)
        side = [path + ".xmp", os.path.splitext(path)[0] + ".xmp"]
        if raw is None:
            for s in side:
                if os.path.isfile(s):
                    with open(s, "rb") as f:
                        raw = f.read()
                    break
    except OSError as e:
        res["err"] = str(e)
        return res
    if raw:
        res.update({k: v for k, v in parse_packet(raw).items()})
    return res


def _rat(b, o, e):
    n, d = struct.unpack(e + "II", b[o:o + 8])
    return n / d if d else 0.0


def _gps_from_tiff(b):
    """Широта и долгота из блока TIFF/Exif (тег GPSInfo 0x8825) или None."""
    if len(b) < 8 or b[:2] not in (b"II", b"MM"):
        return None
    e = "<" if b[:2] == b"II" else ">"

    def ifd(off):
        if off < 8 or off + 2 > len(b):
            return {}
        n = struct.unpack(e + "H", b[off:off + 2])[0]
        r = {}
        for i in range(min(n, 200)):
            o = off + 2 + i * 12
            if o + 12 > len(b):
                break
            tag, typ, cnt = struct.unpack(e + "HHI", b[o:o + 8])
            r[tag] = (typ, cnt, o + 8)
        return r

    root = ifd(struct.unpack(e + "I", b[4:8])[0])
    if 0x8825 not in root:
        return None
    g = ifd(struct.unpack(e + "I", b[root[0x8825][2]:root[0x8825][2] + 4])[0])

    def coord(ref_tag, val_tag):
        if ref_tag not in g or val_tag not in g:
            return None
        off = struct.unpack(e + "I", b[g[val_tag][2]:g[val_tag][2] + 4])[0]
        if off + 24 > len(b):
            return None
        d, m, s = (_rat(b, off + 8 * k, e) for k in range(3))
        v = d + m / 60 + s / 3600
        ref = b[g[ref_tag][2]:g[ref_tag][2] + 1]
        return -v if ref in (b"S", b"W") else v

    lat, lon = coord(1, 2), coord(3, 4)
    if lat is None or lon is None or (lat == 0 and lon == 0) or abs(lat) > 90 or abs(lon) > 180:
        return None
    return [round(lat, 6), round(lon, 6)]


def gps(path):
    """GPS-метка фото (JPEG или TIFF): [широта, долгота] или None. Ошибки не прерывают работу."""
    try:
        with open(path, "rb") as f:
            head = f.read(2)
            if head == b"\xff\xd8":
                while True:
                    b = f.read(1)
                    while b and b != b"\xff":
                        b = f.read(1)
                    m = f.read(1)
                    while m == b"\xff":
                        m = f.read(1)
                    if not m or m[0] in (0xD9, 0xDA):
                        return None
                    if m[0] in (0xD8, 0x01) or 0xD0 <= m[0] <= 0xD7:
                        continue
                    ln = f.read(2)
                    if len(ln) < 2:
                        return None
                    n = struct.unpack(">H", ln)[0] - 2
                    if m[0] == 0xE1:
                        data = f.read(n)
                        if data.startswith(b"Exif\x00\x00"):
                            return _gps_from_tiff(data[6:])
                    else:
                        f.seek(n, 1)
            f.seek(0)
            data = f.read(33554432)
            return _gps_from_tiff(data)
    except (OSError, struct.error, ValueError):
        return None
