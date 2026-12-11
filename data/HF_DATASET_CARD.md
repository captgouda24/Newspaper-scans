---
pretty_name: Newspaper-scans project data
tags:
- history
- economics
- newspapers
- chronicling-america
---

# Newspaper-scans project data

Large files for [captgouda24/Newspaper-scans](https://github.com/captgouda24/Newspaper-scans): prices, store ads
and market reports transcribed from US newspapers in the Library of Congress's
[Chronicling America](https://chroniclingamerica.loc.gov/), 1850–1922, together with the transport and business
sources used with them. Work in progress: transcriptions are added as collaborators finish them. The full record of
every file (source, date, size, checksum, script) is
[`data/MANIFEST.md`](https://github.com/captgouda24/Newspaper-scans/blob/main/data/MANIFEST.md) in the repository.

## Contents, sources and licences

Each folder keeps the licence of its source. If you reuse a file, follow its source's terms and cite it.

| Folder | What it is | Source | Licence / terms |
|---|---|---|---|
| `ads/nn_candidates/` | Newspaper Navigator ad boxes (with OCR) for the project's candidate-region papers, 1900–1922 | Library of Congress Newspaper Navigator (Lee et al. 2020), via [davanstrien/newspaper_navigator](https://huggingface.co/datasets/davanstrien/newspaper_navigator) | Public domain (LoC) |
| `bulk_test/` | A 5-page test shard of Chronicling America page images and OCR | Library of Congress, Chronicling America | Public domain (LoC) |
| `models/american_stories/` | American Stories layout model (YOLOv8, ONNX) | Dell et al., [American Stories](https://huggingface.co/datasets/dell-research-harvard/AmericanStories) project | As released by its authors (the American Stories dataset is CC BY 4.0); cite Dell et al. (2023) |
| `maps/scans/loc_*` | State road maps, 1916–1924 | Library of Congress | Public domain (LoC) |
| `maps/scans/clason1926/` | Clason's Touring Atlas (1926), state mileage maps | David Rumsey Map Collection | Published 1926, public domain in the US; scans by the [David Rumsey Map Collection](https://www.davidrumsey.com/), credit "David Rumsey Map Collection, David Rumsey Map Center, Stanford Libraries" |
| `maps/scans/rumsey_*` | Rand McNally and Clason maps, 1912–1926 | [David Rumsey Map Collection](https://www.davidrumsey.com/) | Images CC BY-NC-SA 3.0 (David Rumsey Map Collection): non-commercial use, attribution, share-alike |
| `maps/nber/DH2015.rar` | Railroad network data 1830–1920 | Donaldson & Hornbeck (2016, QJE) replication data | Redistributed from the authors' public release; cite Donaldson and Hornbeck (2016). Check the original release's terms before reuse |
| `maps/nber/HR2024.rar` | Transport network database, 1830–1920 | Hornbeck & Rotemberg (2024, JPE) | Redistributed from the authors' public release; cite Hornbeck and Rotemberg (2024). Check the original release's terms before reuse |
| `census_manufactures/` | Historical Census of Manufactures microdata, 1850–1880, and a sample with documentation | Hornbeck, Hsu, Humlum and Rotemberg, [cmfdata.org](https://cmfdata.org/) | Made public by its authors; redistributed here from their public release. Cite Hornbeck, Hsu, Humlum and Rotemberg. **Permanent: these files are never to be deleted from this dataset.** |
| `dun/rating_reader/` | Line crops of Dun Reference Book scans (rating column) with the project's transcribed rating codes, for training a rating reader | Library of Congress scans; labels by this project | Scans public domain (LoC); labels: see note below |
| `git_backups/` | `git bundle` backups of the public GitHub repository | This project | Same as the repository |
| `geo/plss/` | Public Land Survey System townships, sections (polygons + centroids) and quarter-quarter / government-lot centroids for KS, NE, IA, OH, MI, with flat lookups (meridian, township, range, section, aliquot -> lat/lon); README in the folder | BLM Cadastral National Spatial Data Infrastructure (CadNSDI), [gis.blm.gov](https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer) | Public domain (US federal) |
| `geo/mcd/` | County subdivisions (civil townships, cities, villages) for KS, NE, IA, OH, MI, 2020 boundaries, as a modern reference | US Census Bureau TIGER/Line 2020 | Public domain (US federal) |

The licence for the project's own transcriptions (ads, market reports, credit ratings) has not been chosen yet.
The underlying newspaper and Dun scans are public domain (Library of Congress).
