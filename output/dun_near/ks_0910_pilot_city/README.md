# Kansas 1909→1910 pilot: town strips plus city pages read in full

Files:
- `ks1909_merged.csv.gz`, `ks1910_merged.csv.gz`: the transcribed rows. The `source` column says strip or full_page.
- `links.csv`: the firm links. The `match` column is exact / fuzzy / base_name / surname / other_town.
- `town_counts.csv`: counts per town and buyer class.
- `handcheck_results.csv`: the 200-firm hand-check.
- `fix_city_towns_*.csv`: the town relabels on city pages.

How the rows were made:
- City sides were read in full with one side of padding either way: 34 sides in 1909 and 36 in 1910.
- Towns come from the reader's own headings plus `fix_city_towns.py`, which handles the wide bands on city pages.
- Linking is done by `link_firms.py`.

Results:
- **Share of 1909 firms still listed in 1910:** 0.747 in all target towns and 0.762 in towns under 150 firms.
  - Examples: Lawrence .87, Atchison .84, Hutchinson .82, Topeka .69, Wichita .64.
- **Hand-check** (run on the earlier links, before the base_name/surname/other_town rules):
  - All 100 continuing pairs are the same firm.
  - 60% of entries and 64% of exits are real.
  - The false ones were untranscribed parts of strips, big-city blocks filed under a small town, lines above a heading,
    and renamed successors.
  - The last two are now handled in the linking. The first two come from strips and do not arise when pages are read in full.
- **Reader spend for the pilot (list prices):** about $15 for the strips, $23 for the city sides, and $13 for the padding sides.
