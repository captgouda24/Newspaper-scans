# State newspapers & markets map: build specification

A self-contained specification of the one-page interactive map built by `tools/state_map/` (Kansas, Nebraska), written
so that the page can be rebuilt for any US state without reading the code. Where this text and the code disagree, the
code wins; section 10 lists what in the code is ambiguous.

Published examples: Kansas (https://claude.ai/artifact/HP6vYL7PyJJypG7WHaMEDV), Nebraska
(https://claude.ai/artifact/4fGTyGautaAx7V2jKyVJMi). Both were built before the latest code: the Kansas build has no
`stname`/`st` keys and its non-CA source field is a 0/1 flag, and neither has the Nebraska source-layer view (`ov`).

## 1. Purpose and audience

Economic historians use the page to see **where local agricultural market prices were printed, 1870–1922** (slider
from 1868), and how much of that record is digitized and read. For one state it shows:

- every town with a Chronicling America (CA) paper, coloured by what CA holds and what the project has read for local
  market reports in the chosen year;
- the papers the Library of Congress US Newspaper Directory lists that CA lacks (grey rings), so the digitized sample
  can be compared with what was published;
- railroads drawing in by the year they appear on Jeremy Atack's maps, with inferred stops, because rail arrival
  changes local prices;
- per town: year-by-year coverage strips for each paper and monthly price charts for the town's own market, with the
  state median for comparison.

Audience: the project's researchers and reviewers, and anyone choosing which papers or archives to read next.

## 2. UI behaviour

### 2.1 Layout

| part | content |
|---|---|
| header (gold band `#e0a526`) | h1 title, lede, figures row, "Loading data… N.N MB" progress while `data.json` streams in |
| main, left `<section>` | (Nebraska) mode buttons and layer filter; map SVG; year controls; legend; "Pin size" and "Show" toggles; railroad note; 5-figure summary (`#sum`) |
| main, right `<aside id=panel>` | town panel (`aria-live=polite`) |
| footer | source notes, then notes generated from `stats`/`ncstats` |

Grid: two columns `1.45fr / 1fr` with 28 px gap; one column at ≤ 900 px. Above 900 px the left section is
`position: sticky; top: 0`. Content max width 1240 px. Title `{state} newspapers: local prices by town and year` unless
`states.py` gives `title`. Fonts: Barlow Condensed 600/700 (headings, big numbers) and Barlow 400/500/600 from Google
Fonts with Arial fallbacks.

Header figures (left to right): papers with any CA issue 1870–1922 and their towns; issues held; issues read; issues
with a home-town market report; usable local quotes (`stats.kept`) and towns with any; non-CA papers (`nc.length`) and
the new towns they add; (if `ov`) Advantage + UNL titles and their issues read.

### 2.2 Year controls

- Slider `#yr`: range **1868–1922**, step 1. Data years are `y0`=1870 to `y1`=1922; at 1868–1869 there are no paper
  data, so pins are empty and only railroads change. Page starts at 1868.
- `#year` shows the year in 52 px condensed type.
- Play button `#play` (48 px circle, ▶ / ❚❚, `aria-label` "Play years" / "Pause"): steps +1 year every 650 ms
  (1400 ms under `prefers-reduced-motion`); stops at 1922; pressing play at 1922 restarts from 1868.
- Arrow keys Left/Right step one year (clamped 1868–1922), on the whole document, except with Alt/Ctrl/Meta, when the
  slider has focus (it handles arrows itself), or when focus is in a text input/textarea/select/contenteditable
  (checkboxes do not block).
- Every year change redraws rails, pins, the summary, and, if a town is open, its non-CA list, the strip highlight and
  the charts.

### 2.3 Pins (year-by-year view)

One `<circle class="pin …">` per town, at the town's page x/y. For a town and year, over its CA papers' year entries
`[held, read, home, quotes, status]` (section 3.4) sum the first four and take the max status:

| class | rule | colour (light / dark) |
|---|---|---|
| `price` | max status = 2 | `#c8371d` / `#ff6a45` |
| `scat` | max status = 1 | `#e8a796` / `#8a4a3c` |
| `read` | summed read > 0 | `#3f5f7f` / `#86a9cc` |
| `held` | summed held > 0 | `#b8b09e` / `#6b6558` |
| `held empty` | `held`, and every paper with issues that year has decade mark `n` (read, nothing found) | held fill, dashed 3 2 stroke in read colour |
| `none` | none of the above; drawn only for towns with CA papers | no fill, held-colour stroke 1.2, opacity .6 |
| `nonca` | would be `none`, but n > 0 non-CA titles publish that year | no fill, grey (`--mute`) stroke 1.8 |

n = the town's non-CA titles whose year runs include the year. A town with no CA papers and n = 0 is not drawn. A
coloured pin with n > 0 gets a grey **halo** ring (`r + 2.6`, not clickable).

Radius:

| state | radius |
|---|---|
| `none` | 2.5 |
| `nonca` | 2.5 + 1.6·√n |
| others, size by "issues held" (default) | 4 + 1.1·√held |
| others, size by "price quotes" | quotes > 0 ? 5 + 0.9·√quotes : 4 |

Draw order: `none`, then `nonca`, then the rest by the size measure descending (small pins on top). Each pin:
`tabindex=0`, `role=button`, `aria-label` and `<title>` =
`"{town}, {year}: {held} issues held, {read} read, {home} with a home-town report, {quotes} price quotes[; n papers
published but not in Chronicling America]"`; for `nonca`: `"{town}[ (county, approximate)], {year}: n papers
published, none in Chronicling America"`. Click or Enter/Space opens the town panel. The selected town gets a ring
(`r + 4`, ink stroke 2.2) and a 15 px label to the right (to the left if x > 80% of width).

"Pin size" buttons (`#sz-iss`, `#sz-q`, `aria-pressed`) switch the size measure. "Show" buttons toggle railroads
(`#tg-rail`), stops (`#tg-stop`) and non-CA rings and halos (`#tg-nc`) by classes on the map SVG.

Legend (year view only), in order: no issues in CA (small ring); published, not in CA (grey ring; ring round a
coloured pin = both); held, not yet read; read, no local market report; local prices found; scattered mentions only;
decade sampled, no local market found (dashed); railroad in operation; line first on the map this year (red); built
between two maps (dashed); stop (inferred).

Summary `#sum` (5 cells, 2 columns at ≤ 520 px): papers publishing in the year (CA papers with issues or in `pub` +
non-CA titles publishing; non-CA count in brackets); papers held in CA (issues, towns); papers read (issues); papers with
status 2 (towns, home-town issues; + papers with status 1 as "scattered"); price quotes that year.

### 2.4 Railroads and stops

Railroads use `y = min(year, 1911)` (the 1911 network is held after 1911). For each line group `{lo, hi, mi, d}`:

| condition | drawing |
|---|---|
| `lo ≥ y` | not drawn |
| `lo < y < hi` | `pend`: width 1.3, dashed 4 4, opacity .45 ("built between two maps") |
| `hi ≤ y`, `hi ≠ year` | solid ink line, width 2 |
| `hi = year` | `new`: red, width 2.6; if the year moved forward by 1–2 years, it animates in (`pathLength=1`, dash-offset 1 → 0 over 1.6 s; off under reduced motion) |

Tooltip: `"{mi} miles of line on Atack's {hi} map (built {lo+1}–{hi})"` (or `({hi})` for a one-year interval).
Stops `[name, x, y, lo, hi]`: drawn if `lo < y`; filled dot r 2.2, opacity .55 if `hi ≤ y`, else hollow (`pend`).
Tooltip `"{name}: line within 2 km by {hi} (built {lo+1}–{hi}) (inferred stop)"`. Order of SVG groups: counties, state
outline, rail, stops, ov, pins, selection.

### 2.5 Non-CA papers

Grey rings and halos (2.3). In the town panel a section "Not in Chronicling America": "{k} titles in the LoC US
Newspaper Directory; {m} publishing in {year} (bold)"; publishing titles listed bold first, the rest in a
`<details>` "{r} other years' titles"; both sorted by first year. Item: `title <small>lccn · published {runs as
"1880–1885, 1890"}[ (directory dates {d}, start|end|both ends uncertain)] · {source label}</small>`.

### 2.6 Town panel

Opens on load on the town with the most usable quotes (`q`). Contents in order:

1. h2 town name (38 px).
2. Sub-line. With CA papers: `{county} County[ (placed at the county centre: town not found in GNIS)] · {p} papers in
   Chronicling America[, {k} more not in it] · {held} issues held, {read} read, {home} with a local report, {q} usable
   home-town quotes` (totals over 1870–1922). Without: `{county} County · no paper in Chronicling America · {k} in the
   newspaper directory`.
3. Railroad line: `Railroad: first line within 2 km is on Atack's {hi} map, so it opened between {lo+1} and {hi}` (or
   `({hi})`), `; shaded gold on the charts` if it has CA papers; else `no line within 2 km on Atack's maps through 1911`.
4. (CA towns) a key sentence for the bars, then per CA paper (sorted by title):
   - `<b>title</b> <small>{years from title} · {lccn}</small>`;
   - **coverage strip**: CSS grid of 53 columns (1870–1922), 34 px high, 1 px gaps. Cell for a year with entry
     `v`, `mx` = the paper's max held in any year: three bars from the bottom, overlapping — grey held `v0/mx`
     (min 6% if > 0), blue read `min(v1, v0 or v1)/mx` (min 6% if > 0), red home `min(v2, v0 or v2)/mx` (min 6% if
     v2 or status > 0; light red if status = 1). A year with no entry that is in the paper's `m` list is a full-height
     pale gold cell (`#efd9a3` / `#5b4b26`): published (paper or lineage), not in CA. Cell title gives the numbers.
     The current year's cell has a 2 px ink outline. Clicking a cell sets the year;
   - **decade row** under the strip: spans of 10 columns (last span 3, labelled `'20`), labels `1870s`…; mark from
     `e`: `o` → ✓ red, `s` → ~ light red, `n` → ✗ blue, `-` → plain.
5. The non-CA section (2.5).
6. (CA towns) h3 "Local price history", the commodity checklist, then charts.

**Commodity checklist** (`#chk`): one chip per commodity series the town has, sorted by number of months descending.
Chip: checkbox, label `comm.n`, small `{unit} · {months} mo`. Default ticked: series whose product is wheat, corn,
hogs_live, butter or eggs and that are not store prices; if none, the first three. Shown: the first 14 plus any
ticked; a link button "all N commodities" shows the rest. Under it a checkbox (default on) "Show {State} median
(dashed blue: median of all towns' monthly prices)". The ticked set resets when another town is picked. No usable
series: "No usable home-town price quotes for this town yet."; none ticked: "Tick a commodity above to chart it."

**Price chart** (one per ticked series, 110 px high, width = container, redrawn on resize):

- header `"{name}, per {unit word}"` and on the right `"{year}: {median here} here, {median state} {State}"` (upper
  median of that year's monthly points; "–" if none); hovering shows the nearest point within 24 px as
  `"{Mon} {YYYY}: {price}"`;
- x: months 1870-01 … 1922-12 (`x = L + (m+0.5)/636·(W−L−R)`, L 40, R 8, top 8, bottom 20), ticks and labels at
  1870, 1880, … 1920;
- y: from the 1st to 99th percentile of the town's points (plus state points if shown), padded 8% each side, floor 0;
  values clipped to the range; three labels (low, mid, high);
- town line red 1.8 px; state median dashed blue 1.2 px; a line breaks where consecutive points are > 18 months
  apart; dots (r 2) if fewer than 80 points;
- rail band: gold (opacity .18) from Jan of `rr[0]+1` to the end of `rr[1]`, a gold line at its end and the label
  "rail";
- current year: gold band (opacity .35) and an ink line at January.

Units words: bu bushel, lb lb, cwt 100 lb, doz dozen, ton, bbl barrel, each, head, sack, gal gallon, cord, pk peck,
qt quart, box, bunch, pair, yd yard, M 1,000 board feet, pack package; others as coded. Money: ≥ $10 `$x.x`; ≥ $1
`$x.xx`; else cents (`12¢`, `4.5¢` below 10¢).

### 2.7 Source-layer view (Nebraska, when `data.ov` exists)

- Mode buttons "Map: where the papers are (all years) | year by year" (`aria-pressed`). The page opens in the
  all-years view; switching to it stops play. In the all-years view the pins group, year controls, legend and
  pin-size buttons are hidden and the layer filter is shown; in the year view the `ov` group is hidden.
- Layer filter: one checkbox chip per layer with a swatch and count — "Local market reports found" (`{rep_towns}
  towns · towns sized by issues with a report`), "Chronicling America", "Advantage county archives", "UNL Nebraska
  Newspapers", "Archives not yet obtained" (`Community History Archive, Ord, Wayne`). All on by default. Unticking
  hides that layer and closes the popup.
- Marks per site (one per town and source), offset so co-located sources do not cover each other:

| layer | shape | fill | offset (x, y) | radius (n = titles) |
|---|---|---|---|---|
| `ca` | circle | read blue | 0, 0 | 3 + 1.2·√n |
| `adv` | square (half-side r) | orange `#d9822b` / `#f0a050` | +5, +1 | 3 + 1.2·√n |
| `unl` | diamond (half-diagonal 1.35 r) | purple `#7b4ea3` / `#b48ad8` | −5, +1 | 3 + 1.2·√n |
| `na` | hollow triangle | none, grey stroke | 0, −6 | 3.2 + 0.9·√n |
| `rep` | ring | red, fill opacity .22 | 0, 0 | 3 + 1.5·√k (k = issues with a report) |

  Draw order: rep rings (bottom), na, ca, unl, adv.
- Click/Enter on a mark: a popup (`role=dialog`, max 380 px) next to the point listing every title of every source at
  that town name, with a coloured dot, title, years and a line: CA `"Chronicling America · {held} issues in CA · {read}
  read · {k} with a local report | no local report found · {lccn}"`; adv/unl `"… · {dl} issues downloaded · …"` (adv
  adds the archive host); na `"{archive} ({host}) · not yet obtained · {pages} pages"`. Close button focused on open;
  Escape, the × or a click on empty map closes it. Clicking a site also opens the matching CA town (same name) in the
  panel.
- Summary in this view: CA titles/towns/read/with report; Advantage titles/towns/downloaded/read/with report; UNL the
  same; titles not yet obtained/towns; towns with a local report (issues).

### 2.8 Light/dark, mobile, accessibility

- Colours are CSS custom properties with `light-dark()`; `color-scheme: light dark` follows the system;
  `:root[data-theme=light|dark]` forces one (set by the host; the page has no theme switch). County fill
  `#f3efe4` / `#1d242c`, county lines in the background colour, state outline grey.
- Width: one column at ≤ 900 px, summary 2 columns at ≤ 520 px; `overflow-x: clip`; nothing may make the document
  wider than the viewport (checked at 420 px). Map is an SVG with `viewBox 0 0 w h`, width 100%.
- Accessibility: map `role=img` with an aria-label; every pin and layer mark focusable (`tabindex=0`, `role=button`,
  `aria-label` = tooltip), Enter/Space activate; visible focus (3 px red outline for controls, thick ink stroke for
  marks); toggle buttons use `aria-pressed`; panel `aria-live=polite`; control targets ≥ 36 px (play 48 px, slider 44
  px); animations off under `prefers-reduced-motion`; all text from data is HTML-escaped.

## 3. `data.json` schema

One JSON object, written compactly (`separators=(",",":")`, `allow_nan=False`), fetched by `index.html` beside it.
Kansas ~1.1 MB, Nebraska ~0.65 MB.

### 3.1 Frame

Coordinates are page pixels of an equirectangular projection at the state's mid-latitude:
`K = cos(round(2·(lat0+lat1)/2)/2 °)` (mid-latitude rounded to 0.5°), `scale = 1000 / ((lon1−lon0)·K)`,
`x = (lon − lon0)·K·scale`, `y = (lat1 − lat)·scale`, `w = 1000`, `h = round((lat1−lat0)·scale)`, where
`(lon0, lon1, lat0, lat1)` is the state's `bbox` in `states.py`. Coordinates are rounded to 0.1 px.

### 3.2 Top-level keys

| key | type | meaning | example |
|---|---|---|---|
| `y0`, `y1` | int | first and last data year | `1870`, `1922` |
| `w`, `h` | int | SVG viewBox size (px) | `1000`, `516` (KS), `460` (NE) |
| `counties` | `[[name, d], …]` | one per county of the state (FIPS prefix), SVG path `d` in page px | `["Norton","M251.4,1.5L325.3,1.4…Z"]` |
| `state` | string | SVG path of the state outline | `"M400.2,1.4L445.8,1.4…Z"` |
| `towns` | array of objects | 3.3; index = town id | |
| `papers` | array of objects | CA papers, 3.4; index = paper id | |
| `comm` | array of objects | commodity series, 3.5; index = commodity id | |
| `ts` | object | town series: `{town id (string): {comm id (string): [ym, v, ym, v, …]}}` | `{"0":{"15":[578,0.38,584,0.54]}}` |
| `km` | object | state series: `{comm id: [ym, v, …]}` | `{"48":[24,6.0,37,3.5]}` |
| `stats` | object | price-row counts, 3.6 | |
| `built` | string | queue snapshot used | `"2026-12-12 02:24 UTC (queue-state commit e11bedf44d8)"` |
| `stname`, `st` | string | state name and USPS code | `"Nebraska"`, `"NE"` |
| `rail` | object | `{lines, stops}`, 3.7 | |
| `nc` | array of arrays | non-CA titles, 3.8; index = nc id | |
| `ncstats` | object | non-CA counts, 3.8 | |
| `ov` | object, optional | Nebraska source layers, 3.9 | |

`ym` = months since January 1870: `(year − 1870)·12 + month − 1`. Values `v` are dollars per the series unit, 3
significant figures.

### 3.3 `towns[i]`

| field | type | meaning |
|---|---|---|
| `n` | string | town name |
| `co` | string | county name (no "County") |
| `x`, `y` | number | page px |
| `p` | int[] | paper ids (into `papers`) |
| `q` | int | usable home-town quotes (kept rows) |
| `rr` | `[lo, hi]`, optional | first railroad within 2 km arrived in (lo, hi] |
| `nc` | int[], optional | nc ids published here |
| `approx` | 1, optional | placed at the county centroid |

Towns with CA papers come first, sorted by name; towns added for non-CA titles follow.
Example: `{"n":"Abilene","co":"Dickinson","x":647.9,"y":186.7,"p":[0,21],"q":18891,"rr":[1868,1872],"nc":[1397,…]}`;
`{"n":"Gas City","co":"Allen","x":903.5,"y":360.5,"p":[],"q":0,"nc":[102,103],"approx":1}`.

### 3.4 `papers[i]` (CA titles of the state, sorted by title)

| field | type | meaning |
|---|---|---|
| `l` | string | LCCN |
| `t` | string | title without place and years |
| `pl` | string | place qualifier from the title, e.g. `"Abilene, Kan."` |
| `yr` | string | years from the title, e.g. `"1888-1935"` (may be empty) |
| `town` | int | town id |
| `y` | array of 53 | per year 1870…1922: `0` or `[held, read, home, quotes, status]` |
| `e` | string, 6 chars | decade marks 1870s…1920s: `o` local market (a year with status 2), `s` scattered only (status 1), `n` issues read and nothing found, `-` not read |
| `m` | int[], optional | years the paper's lineage published but CA holds none of this paper (pale gold) |
| `pub` | int[] | years 1870–1922 with CA issues in the directory title-year table |

Year entry: `held` CA issues; `read` issues read (unique issue ids, a re-read counts once); `home` issues whose
reading has a row placed in the paper's own town; `quotes` home-town rows with a product and a price (before the
quality drops in 4.1); `status` 2 = local prices found, 1 = scattered, 0 = none (4.1).
Example: `{"l":"sn84029386","t":"Abilene Weekly Reflector","pl":"Abilene, Kan.","yr":"1888-1935","town":0,
"y":[0,…,[35,33,25,482,2],…],"e":"-ooooo","m":[1870,…,1882],"pub":[1888,…,1922]}`.

### 3.5 `comm[i]`

| field | type | meaning |
|---|---|---|
| `k` | string | `product\|unit\|side`, side `""` (farm/unknown) or `"store"` |
| `n` | string | label: product with `_` → space, capitalised (special: Hogs (live), Flour, Chickens, Spring chickens), + " (store price)" |
| `u` | string | unit code |
| `q` | int | kept rows statewide |

Only keys with ≥ 400 kept rows statewide, ordered by `q` descending. Example:
`{"k":"hogs_live|cwt|","n":"Hogs (live)","u":"cwt","q":17085}`.

### 3.6 `stats`

| key | meaning |
|---|---|
| `home_priced` | home-tier first-reading rows with product and price, 1870–1922 |
| `in_panel` | of those, rows matched in the analysis panel (repairs available) |
| `drop_flag` | dropped: `price_flag` guessed/illegible/unparsed/no_price or `price_check` high/low |
| `drop_low_repair` | dropped: panel repair confidence low or inferred |
| `repaired_used` | high/medium repairs applied |
| `drop_out_of_band` | dropped: panel says out of band, no repair, reference present |
| `drop_outlier` | dropped: > 2.5× from state median for key and year |
| `drop_outlier_not_in_panel` | of those, rows not in the panel |
| `kept` | rows kept |
| `on_before` | paper-years "on" under the old rule (any local report or any quote) |
| `on_after` | paper-years with status 2 |
| `scattered` | paper-years with status 1 |
| `flipped_off` | paper-years on under the old rule but not status 2 |

### 3.7 `rail`

| field | type | meaning |
|---|---|---|
| `lines[]` | `{lo, hi, mi, d}` | all segments with the same (lo, hi], merged and simplified; `mi` miles; `d` SVG path (open polylines `M…L…`) |
| `stops[]` | `[name, x, y, lo, hi]` | GNIS place with a dated Atack line within 2 km by 1911, arrival in (lo, hi] |

Example: `{"lo":1868,"hi":1872,"mi":1501,"d":"M2.0,196.8L13.7,194.6…"}`, `["Silverdale",689.4,507.0,1881,1889]`.

### 3.8 `nc` and `ncstats`

`nc[i] = [title, lccn, town id, runs, dates, unc, source]`:

| pos | meaning | example |
|---|---|---|
| 0 | title without its place qualifier | `"Hayes County Republican"` |
| 1 | LCCN | `"2001225038"` |
| 2 | town id | `29` |
| 3 | year runs 1870–1922 as flat pairs `[a1,b1,a2,b2,…]` | `[1889,1903]` |
| 4 | directory dates `"{date1}–{date2 or now}"` | `"1889–1903"` |
| 5 | uncertainty bits: 1 start, 2 end | `0` |
| 6 | where to find it (4.5) | `"History Nebraska microfilm"` |

`ncstats`: `titles` (placed), `online` (online-edition records dropped), `geo` (placement counts: `ca_town`,
`gnis_same_town`, `county_same_town`, `gnis`, `gnis_multi`, `county`, `none`), `new_towns`, `approx_towns`,
`film_added`, `film_dup` (microfilm states), `src` (count per source label).

### 3.9 `ov` (source layers; Nebraska)

| field | type | meaning |
|---|---|---|
| `sites[]` | `{n, co, x, y, s, t}` | one per (normalised town, source); `s` ∈ `ca`, `adv`, `unl`, `na`; sorted by source then name |
| `sites[].t[]` | array | `ca`: `[title, years, lccn, issues held, read, with report]`; `adv`: `[title, years, id, downloaded, read, with report, host]`; `unl`: `[title, years, id, downloaded, read, with report]`; `na`: `[title, years, archive, pages, 0, 0, host]`; sorted by report, read desc, title |
| `rep[]` | `{n, x, y, k, by}` | towns with ≥ 1 issue with a local report; `k` issues, `by` `{source: issues}`; sorted by k desc |
| `stats` | object | per source `{titles, towns, read, rep, titles_read, titles_rep}` (+ `dl` for adv, unl); `rep_towns`, `rep_issues`; `notes` (diagnostic counters) |

Example site: `{"n":"Alliance","co":"Box Butte","x":136.4,"y":139,"s":"ca","t":[["Alliance herald","1902-1922","2010270501",1520,40,12]]}`
(illustrative numbers).

## 4. Data rules

### 4.1 Which price rows count

Rows come from the project's `market_local` readings (one JSON reading per CA issue, id
`ML_<lccn>_<YYYYMMDD>e<edition>`, `_R` suffix for a second reading), flattened by `scripts/markets/commodities.py`
(`iter_rows` + `standardize`). Distant reports are never rows.

1. **Reading in use**: `reading == "first"`: the issue's first reading, or the rescue re-read that replaced it (a
   rescue re-read replaces only if it has local rows or the first had none). Check readings are ignored.
2. **Home tier only**: `place_tier == "home"`: the report's market place is the paper's own town, or no town is
   printed ("home", "local", "this city"…). Other tiers (`nearby` ≤ 50 mi, `regional`, `terminal`, `unknown`) are not
   charted. An issue is a **home issue** if its reading has at least one home-tier row (priced or not).
3. `product` and `usd` present; year 1870–1922. These rows are `home_priced` and the `quotes` counts.
4. Drop: `price_flag` ∈ {guessed (a bracketed digit), illegible ('?'), unparsed, no_price}, or `price_check` ∈
   {high, low}: the price is more than **8×** from the product's typical price in its unit (`typical_usd` in
   `data/ref/commodity_products.csv`, converted by weight).
5. Repairs from the analysis panel (joined on task_id, report, row, price_text): drop rows whose repair confidence is
   `low` or `inferred`; for `high`/`medium` repairs use `repaired_value` and `repaired_unit` (qty 1); drop rows in the
   panel with `in_band == False`, no repair and a reference price (`ref_ext`). Rows not in the panel skip this step.
6. Value per unit: `usd / unit_qty` (qty 0 or missing → 1). Side: `price_side == "sell"` → store; buy and unknown
   together.
7. **Unit harmonisation**: each (product, side) takes its most common unit; other units convert by pounds per unit
   when both are known (lb 1, cwt 100, ton 2000; barrel 196 lb for flours and cornmeal, 280 salt, 200 salt pork;
   bushel weights from `data/ref/bushel_weights.csv`); otherwise the row keeps its own unit (its own series key).
8. **Outlier screen**: drop rows more than **2.5×** above or below the state median of the same key and year.
9. Series: monthly median per town and key; state series = median over towns of the town monthly medians. Only keys
   with ≥ 400 kept rows statewide.

**Year status** (per paper-year; `rd` read issues, `hm` home issues, `lo` issues with any non-distant report with
rows): status 2 if `hm ≥ 2`, or `hm = 1` and `hm/rd ≥ 0.10`; else status 1 if `lo > 0` or `hm > 0`; else 0. Decade
mark: `o` if a year has status 2, else `s` if one has status 1, else `n` if any issue in the decade was read, else `-`.

### 4.2 Commodity normalisation and units

`commodities.py` maps the transcribed commodity text to `product` / `family` / `group` by ordered regexes
(`data/ref/commodity_rules.csv`, first match wins, then `commodity_overrides.csv`); "do"/"ditto" takes the row above's
product. Unit: printed (per/grade/price text), else the product's usual unit (`default_unit`); weight classes ("over
200 lbs") and head counts are not units. Livestock quoted in cents below 40¢ with no unit are per lb live weight and
stored per cwt. Price text → dollars: cents and dollars marked, ranges ("90@$1.00", "3a3½c") → low/high, `usd` the
midpoint; a bare number is read as cents or dollars by nearness to the other side of the range or the typical price
(`inferred`, kept). The HF `prices` table carries all of these columns.

### 4.3 Town coordinates

- **CA towns**: the CA title list's lat/lon per title, with `data/ref/ca_title_coord_fixes.csv` applied (rows for the
  state replace lat/lon). Titles are grouped by coordinate rounded to 3 decimals: one town per point, named by the
  most common first city (title case), county = first county.
- **Non-CA titles**, in order: (1) a town already on the map with the same normalised name (`ntown`: lower case,
  saint→st, mount→mt, fort→ft, letters only); (2) a GNIS populated place of that name in the state (from the
  rail-arrival table), choosing the one in the directory's county if several, else the first; a new town, with `rr`
  from that table if its source is Atack and arrival ≤ 1911; (3) the **county centroid** (mean of the county path's
  vertices) for the record's county FIPS: a new town named by the city (or "{County} County"), `approx: 1`; one per
  distinct town name, so several can share a point; (4) else dropped (`geo.none`).

### 4.4 Out-of-state CA titles

A title in the CA list under the state is left out (and printed) if its place qualifier — the last parenthesised
group, before trailing years — is not empty and does not contain the state's `title_tag` (e.g. `Kan`, `Neb`), unless
the coordinate-fix file lists it; or if its coordinates fall outside `bbox`. Examples: "Soldier's Letter (Kansas City,
Mo.)" under Kansas; "(Julesburg, Colo.)", "(Rugby, N.D.)" under Nebraska. A title like "Danskeren (Neenah, Wis.)"
that the fix file moves to Blair, Neb. is kept.

### 4.5 Non-CA papers

- **Universe**: the print-run-gap title-year table (`universe_title_years.csv.gz`: state, lccn, lineage, year,
  in_ca, fips). It holds directory records in scope: print records (`format_variant` empty), frequency daily,
  semi/tri-weekly or weekly, a start year, alive some year 1850–1922, place in the state. Years: start = midpoint of an
  uncertain start ("186u" → 1865); end = lower bound of an uncertain end ("188u" → 1880), never before start;
  ongoing → 2026; unknown end → start year only. `in_ca` = CA has issues for that lccn and year.
- **Non-CA title-years** = rows with `in_ca` false, 1870–1922, grouped by lccn. (This includes CA titles' years that
  CA does not hold; see 10.)
- Records whose title contains the word "Online" are dropped (duplicate online editions).
- **Microfilm-catalogued states** (`dir_formats` with "microfilm", "microfiche"; Nebraska): add directory records of
  those formats with the same frequency and date rules that are not already in the table, unless their
  (normalised title, normalised first city) equals that of any CA title of the state or any print record of the state
  (`film_dup`). Normalised title: lower case, drop parentheses and year ranges, letters only, drop the, and, weekly,
  daily, semi, tri, county, of, a.
- **Year runs**: consecutive years merged into `[a, b]` pairs. Directory dates from `date1_raw`/`date2_raw`; 9999 →
  "now"; uncertain if the record says so or the date has `u` or `?`.
- **"Where to find it"** labels: Kansas: "Newspapers.com (KSHS film)" if the directory lists a holding by `NPT`
  (Kansas Historical Society), else "probably Newspapers.com (KSHS)". Nebraska: "digitized: {platforms}" if an entry
  of the NebraskAccess list has the same town, overlapping years and the same normalised title or a
  `SequenceMatcher` ratio ≥ 0.8 (platforms: Community History Archive (Advantage), Advantage Archives, UNL Nebraska
  Newspapers, a local website, Google News Archive; joined with " / "); else "History Nebraska microfilm" if the
  directory lists an `NHT` holding; else "no film or digitized copy listed". Other states: set `nc_source` and
  `nc_film_code` in `states.py`, or extend `source()`.
- **Lineage gaps** (`m`, CA focus papers only): years from `focus_missing_lineage_years.csv` (print-run-gap analysis:
  the paper's lineage — the title and same-town predecessors/successors linked in the directory — published, CA holds
  none) that this paper has no CA issues for.

### 4.6 Railroads

- Segments: Atack shapefile rows with `STATENAM` = the state name. Interval (lo, hi]: `ExactDate` > 0 and ≤ `InOpBy`
  → (E−1, E]; `InOpBy` a benchmark year B → (previous benchmark, B]; else (InOpBy−1, InOpBy]. Benchmarks: 1826, 1830,
  1835, 1840, 1845, 1850, 1852, 1854, 1856, 1858, 1861, 1863, 1868, 1872, 1877, 1881, 1889, 1893, 1898, 1903, 1911.
- Line groups: per (lo, hi), union and `linemerge`, simplify 300 m in the shapefile's metric CRS, reproject to WGS84,
  project to page px.
- **Town arrival** `rr`: the segment of the state with the smallest `hi` among those intersecting a 2 km buffer of the
  town (in the shapefile CRS).
- **Stops**: rows of the rail-arrival table for the state with an Atack source and `earliest_year_upper` ≤ 1911 (first
  line within 2 km of the GNIS point, any state's segments), kept if inside the page; `[name, x, y, lower, upper]`.

### 4.7 Coverage counts

| count | definition |
|---|---|
| held | CA issues per lccn and year: unique (lccn, date, edition) over LoC batch manifests (`ca_title_year_issues_1850_1922.csv`) |
| read | done markers `ML_<lccn>_<date>e<n>[_R]` of the queue; `_R` folded into its base; unique issues per (lccn, year). Includes issues whose page screen found no market region |
| home ("with a home-town report") | issues whose reading in use has a home-tier row |
| local (status input, layers) | issues (any reading) whose reading has a non-distant report with rows |
| quotes | home-tier first-reading rows with product and price |
| q (town) | kept rows after 4.1 |

## 5. Inputs

| input | what | public source | licence | used by |
|---|---|---|---|---|
| CA title list | lccn, title, state, city, county, lat, lon | LoC API `https://www.loc.gov/collections/chronicling-america/titles/?fo=json&c=150&sp=N` (`scripts/01_fetch_titles.py` → `data/raw/ca_titles.csv`) | LoC: no known restrictions | build, extract, nonca |
| CA issues per title-year | lccn, year, n_issues, n_pages | LoC batch manifests (`scripts/02b`, `02c` → `data/raw/ca_title_year_issues_1850_1922.csv`); the LoC API per-title issue lists give the same | as above | build |
| CA coordinate fixes | lccn → corrected lat/lon | project (`data/ref/ca_title_coord_fixes.csv`), from US-Cities-Database (MIT) and checks | project | build |
| US Newspaper Directory | title records: dates, frequency, format, holdings, links | LoC directory; bulk MARCXML `https://chronam-bib.s3.amazonaws.com/worldcat_titles/bulk7/ndnp_{State}_all-yrs_e_*.xml` (OCLC WorldCat pull, Dec 2024); processed to `titles_universe.csv` (claude/analysis-panel `output/analysis_panel/universe/code/`) | LoC-published catalogue records derived from WorldCat; check OCLC's terms for reuse | nonca |
| print-run-gap tables | `universe_title_years.csv.gz`, `focus_missing_lineage_years.csv` | project (claude/print-run-gaps `output/print_run_gaps/gap.py`); built for KS, NE, IA, OH, MI only | project | nonca |
| NebraskAccess list | digitized Nebraska papers: title, town, county, lat, lon, y0, y1, platform, host, pages | project harvest (claude/analysis-panel `output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv`) of the public NebraskAccess list | project | nonca, layers (NE) |
| Atack railroad GIS | `RR1826-1911Modified103123.shp` | Jeremy Atack, https://my.vanderbilt.edu/jeremyatack/data-downloads/ (May 2016, rev. 31 Oct 2023) | free download for research; cite Atack as on the page | rail |
| rail-arrival table | per GNIS place: first line within 2 km (lower, upper], source | project (`data/national/town_rail_arrival.csv.gz`, claude/rail-arrival), from Atack + USGS GNIS | project; GNIS public domain | rail, nonca, layers |
| county boundaries | `counties-10m.json` (TopoJSON, Census 2017 cartographic boundaries) | us-atlas 3.0, `https://cdn.jsdelivr.net/npm/us-atlas@3/counties-10m.json` | ISC (us-atlas); Census data public domain | geo |
| market_local readings | one JSON per read issue: reports, rows | project queue (`queue-state` branch: `results/market_local/`, `done/`, `tasks/`); not public as such | project | extract, build, layers |
| market_local dataset | `prices`, `coverage`, `papers` tables (parquet, csv.gz) | Hugging Face `captgouda24/newspaper-ads-data`, `market_local/dataset/latest/` (nightly, `docs/DATASET.md`) | public; the card declares no licence; newspapers are public domain | substitute for readings (section 8) |
| analysis panel | `rows.parquet` with repairs (`repair_*`, `in_band`, `ref_ext`) | project (claude/analysis-panel, frozen 2026-12-09); the HF `prices` table carries the same columns, rebuilt nightly | project | build |
| parser | `scripts/markets/commodities.py`, `market_place_lookup.py`, `price_side.py`, `data/ref/*` | project repo (main) | project | extract |
| portal titles (NE) | `data/portal/reading_titles.csv`, `unl_titles.tsv`, `adv/titles.tsv` | project | project | extract, layers |

## 6. Build pipeline

All scripts take `--state XX --work <folder>`; outputs go to `<work>/data` and `<work>/site`.

| step | script | reads | writes |
|---|---|---|---|
| 1 | `geo.py` | `dl/counties-10m.json`, `bbox`, `fips` | `data/geo.json` (`w, h, x0, y1, k, s, counties[{id,n,d}], state`) |
| 2 | `extract.py` | `q/` (queue-state sparse checkout), CA titles of the state (+ portal titles) | `data/<st>_rows.csv.gz` (flattened standardized rows), `data/<st>_facts.json` (per task: `local, distant, nrows, schema`) |
| 3 | `build.py` | geo, CA lists, coord fixes, `data/done_ml.txt` (= `git ls-tree --name-only queue-state done/`), rows, facts, `data/rows.parquet` | `site/data.json` (y0…st) |
| 4 | `rail.py` | `rr/atack/*.shp`, `rr/tra.csv.gz`, data.json | adds `rail`, `towns[].rr` |
| 5 | `nonca.py` | `NS_GAPS`, `NS_UNIVERSE` (+ `ne_digitized.csv`), `rr/tra.csv.gz` | adds `nc`, `ncstats`, new towns, `papers[].m`, `papers[].pub` |
| 6 | `layers.py` (NE only) | `q/tasks/sources/*`, `u/ne_digitized.csv`, `u/adv_titles.tsv`, portal files | adds `ov` |
| 7 | `page.py` | `index.html` template, `states.py` texts | `site/index.html` (fills `{{TITLE}}`, `{{STATE}}`, `{{LEDE}}`, `{{SEARCH_EXTRA}}`, `{{OV_NOTE}}`, `{{NC_NOTE}}`, `{{NC_FILM}}`; asserts none left) |
| 8 | `shot.js` | `site/` | screenshots; exit 1 on failure |

Order matters: 3 overwrites `data.json`; 4–6 load and extend it. The site is `index.html` + `data.json`.

**Validation (`shot.js`, Playwright/Chromium)**: serves the site locally; at 1300 px light and 420 px dark, with
Google Fonts blocked: waits for `#pins circle`; logs pin counts by class, rail paths and stops at load and at 1880,
1895, 1910 (set via the slider's `input` event); fails if the page text, any `title`/`aria-label` or the document title
contains `${`, `{{`, `undefined` or `NaN`; presses Right, Right, Left from 1910 and requires 1911; clicks the 4th
`price` pin, ticks the last commodity chip, logs panel name, chips, charts, strips; opens the first `nonca` pin panel;
toggles rails, stops and non-CA off and checks `#rail`/`#stops` hidden; fails on console errors (other than fonts) or
`scrollWidth` > viewport width. The build scripts print diagnostics (left-out titles, drop counts, geocoding counts,
rail mileage per interval) that should be read.

## 7. Adapting to a new state

Add an entry to `STATES` in `states.py`:

| key | meaning |
|---|---|
| `name` | full name as in the CA list's `state` column and Atack's `STATENAM` |
| `fips` | 2-digit state FIPS (county ids start with it) |
| `bbox` | `(lon0, lon1, lat0, lat1)` just enclosing the state; sets the projection and the off-page filter |
| `title_tag` | regex for the state abbreviation inside CA/directory place qualifiers (`Kan`, `Neb`, `Iowa`, `Ohio`…) |
| `dir_formats` | directory formats counted as papers: `("",)` print only; add `"microfilm", "microfiche"` where the directory catalogues from film |
| `nc_source`, `nc_film_code` | two labels and the holding code for the "where to find it" line, or `None` and a per-title rule in `nonca.source()` |
| `nc_note` | footer sentence explaining the labels |
| optional `title`, `lede`, `search_extra`, `ov_note` | page texts (`ov_note` only with layers) |

Pitfalls:

- **Out-of-state titles filed under the state** in the CA list (place qualifier names another state). Check the
  "left out" list `build.py` prints; add a coordinate fix for any that really belong.
- **Titles placed at a county centre or a wrong point by LoC**: LoC coordinates can be a county centroid or another
  state's town of the same name. Check towns that sit at county centres or off the page; fix them in
  `ca_title_coord_fixes.csv`. Non-CA records not found in GNIS fall back to county centroids (`approx`); several can
  share one point.
- **Microfilm-only catalogues**: if the directory has few print records for the state (Nebraska: 433 titles vs about
  3,500 on state microfilm; a Rowell 1880 check matched only 36%), add the film formats to `dir_formats` and check
  `film_dup`.
- **Print-run-gap tables exist only for KS, NE, IA, OH, MI**: for other states rebuild `universe_title_years.csv.gz`
  and `focus_missing_lineage_years.csv` (gap.py) first; `titles_universe.csv` covers KS NE IA OH MI MO IL IN WI MN.
- Mid-latitude for the projection is rounded to 0.5°; tall states give tall pages (h grows).
- Very few CA papers or reads give an empty map: the pin rules need home-tier rows.
- `layers.py` is Nebraska-only (asserts `NE`).

## 8. Minimal version (public data only)

Without queue access a builder can reproduce everything except the Nebraska source layers and the "read but nothing
found" distinction for issues read before the dataset build:

| part | public source |
|---|---|
| counties, state outline, projection | us-atlas `counties-10m.json` |
| CA papers, towns, held issues | LoC CA title list API (or the HF `papers` table, which has coordinates with the fixes applied and `n_issues_held`) and per-year issue counts (HF `coverage`: one row per CA issue 1870–1922 in the market_local scope or of a market-city paper left out of it, `year`, `lccn`; for titles outside both, use the LoC per-title issue lists) |
| read, home, local per paper-year | HF `coverage`: `read`, `has_local_report`, `n_quotes`; home issues from HF `prices` (`place_tier == "home"`, unique `issue_id`) |
| price rows | HF `prices`: `reading`, `place_tier`, `product`, `usd`, `unit`, `unit_qty`, `price_flag`, `price_check`, `price_side`, `repair_confidence`, `repaired_value`, `repaired_unit`, `in_band`, `ref_ext`, `date`, `lccn`; apply 4.1 steps 2–9 (every row is "in the panel") |
| railroads | Atack shapefile (4.6); stops and town arrival by buffering GNIS points (USGS, public) 2 km against dated segments, or from HF `papers.rail_first_year_lower/upper` for CA towns |
| non-CA papers | LoC directory MARCXML (S3 link above): filter and date as 4.5; lineage links from MARC 780/785 (preceding/succeeding) |

```python
import pandas as pd
b = "hf://datasets/captgouda24/newspaper-ads-data/market_local/dataset/latest/"
prices = pd.read_parquet(b + "prices.parquet", filters=[("paper_state", "==", "Kansas")])
coverage = pd.read_parquet(b + "coverage.parquet", filters=[("state", "==", "Kansas")])
papers = pd.read_parquet(b + "papers.parquet")
```

Not reproducible publicly: the Nebraska layers (portal indexes, Advantage/UNL title lists), the NebraskAccess-based
labels (unless the list is re-harvested) and `built` (use `dataset_version`).

## 9. Text on the page

Footer notes (generated): price-row counts and drop reasons from `stats`; the non-CA rule with `ncstats` counts and
the state's `nc_note`; the definition of "local prices found" (≥ 2 home issues, or ≥ 10% of read issues) and the
old/new rule counts; "Read" includes issues whose screen found nothing. Static footer: data sources, county-boundary
caveat (today's counties), Atack citation and the 300 m simplification and 2 km rule; railroad note under the
controls.

## 10. Ambiguities in the code

1. **CA titles in the non-CA list.** `nonca.py` takes every title-year with `in_ca` false, so CA titles appear in
   `nc` (and in grey rings and "Not in Chronicling America") for their published years that CA does not hold
   (26 in the Kansas build, 28 in Nebraska). Their missing years also show as `m` strips for focus papers.
2. **`shot.js` does not handle the layer view.** With `ov` present the page opens in the all-years view, where
   `#pins` is `display:none`; `waitForSelector('#pins circle')` waits for a visible pin and times out (reproduced on a
   Nebraska build with a stub `ov`). It needs to click `#md-yr` first.
3. Rails and stops stay visible in the all-years view, drawn for the slider's year (1868 at load), though the year
   controls are hidden.
4. `quotes` in year entries counts home rows before quality drops; `q` per town counts after; "price quotes" pin size
   and the summary use the former.
5. The 1920s decade mark counts reads from 1920–1929, years outside the data.
6. `local` (status input) is any non-distant report in any tier, not home only; with v2 readings a paper reprinting
   another town's market can reach status 1 ("scattered") with no home row.
7. Stops are not de-duplicated (the published builds have one duplicate each); several GNIS places can share a name.
8. County-centroid towns are keyed per town name, so several approximate towns stack on one point.
9. The non-CA source label is inserted into HTML unescaped (`ncItem`), unlike other fields.
10. The page label "with a local report" in the panel sub-line is the home-issue count; elsewhere "local" means any
    non-distant report.
11. The town for a non-CA title with several GNIS namesakes and no county match is the first in file order
    (`gnis_multi`).
12. `pub` comes from the directory table, so a CA title whose directory record is out of scope has no `pub`.
13. The analysis panel used for repairs is frozen (2026-12-09); rows read later get no repair or band check, only the
    2.5× screen.
