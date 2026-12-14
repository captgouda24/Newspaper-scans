# Blue Book build for the focus states (NE, KS, IA, OH, MI): inventory, pilot, plan

Branch `claude/bluebook-focus`, 2026-12-14. This note builds on `notes/maps_plan.md`, `notes/national_network_plan.md`, `notes/infrastructure_sources.md` §8 and `notes/market_access.md`.

## 1. What exists (inventory)

Files:
- `data/maps/bluebook_inventory_focus.csv` has one row per item: 147 items, archive.org and HathiTrust. It holds every Automobile Blue Book volume found for 1901–1927, plus other route guides for the focus states.
  - **archive.org rows** carry the page count, the PDF name and size, and per focus state the number of route-page leaves, the number of route headers, and the leaf ranges.
  - Leaf ranges come from `scripts/maps/30_bluebook_state_ranges.py`. It parses the per-leaf OCR and gives each route header the state of its origin, or of its destination when the origin's state is not printed.
  - **HathiTrust rows** come from the catalog API only; babel was not touched. They carry enumcron and rights. Their territory is *inferred* from the series scheme and is labelled `[inferred]`.
- `data/maps/bluebook_focus_coverage.csv` gives one row per year (1901–1925) and state. It shows the best source:
  - `open_archive_org`: full-view volume with an OCR index and leaf ranges;
  - `hathitrust_only`: full view on HathiTrust, page images not fetched here;
  - `extension_routes_only`: the state appears only as extension routes from a neighbouring volume;
  - `missing`.

### Volume scheme (from the front matter)

| Years | Series | Volume for OH/MI | Volume for IA | Volume for NE/KS |
|---|---|---|---|---|
| 1901–1908 | 1–3 vols, East only | none | none | none |
| 1909–1911 | 4 vols | v4 Middle West | v4 Middle West (1911: 79 IA leaves) | v4 extensions (1911: NE 21, KS 2) |
| 1912 | 5 vols | v4 Central States (IL IN KY MI OH WI) | v5 Mississippi R.–Pacific | v5 |
| 1913–1915 | 6 vols | v4 Middle West | v5 Mississippi R.–Pacific (v4 has only 7–18 IA extension leaves) | v5 |
| 1916 | 6+ vols | v4 | v5 (umn) | v5 (inferred) |
| 1917 | 10 vols | v4 OH MI IN KY | v5 IL WI MN IA MO | v5 extensions (NE 19–31, KS 5–6); main volume not identified |
| 1918–1919 | 11 vols | v4 | v5 | 1919 v7 (inferred) |
| 1920 | 11 vols | v4 IN KY MI OH | v5 (not found online) | v7 CO NE KS TX …; v10 ND SD KS MT WY CO (+NE) |
| 1921–1922 | 12 vols | v4 | v6? (umn 1921 v6; unverified) | v9 Northwest incl. NE; v10 (unverified) |
| 1923–1925 | 4 vols | 1923 v2 = East and South (OH 14 ext. leaves only); Middle West probably v3 (uiug 1924:3; unverified) | | |

Minor Ohio extension routes also appear in vol 3 (Pennsylvania and the South): 1910, 1915, 1916, 1917, 1920.

### Coverage by state, 1909–1925 (17 years)

| State | open (archive.org) | HathiTrust only | extension routes only | missing |
|---|---|---|---|---|
| OH | 7 (1911–15, 1917, 1920) | 6 (1909, 1910, 1916, 1918, 1921, 1922) | 1 (1923) | 3 (1919, 1924–25) |
| MI | 7 (1911–15, 1917, 1920) | 6 | 0 | 4 (1919, 1923–25) |
| IA | 2 (1911, 1917) | 4 (1909, 1910, 1916, 1918) | 5 (1913–15, 1920–21) | 6 (1912, 1919, 1922–25) |
| NE | 3 (1917 [31 leaves, two copies], 1920, 1921) | 2 (1916, 1919) | 4 (1909–11, 1918) | 8 |
| KS | 1 (1920) | 2 (1916, 1919) | 3 (1911, 1917, 1918) | 11 |

Sources that could not be used:
- loc.gov returned a Cloudflare challenge; it was not bypassed.
- The Google Books API returned 429 (quota exceeded).

So 1912 v5, 1913–1915 v5, 1919 v4/v5, 1920 v5 and all of 1923–25 may exist in collections that were not reached.

### Other route guides (where the Blue Books are thin)

- **Iowa**
  - Huebinger's *Pocket automobile guide for Iowa, covering every road in the state*, 1915 (HathiTrust mdp.39015064566030). This is the best pre-1917 Iowa source.
  - Iowa State Highway Commission registered-route maps (see `notes/iowa_sources.md`).
- **Nebraska**
  - Huebinger's Omaha–Denver transcontinental route, 1911 (HathiTrust loc.ark:/13960/t57d3nj71).
  - Lincoln Highway road guides: 1916 (HathiTrust njp) and 1918 (archive.org `completeofficial1918unse`, now on HF). Both cover OH, IA and NE along the Lincoln Highway only.
- **Ohio**
  - Goodrich route book "Ohio", 1916 (HathiTrust hvd.32044122070808). This is the only Goodrich route book found for a focus state; none was found for IA, NE, KS or MI.
  - Mendenhall's guide and road map of Ohio, 1915 (archive.org, now on HF).
- **Michigan**
  - King's Official Route Guide sect. 7 (MI and northern IN): 1913, 1919, 1920 (HathiTrust).
  - Scarborough's Michigan road map and guide 1913, and Michigan tour book 1917 (HathiTrust).
  - Bowen's Michigan guide, 1916 (HathiTrust).
- **IN/OH/MI/IL/WI trunk lines**: Scarborough's official tour book, 1916 and 1918 (archive.org, now on HF) and 1917 (HathiTrust).
- **Kansas**: nothing found beyond 1920 v7/v10. Kansas is the weakest state. Clason has no 1926 KS or NE sheet on main yet (`work/maps/clason1926_sheets.csv` lists OH, MI and IA).

## 2. Downloads

The open focus PDFs were downloaded from archive.org (honest User-Agent, one file at a time, md5-verified against archive.org metadata). They were uploaded to the public HF dataset `captgouda24/newspaper-ads-data` under `maps/bluebook/<archive_id>.pdf` and then deleted locally. Every file is listed in `data/MANIFEST.md`, in the table "HF maps/bluebook".

Page images for a shard are cut from these PDFs, or fetched on demand from `https://archive.org/download/<id>/page/n<leaf>_w1300.jpg`, as the pilot did.

## 3. Pilot: 1917 vol. 5, Des Moines routes (leaves 1032–1046, pp. 1019–1033)

What was read:
- Read from page images (not OCR) into the existing `bluebook_route_v2` schema.
- 10 routes: 971–976, 973a, 978, 980, and 981 (981 is partial because it runs past the shard).
- 99 places, giving 88 edges (`work/maps/bluebook/bb1917v5_*`).
- Edges were built with `scripts/maps/10_bluebook_edges.py`. The script now takes the GNIS distance anchor from `BB_CENTRE` instead of hard-coding Harrisburg.

Internal checks:
- **9/9 complete routes end exactly on the printed total.**
- The cumulative column is cut in the binding on right-hand pages; it was rebuilt from the intermediate column.
- One printed misprint was found (route 971 intermediate "6.5" for 16.5). The reverse route confirms it.

Hand check (`bb1917v5_pilot_handcheck.csv`, 24 checks): **24/24 agree.**
- Reverse Route 930 (Mason City→Des Moines), read independently: 10/10 places agree exactly.
- Re-read of leaves 1038 and 1046 at full resolution: 7/7.
- Reverse-route totals from the OCR headers: 6/6.

The OCR text alone gets only 58/98 cumulative miles right. That is why page images are required.

GNIS match:
- 95/98 places matched in-state (94 exact, plus Wilton Junction via a GNIS variant name, added as an alias in `geo.py`).
- The 3 unmatched (Fairmount, Somerset, a Springfield crossroads) are not GNIS populated places.
- Detour ratio (road mi / crow-fly): median 1.16, range 0.79–1.90.

Against Clason 1926 Iowa (`bb1917v5_pilot_clason1926_compare.csv`): **13/16 town pairs within 15%.** The 3 misses are real realignments:
- Newton–Laurel: 19.9 → 17.
- Homestead–Iowa City via Oxford/Coralville: 21.9 → 16.
- Harper–Keota: 5.6 → 4.

Surface:
- All 1917 Iowa routes are "dragged dirt", except the last 7 miles into Davenport (macadam).
- By 1926, Des Moines–Mitchellville and parts of the River-to-River road are paved or graveled. The surface change, not the alignment, is the main thing that changes between 1917 and 1926 in Iowa.

Cost:
- The pilot used about 17 page images plus output, roughly 100k tokens for 15 leaves (about 7k per leaf; 1.1k per edge).
- The 75 completed `bluebook_route` shards in `work/map_shards.csv` measured **14–16k tokens per leaf** (aggregate 16.0k per leaf, 7.2 edges per leaf, 2.2k per edge), including subagent overhead.
- The plan below uses 15k per leaf.

## 4. Full focus-state build

### Scope

The OCR leaf counts below are route pages whose route starts or ends in the state. They include whole routes that run out of state and some leaves shared with neighbours, so they are upper bounds. The table uses one edition per era, plus the two copies where the second is needed to fill gaps.

| Era | Volume (archive.org) | Focus leaves | Shards (15 leaves) |
|---|---|---|---|
| ~1911 | 1911 v4 (OH 98, MI 59, IA 79, NE 21) | 257 | 17 |
| ~1912–13 | 1912 v4 (OH 100, MI 86) *or* 1913 v4 (OH 143, MI 115) | 186–258 | 12–17 |
| ~1915 | 1915 v4 (OH 176, MI 132, IA ext 15) | 323 | 22 |
| 1917 | 1917 v4 (OH 293, MI 180) + v5 (IA 152–201, NE 19–31, KS 5) | 473 + 190 | 44 |
| 1920–21 | 1920 v4 (OH 308, MI 201) + v7/v10 (NE 64+75, KS 128+50, IA ext 31) + 1921 v9 (NE 38) | 509 + 386 | 60 |
| **Total** | | **≈2,300–2,400 leaves** | **≈155–160 shards** |

Token and labour estimate:
- At 15k tokens per leaf: **≈35M tokens**. At the pilot rate of 7k per leaf: ≈17M.
- Expected output: **≈16–17k edges** (7 per leaf).
- At the 1–2M tokens per volunteer per week assumed in `notes/national_network_plan.md`, this is about 20–35 volunteer-weeks.
- Doing OH/MI 1917 + 1920 and IA/NE/KS 1917 + 1920 first (about 1,550 leaves, ≈23M tokens) gives a two-point panel for all five states.

Cheaper options:
- **Dedupe by route.** Most routes repeat across editions, so a later edition only needs the routes whose totals changed. Route totals and headers are in the OCR and are reliable even where the columns are scrambled (6/6 headers agreed). A diff of route headers between editions lists the routes to re-read. This should cut later editions by half or more; to be measured on 1915→1917 v4.
- **Skip reverse routes.** A reverse route repeats a route's edges in the other direction and adds none. Read only one direction, and check its total against the reverse route's OCR header.

### Queue fit

This fits the existing **`map_edges`** type, kind `bluebook_route`. The type file already covers "one Blue Book page range"; 75 shards ran through `scripts/maps/run_shard.py` on `claude/maps`. No new task type is needed. What is needed:
1. **Shard rows** in `work/map_shards.csv`: `kind=bluebook_route`, `source_id=<archive id>`, `unit=bb<year>v<vol>_<hub>_leaf<a>-<b>`, `input_spec` = leaf range and leaf-page offset.
   - Build them from the leaf ranges in `bluebook_inventory_focus.csv`, cutting at route headers so that no route is split across shards. The pilot's route 981 shows why.
   - Order: hub cities first.
2. **Calibration (as for `stat_table`)**: the pilot JSON plus the reverse-route hand check become the gold page set for Iowa. A volunteer's first shard is scored against it.
3. **Central checks**, none of which needs a second reader:
   - the route's last cumulative mile equals the printed total;
   - the reverse route's total matches;
   - the cumulative column increases;
   - GNIS match within state at a mileage-consistent distance;
   - detour between 0.75 and 2.0.
   A shard that fails the total check on more than one route is re-queued.
4. **Inputs**: `run_shard.py prepare` should fetch the leaves from the HF PDF (`maps/bluebook/<id>.pdf`, pages = leaf index) rather than archive.org, so that volunteers do not load archive.org.

Model: Opus at default effort. Running mileages need care, especially the binding-cut cumulative column.

### Before ~1910: wagon roads and the PLSS grid

The Blue Books are motor-route guides. Before about 1911 they do not cover IA, NE or KS at all, and even in 1917–1920 they cover only main touring routes. Most 1900–1910 farm-to-town hauling in the plains used section-line roads that no guide records.

What the notes assume now (`notes/market_access.md`):
- a dirt-road fallback linking each town to its 6 nearest towns within 30 miles;
- road length = crow-fly × 1.25;
- the Donaldson–Hornbeck wagon rate of 23.1¢/ton-mile;
- improved roads 15¢ and hard-surfaced 12¢, both placeholders.

Iowa test from this pilot (66 adjacent edges with crow > 3 mi):
- road/crow-fly median is 1.14 (mean 1.17); road/L1 (Manhattan, PLSS-grid) median is 0.98.
- Median absolute relative error: **6.2% for L1 vs 11.9% for crow × 1.25**.
- Summed over the edges: road 741 mi, L1 769, crow × 1.25 800.
- Mean L1/L2 is 1.20, close to the 4/π ≈ 1.27 expected for random directions.

Even 1917 motor routes in Iowa mostly follow the section lines.

Recommendation:
- **Pre-motor-guide years in IA, NE, KS and MI**: replace crow × 1.25 with **L1 distance on the PLSS grid**, using local section-line orientation from `geo/plss` (CadNSDI, already on HF; `notes/geo_land_patents.md`). Keep the nearest-6-within-30-mi rule and the 23.1¢ wagon rate.
- **Ohio**: L1 applies only in its PLSS parts. About 30% of Ohio's land is outside the PLSS: the Virginia Military District, the Western Reserve and others, listed in the `geo_plss_validation.txt` low-coverage counties. Those parts keep crow × ~1.2–1.3 until checked against the 1911–1915 Blue Book Ohio routes.
- **From each state's first Blue Book edition**: Blue Book edges replace the grid links where they exist, and supply surface for the improved/hard-surfaced rates. Grid links stay as the local network.

## 5. Files on this branch

Data:
- `data/maps/bluebook_inventory_focus.csv`
- `data/maps/bluebook_focus_coverage.csv`

Pilot (`work/maps/bluebook/`):
- `bb1917v5_desmoines_leaf1032-1046.json`
- `bb1917v5_edges.csv`
- `bb1917v5_places.csv`
- `bb1917v5_pilot_handcheck.csv`
- `bb1917v5_pilot_clason1926_compare.csv`

Scripts:
- `scripts/maps/30_bluebook_state_ranges.py` (new): per-state leaf ranges from the archive.org OCR.
- `scripts/maps/10_bluebook_edges.py`: `BB_CENTRE` anchor.
- `scripts/maps/geo.py`: Wilton Junction alias.
