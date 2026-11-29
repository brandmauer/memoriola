"""Автоматические координаты мест родословной: поиск по названию места из GEDCOM.

Порядок источников координат (первый найденный побеждает): places_coords.csv (вручную) > GEDCOM (MAP/LATI/LONG) > KML/GPX > этот модуль.
Поиск: OpenStreetMap Nominatim (запасной сервер Photon). Ответы сохраняются в project/geocache.json, поэтому при следующих сборках
интернет нужен только для новых мест. Нет интернета: места остаются без координат, сборка не прерывается, поиск повторится позже.
Если точное название не найдено, ищется укрупнённое (без деревни, без района): такая точка помечается «приблизительно».
Только стандартная библиотека Python.
"""
import csv
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import textio

NOMINATIM = "https://nominatim.openstreetmap.org/search"
PHOTON = "https://photon.komoot.io/api/"
UA = "gensite-genealogy/0.1 (family tree site builder; local use)"
PAUSE = 1.1               # секунд между запросами (правило Nominatim: не чаще одного в секунду)
REQ_TIMEOUT = 15
FAIL_LIMIT = 3            # столько подряд сетевых сбоев, и поиск прекращается (нет интернета)
NEG_DAYS = 90             # «не найдено» помнится столько дней, потом ищется снова
TOTAL_LIMIT = 900         # секунд на весь поиск за одну сборку (config.ini: geocode_limit); недостающее докачается в следующий раз
MAX_VARIANTS = 4          # запросов на одно место
CACHE_V = 2               # версия кэша: при смене способа выбора результата старые ответы отбрасываются
CITIES = {"москва", "санкт-петербург", "севастополь", "ленинград", "петербург"}   # города федерального значения: область рядом с ними в записях бывает чужой («Москва, Московская обл.»)
_SETTLE = {"city", "town", "village", "hamlet", "suburb", "neighbourhood", "quarter", "isolated_dwelling", "locality", "municipality", "borough", "city_district"}

_NOISE = re.compile(r"^[\s?.\-–—_/\\()]*$|^(неизвестн\w*|не\s*известн\w*|нет\s+данных|н/д|без\s+места|unknown|n/?a)$", re.I)
_DROP_SEG = re.compile(r"^(российская\s+империя|российская\s+федерация|ссср|рсфср|russian\s+empire|ussr|soviet\s+union)$", re.I)
_PREFIX = re.compile(r"^(?:(?:д|дер|с|г|гор|п|пос|пгт|рп|х|хут|ст|ст-ца|а|сл|им|ур|уроч)\.\s*|(?:деревня|село|город|посёлок|поселок|хутор|станица|аул|слобода|село)\s+)(?=\S)", re.I)
_WORDS = ((re.compile(r"\bр-?н\b\.?", re.I), "район"), (re.compile(r"\bр-?он\b\.?", re.I), "район"), (re.compile(r"\bобл\b\.?", re.I), "область"),
          (re.compile(r"\bреспублика\b|\bреспуб\b\.?|\bресп\b\.?", re.I), "республика"), (re.compile(r"\bгуб\b\.?", re.I), "губерния"),
          (re.compile(r"\bг\.\s*о\.", re.I), "городской округ"), (re.compile(r"\bАО\b"), "автономный округ"))


def clean_segment(s):
    s = re.sub(r"[?\[\]{}]", " ", s or "")
    s = _PREFIX.sub("", s.strip())
    for rx, rep in _WORDS:
        s = rx.sub(rep, s)
    return re.sub(r"\s+", " ", s).strip(" .;")


def is_noise(name):
    return bool(_NOISE.match((name or "").strip()))


def variants(name):
    """Название места -> [(запрос, число отброшенных первых частей)]. GEDCOM пишет от малого к большому: «деревня, район, область, страна».
    Сначала полное название, затем «первая часть + регион», затем всё более крупное место (последнее считается приблизительным)."""
    segs = [clean_segment(x) for x in (name or "").split(",")]
    segs = [x for x in segs if x and not _DROP_SEG.match(x) and not is_noise(x)]
    if not segs:
        return []
    if segs[0].casefold() in CITIES:
        segs = segs[:1]                                      # «Москва, Московская обл., Россия»: ищем сам город, а не область
    out = [(", ".join(segs), 0)]
    if len(segs) >= 3:
        out.append((", ".join(segs[:1] + segs[-2:]), 0))        # без промежуточных частей (устаревший район), но с регионом: тёзок не путаем
    for k in range(1, min(len(segs), 3)):
        if len(segs) - k >= 1:
            out.append((", ".join(segs[k:]), k))
    seen, res = set(), []
    for q, k in out:
        if q.casefold() not in seen:
            seen.add(q.casefold())
            res.append((q, k))
    return res[:MAX_VARIANTS]


def _get(url, params, opener=None):
    full = url + "?" + urllib.parse.urlencode(params)
    if opener:
        raw = opener(full)
    else:
        req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.5"})
        with urllib.request.urlopen(req, timeout=REQ_TIMEOUT) as r:
            raw = r.read()
    return json.loads(raw.decode("utf-8"))


def _valid(lat, lon):
    return -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0)


def _pick(items):
    """Из ответов Nominatim выбирается населённый пункт (place=city/town/village...), а не граница области или района:
    у границы «центр» бывает в стороне от самого города. Нет пункта: первый ответ, как отдал сервер."""
    if not items:
        return None
    for it in items:
        if it.get("category", it.get("class")) == "place" and it.get("type") in _SETTLE:
            return it
    return items[0]


def lookup(query, opener=None):
    """Один запрос. -> {"lat", "lon", "label"} или None (сервер ответил, но ничего не нашёл). Сетевые ошибки поднимаются как OSError."""
    last = None
    try:
        data = _get(NOMINATIM, {"q": query, "format": "jsonv2", "limit": 6, "accept-language": "ru"}, opener)
        if isinstance(data, list):
            it = _pick(data)
            if it is None:
                return None
            lat, lon = float(it["lat"]), float(it["lon"])
            if _valid(lat, lon):
                return {"lat": round(lat, 6), "lon": round(lon, 6), "label": str(it.get("display_name", ""))[:160]}
            return None
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
        last = e
    try:                                    # запасной сервер: Nominatim не ответил
        data = _get(PHOTON, {"q": query, "limit": 5, "lang": "default"}, opener)
        feats = data.get("features") or []
        if not feats:
            return None
        ft = next((f for f in feats if (f.get("properties") or {}).get("osm_key") == "place" and (f.get("properties") or {}).get("osm_value") in _SETTLE), feats[0])
        lon, lat = ft["geometry"]["coordinates"][:2]
        pr = ft.get("properties") or {}
        if not _valid(lat, lon):
            return None
        label = ", ".join(str(pr[k]) for k in ("name", "county", "state", "country") if pr.get(k))
        return {"lat": round(float(lat), 6), "lon": round(float(lon), 6), "label": label[:160]}
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError, IndexError) as e:
        raise OSError(str(last or e))


def load_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
        if isinstance(c, dict) and isinstance(c.get("q"), dict) and c.get("v") == CACHE_V:
            return c
    except (OSError, ValueError):
        pass
    return {"v": CACHE_V, "q": {}}


def save_cache(path, cache):
    if not path:
        return
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=0, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        pass


def _num(s):
    try:
        return float(str(s).strip().replace(",", ".").replace("°", ""))
    except ValueError:
        return None


def read_manual(path):
    """places_coords.csv: Место; Широта; Долгота (можно «Место; 55.75, 37.62»). Первая строка с заголовком необязательна. -> {название: (lat, lon)}."""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    for r in csv.reader(io.StringIO(textio.read_text(path).text), delimiter=";"):
        r = [x.strip() for x in r]
        if len(r) < 2 or not r[0]:
            continue
        if len(r) >= 3:
            lat, lon = _num(r[1]), _num(r[2])
        else:
            parts = re.split(r"[\s,]+", r[1].strip())
            lat, lon = (_num(parts[0]), _num(parts[1])) if len(parts) >= 2 else (None, None)
        if lat is None or lon is None or not _valid(lat, lon):
            continue
        out[" ".join(r[0].split()).casefold().replace("ё", "е")] = (lat, lon)
    return out


def _key(name):
    return " ".join((name or "").split()).casefold().replace("ё", "е")


def apply_manual(model, manual):
    """Ручные координаты главнее всех остальных. -> число мест."""
    n = 0
    for pl in model.places.values():
        v = manual.get(_key(pl.name))
        if v:
            pl.lat, pl.lon, pl.coord_src, pl.coord_approx = v[0], v[1], "places_coords.csv", False
            n += 1
    return n


def run(model, cache_path, enabled=True, limit=TOTAL_LIMIT, log=print, opener=None, sleep=time.sleep, clock=time.time):
    """Ищет координаты местам без них. -> {"found", "cached", "approx", "missing", "offline", "skipped"}.
    Места с большим числом упоминаний ищутся первыми: если время вышло, остальное докачается в следующую сборку."""
    st = {"found": 0, "cached": 0, "approx": 0, "missing": 0, "offline": False, "skipped": 0}
    todo = sorted((p for p in model.places.values() if p.lat is None or p.lon is None), key=lambda p: (-len(p.uses), p.name.casefold()))
    if not todo:
        return st
    cache = load_cache(cache_path)
    q = cache["q"]
    now = time.time()
    deadline = clock() + max(30, limit)
    fails, dirty, asked, last_req = 0, 0, 0, 0.0

    def fresh(e):
        return e is not None and (not e.get("none") or now - e.get("t", 0) < NEG_DAYS * 86400)

    for pl in todo:
        if is_noise(pl.name):
            st["skipped"] += 1
            continue
        got, k_used, net = None, 0, False
        for query, k in variants(pl.name):
            e = q.get(query)
            if not fresh(e):
                if not enabled or st["offline"] or clock() > deadline:
                    break                   # более точный вариант не проверен: приблизительным не подменяем
                wait = PAUSE - (clock() - last_req)
                if wait > 0:
                    sleep(wait)
                last_req = clock()
                try:
                    res = lookup(query, opener)
                except OSError as ex:
                    fails += 1
                    log("не удалось найти «%s»: %s" % (query, ex))
                    if fails >= FAIL_LIMIT:
                        st["offline"] = True
                    break
                fails, net = 0, True
                asked += 1
                e = q[query] = dict(res, t=int(now)) if res else {"none": 1, "t": int(now)}
                dirty += 1
                if asked % 25 == 0:
                    log("поиск координат: запросов %d, найдено мест %d" % (asked, st["found"]))
                    save_cache(cache_path, cache)
                    dirty = 0
            if e and not e.get("none"):
                got, k_used = e, k
                break
        if got:
            pl.lat, pl.lon = got["lat"], got["lon"]
            pl.coord_approx = k_used > 0
            pl.coord_src = "OpenStreetMap" + (" (приблизительно, найдено: %s)" % got.get("label", "")[:70] if k_used else "")
            pl.coord_label = got.get("label", "")
            st["found"] += 1
            st["approx"] += 1 if k_used else 0
            st["cached"] += 0 if net else 1
        else:
            st["missing"] += 1
    if dirty:
        save_cache(cache_path, cache)
    return st
