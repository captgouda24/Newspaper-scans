# Do small-town papers run before and after the railroad? (2026-12-06)

Paper towns: Chronicling America titles with >=26 issues in a year (data/raw/ca_title_year_issues_1850_1922.csv), big
cities excluded, located with GNIS (claude/maps data/national/gazetteer_gnis_us.csv.gz). Rail: Atack 1826-1911 GIS
(claude/maps data/raw/maps/atack/), earliest InOpBy of any line within 2 miles. InOpBy after 1870 is a benchmark year
(1872, 1877, 1881, 1889, 1893, 1898, 1903, 1911); only 231 of 15,085 segments in these states have an exact date.

| state | paper towns | paper before and after first rail (generous: benchmark year = arrival) | conservative (before the previous benchmark) | intervals with 25+ new rail miles within 15 mi |
|---|---|---|---|---|
| Kansas | 33 | 4 | 1 (Emporia) | 10 in 7 towns |
| Nebraska | 26 | 5 | 1 (Red Cloud) | 6 in 5 towns |
| Ohio | 66 | 12 (mostly 1850s-1872) | 8 | 15 in 11 towns |
| Michigan | 23 | 4 | 1 (Alpena) | 8 in 6 towns |
| Iowa | 28 | 6 | 4 | 10 in 7 towns |

Almost every digitized small-town paper starts after its town had a railroad. A second-railroad count was attempted
(scripts/region/shocks.py) but Atack's RRname field doesn't separate companies usably; its zero result is not a finding.
Files: paper_towns_rail.csv (town, rail benchmark year, paper run); scripts in scripts/region/.
