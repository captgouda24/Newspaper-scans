# Non-newspaper sources of local farm prices, 1850-1922 (branch `claude/price-sources`, 2026-12-14)

Goal: find town- or county-level prices paid to farmers that do not come from newspaper market columns, check that
they really exist page by page, and start collecting the open ones. The focus states are NE, then KS, IA, OH and MI.

What was checked first, so it is not redone: `notes/market_sources.md`, `notes/model_data_inventory.md`,
`notes/crop_stats.md`, `notes/entry_surplus.md`, `notes/shipments_terminal.md`, `notes/literature.md`,
`notes/table_queue.md`, and `data/MANIFEST.md` on main and on every branch. None of the sources below had been
collected before. The Kansas Board county values (ICPSR 7594), FTC Grain Trade, GDJ, CBOT/terminal reports and the
USDA Yearbook terminal tables were already known and are not repeated.

Access rules: honest User-Agent, about 1 request/s, every long job `nice -n 19`. HathiTrust babel and catalog search,
CORE, CRL Digital Collections (403 from its load balancer) and newspapers.com "open content" all refuse scripts or
show a bot check; none were used past that point. Open to scripts: archive.org (metadata, OCR, page images),
census.gov PDFs, Harvard Dataverse, and **K-State's K-REx DSpace API** (Kansas Farmer, public-domain mark).

## Ranked summary: what each source could add for the focus states

| Rank | Source | Unit | Focus-state coverage it could add (NE / KS / IA / OH / MI) | Open to scripts? | Status on this branch |
|---|---|---|---|---|---|
| 1 | Kansas Board county acres x bushels x **value** (implied unit value), 1872-1922 | county-year, by crop | KS only: 105 counties x about 50 years = about 5,000 county-years x 8-10 crops | 5 report years on IA, the rest HathiTrust | **indexed only, not queued**: the owner is getting ICPSR 7594 (derived Kansas county prices) through a contact; the IA leaf index is for checking 7594 |
| 2 | Census 1909 per-crop county value (ICPSR 35206 DS0009) plus livestock value per head 1900/1910/1920 | county-year | all 5 states, about 550 counties x 1 year (crops) and x 3 years (livestock) | ICPSR (owner, via contact) | not downloaded; 35206 will cover it, printed volumes only as a cross-check |
| 3 | USDA *Monthly Reports* county-correspondent extracts, 1863-1883 | county-month, text | priced county-years: NE 9, KS 34, IA 51, OH 43, MI 18 (155); all entries (condition text, no price): NE 296, KS 575, IA 740, OH 780, MI 444 county-years | yes (archive.org) | **collected**: all entries extracted to CSV |
| 4 | Indian Affairs contract awards, 1877-1899 | delivery point-year, by commodity | delivery points only: Omaha, Sioux City, Kansas City, Genoa, Santee, Winnebago, Lawrence (Haskell), Tama, Mount Pleasant: roughly 10 points x 16 years = about 150 point-years, many commodities; most rows are Dakota/West | yes (archive.org) | **collected and queued**: 203 `stat_table` tasks (family `contract_awards`, tier 9) |
| 5 | Quartermaster contract statements, 1866-1880 | post-date | a few Kansas/Nebraska forts per year; only one statement (1866-67) is on IA | 1 volume on IA; the rest Serial Set on HathiTrust | 10-leaf pilot queued (`qm_contracts`) |
| 6 | Illinois Transactions county value columns; Iowa Year Book assessed livestock values | county-year | IL (not a focus state) some years; IA livestock assessed values 1902-1922 | yes | indexed (partial survey), not queued beyond the existing crop queue |
| 7 | Farm papers (Kansas Farmer, Wallaces', Michigan Farmer, American Agriculturist) | issue | essentially nothing: market columns are Kansas City/Chicago/Detroit | yes (K-REx, archive.org) | sampled; not worth queueing |


## 1. USDA Monthly Reports (1863-1876) and the crop-condition reports (1877-1883)

- **What**: *Monthly Report of the Department of Agriculture* (Division of Statistics). Every issue prints
  "extracts from correspondence": one line per county correspondent, grouped by state ("Kansas.— Jackson: ...").
  Most lines are about crop condition. Some quote the local selling price.
- **Verified example**: IA `monthlyreportofa18751875unit_2` (Nov.-Dec. 1875), leaf 10, printed p. 481, corn section:
  "Kansas.— ... Clay: Will yield 50 bushels per acre; price 15 cents at the depot." and "Nebraska.— ... Clay: An
  entire failure last year; this, runs from 20 to 60 bushels per acre, and averages 40; all sound; sells at 20
  cents." Same issue, Wisconsin, Crawford: "Wheat is worth $1 per bushel; corn 50 cents ...".
- **Years on IA**: 125 *Monthly Report* items 1863-1876 plus 83 *Report upon the condition of crops* items 1877-1883 (many duplicate copies); county entries found in 91 volumes, years 1863, 1867, 1869-1876, 1878-1883 and 1889. After 1876 the series becomes the numbered *Report upon the condition of crops*
  (1877-1883, IA `reportuponcondit*`), mostly state percentage tables.
- **Geography / frequency**: county, monthly (bimonthly in some years). Buy side: the price the farmer got
  ("at the depot", "on the streets by wagon-load").
- **Density (measured)**: 20,885 county entries extracted (19,088 after dropping duplicate copies; two layouts are parsed: "State.— County: text" from about 1870, "X County, State.— text" in the 1860s). About 2% carry a price. Unique entries, all / priced: NE 827 / 9, KS 2,105 / 45, IA 2,406 / 63, OH 2,642 / 52, MI 1,361 / 19, IL 2,725 / 39, IN 2,332 / 54, MO 2,321 / 38, MN 1,136 / 18, WI 1,233 / 26. Focus-state priced entries by year: 1869 3, 1870 6, 1871 20, 1872 18, 1873 41, 1874 44, 1875 27, 1876 10, 1878 8, 1879 10, 1882 1. So this is a thin, 1870s-only supplement: about 155 priced county-years in the focus states, against about 2,800 county-years with condition-only text. The `has_price` flag is a regex (price token plus a commodity or "sell/worth/price" word), so expect some false positives.
- **Collected**: `data/price_sources/usda_monthly_county_entries.csv.gz` (every county-correspondent entry for NE,
  KS, IA, OH, MI, IL, IN, MO, MN, WI; flag `has_price`, the price tokens found, and up to 1,500 characters of text),
  `data/price_sources/usda_monthly_volumes.csv` (volumes, entries, priced entries).
- **Crop Reporter (1899-1913)**: not on archive.org under that title (only references to it in the USDA *Monthly
  list of publications*, e.g. IA `CAT11099554014`). By its design (Sarle 1927, USDA Bull. 1480, in
  `notes/literature.md`) it prints **state** averages of prices to producers, not counties. Not pursued.
- **Next step**: the priced entries are text, not tables, so no stat_table task is needed. A regex/LLM pass over the
  CSV can turn them into (county, month, commodity, price) rows.

## 2. Farm periodicals with county correspondents

| Title | Where open | Issues 1850-1922 open to scripts | County local prices found? |
|---|---|---|---|
| Kansas Farmer (Topeka) | **K-State K-REx** (DSpace REST API, Public Domain Mark), also CRL (403 to scripts) and newspapers.com KSHS open content (bot check) | about 2,400 (index: `data/price_sources/krex_kansas_farmer_issues.csv`, 3,400 items 1863-1950s) | essentially none: 1870-1879 fully scanned (360 issues, then stopped), 22 county-name snippets near a price token, almost all estray/fair/advertising notices (`data/price_sources/kansas_farmer_local_snippets_1870_1879.csv`); 19 issues sampled 1875-1918 likewise |
| Wallaces' Farmer (Des Moines) | archive.org `sim_wallaces-farmer_*` | 1,431 weekly issues 1898-1925 | no county price notes in the sampled issues (1902-10-17, 1910-11-11): feeding-cost and letter prices only |
| Michigan Farmer (Detroit) | archive.org `sim_michigan-farmer_*` | 885 issues 1843-1898 | none in the sampled issue (1885-10-13); market page is Detroit |
| American Agriculturist | archive.org `sim_american-agriculturist_*` | about 2,300 1850-1925 | none in the sampled issue (1885-10) |
| Nebraska Farmer | archive.org: 7 scattered items (1900s+), none before 1900 | - | not checked |
| Iowa Homestead | archive.org: 13 items | - | not checked |
| Prairie Farmer, Ohio Farmer, Orange Judd Farmer, Breeders' Gazette (pre-1919), Western Rural | not on archive.org for the period (0-2 items each) | - | HathiTrust or microfilm only |
| Farmers' Alliance (Lincoln, 1889-92) | Chronicling America (already in the newspaper pipeline) | - | - |

Kansas Farmer density, measured on 19 issues 1875-1918 (`data/price_sources/farm_paper_density_sample.txt`): the
county entries are fair notices, Alliance resolutions, breeders' addresses and club news; the price lines are Kansas
City/Chicago market reports. The 1870s full pass found no regular "county crop and price" column. Some issues reprint county-newspaper paragraphs ("Kansas Notes"), which are already reachable through the newspapers themselves. Not worth a farm-paper pass.

## 3. Military and Indian-service purchases at named posts and agencies

### 3a. Commissioner of Indian Affairs, "Abstract of proposals received and contracts awarded"
- **What**: every annual report (from about 1870 to 1908 on IA) prints the bids opened in New York, Chicago, St. Louis
  or Omaha for the next fiscal year: one table per commodity (beef gross/net, bacon, flour, corn, oats, wheat,
  feed, bran, beans, sugar, coffee...), one row per **point of delivery** (agency, school or railroad town with its
  state), the quantity offered and awarded, and each bidder's price (awarded rates in large type).
- **Verified example**: IA `bp_982453-10` (report for FY 1900, advertisement of March 30, 1899), image leaf n410,
  printed p. 376, "CORN—Continued ... Abstract of proposals received and contracts awarded in Chicago, Ill.":
  row 5 "Chamberlain School, S. Dak., 10,000 [lb offered], 10,000 [awarded], .79 [Willock], **.69** [Sanford,
  awarded], .76 [Brown]" (dollars per 100 lb). 1889 report (`annualreportofco188900unitrich`, leaf 563, p. 554):
  beef, gross, by agency.
- **Geography**: Nebraska points include Genoa school, Santee, Omaha and Winnebago agencies, and Omaha, Sioux City
  and Kansas City as railroad delivery points; Kansas: Haskell Institute (Lawrence), Potawatomi, Kickapoo; Iowa:
  Tama (Sac and Fox); Michigan: Mount Pleasant school. Most rows are Dakota, Indian Territory and Western agencies.
- **Buy side**: government purchase price delivered at the point: a delivered, wholesale-lot local price, not the
  farm-gate price.
- **Collected**: `data/price_sources/arcia_contract_leaves.csv` (one row per contract-abstract leaf: volume, leaf,
  printed page, commodity words, price-token count and hits for NE/KS/IA/MI/OH place names) and
  `data/price_sources/arcia_contract_text.jsonl.gz` (the IA OCR of those leaves). 3,906 abstract leaves in 39 volumes (advertisement years 1877-1899 on IA; 1886-87, 1890-92 and 1895-96 not found on IA). Leaves naming a place in NE 883, KS 681, IA 518, MI 206, OH 105 (a "place" hit includes railroad delivery points). The queue takes one copy per advertisement year, and only leaves with a grain/flour/meat word and a NE/KS/IA place: 203 leaves, 16 years (1877-1885, 1888, 1889, 1893, 1894, 1897-1899).
- The tables are wide and the OCR is poor, so they are queued as `stat_table` pages (family `contract_awards`, below).

### 3b. Quartermaster's Department contract statements
- **What**: the Secretary of War sent Congress statements of all contracts made by the Quartermaster's Department
  (place and date, parties, nature of contract with the unit price, bond), monthly or half-yearly in the late 1860s
  and 1870s, printed as House Executive Documents.
- **Verified example**: IA `executivedocumenv11unit` (House Ex. Docs., 40th Cong., 2d sess., vol. 11), Ex. Doc. 148
  "Contracts by the Quartermasters' Department" (Feb. 4, 1868), printed sideways on image leaves n779-n788: no. 31
  "Fort Steilacoom, W. T., Sept. 15, 1866 ... For 50,000 pounds of oats, at 1 5/16 [cents] per pound, in coin";
  no. 35 "Fort Riley, Kan., June 22, 1866" (ferry lease); no. 106 "New Orleans, La., Nov. 18, 1867 ... 1,290 bushels
  [oats] at 76 cents per bushel; 1,743 bushels at 78 cents per bushel".
- **Coverage problem**: this volume's statement has 109 contracts, few of them grain at Nebraska or Kansas posts.
  The other statements (40th Cong. vol. 13 and the other years) are not on archive.org: the BSB scans
  (`110374xxbsb`) and Google Serial Set scans (`unitedstatescon*offigoog`) are scattered volumes. A survey of the
  95 BSB House/Senate document volumes of 1860-1880 found no other contract statement. The full run is in the
  Serial Set on HathiTrust (owner, browser) or ProQuest. The QMG annual reports themselves give totals only
  (e.g. "5,590,490 pounds of corn" bought, IA `reportquarterma01corpgoog`), not prices by post.
- **Queued**: the 10 leaves of Ex. Doc. 148 as a pilot (`qm_contracts_1867`).

## 4. Census county crop quantity x value (1879, 1899, 1909, 1919)

Checked in the ICPSR 35206 codebooks (public Harvard Dataverse copy, doi:10.7910/DVN/TAQCKK) and the published
volumes on census.gov (public domain, open; archive.org has only scattered census volumes, e.g. 1920 vol. VI part 3
`fourteenthcensus63unse`):

| Census | County crop VALUE by crop? | What there is |
|---|---|---|
| 1880 (crop of 1879) | **no** | county bushels; value only for all farm products (`farmout`), orchard, market garden, forest |
| 1900 (crop of 1899) | **no** (published) | 1900 vol. VI, Cereals, Table 55 "Acreage and production of barley, buckwheat, corn, oats, rye and wheat in 1899, by counties": acres and bushels only; value by crop is state-level (Tables 1-54). ICPSR DS0008 has no per-crop value (only dairy, poultry, misc. crops, hemp, orchard values) |
| 1910 (crop of 1909) | **yes in ICPSR 35206 DS0009** (`cornval`, `wheatval`, `oatsval`, also `hayval`, `cerealva`); **no** in the published state chapters | published 1910 vol. VI-VII, Table 4 "Value of all crops and principal classes thereof" by county (cereals, other grains, hay and forage, vegetables, fruits) + "Selected crops (acres and quantity)". Verified on the Nebraska chapter (census.gov `1910/volume-7/volume-7-p2.pdf`, p. 48). So per-crop county value for 1909 needs the ICPSR file |
| 1920 (crop of 1919) | **no** | ICPSR DS0010/0011: county corn/oats/wheat acres and bushels (`var147`-`var152`) and class values only (`var139` cereals, `var141` hay); the published 1920 vol. VI county tables (no text layer on census.gov) follow the same plan |

Livestock unit values by county exist in all three: number and value of cattle, swine, horses, sheep on farms
(1900 June 1, 1910 April 15, 1920 January 1; ICPSR DS0009 `pigval`, `cattlval`; 1920 `var71`, `var99`; published
Table 1 of each state chapter) -> value per head by county. These are enumerators' inventory valuations, not sale
prices, but they are county x commodity unit values for 3 dates.

Collection: nothing downloaded. The owner is getting ICPSR 35206 through a contact, and it has the 1909 per-crop county values (DS0009). The published census.gov PDFs are only a cross-check (Nebraska 1910 chapter: 104 pages, 11.8 MB; Nebraska + Kansas 1920 chapter: 18.6 MB, image-only).

## 5. State reports with county prices or county values

| Report | County price/value content (verified) | Years open on IA | Status |
|---|---|---|---|
| **Kansas State Board of Agriculture** biennial/quarterly reports | county **value** of each crop beside acres and bushels -> implied county unit value per crop per year. Verified: 4th quarterly report 1879 (`quarterlyreporto00unse` leaves 10-11, "Summary by counties, showing number of acres, product, and value of crop, for 1879"); same layout 1883-84, 1893-94, 1917-18 | 1874-75, 1879, 1883-84, 1893-94, 1917-18 (5 volumes, 109 pages located by `claude/crop-stats`) | **indexed only** (`data/price_sources/kansas_board_ia_leaves.csv`), not queued: ICPSR 7594 is coming through the owner's contact; use the leaves to check it (also the existing pilots `data/crops/kansas_pilot.csv` and `data/gaez/crops/ks_board_county_year.csv` on `claude/gaez`) |
| Kansas Board monthly/quarterly crop reports with correspondents | the 1880 quarterly report on IA has no priced county entries | 1880 | low |
| Nebraska State Board of Agriculture; Bureau of Labor & Industrial Statistics biennials | no county price tables found on IA (1903-04, 1913-14 biennials: acreage and yield, surplus products) | 2 biennials | the 1887-1901 biennials are HathiTrust-only (record 100111617) |
| Illinois State Board/Dept. of Agriculture, Transactions and crop statistics | county "value" columns for some crops (e.g. 1880 turnips "Value of crop produced", `transactionsdep03agrigoog` leaf 405); 1884 "average value per acre received for the crops" by county (`transactionsdep00agrigoog` leaves 290-303) | 1880s Transactions | crop pages already in tier 5 of the crop queue (`crop_county` hint asks for value columns) |
| Ohio Secretary of State; Ohio Board of Agriculture | county acres and bushels; no county price columns in the IA pages surveyed. Wright's *Index of all reports issued by bureaus of labor statistics* (1902, IA `indexallreports01wriggoog`) lists "Farm products, prices of, by counties - Ohio" (Ohio Bureau of Labor Statistics); the four Ohio BLS volumes on IA (1889, 1890, 1900, 1902) have no such table | - | the right Ohio BLS volume is not on IA: owner (HathiTrust) |
| Michigan monthly crop reports (*Michigan Crop Report* 1882-1921) | not on IA | - | HathiTrust-only (record 000554201) |
| Iowa Year Book of Agriculture | county number and **assessed** value of cattle, horses, swine by county (e.g. 1904 `iowayearbookofag05iowa` leaves 266-295, "Number and Value of Cattle, by Counties ... Average Value"); crop values are state-level "value at farm price December 1" | 1902-1922 | low priority (assessed values) |
| Iowa Weather and Crop Service | no county prices in the 1892-93 *Monthly Review* (`monthlyreviewio00servgoog`) or 1918 annual report | 1892-93, 1918 | none |
| Illinois/Iowa/SD experiment station farm-price bulletins | already in `notes/literature.md` (Norton & Wilson 1930 etc.) | - | - |

Do the crop-stats tasks capture price/value columns? **Yes for value**: the `crop_county` hint lists "acres, bushels,
yield, value" and the crop-stats output schema has `measure = value`. They capture any county value column on the
1,542 queued pages. Kansas, the state with value columns in every report, stays excluded: ICPSR 7594 will cover it.

## 6. Other leads

- **USDA prices received by farmers** (from 1908-10): state averages only (Sarle 1927; USDA Stat. Bulls. 14-15).
  Benchmark, not county.
- **Industrial Commission 1900-01**: already in `notes/freight_literature.md` (vol. 6, pp. 72-73); testimony
  quotes scattered local prices, no tables.
- **Elevator company records**: FTC vol. 1 (known); no open digitized elevator ledgers found.
- **Railroad land-company reports**: not searched for prices (time).

## 7. Owner-only blockers (beyond the list already passed on)

Already on the owner's list: Kansas 1872-73, Ohio gaps, Michigan 1879-1904, Illinois circulars, Iowa Year Books 1900,
1901, 1915. ICPSR 7594 and 35206 are coming through the owner's contact, so they are not blockers. New:
1. **Kansas Board reports that are HathiTrust-only** (for checking 7594, or as a fallback). Beyond 1872-73: 1874,
   1874-75, 1876, 1877-78, 1879-80, 1881-82, 1885-86, 1887-88, 1889-90, 1891-92, 1895-96, 1897-98, 1899-1900,
   1901-02, 1903-04, 1905-06, 1907-08, 1909-10, 1911-12, 1913-14, 1915-16, 1919-20, 1921-22. The htids for each are
   in `data/price_sources/kansas_board_volumes.csv` (record 009149269). IA has 1875, 1879 (4th quarterly), 1883-84,
   1893-94 and 1917-18.
2. **Quartermaster contract statements** in the Serial Set, 1866-1880 (House/Senate Ex. Docs. "Statement of contracts
   made by the Quartermaster's Department"; one is in 40th Cong. 2d sess. vol. 13, document number not verified),
   HathiTrust Serial Set. Only Ex. Doc. 148 (vol. 11) is on IA.
3. **Ohio Bureau of Labor Statistics** annual report with "Farm products, prices of, by counties" (per Wright's
   index; the year is in the index's report column), HathiTrust.
4. **Nebraska Bureau of Labor & Industrial Statistics** biennials 1887/88-1901/02 (HathiTrust 100111617), to check
   for county farm-price tables (Wright's index lists two Nebraska "farm products" entries).
5. **Michigan Crop Report** 1882-1921 (HathiTrust 000554201): monthly county correspondents; not checked for prices.
6. **Kansas Farmer** via CRL Digital Collections is 403 to scripts; not needed (K-REx is open).

## 8. Files (branch `claude/price-sources`)

All under `data/price_sources/` (all small, in git; listed in `data/MANIFEST.md`):

| File | What |
|---|---|
| `usda_monthly_county_entries.csv.gz` | every county-correspondent entry 1863-1889 for 10 Midwest states; `has_price`, commodities, price tokens, text, `dup_of` for duplicate copies |
| `usda_monthly_volumes.csv` | USDA volumes scanned, with entry and priced-entry counts |
| `arcia_contract_leaves.csv` | index of 3,906 Indian Affairs contract-abstract leaves (volume, leaf, page, commodity, place hits) |
| `arcia_contract_text.jsonl.gz` | IA OCR of those leaves |
| `kansas_board_volumes.csv` | Kansas Board reports 1872-1922: archive.org id or HathiTrust htids |
| `kansas_board_ia_leaves.csv` | county acres/product/value leaves in the IA Kansas volumes (for checking ICPSR 7594) |
| `krex_kansas_farmer_issues.csv` | K-REx index of 3,400 Kansas Farmer items (uuid, date) |
| `kansas_farmer_local_snippets_1870_1879.csv` | county snippets near prices, Kansas Farmer 1870-1879 (partial pass, low value) |
| `farm_paper_density_sample.txt` | the farm-paper density sample |
| `state_report_price_value_pages_partial.csv` | per-leaf survey of state reports for county price/value pages (partial: 62 of 287 volumes surveyed) |

Queue: `data/stat_tables/sources.csv` rows `arcia_contracts_{1877..1899}` (16 rows, 203 leaves) and `qm_contracts_1867`
(10 leaves); `scripts/stat_tables/build_tasks.py` on this branch adds the `contract_awards` and `qm_contracts` hints;
`data/stat_tables/tasks.csv` regenerated (213 new tasks; test passes). Kansas is **not** in the queue.

Scratch scripts (not committed): archive.org OCR survey, USDA correspondent parser, ARCIA locator, K-REx client.
