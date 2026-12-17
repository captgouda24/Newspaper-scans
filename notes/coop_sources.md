# Farmers' co-op elevators: entry dates and price records (2026-12-16)

Question: can we date co-op entry town by town, at scale, and do co-ops leave price records we can
use as a validation series? Short answer: **entry dates, yes** (one national digitized register plus
the trade journal); **co-op price records in archives, essentially no** (paper scraps, as feared).
The usable co-op prices are the ones **already in our newspaper readings**, where a paper says its
market is "furnished by the Farmers' Elevator". There are few of these.

Files: `data/coops/` (inventories, scans, pilot), tools in `data/coops/tools/`. See `data/MANIFEST.md`.

## 1. Ranked usable sources for co-op entry dates

| # | Source | Scale (focus states) | Years | Access | Effort |
|---|---|---|---|---|---|
| 1 | **NARA T947, Records of Farmers' Marketing and Purchasing Cooperatives** (RG 103, NAID 688989625). One card per co-op: name, town, county, enterprise, **year organized**, incorporated, members and sales by year; the back has the **out-of-business date** and cause. Reels 1-16 are co-ops alive in 1943 (by commodity); reels 17-38 are those that died **before 1943** (by state), so dead early co-ops are in it. | Parsed from NARA's OCR (24 of 38 reels: every grain and "prior to 1943" reel for the focus states): 2,054 grain co-ops organized by 1922 in 1,744 distinct town names across IA, KS, NE, OH, MI, MN, ND, SD (`t947_summary.csv`); 1,525 grain cards carry a dated "out of business" back | organized 1862-1942 | Digitized, OCR'd, free (catalog.archives.gov proxy API; ~1 h to harvest) | Low. OCR is rough; the regex parser gets about 90% of fronts and a year for ~93% of grain cards. A model read of the ~28k card images (front+back pairs) would clean it. |
| 2 | **Grain Dealers' Journal "Town, St.—" news items** (already on HF `entry/journals_ocr`) | 9,763 co-op items in the 8 states; 2,140 say organized/incorporated; towns with an "organized" item: IA 325, NE 350, KS 237, MN 249, OH 148, MI 62, ND 55, SD 34 (`gdj_coop_counts.csv`, `gdj_coop_items_focus.csv.gz`) | 1903-1922 (the dateline style starts 1903) | Local already | Low. Hand check: 30/40 "organized" items (75%) really report a new co-op at that town (`gdj_coop_items_sample.csv`). |
| 3 | **Ohio Secretary of State annual report**: corporations filed in the year, with a "Co-operative companies" section (name, location, purpose, date filed, capital) | Every Ohio charter; FY1920-21 volume has 29 farmers' exchange / grain / elevator companies | 1853-1942, annual | HT 011159784 (full view); one year on IA (`annualreport44statgoog`) | Medium: hand download, then OCR the lists. |
| 4 | **Nebraska Secretary of State biennial report**: all incorporations filed (name, business, place, capital, date filed, incorporators) | Every NE charter | verified 1883-84 (IA `esrp1268223691`, 1876-84 only) | Later volumes not found online | Medium-high: later biennia need locating. |
| 5 | **Minnesota AES Bull. 164 (Durand & Jensen 1916)** list of 296 farmers' elevators by town and county (204 with year organized in Table II); **Bull. 224 (1925)** buyers at every MN station | MN ~300 towns (1915), every station (1925) | cross-sections | Open (UMN conservancy) | Low. |
| 6 | **Kansas Secretary of State biennial reports** | probably every KS charter | 1878-1930 | HT 000047559, 007911213, 009008871 (full view) | Not verified: open one volume first. |
| 7 | **Iowa Secretary of State "Iowa corporations" lists** | 259 farmers' co-op lines in 1919 (name, town) | 1917, 1919, 1922 (+1918-30 bound) | publications.iowa.gov 27828, 44058, 43986 | Low, but **no dates**: a stock list, so only bounds entry. |
| 8 | **Dakota Territory index to articles of incorporation** (SD State Archives) | 3,166 corporations, ND+SD | 1878-1889 | PDF on history.sd.gov (script download returned HTML) | By hand; too early for most co-ops. |

T947 and GDJ agree loosely. For the 491 towns in both, the median gap between their earliest organized years is 0, but only 53% fall within ±1 year: a town can have several co-ops, and reorganizations and GDJ announcements of planned co-ops add noise. The recommended entry date is T947's organized year, checked against GDJ's first "organized" item.
T947 Iowa grain co-ops organized by 1922 (363) is below Nourse's count of about 500 Iowa farmers' elevators, because parsing and OCR loses some cards (about 10% at the parser) and some early co-ops were never carded. Grain co-ops organized by 1922 come to 316 for MN and 65 for SD; SD looks under-carded.

## 2. Co-op price records

**Archives: nothing usable at scale** (`archive_holdings.csv`, 29 entries). Every co-op collection found is paper, and nearly all hold only articles, minutes, a stock register or a handful of letters:
- ND: SHSND Brinsmade, Carpio, East Fairview and Benedict; Sawyer's 3 price schedules.
- NE: History Nebraska Minden, St. Paul, Newman Grove and Archer.
- MI: MSU's Vestaburg ledger.
- KS: K-State and KU collections.

The only microfilm is the Minden minutes (1902-80), which carry dates but no prices.
The larger bodies are also paper and offsite:
- Farmers' Grain Dealers Assn papers at U. Iowa (62 boxes, auditors' records);
- NARA RG 136 elevator lists;
- NARA KC RG 5, Grain Corporation correspondence with co-ops 1917-20;
- the FTC grain-inquiry files, indexed in RG 122 NAID 575584; the 1918 country-elevator questionnaires were not found as a series.

Not searched: ArchiveGrid (Cloudflare). Nothing was found for Ohio History Connection or the Bentley. A brief Internet Archive search turned up no co-op annual report or audit that prints prices paid.

**Newspapers (our read set): a small usable series.**
- Coverage of the archived market_local readings: 159,833 local reports; 34% carry a source line, 2.4% name an elevator or mill, and only **256 (0.16%) name a co-op** (`readset_coop_reports.csv`).
- Concentration: Beatrice NE gives 139 (1908-22, "Furnished by Farmers' Elevator" 1921-22), Julesburg CO 83 (1920-22), Decatur NE portal 32 (Onawa Farmers' Elevator, 1912-15), Crestline OH 18 ("Farmers' Equity Union Exchange", 1920), Abilene KS 5, Wakeeney KS 4, Denison IA 3, Red Cloud NE 2.
- Only 56 of 197,195 located regions have a co-op name in the OCR hint.

**Do co-op quotes differ from other quotes in the same paper?** Beatrice prints both a co-op table and a second grain table (Black Bros. where named), so the two can be compared issue by issue (`coop_vs_other_quotes.csv`, same issue and product, local quotes only):

| Paper | Product | Issue pairs | Median co-op minus other | Co-op lower / equal / higher |
|---|---|---|---|---|
| Beatrice | wheat | 81 | **-4 c/bu** | 89% / 6% / 5% |
| Beatrice | corn | 45 | 0 | 42% / 31% / 27% |
| Abilene | wheat | 2 | +0.5 c | n/a |

Beatrice 1921-22: the co-op's posted wheat bid is usually 4-10 cents below the other dealer's. The likeliest reason is a grade difference: the co-op lists No. 2, while the other table is often ungraded or a top grade. This is one paper, one co-op and two years. It shows the comparison can be made; it does not show a co-op effect.

## 3. Pilot (21 town-papers, entry year from T947 or GDJ, ±5 years; no model reading)

`pilot_ocr_hits.csv`, one row per paper-year:

| Window | CA issues | Issues read | Local reports read | Reports naming a co-op | Region hints naming co-op | American Stories articles | AS co-op mentions | AS co-op mention near a price |
|---|---|---|---|---|---|---|---|---|
| pre-entry | 6,723 | 4,905 | 6,495 | 3 | 1 | 60,965 | 61 | 3 |
| post-entry | 6,390 | 4,393 | 5,377 | 119 | 26 | 70,682 | 71 | 2 |

- **Are these pages already in the read set?** Yes for IA, KS, MI and NE (e.g. Denison 574 of 574 issues read in the window). The MN and SD pilot papers (Austin, New Ulm, Willmar, Winona, Wagner, Webster) are barely read or not read.
- **How often do co-op prices appear after entry?** Almost never outside Beatrice. 113 of the 119 post-entry co-op-named reports are Beatrice's. The other 20 papers have 6 co-op-named reports and 4 region hints in 1,876 post-entry local reports (Abilene, Denison, Alma, Red Cloud). Most country papers print "Local markets" with no dealer named. The co-op's arrival does not show up as a named co-op quote, though it may still move the unnamed quote.
- **American Stories** (article text, no ads) has co-op mentions at 1.0 per 1,000 articles before and after entry, and almost never next to a price. It is not a route to co-op prices.
- The LoC full-text search was not used beyond two probes: the second returned 429, so the shared limiter was backed off and LoC JSON search was dropped.

## 4. What is unusable, and why

- Co-op business records in state and university archives: paper, fragmentary (minutes and stock books), 1-5 items per town, mostly not the focus states, rarely pre-1923 prices.
- NARA RG 136, RG 122 and RG 5 (Omaha): paper; they would need an on-site or reference-request visit.
- MN and ND warehouse licence registers: unprinted or paper. The printed MN commission reports (checked 1905-07) carry complaints only, and the SD reports (1898) carry fee totals only.
- Iowa Corporations lists: no dates. The Iowa 1903 dealers' directory leaves out farmers' companies by design, though it is useful as the pre-entry dealer set.
- Kenkel, Elsworth (USDA Bull. 1302), Nourse and Jesness: state or year counts only, with no town lists.
- Farmers' Elevator Guide: only 1921-22 on IA.
- Google Books API (429) and ArchiveGrid (Cloudflare): not reached; nothing was circumvented.

## 5. HathiTrust volumes to download by hand (browser; babel is blocked for scripts)

| State | What | HT record / ids |
|---|---|---|
| OH | Annual report of the Secretary of State (corporation lists, "Co-operative companies") 1900-1922 | record 011159784 |
| OH | Names of corporations 1905 | 001718234 (mdp.39015038807833); 100211191 (uiug.30112065933506) |
| KS | Biennial report of the Secretary of State 1878-1930 (open one volume to confirm charter lists) | 000047559 (mdp.*); 007911213 (uiug.30112042660370 through ...628); 009008871 |
| IA | Iowa corporations 1918-30 | 102298012 (uiug.30112107923077) |
| ND | Board of Railroad Commissioners reports (licensed warehouses?) | 010418449 (mdp.35112102889195 ... 336); 011678767 (hvd.hl2o97 etc.) |
| SD | Board of Railroad Commissioners annual reports | 008893478 |
| NE | State Railway Commission annual reports 1908-22 | 008929577 (hvd.hl28qx ... hl28vr) |
| NE | Secretary of State biennial reports after 1884 | not found in the HT catalog by API; search the catalog by hand |

## 6. Next steps

1. **T947 model read** (under way since 2026-12-17): all 38 reels' frames are on HF `coops/t947/images/` (from NARA's whole-reel PDFs), and the `coop_cards` queue type (`work/types/coop_cards.md`, 3-task 33-card hand-read gold set) reads them 12 card groups a task; tiers 1-4 (1,616 tasks: grain/store/purchasing in the focus states first) are seeded. `data/coops/tools/coop_entry.py` merges the readings, the regex parse and GDJ into `data/coops/coop_entry.csv`. Earlier plan: queue the ~57k images (front and back pairs) as a small extraction task: name, town, county, enterprise, organized, incorporated, out-of-business year, and members and sales by year. Harvest the remaining 14 reels if non-grain co-ops matter. Regex output is in `t947_cards.csv.gz` (12,630 cards).
2. **Entry panel**: build town × first-co-op year from T947, with GDJ as a check. Match to paper towns via `paper_town`.
3. **Co-op quotes**: tag reports whose source line names a farmers' or equity elevator (the scan in `tools/readset_coop_scan.py`) as a dealer-type variable. Read Julesburg and Crestline in full for more same-paper comparisons.
4. Hand-download Ohio SoS 1900-22 and one Kansas biennial (section 5) to see whether charter lists add dates T947 lacks.
5. Optional NARA reference requests: RG 136 NAID 7456105 (elevator lists), and the FTC 1918 country-elevator questionnaires (RG 122).
