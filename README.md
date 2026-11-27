# Genealogy Website Generator

[English](README.md) | [Русский](README.ru.md)

**Turn a GEDCOM family tree into a browsable, static family-history website.**

Generate a website containing individual and family pages, a family tree, places, sources, a searchable media archive, and a map—ready to open locally or publish to a web host.

## Features

- **GEDCOM import:** build from a `.ged` file or a ZIP archive containing a GEDCOM export.
- **Individual and family pages:** browse people, relationships, and life events.
- **Family tree:** explore connected generations.
- **Places and maps:** use location data from GEDCOM, KML/KMZ files, and project mapping data.
- **Media archive:** include photographs and other files associated with the genealogy data.
- **Face annotations:** read XMP face/name annotations and assist with matching names to people in the tree.
- **Sources and search:** browse source records and search the generated site.
- **Customization:** configurable themes, fonts, and project settings.
- **Extensible:** add Python modules to extend site generation.
- **Build diagnostics:** review issues reported during processing.

## Quick start (Windows)

1. Install **Python 3.10 or newer**.
2. Extract the project archive, preserving its directory structure.
3. Put your GEDCOM export in `project/` as `family.ged` (a ZIP export is also supported), or keep the file elsewhere and pass it to the build script.
4. Place media files in `project/media/`.
5. Before building, edit `project/config.ini` and add valid API keys for the map layers you intend to use (see [Project settings](#project-settings)).
6. Run `gensite_onefile.py`.
7. The generated website will be available in `site/`. The `project/` directory contains sample data, so you can simply run the script to see how it works.

## Command-line usage

Run from the project root:

```bash
python tools/build.py --gedcom project/family.ged --out site
```

The build script also supports options for project/config paths and KML files. See:

```bash
python tools/build.py --help
```

## Project settings

Project options are configured in `project/config.ini`. Edit the file before building; rebuild the site after changing settings.

- **Site identity:** `title` and `subtitle` set the website name and introductory text.
- **Appearance:** `theme` selects the visual theme (`ivory`, `graphite`, `forest`, `sepia`, or `ocean`); `font` selects the font (`literata`, `inter`, `manrope`, or `ptsans`).
- **Family tree:** `start_person` sets the starting individual (for example, `I1`; empty means the first person in the GEDCOM file); `generations` sets the number of ancestor generations shown.
- **Media:** `media_mode = copy` copies media into the generated site, making it portable; `link` references the media folder instead.
- **Face annotations:** `faces_unconfirmed = show` displays unconfirmed XMP name matches as suggestions; `hide` shows only confirmed matches listed in `project/name_aliases.csv`.
- **Maps:** `map_light` and `map_dark` choose the default map layers for light and dark themes. Available layer IDs are listed in the `[maps]` section.

**Map API keys must be added to `project/config.ini` before building.** In the `[keys]` section, replace `YOUR_API_KEY` with your own key for each provider used by the selected map layers. The sample configuration includes MapTiler and CARTO key fields and links to their key pages. Layers that do not require a key can be used without one. Do not publish your private API keys in a public repository.

## Screenshots

### Family tree
| Dark theme | Light theme |
|---|---|
| ![Family tree — dark theme](screenshots/family-tree-dark.png) | ![Family tree — light theme](screenshots/family-tree-light.png) |

### People directory
| Dark theme | Light theme |
|---|---|
| ![People directory — dark theme](screenshots/people-directory-dark.png) | ![People directory — light theme](screenshots/people-directory-light.png) |

### Map
| Dark theme | Light theme |
|---|---|
| ![Map — dark theme](screenshots/places-map-dark.png) | ![Map — light theme](screenshots/places-map-light.png) |

### Sources and documents
| Dark theme | Light theme |
|---|---|
| ![Sources and documents — dark theme](screenshots/sources-documents-dark.png) | ![Sources and documents — light theme](screenshots/sources-documents-light.png) |

## Project layout

```text
project/                 # Your genealogy project data and settings
  family.ged             # GEDCOM input (example/default name)
  media/                 # Photos and other media
  config.ini             # Project configuration
  *.kml / *.kmz           # Optional map data
tools/
  build_site.bat          # Windows build launcher
  build.py                # Main build script
  gensite/                # Generator modules and assets
  gensite/modules/        # Extension modules
site/                     # Generated website
screenshots/              # README screenshot gallery
```

## Extending the generator

The generator supports extension modules in `tools/gensite/modules/`. An example module is included in the project; see the modules README for the extension interface and conventions.

## Output

The generated site is static HTML, CSS, and JavaScript. Open `site/index.html` in a browser or upload the contents of `site/` to a static web host. Some external map or online resources may depend on connectivity or their own configuration.

## Data

Use your own GEDCOM export and media collection. Check the generated output before publishing, especially if your genealogy data contains information about living people or private documents.
