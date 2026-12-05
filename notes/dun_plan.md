# Dun credit data: plan (draft, 2026-12-05, branch `claude/dun`)

**Status:** steps 1–6 of the brief are done. Nothing has been bulk-downloaded or bulk-transcribed, and no queue tasks have been added.

## 1. Access and rights

### R. G. Dun & Co. credit ledgers (handwritten, Baker Library, Harvard Business School)

**Where they are held.** Baker Library Special Collections, Harvard Business School. This is confirmed. They are used in the de Gaspé Beaubien Reading Room: "All materials are available for use in Baker Library's de Gaspé Beaubien Reading Room." (https://library.harvard.edu/collections/rg-dun-company-credit-reports)

**Volume count: there is a discrepancy.**
- The HBS highlights page (https://www.library.hbs.edu/special-collections-and-archives/collections/highlights/rg-dun) and the Harvard Library collection page (above) both say **2,522 volumes**, "from the 1840s to the 1890s", and "most complete from the 1850s to the early 1880s".
- The figure the user quoted, **2,580 volumes, 1841 to the early 1890s**, appears on an older HBS "Dun & Bradstreet collections" page (https://pubprd.library.hbs.edu/find/collections-archives/special-collections-and-archives/collecting-areas/r.g.-dun-co.-dun-bradstreet-collections). I saw that only as a search snippet; I did not load the page.
- HBS's own guide title, also seen only in a snippet, says 1840–1895.
- The current official figure is 2,522.

**Digitized or openly viewable: not that I could find.**
- None of the HBS or Harvard pages I loaded mentions digitized or online ledger volumes. I found no online copy anywhere.
- Hagley Library holds a microfilm copy. Its finding aid (https://findingaids.hagley.org/repositories/3/resources/1852) says photocopying is not permitted and that permission to publish must come from both Hagley and Dun & Bradstreet. That is from a search snippet; I did not load the page.

**Terms of use.**
- **Use agreement.** Users must complete it first. https://www.library.hbs.edu/rg-dun-use-agreement says: "All users must complete this form before using the R.G. Dun & Co. credit report volumes or requesting research services."
- **Reproduction.** "while we do not offer reproduction services for the Dun credit report volumes, they may be photographed by users."
- **Publication.**
  - HBS says permission is required to "cite, quote, or use information obtained from" the collection, "due to donor agreements or copyright".
  - Some requests are forwarded to Dun & Bradstreet for additional review.
  - Permission is "one-time, one-edition".
  - These quotes come from search snippets of HBS pages (https://www.library.hbs.edu/special-collections-and-archives/finding-and-using/use-permissions and the publication checklist). The checklist PDF returned 404 when fetched. There is also a "Dun Publication Review Process" linked from the highlights page, which I did not read.
- **Identifying individuals.** I could **not** find the specific policy on naming individuals you recalled, in any page I could load. It may be in the use agreement form itself or in the publication review page. Ask HBS Special Collections directly before planning anything with the ledgers.

**Bulk image download: not permitted in practice.** HBS offers no reproduction service. Photography is allowed only by users in the reading room, and publication requires case-by-case permission with possible D&B review.

**Repository is public (noted 2026-12-05).** Nothing from the ledgers (no transcriptions, images or quotations) is in git or on HF, and none should be added unless HBS confirms that public redistribution is allowed. Everything committed for this workstream comes from the printed Reference Book (LoC 1900–1924 and the Internet Archive key page, 1910), which is public domain.

**Conclusion.** The ledgers are not openly available. A national ledger panel would need on-site photography at Baker plus a negotiated permission. I did not try to get around any of this. Effort goes to the Reference Books.

### Dun's Reference Book (printed ratings)

| Source | What is there | Use for us |
|---|---|---|
| **Library of Congress**, "Dun & Bradstreet Reference Book Collection" (https://www.loc.gov/collections/dun-and-bradstreet-reference-book/) | 284 items, 1859–1924, about 266,000 page images (inventory: `data/dun/loc_refbook_items.csv`) | **Main source** |
| HathiTrust (https://catalog.hathitrust.org/Record/102951527) | One full-view US volume, 1924 (Ohio State) | Not useful |
| Internet Archive | 186 items, almost all University of Toronto scans of the **Canadian** edition, 1872–1927 (`data/dun/ia_refbook_items.csv`). It also has a 1926 "Entries for Auburn, Indiana" extract (https://archive.org/details/entriesforauburn00unse) | Not US. Useful only for the **key page**, which the US microfilm lacks |
| Google Books | No full-view copy found by search | — |

**LoC coverage and format.**
- **Years.**
  - 1859, 1860 (5 parts), 1864–1890 and 1899–1924 are present.
  - **Missing: 1861–63 and 1891–98.** 1890 has only July; 1889 has only January and March.
  - None after 1924. Dun continued the book to 2006 (LoC blog, https://blogs.loc.gov/inside_adams/2022/01/digital-collections-dun-bradstreet/), but LoC digitized only through 1924.
  - The user's "LoC has digitized a large portion" is right for 1859–1924. The idea that the digitized run continues well into the 20th century holds only to 1924.
- **Frequency.** Quarterly (January, March, July, September) from 1875; 1873 and 1874 have three editions each. 1900–1924 has 93 editions; some quarters are missing, e.g. July 1907, March 1913, July 1915, January and March 1918.
- **States per volume.** From 1900 each edition is split into parts:
  - January 1910: part 1 is Alabama–Nebraska (642 images); part 2 is Nevada–Wyoming plus Canada (733 images).
  - From 1919–1920 some editions have three parts, and LoC sometimes combines parts of adjacent editions in one item (e.g. "March/July 1919; Vol. 204/205, part 2 & 1").
  - Approximate image ranges for January 1910 are in `data/dun/state_ranges_jan1910v167p{1,2}.csv`: Illinois about 172–252, Indiana 253–292, Iowa 293–328, Ohio (part 2) 206–278.
- **Format.** 1900–1924 are scanned from **microfilm** (call number Microfilm 04783). **Each image is a two-page spread.** The pre-1900 volumes were scanned from the original books, one page per image (LoC blog: https://blogs.loc.gov/inside_adams/2023/05/dun-bradstreet-digitial-collection-additions/).
- **Rights.** "The contents of the Library of Congress Dun & Bradstreet Reference Book Collection are in the public domain and are free to use and reuse." This is quoted from LoC item pages and the blog. The rights page itself returned 403 to my fetcher.
- **Image API.** Yes, IIIF Image API level 2: `https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:<item>:<0001>/<region>/<size>/0/default.jpg`.
  - There is one IIIF manifest per item, e.g. https://www.loc.gov/resource/stbdandb.jan1910v167p1/manifest.json.
  - Full resolution is about 9,500 × 7,700 px per spread. Region requests work, so we fetch only crops.
  - tile.loc.gov did not throttle about 400 requests. The www.loc.gov JSON API returned 429 after a burst.
- **Existing OCR.** LoC has per-page ALTO OCR, via the `word-coordinates-service` URL in each page's JSON. It **is not usable** for structured data:
  - It reads across the five columns, so names and ratings come apart.
  - On the sample page, the firm's surname appears in the OCR for 84% of rows. **The surname and both rating codes appear on the same OCR line for only 14%.**
  - Many legible names are missing or garbled (e.g. "Runtzel", "Gabathuler").
  - The key to ratings is not in the US microfilm. The 1868 volume prints an older numeric key (https://www.loc.gov/resource/stbdandb.00221930411/?sp=4), so **the key changed over time.** We use the January 1910 key from the Canadian edition (IA); see the risks section.

## 2. Prior work (details in `notes/dun_prior_work.md`)

- **No national firm-by-town panel from the Reference Book exists, and no OCR or machine-learning digitization of it was found.**
- Closest:
  - Hansen & Ziebarth (AEJ: Macro 2017): every Mississippi firm in the Reference Book, 1929–35. Replication package at openICPSR 114125; contents unverified.
  - Richardson, Del Angel & Gou (NBER w32928; ICPSR 34016): national Dun failure counts by industry and state, 1895–1935, from *Dun's Review*.
- Ledger studies cover single cities or states and their data are not public: New Orleans (Brennecke), Maryland (González–Marshall–Naidu), New York partnerships (Hilt–O'Banion).
- Checked and found **no** Dun use:
  - Atack–Bateman–Weiss, Ager–Boustan(–Eriksson), Hornbeck–Rotemberg, Quincy, Bodenhorn.
  - Lamoreaux appears only as an adviser.
  - Olegario, Madison, Sandage, Lipartito and Carruthers–Cohen are qualitative or institutional.

## 3. Feasibility sample

**Edition.** January 1910, Vol. 167, part 1, image 0300, printed page 16, Iowa: Cumberland–Darbyville plus Davenport A–L. The files are in `output/dun/handcheck/` (crops, raw transcription and a CSV of 695 rows).

**Page structure.**
- Two printed pages per image, five columns per page.
- Towns appear alphabetically. Each heading reads "TOWN, County Co.—map grid", then optional "(R. D. to …)", then "Population N—A Banking Town" or "Banking Town X".
- Large cities have a full-width heading, and the city's list runs across all five columns.
- Each firm line reads: margin trade symbol, name, line of trade, then capital code (AA … M) and credit code (A1, 1 … 4).
- Other marks: "(d)" for divided liability; parenthetical branch and cross-reference notes; a credit-only figure for firms hard to rate; no rating at all for some.
- Of 695 rows: 606 have a capital code, 22 are credit-only, and 67 are unrated.

**Key (January 1910).** It is a matrix of 17 capital bands against 4 credit grades: High, Good, Fair, Limited (`data/dun/key_ratings_1910.csv`). Some bands:
- AA is over $1 million; M is under $500.
- G is $5,000–10,000, and a G firm can only be credit 3, 3½ or 4.

**OCR versus vision.**
- **LoC OCR:** not usable (see above).
- **Local Tesseract 5:** free, and runs on correctly cropped full-resolution columns. It keeps lines intact. With a simple parser it got:
  - names right on 80% of the 304 checked rows;
  - capital codes 79%, credit codes 67%, both 65%.
  
  That is a useful draft or cross-check, but not good enough alone.
- **Vision transcription by Claude from 50% crops:** used here.

**Accuracy.**
- Pass A transcribed all 695 rows from 50% crops. Pass B re-read 304 rows at full resolution.
- Field-level agreement over those 304 rows:
  - town headings 17/17;
  - firm name 303/304: one letter wrong, "Branch" for "Brauch", now fixed;
  - line of trade 304/304;
  - capital code 304/304;
  - credit code 304/304.
- All 695 rows are consistent with the key.
- **Caveat:** passes A and B were made by the same reader at two resolutions, so this is not an independent check. The owner should spot-check the crops; suggested rows are in `output/dun/handcheck/README.md`.
- Hard cases:
  - ½ is sometimes printed broken ("3¾"-like).
  - Some marks are faint on the microfilm.
  - Broken type such as "Impits" for "Implts" is kept as printed.

**Session usage per page (estimate).** One printed page is:
- about 700 rows and 15 crops at 50%;
- about 9.5k image-input tokens;
- about 10k output tokens (28.6k characters of pipe-format text);
- plus tool-call overhead.

Roughly **25–40k tokens per printed page, or 50–80k per LoC image**. I could not measure this session's exact share of a subscription window. The pilot should record tokens per task.

## 4. Linking design

### Firms across editions

- **Blocking.** Compare firms only within the same state and town, using `town_id` from the gazetteer below.
- **Name normalization.**
  - Lower-case the name.
  - Strip punctuation and "(not inc.)" / "(Inc.)" / "Co." / "& Co." / "& Son(s)" / "Bros", recording each as a flag.
  - Expand first-name abbreviations: Wm → william, Chas → charles, Geo → george, Jno → john, Jos → joseph, Thos → thomas, Fred'k → frederick.
  - Keep the surname-first order. Split it into a surname token plus initials or first name.
  - Hold "(Mrs. W. H.)" as a spouse field.
- **Trade normalization.** Map the printed trade string to about 60 trade classes. Use the margin trade symbol as a second key, since the symbol table is printed in each edition (the Canadian 1910 table is in IA leaf 2).
- **Match score.** Combine Jaro–Winkler similarity on the normalized name (≥0.92), equal or compatible trade class, and rating proximity (capital band within ±2 steps).
- **Rules, in order:**
  1. Exact normalized name and the same town: match.
  2. Name JW ≥ 0.92 and the same trade class: match.
  3. Name JW ≥ 0.92 with a different trade: match, flagged `trade_change`. This happens: "G. S." becomes "G. S. & H'ware".
  4. Surname match plus initials consistent plus same trade, and the given name abbreviated in one edition: match.
  5. A partnership or "& Son" form that drops or adds a partner ("Ferguson & Meredith" to "Ferguson E. L."): no automatic match; candidate link flagged `succession`.
  6. Resolve one-to-many candidates by the highest score (Hungarian assignment within town × edition pair).
- **Edition spacing.** Link adjacent annual editions first, then bridge gaps of one or two editions for firms missing in between. A firm can drop out for one edition through "rating withdrawn" or a printing omission.
- **Validation.** Hand-label 300 candidate pairs from one Iowa county. Target at least 97% precision before panel construction.

### Towns: a shared gazetteer

- Key: (state, printed town name, county).
- Build it from the town headings across editions. Each heading also gives population, map grid, banking-town status and R.D. (rural delivery) links.
- Geocode against the GNIS populated places already used on branch `claude/maps` (`138d1e5 … GNIS gazetteer`). Match on state + county + name, fuzzy on name, using Dun's county as the tie-breaker. Then hand-resolve the remainder.
- The output `town_id` should be the same ID used by the newspaper and maps work, so firm counts join directly to newspaper towns and catchments.
- Changes over time:
  - Renames and mergers: Dun sometimes notes "(See Wall Lake)".
  - Neighbourhood listings inside cities.
  - "(near)" addresses.
- Dun's own map grid ("5 D") is a free check on the geocode.

### Entry, exit and survival

- **Entry** in edition t: a firm present in t and absent from all linked editions before t, from a start edition at least 2 editions earlier, to avoid left-censoring.
- **Exit:** a firm absent in t+1 and t+2.
- **Rating change:** a capital band or credit grade change between consecutive appearances.
- **Town level:** counts by trade class × capital band; entry and exit rates; net change. Ratings give a crude size distribution (band midpoints) and worth totals by town.
- **Failures:** to separate failures from other exits, merge in *Dun's Review* failure lists or the ICPSR 34016 aggregates as a check. Exit from the Reference Book is not failure.

### Selection: only rated or listed firms appear

- The book lists businesses known to the agency: merchants, manufacturers and traders. It omits professions and most services, and it under-lists the very smallest firms and firms that never sought credit. Unrated listings are included and we keep them.
- Coverage may change over time, as Dun's reporter network grew. Watch for this in the edition totals: 1,632,460 names in January 1910, printed on the statistics page.
- Planned checks:
  1. Compare town-level counts of grocers and general stores with the 1900, 1910 and 1920 census occupation counts (IPUMS full-count, "retail merchants" by county) to estimate coverage ratios by county and decade.
  2. Look for structural breaks in counts when Dun changes format.
  3. Report results separately for the rated subsample (capital code present) and for all listings.
  4. Treat exits of M- and L-rated firms with caution, since listing thresholds bite there.

## 5. Shard design for bulk transcription

**Instruction file.** The pinned instructions are `work/types/dun_refbook_pages.md` on this branch. The type is **held**; no tasks have been added. The file contains the exact per-crop prompt, the line format, the output schema, the self-checks, and these scripts:
- `scripts/dun/crops.py`: makes reproducible crops of 5 columns × 3 segments from IIIF. Tested on image 0300: page boxes detected correctly.
- `scripts/dun/build_rows.py`: assembles and decodes rows, removes overlap duplicates, checks against the key, and writes `check_report.txt`. Tested on the hand-check page: 695 rows, 0 errors, correct town assignment.

**Task unit.** 2 LoC images, which is 4 printed pages and about 2,800 rows: an estimated 100–160k tokens of session usage.
- This deviates from the brief's 10–20 pages. At about 700 lines per printed page, a 10–20-page task would be 7,000–14,000 lines, which is too large for one session.
- The unit is set in the task params and can be raised after the pilot.

**Volume (from `data/dun/loc_refbook_items.csv`; state shares from January 1910).**
- The four pilot states (Illinois, Indiana, Iowa, Ohio) are about 226 of 1,375 images, or 16%. Canada is about 95 images, or 7%.
- One edition per year (January where present), 1900–1924, is 25 editions and 34,683 images.

| Scope | LoC images | Printed pages | Tasks (2 images each) | Est. firm rows |
|---|---|---|---|---|
| One edition, pilot states (Jan 1910) | ~226 | ~450 | ~113 | ~0.3 M |
| Pilot states, 6 benchmark years (1900, 1905, 1910, 1915, 1920, 1924) | ~1,350 | ~2,700 | ~680 | ~1.8 M |
| Pilot states, annual 1900–1924 | ~5,700 | ~11,400 | ~2,850 | ~7–8 M |
| US (excl. Canada), annual 1900–1924 | ~32,300 | ~64,600 | ~16,100 | ~40 M |
| US, every quarterly edition 1900–1924 | ~124,300 | ~248,700 | ~62,000 | — |

- Image counts include maps, title pages and bank lists, which are perhaps 5–10% of images. crops.py skips most of them.
- Some editions have parts missing at LoC: January 1913 is short, and 1918 has no January edition.

**Cost in session usage (estimate).**
- About 30k tokens per printed page.
- The 6-benchmark-year pilot-state tranche (~2,700 pages) is roughly 80M tokens.
- Annual pilot states (~11,400 pages) are roughly 350M tokens.
- Annual national coverage is about 2 billion tokens. That is not realistic from donated sessions alone.

**Recommendations.**
1. Pilot: January 1910, Iowa (about 36 images, or 18 tasks), done by 2–3 collaborators with 10% overlap, to measure agreement and real usage.
2. Then the 6 benchmark years for the four pilot states.
3. Test a **Tesseract-first pipeline**, sketched in `scripts/dun/05_tesseract_eval.py`: a free local OCR draft, with the model correcting only rows flagged by key checks or low confidence. That could cut output tokens a lot, but how much has to be measured.

## 6. Risks

- **Rating key drift.** The key differs between 1868 (numeric A1+ to 4) and 1910 (AA to M). The 1910 key comes from the Canadian edition; it is likely identical to the US one but not verified.
  - Each year's key must be confirmed before that year's tasks open. Use the Canadian IA copies, whose key leaf is present for most years 1872–1927.
  - Band cut-offs may also change between 1900 and 1924. The "credit-only" line and the (d) convention should be checked too.
- **Microfilm quality.** Some spreads are faint or skewed. "BEST COPY AVAILABLE" targets appear in the film. Missing parts and quarters at LoC leave gaps.
- **Selection.** Only listed businesses appear; see section 4. Exits are not failures.
- **Transcription consistency across collaborators.** The format is fixed and `build_rows.py` enforces the key. Overlapping 10% of tasks and checking agreement is still needed.
- **Name linking.** Partnership changes, abbreviations and spouse-name forms will produce false exits and entries. Hand-validation is planned.
- **Scale.** National annual coverage is beyond donated session usage at current per-page cost. Scope to the pilot states and benchmark years unless the Tesseract hybrid proves much cheaper.
- **Ledgers.** Using them requires HBS permission and possibly D&B review, with publication limits. Do not plan on them without contacting HBS.

## Datasets created (all in git on branch `claude/dun`; see `data/MANIFEST.md`)

- `data/dun/loc_refbook_items.csv`: LoC collection inventory (284 items).
- `data/dun/ia_refbook_items.csv`: Internet Archive inventory (186 items).
- `data/dun/key_ratings_1910.csv`: the January 1910 key.
- `data/dun/state_ranges_jan1910v167p{1,2}.csv`: sampled running heads giving state image ranges.
- `data/dun/loc_ocr_jan1910v167p1_0300.json`: LoC OCR of the sample image.
- `output/dun/handcheck/`: crops, raw transcription and `jan1910_iowa_p16_rows.csv`.

## Update 2026-12-05 (later): task type opened

- **Queue.** `dun_refbook_pages` is **open**. Tasks are appended to `queue-state:tasks/tasks.csv` by `scripts/dun/08_publish_tasks.py`, which never rewrites or removes existing rows.
  - Task ids are stable: `D<loc_id>_<first image>`.
  - Each task's params carry a `setup` command that copies the Dun scripts and instructions from `claude/dun`, so collaborators can keep cloning `main`.
- **Coverage.** One edition per year, 1900–1924: January where it exists, March 1900, July 1918. US pages only; Canadian pages are skipped.
  - State ranges come from a running-head scan of every 3rd image (`scripts/dun/06_edition_state_map.py`, output in `data/dun/state_map/`), smoothed so states run alphabetically.
  - Combined LoC items (e.g. "September/January 1921/1922") are split at the restart of the alphabet.
- **Priorities.**
  1. Pilot: January 1910, Iowa (18 tasks).
  2. Illinois, Indiana, Iowa and Ohio in benchmark years 1900, 1905, 1910, 1915, 1920 and 1924.
  3. The four pilot states, other years.
  4. Other states, benchmark years.
  5. Other states, other years.
- **Replicates.** About 1 task in 30, and 1 in 10 in the pilot, has an `R` duplicate, to measure agreement between transcribers.
- **Rating keys.** `data/dun/keys_ratings.csv` holds the January keys for 1900 (used for 1900–1904), 1905 (1905–1909) and 1910 (1910–1924).
  - The 1900 key differs from 1910: A+ is $750k–1M rather than over $750k; L is under $1,000; credit-only 1½ is High.
  - The 1924 key is partly hidden by a bookplate; its visible Limited column matches 1910.
  - All keys come from the Canadian edition on Internet Archive. The LoC microfilm of the US edition omits the key page.
- **First real task, end to end.** `Djan1910v167p1_0309R` was claimed from a fresh clone of `main`, transcribed, validated and submitted. Its results are on `queue-state`.
  - Output: 3,035 rows, 145 towns, 0 hard errors.
  - Spot check: 7 of 7 visible rows matched.
  - The key check caught one misread ("M 3" was really a credit-only "3").
  - The test found and fixed two bugs: crop detection on right-hand pages with a binding shadow, and duplicate rows at crop joins.
  - Measured cost: 60 crops, about 3,000 rows. Roughly half a million tokens of session context for one task, which is more than the earlier estimate.
- **Known blocker.** `scripts/queue.py check` on `main` probes the bare `https://tile.loc.gov/`, which returns 403. So every collaborator sees "SETUP INCOMPLETE", although IIIF works. This was reported to the parent session; it needs a fix on `main`, which this branch may not push.

## Update: subagent workflow (cost control)

- **Workflow.** The task instructions now tell the main session to coordinate only. One subagent per column (3 crops) reads `scripts/dun/dun_prompt.md` and the images, writes the files, and returns one line. Images are therefore never re-sent in a long conversation.
- **Test.** Two workers transcribed the calibration crops (Jan 1910 Iowa p.16, left page, columns 1–2) and passed the gold scorer.
  - Recall 1.00, firm name 0.993, trade 0.996, capital 0.996, credit 1.00; 0 hard errors.
- **Measured cost.** About 78k and 88k subagent tokens per column (3 crops, about 150 lines), so roughly 1.7M per 2-image task. The main session grows by about 20 short lines per task.
- **Comparison.** The first task, done entirely in one conversation, had about 0.5M of context re-sent on every turn.
- **Unknown.** How the subagent tokens map to plan usage is still unmeasured; the instructions ask collaborators to record their usage meter before and after each task.
