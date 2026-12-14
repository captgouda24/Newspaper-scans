# Sanborn maps as a source for grain elevators: Nebraska pilot (2026-12-14)

**Question.** Do Sanborn fire-insurance maps record grain elevators? If they do, can we get elevator counts, owners (line company, independent, farmers' co-op, mill) and capacity by town and year for the Nebraska market-power panel?

**Short answer.**
- **Yes, where the map reaches the tracks.** Every elevator drawn in the pilot carries the owner's name.
  - From about 1900, the label almost always also gives capacity in bushels, the year built, construction (cribbed or not, iron-clad) and power (horse, steam, gasoline, electric).
  - Mills get a full block: barrels a day, power, machinery by floor, and the capacity of the mill's own elevator.
- **But Sanborn omits elevators in two situations, so it cannot be the only source:**
  - Small towns whose one-sheet editions map only the business blocks, so the railroad is never drawn.
  - Larger towns where elevators stand along the tracks beyond the mapped blocks.
- The Grain Dealers' Journal (GDJ) news items agree closely with what the maps do show. They are the natural complement for what the maps miss.

Data: `data/sanborn/elevators_pilot.csv` has 57 rows. These are 42 grain facilities (elevators, mill elevators, grain warehouses, cribs), 10 flour and feed mills without a separate elevator, and 5 "not shown" or "none shown" placeholder rows. They cover 6 towns and 21 editions, 1885–1918.

## 1. What was read

| town | county | editions read (month) | sheets in those editions | market_issues |
|---|---|---|---|---|
| Red Cloud | Webster | 1886-08, 1892-09, 1897-07, 1905-01, 1912-08 | 13 | 2,227 |
| McCook | Red Willow | 1889-08, 1897-07, 1909-06 | 13 | 1,382 |
| Broken Bow | Custer | 1892-10, 1897-03, 1902-08, 1910-02, 1918-10 | 11 | 592 |
| Loup City | Sherman | 1900-07, 1909-10 | 3 | 1,134 |
| Columbus | Platte | 1885-10, 1909-09, 1914-12 (1889 index only) | 24 | 1,728 |
| Harrison | Sioux | 1902, 1909, 1918 | 3 | 819 |

- **Images.**
  - Source: LoC JPEG 2000 masters, `jp2_url` in the manifest, from `tile.loc.gov/storage-services`. Each is about 6–7 MB and downloads in about 1.3 s.
  - Decoded locally at half resolution (Pillow `reduce=1`, 3225×3825 px, about 1.5 s), the same as `stage_images.py`.
  - Read as quarter-scale thumbnails to find the elevators, then as crops at 50% scale to read labels.
  - At 50% every elevator label was legible: capacity figures, "Not cribbed", "Gasol. Eng.", built years. Full resolution was never needed.
- **Fetching.**
  - Honest User-Agent; about one request every 1.2 s plus retries; 116 sheets in all.
  - The IIIF image server (`/full/pct:50/...`) was unreliable for this. It often returned HTTP 525, and twice a request stalled for more than 10 minutes.
  - The storage jp2 route worked. Its first request on an item often gets a 525, and a retry after 5 s succeeds.
  - Image caches were deleted after the pilot.
- **Nebraska is not yet staged** on HF `captgouda24/sanborn-maps`; only Kansas is under `images/`. Once it is, the reading needs no LoC requests at all.

## 2. Findings

### 2.1 What a label gives (examples)

| town, edition, sheet | label as printed (abridged) |
|---|---|
| Loup City 1909, s.1 | "D.G. Taylor Grain Elevator. Built 1891 Not cribbed. Capc'y 50,000 bus."; 50-gal gasoline tank, gasoline engine; on the U.P.R.R. |
| Loup City 1909, s.1 | "Omaha Elevator Co. **Not in operation.** Rebuilt 1906 Not cribbed. Capacity 30,000 bus. Gasolene power." (C.B.&Q.) |
| Loup City 1909, s.1 | "Sherman Co. Grain, Coal, Lumber & Live Stock Ass'n. Built 1906 Not cribbed. Capacity 15,000 bu." (the farmers' company) |
| Loup City 1909, s.1 | "Loup City Milling & Light Co. Capacity 100 bls. Power: water ... Elevator capacity 10,000 bu." |
| Red Cloud 1886, s.2 | "Gregg & Kyser Elevator. No watchman no fire app." (horse power, B.&M.) |
| Red Cloud 1905, s.3 | "Duff Grain Co's Elevator. Cap: 8000 bush. Built: 1897. Not cribbed." and "W.H. Ferguson's Elevator. Cap: 10,000 bus. Built: 1886." |
| Red Cloud 1905, s.3 | "Red Cloud Milling Co. R.B. Kummer, Prop'r. Cap: 75 bbls ... Elevator cap 10,000 bus. Built 1902." |
| McCook 1889, s.2 | "C.G. Potter, Grain Elevator. Cap'y 10,000 bu. in 6 bins" and "A.J. Thompson's Grain Elevator and W.Ho. Cap'y 10,000 bushels in 4 bins" |
| McCook 1909, s.8 | "Updike Grain Co. Built 1904. Cap'y 22000 bu. 1 cleaner, 1 hopper scale. Not cribbed." (iron-clad; gasoline engine house); second Updike house "Built 1899. Cap'y 7000 bu. No machinery" |
| Broken Bow 1902, s.2 | "Central Granaries Co's Elevator. Capacity: 15,000 bush. Built: 1888." and "Wilson Bro's Elevator. Cap'y: 15,000 bushels. Built: 1887." |
| Broken Bow 1918, s.3 | "F.J. Bahr - Elevator. Elevator built 1887. Cap'y: 12,000 bus. Not cribbed. Power: Gasol. Eng." |
| Columbus 1909, s.5 | "T.B. Hord Grain Co. Built 1908, Crib constr'n. Cap'y 250,000 bu. Power: elec." |
| Columbus 1885, s.4 | "J.P. Becker and Co. Elevator. 30' high, 42' to cupola. Capacity 10,000 bshls. 17 bins." |

**Field coverage for the 36 elevators actually drawn and read:**

| | n | owner named | capacity printed | year built | power shown |
|---|---|---|---|---|---|
| editions before 1900 | 11 | 10 | 4 (McCook, Columbus) | 2 | 10 |
| editions 1900 and later | 25 | 25 | 23 | 21 | 24 |

- Owner coverage excludes "Elevator used for Ware Ho." (Columbus 1885), whose owner was not named.
- Red Cloud 1886–1897 printed no capacities.
- Power is usually readable from the drawing even without a note: horse-power annex, "Gasol. Eng.", boiler room, or electric motor.

**Other things the maps give:**
- **Operating status.** For example, Omaha Elevator Co. at Loup City is "Not in operation" in 1909. GDJ for 1908-04 says that elevator was leased out and the company would resume operating it.
- **Railroad.** The track is labelled on the same panel.
- **Side facilities.** Corn cribs, coal sheds and scales are drawn beside the elevator.
- **Building identity across editions.** The same building can be followed by lot number and bin dimensions even when the name changes. This gives ownership turnover:
  - Red Cloud, lot 13: N.H. Warren & Co. (1886, 1892), then W.H. Ferguson (1897, 1905, "built 1886").
  - McCook: the 40×30 house "10,000 bu. in 6 bins" was C.G. Potter's in 1889 and H.H. Easterday & Co.'s in 1897.
  - Broken Bow: Wilson Bros. (1902, "built 1887"), then F.J. Bahr (1910, 1918, "built 1887").
- **Owner names come as printed, not by type.** Type has to be assigned from a name dictionary, with GDJ for unclear names. In the pilot:
  - Line companies: Updike, Duff, Central Granaries, T.B. Hord, Omaha Elevator Co.
  - Farmers' companies: "Sherman Co. ... Ass'n", Farmers Grain & Stock Co.
  - The rest are individuals or partnerships, and millers' elevators.
- **Errors exist.**
  - "D.G. Taylor" at Loup City is E.G. Taylor in about 15 GDJ items.
  - Red Cloud 1892 keeps the note "250' to elev'r, see above" on the Warren elevator although the Gregg & Kyser elevator it refers to is no longer drawn.

### 2.2 When Sanborn omits elevators

| case | editions | what happens |
|---|---|---|
| One-sheet editions of small towns | Loup City 1900; Broken Bow 1892 and 1897; Harrison 1902, 1909, 1918 | Only the town blocks are mapped. Broken Bow 1892 says "About 1/4 Mile Omitted". No railroad or elevator is drawn, although elevators stood there (see below). |
| Larger towns: elevators along the tracks outside the mapped blocks | Columbus 1909 and 1914 | GDJ elevators missing from both the index and the sheets: Western Grain Co., which bought the Farmers & Merchants elevator (GDJ 1907-02: "can ship on the U.P. and the B. & M."); and Farmers Grain & Stock Co., which bought the Omaha Elevator Co.'s house (GDJ 1906-11). The 1885 edition likewise shows only the elevators on the 12th St. spur. |
| Elevators reported in GDJ but not drawn | Broken Bow 1910 and 1918 | GDJ 1904-09 has "S.J. Lonergan's eltr. is completed"; GDJ 1919-06 has Wolford buying F.M. Miller's elevator. Neither appears. They may have stood outside the mapped strip, or they may be the same buildings under other names; it is unresolved. |

Evidence that the Loup City and Broken Bow omissions hide real elevators:
- **Loup City.** The 1909 edition dates Taylor's elevator to 1891. The 1900 edition has no railroad, and GDJ 1900-02 advertises a 30,000-bu Loup City elevator for sale.
- **Broken Bow.** The 1902 edition dates the two elevators to 1887 and 1888, yet the 1892 and 1897 editions draw neither, and GDJ 1900-06 offers H.H. Wirt's 18,000-bu elevator at Broken Bow for sale.

The maps carry no "elevator not shown" note; the omission is visible only from the extent of the map. Two map features show whether the elevator strip is covered:
- the key map on sheet 1 (from about 1900), which shades the mapped blocks;
- the explicit "Located ... mile ... of Court Ho." insets for detached plants.

When an edition's railroad corridor is mapped, the drawn elevators match GDJ well (§3).

### 2.3 Sheet selection works through the specials index

- **Editions with an index.** From about 1889 in Columbus, and in all editions from about 1900 in the pilot towns, sheet 1 has an "INDEX / SPECIALS" table. It lists every elevator, mill and grain company with its sheet number. Examples:
  - Red Cloud 1905: "Duff Grain Co., Elev'r ... 3", "Ferguson, W. H., Elev'r ... 3", "Kummer, R. B., Milling Co ... 3".
  - Broken Bow 1910: "Bahr, F. J., Elevator ... 2", "Central Granaries Co., Elevator ... 2".
  - McCook 1909: "Updike ... Grain Co. ... 8", "Real & Esterday ... Elevator ... 7", "McCook Milling Co. ... 8".
  - Columbus 1914: "Hoard, T. B., Grain Co. ... 5", "Elevator Roller Mills Co. ... 4", "Schroeder, G. A., Roller Mills ... 10".
- **One index crop (about 1k image tokens) therefore picks the sheets.**
  - In every case checked, the elevators drawn on the sheets were in the index.
  - It does not reveal elevators outside the mapped area; the key map on the same sheet shows whether the tracks are covered.
- **Editions without an index.** These are pre-1900 and one- or two-sheet editions. All sheets must be looked at, but there are only 1–4 per edition.
- **Where the elevators sit.** In small towns they are on the sheet with the depot, often in a separate panel or inset strip along the track (Red Cloud, McCook, Broken Bow 1902). In bigger towns they are on the one or two sheets along the main line.

## 3. Completeness against the Grain Dealers' Journal

- **Method.** GDJ hOCR (`entry/journals_ocr/`, 1898–1922, local copy) was searched for "<Town>, Neb". The hits were 47 for Loup City, 56 for Red Cloud, 62 for McCook, 41 for Broken Bow and 66 for Columbus (Beatrice: 267). Items within about 5 years of each edition were compared with the map.
- **Before 1898.** GDJ starts in 1898, so the 1885–1897 editions have no check from it.

| town, edition | Sanborn grain facilities | GDJ firms active near that date | verdict |
|---|---|---|---|
| Loup City 1909 | Taylor (U.P.), Omaha Elev. Co. (C.B.&Q., idle), Sherman Co. farmers' ass'n (C.B.&Q.), Loup City Milling & Light Co. | E.G. Taylor; Omaha Eltr. Co. (leased, resuming 1908); Sherman Co. Grain, Coal & Livestock Ass'n / Farmers Eltr. Co. (built 1906; Weekes elevators passed to it 1908); Loup City flour mills, Taylor's from 1907; "Mill & Light Co." 1911 | complete; Taylor's initials wrong |
| Red Cloud 1905 | Duff (1897), Ferguson (1886), Kummer mill elevator | Duff (resumed building 1900), Ferguson (manager resigned 1906) | complete |
| Red Cloud 1912 | Duff only, plus Kummer and Diamond mills | 1909: "Both eltrs. here are owned by the Duff Grain Co."; 1911-04: a Duff elevator burned; Diamond Mlg. Co. 1914 | complete (one elevator burned, consistent) |
| McCook 1909 | Updike ×2 (1899, 1904), Real & Easterday (1901), McCook Milling Co. | Updike (agent S.S. Garvey); Frank Real & Co. succeeded Easterday 1906; Ferguson's two elevators (1905), apparently the Updike pair, since Ferguson built a 30,000-bu house in 1904–05 | complete |
| Broken Bow 1902 | Central Granaries, Wilson Bros., 2 flour mills, feed mill | Wilson Bros. (1903), Central Granaries (agent C.E. Sheppard 1903) | complete |
| Broken Bow 1910 / 1918 | Bahr (ex-Wilson), Central Granaries; roller mill in 1910, gone by 1918 | Bahr bought R. Anderson's elevator "on the Q" 1909; Globe mill burned 1917; also Lonergan (1904), F.M. Miller (to 1919), a "Co-operative Co." (1917) | owners partly confirmed; 1–2 GDJ elevators not drawn |
| Columbus 1909 / 1914 | Hord 250,000 bu (1908), Elevator Roller Mills, Columbus (Schroeder) Roller Mills | Hord: 250,000-bu cribbed house 1908–09 (exact match); Elevator Roller Mills ("operating 2 elvtrs.", 1916); Schroeder mill; plus Western Grain Co. and Farmers Grain & Stock Co. | 2 of about 5 elevators missing |
| Harrison 1902–1918 | none drawn | Lacy Bros. / Lacy & Deickman "grain, lumber and implement business" (1906) | tracks not mapped |

- **Summary.** Where the tracks are mapped, Sanborn found every elevator GDJ names for those towns and years, and GDJ confirms Sanborn's capacities and building dates where both give them: Hord 250,000 bu, built 1908; Ferguson's new house 1904. Where the tracks are not mapped, Sanborn shows nothing.
- **Coverage problem.** In this pilot that affected 7 of 21 editions entirely (all one-sheet editions, including Loup City 1900 and Broken Bow 1892 and 1897), and 2 editions (Columbus) partly.
- **Recommendation.** For a town-year elevator count, use Sanborn for owner, capacity and construction where it covers the tracks, and GDJ for presence or absence where it does not. GDJ covers about 25 Nebraska dateline items per issue, 1898–1922.

## 4. Cost and plan for full Nebraska coverage

**Scope.** Nebraska 1870–1925 has 480 editions in 114 towns, with 2,854 sheets; 52 sheets lack an IIIF or jp2 id in the manifest and need the item record. Edition sizes:

| sheets per edition | editions | sheets |
|---|---|---|
| 1–2 | 228 | 370 |
| 3–4 | 101 | 340 |
| 5–10 | 98 | 663 |
| 11–30 | 40 | 634 |
| 31+ (Omaha ×7, Lincoln ×2, Hastings ×2, Grand Island) | 13 | 847 |

**Sheet selection.**
1. **Editions of 1–2 sheets and editions with no index.** Look at every sheet. Then mark the edition as "tracks not mapped" if no railroad is drawn, which makes the town-year a GDJ-only observation.
2. **Editions with an index (about 3+ sheets, about 1890 on).** Read the SPECIALS index on sheet 1 at 50% scale. Keep entries with Elev, Elevator, Grain, Mill, Milling, Granaries, Crib or Farmers, plus line-company names. Also read the key map to see whether the railroad strip is shaded, i.e. covered.
3. **Read the selected sheets.** For each, a quarter-scale thumbnail locates the elevator; one crop per elevator reads the label.
4. **Leave Omaha's terminal elevators out**, or do them as a separate task. Omaha is a terminal market, not a country buying point.

**Volume.**
- **Sheets to view:**
  - about 710 in editions of up to 4 sheets (all sheets; editions of 3–4 sheets from about 1900 have an index and can drop to about 1 sheet);
  - plus about 150 index crops;
  - plus about 2.5 elevator or mill sheets in each of the 151 larger editions, about 400.
  - Total: **about 1,100–1,250 sheet views of the 2,854 sheets (40–45%).** With Omaha's 567 sheets excluded, very few of the big-city sheets are needed.
- **Image tokens.** Thumbnail about 1.0k, plus 1–2 crops at about 0.9–1.3k, gives about 2.5k a sheet. That is **about 3M image tokens**, or about 4–5M new tokens with prompts and CSV output.
- **Measured in the pilot.** About 100 image views for 21 editions in 6 towns, about 5k image tokens an edition, which scales to about 2.4M for 480 editions.
- **Comparison.** Reading all 2,854 sheets in full detail at the plan's 35–45k a sheet (`sanborn_plan.md`) would be about 100–130M tokens; an elevator-only pass over all sheets at about 3k a sheet would be about 9M.
- **In a volunteer-queue session.** Each task's context grows as images accumulate. Re-processed input runs about 0.5–1M tokens a task, mostly cached; new tokens stay about 40k a town.

**Tasks** (draft type, for the volunteer queue):
- **One task is one town, all editions 1870–1925.** There are 114 tasks. The median town has 4 editions and about 12 sheets to view.
- **Input:** the town's rows from `sheets.parquet`, plus that town's GDJ dateline snippets (`data/entry` / HF `entry/journals_ocr/`) for cross-checking.
- **Output:** rows in the schema of `elevators_pilot.csv`, plus one row per edition with these fields:
  - `tracks_mapped` (yes / partly / no);
  - `index_present`;
  - `n_elevators_drawn`;
  - `gdj_firms_not_drawn`.
- **Self-checks:**
  - Every grain entry in the specials index has a row.
  - Every drawn elevator has owner, capacity, built and power fields, or an explicit blank.
  - Buildings are linked across editions by lot and dimensions (`same_as_prev`).
- **Owner type** is assigned centrally afterwards: a dictionary of line companies (Updike, Duff, Central Granaries, Hord, Omaha Elevator, Nye-Schneider-Fowler, Trans-Mississippi, Ewart, Westbrook-Gibbons, ...) and of farmers' keywords (Farmers, Co-operative, Equity, Union, county associations), and GDJ for the rest.

**Images.**
- Run the existing `sanborn_images` staging for Nebraska: 2,854 sheets at about 1.5 MB each, about 4.3 GB, at 50%, which the pilot shows is enough for every elevator label.
- Tasks then fetch single sheets by HTTP range from `index/staged/nebraska.parquet`, with no LoC load.
- If staging is not run:
  - Fetch directly from `jp2_url` (storage-services, not IIIF), about 1,250 requests, with retries for 525s.
  - This takes about 30–40 minutes at one request a second, plus 1.5 s of CPU per sheet to decode.

**Order.**
- Start with the 16 Nebraska towns that have market_local newspapers.
- Then do every town with 2+ editions in 1885–1920, about 100 towns.
- Then add GDJ-only town-years where Sanborn does not map the tracks.
