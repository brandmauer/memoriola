# Генератор генеалогического сайта

[English](README.md) | [Русский](README.ru.md)

**Превратите GEDCOM-родословную в готовый сайт семейной истории в один клик.**

Перетащите файл `.ged` (или ZIP-экспорт из Webtrees) на `tools\build_site.bat`: сайт соберётся и сам откроется в браузере. Без сервера, без базы данных, из программ нужен только Python. Результат это обычный статический HTML: работает без интернета, копируется на флешку или загружается на любой хостинг.

## Что получится

- Страницы людей и семей: события, заметки.
- Интерактивное древо предков.
- Места и карта: координаты берутся из GEDCOM и файлов KML/KMZ/GPX, недостающие **находятся автоматически по названию места**.
- Медиаархив: фото, документы, аудио, видео; файлы привязываются к людям по меткам лиц XMP, именам папок и названиям файлов.
- Отчёт о сборке (`admin.html`): какие проблемы найдены в данных.

## Скриншоты

| | Тёмная тема | Светлая тема |
|---|---|---|
| Древо | ![Древо, dark](screenshots/family-tree-dark.png) | ![Древо, light](screenshots/family-tree-light.png) |
| Люди | ![People, dark](screenshots/people-directory-dark.png) | ![People, light](screenshots/people-directory-light.png) |
| Карта | ![Map, dark](screenshots/places-map-dark.png) | ![Map, light](screenshots/places-map-light.png) |
| Источники и документы | ![Sources, dark](screenshots/sources-documents-dark.png) | ![Sources, light](screenshots/sources-documents-light.png) |


## Быстрый старт (Windows)

1. Установите **Python 3.10 или новее** (python.org).
2. Положите экспорт в `project/` под именем `family.ged` либо перетащите `.ged`/`.zip` на `tools\build_site.bat`. Фото и документы: `project/media/` (или укажите `media_dir` в `project/config.ini`).
3. Дважды щёлкните `tools\build_site.bat`. Сайт появится в `site/` и откроется сам.

Вариант из одного файла: `gensite_onefile.py` делает то же самое без папки `tools`.

## Настройки

Все параметры лежат в `project/config.ini`, у каждого есть комментарий: название и тема, с кого начинается древо, папка медиа и миниатюры, слои карты, автопоиск координат (`geocode`), офлайн-карта. Измените строку и пересоберите сайт. Слои карты, которым нужен ключ (MapTiler, CARTO), берут его из раздела `[keys]`; не публикуйте свои ключи.

Координаты мест вручную: `project/places_coords.csv` (`Место;Широта;Долгота`). Файлы KML/KMZ/GPX из `project/` показываются на карте под названием карты, записанным в файле. Подробнее: `tools/MAPDATA.md` (карты), `tools/CONFIG_THUMBS.md` (миниатюры), `tools/gensite/modules/README.md` (модули).

## Состав

```text
project/                 # ваши данные и настройки
  family.ged  media/  config.ini  *.kml  places_coords.csv  name_aliases.csv
tools/
  build_site.bat         # сборка в один клик (Windows)
  build.py  gensite/     # генератор, оформление, модули
site/                    # готовый сайт (откройте site/index.html)
```

## Приватность

Проверьте результат перед публикацией: в GEDCOM и медиафайлах часто есть сведения о живых людях и личные документы.


