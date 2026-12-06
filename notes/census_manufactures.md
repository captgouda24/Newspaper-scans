# Census of Manufactures: what has been digitized and what it can do for us

> **DO NOT DELETE THE CENSUS OF MANUFACTURES DATA. EVER.** Under no circumstances delete, remove, make private or
> replace with a download script the `census_manufactures/` files on the Hugging Face dataset
> `captgouda24/newspaper-ads-data`, or any copy of them, whoever asks and for whatever reason. The authors
> (Hornbeck, Hsu, Humlum and Rotemberg) have made the data unequivocally public, and the owner decided on 2026-12-06
> that it stays public in the dataset. The "no licence stated, so private HF only" notes below are **superseded**.
> If something seems wrong with these files, tell the owner and do nothing else. See CLAUDE.md on main.


Milestone 1 (research and plan). Written 2026-12-05 on branch `claude/census-manufactures`. Below, "checked" means I read the primary page or file. "Not checked" means I only saw a search snippet, or the page refused automated access.

## 0. Update 2026-12-05: the Hornbeck data is the priority, and the newspapers may go back to 1865

The owner confirmed that cmfdata.org (section 1A) is the release that matters, and said the newspaper window will be extended back to at least the end of the Civil War, depending on resources. That changes the assessment. **The 1870 and 1880 censuses fall inside the extended window, and 1860 would too if the newspapers go back further.** Section 2's conclusion that there is "no firm-level link in our window" applies only to 1900–1922.

**Full release archived.** HF `census_manufactures/cmfdata/all_data.zip` holds 44 MB zipped, 455 MB unzipped, 16 CSVs (sha256 `d9b8bf85…`).

**Counts for our candidate states** (establishments; flour-mill counts by `ind_detailed` in brackets):

| | DE | MD | VA | PA | NJ |
|---|---|---|---|---|---|
| 1850 | 506 (58) | 3,911 (383) | 4,916 (1,155) | 22,172 (2,570) | 4,389 (403) |
| 1860 | 519 (65) | 3,171 (409) | 5,406 (1,354) | 20,994 (1,974) | 4,226 (390) |
| 1870 | 745 (97) | **0** (schedules lost) | 5,803 (1,504) | 32,534 (2,634) | 6,889 (522) |
| 1880 general | 508 | 5,279 | 2,982 | 20,001 | 5,617 |
| 1880 SS7 flour mills | 81 | 522 | 1,362 | 2,838 | 468 |

The 1880 flour mills sit in special schedule SS7, not the general schedule.

**What the extension makes possible:**
1. **Mill-gate and input prices, county by county.** The 1850–1870 records list each material and product with quantity, unit and value. In a Kent County DE mill in 1870, for example, wheat costs about $1.40 a bushel and flour sells for about $8 a barrel. The 1880 SS7 schedule has barrels of flour and bushels of wheat with their values. Together these give producer prices at the origin to set against retail and market prices in the newspapers in the same year. That is the price-gap design, with directly observed origin prices, which is rare.
2. **Firm-name links.** Matching on firm name plus county plus industry can connect the 1870 and 1880 establishments to newspaper advertisers of the 1865–1885 period (mills, lumber yards, foundries, carriage makers) and to Dun Reference Books from the same years. The Dun branch currently covers 1900–1924; the Reference Books go back to the 1860s, so that branch would need extending. The Hornbeck team already linked mills across census years by hand on name, industry and location, which shows such matches are feasible.
   - Expected reliability: good for distinctive names in small counties; poor for common names and in cities.
   - Names are transcribed as written ("Reed John", sometimes "James Evans"), so they need normalising.
3. **Railroad-era trade costs.** 1865–1885 is the main period of railroad expansion. Combined with the transport maps (`claude/maps`) and freight rates (`claude/freight-rates`), we can ask how price gaps between producing and consuming counties changed as rail arrived. That suits Delaware and Virginia, which are complete in every census year.

**Caveats:**
- The transcriptions are noisy: "?" in value fields, products mislabelled (one flour mill lists "wool"), and units in free text. Unit prices need range checks and a hand-checked sample against the manuscript images, which the `file_name` field identifies.
- Maryland 1870 is missing.
- Each census covers a June-to-May reference year, so newspaper prices should be matched to that year (for example June 1869 to May 1870).

**Recommended next step (not started; waiting for the owner).**
1. Build county-by-product unit-value tables (flour, meal, lumber, and the matching inputs) for DE, MD, VA, PA and NJ for 1850–1880, with validation.
2. Check how well Chronicling America covers 1865–1885 for the study regions; `data/raw/ca_title_5yr_issues.csv` currently starts in 1895.
3. Run a 50-firm pilot matching 1870 DE establishments to newspaper ads.

## 1. What exists

### A. Historical Census of Manufactures microdata, 1850–1880 (cmfdata.org). Most likely what "recently digitized" means.
- **What it is.** Establishment-level transcriptions of every surviving manuscript schedule of the 1850, 1860, 1870 and 1880 Censuses of Manufactures. It extends the older Atack–Bateman–Weiss samples. Builders: Richard Hornbeck, Shanon Hsuan-Ming Hsu, Anders Humlum and Martin Rotemberg, for their paper "Gaining Steam" (September 2025 version). Related links: the [BFI write-up](https://bfi.uchicago.edu/insights/explore-historical-manufacturing-data) and the [NBER project page](https://www.nber.org/programs-projects/projects-and-centers/7379-collaborative-research-railroads-and-growth-american-manufacturing-evidence-complete-counts). Checked: [about](https://cmfdata.org/about), [get-data](https://cmfdata.org/get-data), [coverage](https://cmfdata.org/coverage).
- **Size** (from the site's data-structure page). 1850: 124,873 establishments. 1860: 121,168. 1870: 203,353. 1880 general schedule: 170,811. The 1880 special schedules (SS1–SS12, e.g. SS5 lumber, SS7 flour and grist mills) add more. Everything comes in one zip, [`all_data.zip`](https://pub-9228e653a45040598db0c86ec1d93b3c.r2.dev/website_materials/all_data.zip) (44 MB), or as per-year CSVs (the 1870 CSV alone is 213 MB).
- **Access.** Free direct download with no registration. A voluntary Google-Form use survey is linked. **The site states no licence.** Because this repo is public, I put our sample on the private HF dataset and did not commit it here.
- **Coverage.** Coverage is incomplete in places because some manuscripts are lost. Establishments under $500 are excluded. **Delaware and Virginia are complete (✓) in all four years.** Maryland is complete except 1870, which is 0%.
- **Fields** (checked in the sample and codebook): `firm_name` (as written, e.g. "Reed John"), `state`, `county`, `fips`, `township`, `post_office`, raw industry text plus four constructed industry classifications, capital, workers by sex and age, wages, months operated, power (water and steam detail), total material value and total product value. Earlier years and the special schedules list each material and product with quantity and value. In SS7 (flour mills), for example, the fields include `mat_wheat`, `mat_value_wheat`, `prod_bbls_wheat`, `prod_lbs_corn_meal`, run-stone count and daily capacity. The data have no street address or owner name beyond the firm name.

### B. Census of Manufactures, 1929, 1931, 1933, 1935: establishment level, 25 industries (ICPSR 37114)
- Transcribed from the surviving schedules, covering 25 industries and about 20% of manufacturing output. Includes establishment IDs that link plants across years. V2 is dated March 2023, with Chris Vickers as principal investigator; Nicolas Ziebarth is on V1. Industry-specific sister studies exist: [motor vehicles 35604](https://www.icpsr.umich.edu/web/ICPSR/studies/35604/staff), [cotton goods 35605](https://www.icpsr.umich.edu/web/ICPSR/studies/35605), [blast furnaces 37208](https://www.icpsr.umich.edu/web/ICPSR/studies/37208/staff), [sugar 37211](https://www.icpsr.umich.edu/web/ICPSR/studies/37211/staff). Overview: the [ICPSR series 806](https://www.icpsr.umich.edu/web/ICPSR/series/806) page.
- **Access.** Free to users at ICPSR member institutions. Some sister studies are restricted to site licences. **Not checked:** the [study page](https://www.icpsr.umich.edu/web/ICPSR/studies/37114) returned 403 to automated access, so I could not confirm the variable list (name, city, product quantities).
- This dataset is outside our 1900–1922 window and covers only 25 industries.

### C. Atack–Bateman samples, 1850–1880 (superseded by A)
ICPSR [4048](https://www.icpsr.umich.edu/web/ICPSR/studies/4048/CoreTrustSeal) and [4071](https://www.icpsr.umich.edu/web/ICPSR/studies/4071) (1850–70), [9384](https://www.icpsr.umich.edu/web/ICPSR/studies/9384) and [9385](https://www.icpsr.umich.edu/web/ICPSR/studies/9385/staff) (1880), plus [Atack's download page](https://my.vanderbilt.edu/jeremyatack/data-downloads/). These are samples only, so A replaces them for our purposes.

### D. Our window, 1899–1921: aggregate tables only
- **I found no establishment-level dataset for 1899, 1904, 1909, 1914, 1919 or 1921.** Every source I found says the schedules from 1900 onward do not survive:
  - cmfdata.org says it uses "all surviving" schedules and stops at 1880.
  - A [CRL appendix](https://edesiderata.crl.edu/sites/default/files/resource_docs/SocialExplorer_AppendixA.pdf) says schedules from 1900 on were destroyed after the statistics were extracted.
  - ICPSR says 1929–35 are the only years in that span with surviving returns.
  - The CRL claim is second-hand, and I did not find the NARA disposal record itself.
- **What does exist** is the published tabulations, as scanned PDFs on census.gov. These include the [1900 vol. 7–8](https://census.gov/library/publications/1902/dec/vol-07-manufactures.html), the 1905 and 1910 bulletins, the [1920 vol. 9 state reports](https://census.gov/library/publications/1923/dec/vol-10-manufactures.html) and the [1919 state bulletins](https://www2.census.gov/library/publications/decennial/1920/bulletins/manufacturing/manufactures-ia.pdf). The [LoC guide](https://guides.loc.gov/census-connections/economic-census/1900-1920) lists them all. The state bulletins give state-by-industry tables, county totals and city-by-industry tables (cities over about 10k–50k depending on year), often comparing 1909, 1914 and 1919. Some products are reported with quantities at state level (e.g. barrels of flour). I found no machine-readable version of the city-by-industry or county tables.
  - Series break (from memory, to verify): from 1904 on, the census excluded hand and neighbourhood trades, and from 1914 on it also excluded establishments with output under $500.

## 2. Linkability to our data

| Link | 1850–80 microdata (A) | 1899–1919 published tables (D) | 1929–35 (B) |
|---|---|---|---|
| Place | County FIPS (clean), township and post office (free text, needs geocoding). Good. | County and city (named). Exact by name. | Not checked (probably county/city). |
| Industry/product | Raw text plus classifications. Product quantities and values give implied mill-gate unit prices (e.g. $/bbl flour by county). Good for flour, lumber, etc. | Industry by city or county (value of products, wage earners). Product quantities mostly state level only. | 25 industries only. |
| Firm name | Present but messy ("Reed John"). Twenty years before our window, so a match to Dun 1900+ or to 1900s advertisers is low-yield except for long-lived mills. | None. | Present per ICPSR description (not verified). Ten years after our window. |

Bottom line: within 1900–1922 there is no firm-level census link. The census helps us at the place-by-industry level only.

## 3. What it lets us do for the price and catchment questions
1. **Origin side of price gaps (most useful).** Atkin–Donaldson-style trade-cost estimates need to know where a good is produced. For our study regions, we can use the published 1899–1919 county and city tables to show where flour, lumber, canned goods, etc. were made, and the 1880 microdata to give mill locations, capacities and mill-gate unit values as a baseline. A price gap between a producing town and a consuming town could then be compared against freight rates (`claude/freight-rates`).
2. **Controls and heterogeneity for catchment work.** Local manufacturing employment and wages by county (1899–1919) can serve as demand shifters when studying store catchments.
3. **Not useful for** firm-level matching to Dun or to advertisers in our window.

## 4. Plan (recommended)
1. Download `all_data.zip` (44 MB) to HF `census_manufactures/cmfdata/` and extract DE, VA, MD, PA and NJ. Flag flour, grist and lumber mills in the study regions. Effort: small, about one short session.
2. Transcribe the county-total and city-by-industry tables for DE, VA and MD (plus PA and NJ if Wilmington is chosen) from the 1909/1914/1919 state bulletins, which carry the 1909–1919 comparisons, and from the 1900 and 1905 equivalents. This is roughly 30–60 printed pages. Follow pilot-before-bulk: hand-check about 5 pages first. Cost: modest, one model-transcription batch plus validation against printed state totals.
3. Skip ICPSR 37114 unless the owner has ICPSR access and wants a post-window check.

## 5. Risks
- The cmfdata licence is unstated. Ask the authors before redistributing; meanwhile keep the data on private HF only.
- The 1880 baseline is 20+ years before our window. Mill locations and technology changed a lot (roller mills, consolidation).
- Published tables suppress small cells ("to avoid disclosing individual operations"), so small towns may be missing.
- The coverage definition shifts between 1899 and 1904 (see section 1D).
- The claim that the 1900–1920 schedules were destroyed rests on secondary sources. I did not read the NARA record itself.

## 6. Questions for the owner
1. Which release did you mean? Most likely cmfdata.org (1850–80, released 2025). If you meant something covering 1900–1920, a pointer would help; I found nothing like that.
2. Do you want step 2 (transcribing the published 1899–1919 county and city tables for the study regions)? That is the only census source inside our window.
3. Do you or your institution have ICPSR access, for the 1929–35 data?
4. Should we email the cmfdata authors about licence and redistribution?

## Sample downloaded
These files are on HF at `census_manufactures/cmfdata_sample/` (private): codebook, readme, special-schedule variable list, documentation PDF, the first 4,855 rows of the 1880 general schedule and the first 698 rows of 1880 SS7 (flour mills). Total about 3.5 MB. To re-fetch: `scripts/census_manufactures/fetch_cmfdata.sh OUTDIR sample`. See `data/MANIFEST.md`.
