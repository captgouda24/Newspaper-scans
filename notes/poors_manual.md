# Poor's Manual of the Railroads: full archive (2026-12-14)

Branch `claude/gallant-feynman-44wath`. Owner-approved goal: keep the **whole** *Poor's Manual of the Railroads of
the United States* (H.V. & H.W. Poor, New York, annual 1868-1924), not only the opening-date pages in
`rail_sources/`, so the project has the financial sections (capital stock and shares, funded debt, earnings and
expenses, balance sheets, corporate histories, officers). Published in the US before 1929: **public domain**.

## What's where

| What | Where |
|---|---|
| IA OCR per edition: `_hocr_searchtext.txt.gz` + `_hocr_pageindex.json.gz` (search text and its per-leaf offsets), `_djvu.txt.gz` (plain text, gzipped by us), `_chocr.html.gz` (word boxes, for table parsing) | HF `captgouda24/newspaper-ads-data`, `poors_manual/ia_ocr/<identifier>/` |
| Page scans per edition: `<id>.pdf` (IA's compressed PDF with OCR text layer) and `<id>_jp2.zip` (one JPEG 2000 per leaf at the scan's original resolution, IA "Single Page Processed JP2 ZIP"; `_tif.zip` for `poorsmanualrail00poorgoog`, which has no JP2s) | HF `poors_manual/ia_scans/<identifier>/` |
| Per-file index: edition year, IA identifier and volume label, leaves, HF path, bytes, SHA-256, source URL; plus one row per edition year 1868-1924 *without* an IA copy (HathiTrust-only or gap) | `data/poors_manual/editions_index.csv` (GitHub) |
| Scripts | `scripts/poors_manual/archive_ia.py` (download, upload, verify size + LFS sha256 on HF, delete), `scripts/poors_manual/coverage_rows.py` (HathiTrust-only and gap rows) |

Image choice: the JP2s are kept as IA serves them, not re-encoded (sampled pages: long side 3,400-4,300 px), so
small table type stays readable; the IA PDF is kept as well because it is compact and searchable. Nothing is
re-encoded.

## Coverage by edition year

Year = first year of the manual's title span ("for 1868-69" = 1868). This differs by one for the first volume from
`scripts/rail_dates/poors_search.py`, which labels `poorsmanualofrai1186unse` 1869.

- **On HF (Internet Archive, 28 items, 27 edition years):** 1868, 1869, 1873, 1874, 1876, 1877, 1878, 1880, 1881,
  1882, 1884, 1885, 1887, 1889 (two scans: `bub_gb_E6koAAAAYAAJ` and `manualrailroads00unkngoog`), 1891-1903.
  Two items were found beyond `data/rail_dates/poors_editions.csv`: `india.history.resource.73994` (the 1869-70
  edition, a 2026 re-upload of a 300 ppi scan; its files are named `73994_*`) and `manualrailroads00unkngoog`
  (a second, Harvard/Google scan of 1889; no hOCR, plain text only).
- **HathiTrust full view only, not archived:** 1870, 1871, 1872, 1875, 1879, 1883, 1886, 1888, 1890, 1904-1917,
  1919-1924 (identifiers in the index and in `data/rail_dates/poors_editions.csv`).
- **Gap (no digitized copy found):** 1918.

## HathiTrust: why not downloaded, and how it could be

`babel.hathitrust.org` answers every scripted request (even `robots.txt`) with a Cloudflare challenge
(`data/rail_dates/poors_editions.csv`, column `ocr_bulk_access`), and HathiTrust's terms ask for bulk downloads to
go through its research datasets rather than the page viewer, so nothing was scraped. Routes that would work:
(1) a **HathiTrust research dataset request** for the public-domain volumes of record 000636903 (full text and page
images, delivered by rsync after an agreement); (2) the **HTRC Extracted Features** files (public, per-page token
counts only: no layout, not enough for tables); (3) single volumes by hand in a browser (PDF download of a full-view
volume is allowed one at a time for people). Most of the 1904-1924 volumes are Google scans (`mdp.`, `coo.`,
`uiug.`); if they appear later on the Internet Archive (`bub_gb_*` items), `archive_ia.py` takes any IA id.

## Re-fetching

    pip install huggingface_hub
    python3 -c "from huggingface_hub import snapshot_download; snapshot_download('captgouda24/newspaper-ads-data', repo_type='dataset', allow_patterns=['poors_manual/ia_ocr/*'], local_dir='.', token='dummy')"

(`ia_scans/` is 30.9 GB, `ia_ocr/` 2.1 GB, 165 files in all; fetch one edition with `allow_patterns=['poors_manual/ia_scans/<id>/*']`.) To rebuild from
the source: `python3 -I scripts/poors_manual/archive_ia.py {ocr|chocr|scans} WORKDIR INDEX_CSV [ID ...]`.
A page leaf `nN` in the page index is `https://archive.org/download/<id>/page/nN.jpg` online and the N-th JP2 in
the zip.
