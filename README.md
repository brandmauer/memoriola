# Genealogy Website Generator

[English](README.md) | [Русский](README.ru.md)

**Turn a GEDCOM family tree into a ready-made family-history website, in one click.**

Drop your `.ged` file (or a Webtrees ZIP export) on `tools\build_site.bat` and the site is built and opened in your browser. No server, no database, no installation beyond Python. The result is plain static HTML that works offline and can be copied to a flash drive or uploaded to any web host.

## What you get

- Pages for every person and family, with events, notes and a link to the long notes of an event.
- Interactive ancestor tree.
- Places and a map: coordinates from GEDCOM and KML/KMZ/GPX files are used, and the missing ones are **found automatically by place name** .
- Media archive: photos, documents, audio, video; files are linked to people by XMP face tags, folder names and file names.
- Build report (`admin.html`) listing problems found in the data.

## Screenshots

| | Dark theme | Light theme |
|---|---|---|
| Family tree | ![Family tree, dark](screenshots/family-tree-dark.png) | ![Family tree, light](screenshots/family-tree-light.png) |
| People | ![People, dark](screenshots/people-directory-dark.png) | ![People, light](screenshots/people-directory-light.png) |
| Map | ![Map, dark](screenshots/places-map-dark.png) | ![Map, light](screenshots/places-map-light.png) |
| Sources and documents | ![Sources, dark](screenshots/sources-documents-dark.png) | ![Sources, light](screenshots/sources-documents-light.png) |


## Quick start (Windows)

1. Install **Python 3.10 or newer** (python.org).
2. Put your export in `project/` as `family.ged`, or drag the `.ged`/`.zip` file onto `tools\build_site.bat`. Photos and documents go to `project/media/` (or set `media_dir` in `project/config.ini`).
3. Double-click `tools\build_site.bat`. The site appears in `site/` and opens automatically.

A single-file launcher, `gensite_onefile.py`, does the same without the `tools` folder.

## Settings

All options are in `project/config.ini`, each with a comment: title and theme, starting person of the tree, media folder and thumbnails, map layers, automatic coordinate search (`geocode`), offline map. Change a line, then rebuild. Map layers that need an API key (MapTiler, CARTO) take it from the `[keys]` section; do not publish your keys.

Manual place coordinates go to `project/places_coords.csv` (`Place;Latitude;Longitude`); extra map layers from KML/KMZ/GPX files placed in `project/` are shown on the map under the name of the map stored in the file. More: `tools/MAPDATA.md` (maps), `tools/CONFIG_THUMBS.md` (thumbnails), `tools/gensite/modules/README.md` (extension modules).

## Layout

```text
project/                 # your data and settings
  family.ged  media/  config.ini  *.kml  places_coords.csv  name_aliases.csv
tools/
  build_site.bat         # one-click build (Windows)
  build.py  gensite/     # generator, assets, modules
site/                    # generated website (open site/index.html)
```

## Privacy

Check the result before publishing: GEDCOM files and media often contain data about living people and private documents.

