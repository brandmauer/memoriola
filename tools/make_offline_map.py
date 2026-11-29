#!/usr/bin/env python3
"""Готовит офлайн-карту: слои GeoJSON -> один пакет project/offline_map.pack.json.

Запуск из корня проекта:
  python tools/make_offline_map.py project/mapdata --focus 55.75,37.62 --focus 56.3,44.0 --km 40
  python tools/make_offline_map.py regions.geojson districts.geojson forests.geojson water.geojson rivers.geojson places.geojson --out project/offline_map.pack.json

Файлы: любые GeoJSON или GeoJSONSeq (osmium export). Слой определяется по тегам OSM или по имени файла
(regions, districts, forests, water, rivers, places, residential). --focus повторяется: вокруг этих точек (радиус --km)
сохраняются мелкие объекты (деревни, малые реки, лес); вне фокуса остаются районы, крупные реки и озёра, города.
Без --focus подробно всё. Если папка project/mapdata есть, build.py соберёт карту сам и пакет вручную не нужен.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from gensite import offmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="файлы GeoJSON или папки с ними")
    ap.add_argument("--out", default="project/offline_map.pack.json")
    ap.add_argument("--focus", action="append", default=[], metavar="ШИРОТА,ДОЛГОТА")
    ap.add_argument("--km", type=float, default=40.0, help="радиус подробной зоны вокруг каждой точки фокуса")
    ap.add_argument("--zmax", type=int, default=12, help="максимальный масштаб, на котором нужна детальность (10..14)")
    a = ap.parse_args()
    files = []
    for p in a.inputs:
        if os.path.isdir(p):
            files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith((".geojson", ".json", ".geojsonl", ".geojsons")) and not f.endswith(".pack.json"))
        else:
            files.append(p)
    if not files:
        print("Нет входных файлов")
        return 2
    try:
        pts = [tuple(float(x) for x in f.split(",")) for f in a.focus]
    except ValueError:
        print("--focus: ожидается ШИРОТА,ДОЛГОТА, например 55.75,37.62")
        return 2
    pack = offmap.build_pack([(f, "") for f in files], offmap.focus_boxes(pts, a.km) if pts else None, max(8, min(15, a.zmax)), log=print)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(offmap.dumps(pack))
    print("Готово: %s (%.2f МБ)" % (a.out, os.path.getsize(a.out) / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
