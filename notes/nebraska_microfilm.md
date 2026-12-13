# Nebraska 1854-1922: undigitized papers by surviving format (microfilm / paper only / none)

Branch `claude/ne-microfilm`, 2026-12-13. Question (owner): of the Nebraska papers alive 1854-1922 that are not
digitized, how many are on microfilm (cheap to scan), how many survive only on paper (expensive), and how many are not
known to survive? Data: `data/nebraska/holdings_by_format.csv` (summary), `titles_holdings_1854_1922.csv` (one row
per title), `nshs_microfilm_reels.csv.gz` (History Nebraska's reel inventory, parsed).

## Answer

Not digitized: **1,872 titles, 17,537 title-years** (LoC directory, 1854-1922).

| format | titles | title-years (directory life) | title-years actually on film |
|---|---|---|---|
| microfilm, History Nebraska (NSHS) | **1,758 (94%)** | 16,575 | **11,281** (10,718 with half a year or more of issues) |
| microfilm, other library only | 11 (0.6%) | 46 | not known |
| original paper only | 39 (2%) | 250 | n/a |
| no known holdings | 64 (3%) | 666 | n/a |

Title-years, all 17,537:

| | title-years | share |
|---|---|---|
| on NSHS film (reel dates confirm it) | 11,281 | 64% |
| NSHS holds film, but no dates are recorded (238 titles) | 1,058 | 6% |
| years inside NSHS-filmed titles that no reel covers | 4,236 | 24% |
| other library's film | 46 | 0.3% |
| original paper only | 250 | 1.4% |
| no known holdings | 666 | 3.8% |

The 4,236 uncovered years are an upper bound on what is lost. Directory start and end dates are loose (uncertain
dates take the decade midpoint, and an end date is often just the last issue someone holds), so some of these years
are not real gaps.

**So nearly everything that survives is on History Nebraska's film. Paper-only survival is rare (39 titles, about
250 title-years).** The open question is not the format but gaps: about a quarter of the title-years in filmed titles
have no reel.

## Reels, issues, cost (estimates)

For the 1,758 undigitized titles on NSHS film:
- **Reels: ~3,800** (3,815). Counted from the NSHS inventory: every reel of a linked call number, pro-rated by the
  share of its date span that falls in the title's 1854-1922 years. The pro-rating is done per call number, so a
  title-change lineage that shares one call is not double counted. There may be **~500 more**: 514 pre-1923 reels
  belong to 181 NSHS call numbers that match no directory title, and the 238 titles with no dates have no reels counted.
- **Issues: ~570,000** (estimate). Film-years times issues a year (weekly 52, semi/tri-weekly 104, daily 310), times
  within-year completeness: the USNP 866 issue-level share where we have it, else 0.85. With full runs it would be
  790,000.
- **Pages/frames: ~4.6M** (estimate, at 8 pages an issue; 6.3M with full runs). That works out to ~1,200 frames a
  reel, which is plausible for 35 mm newspaper film.
- **Scan cost** (vendor rates assumed, not quoted):
  - $15-40 a reel x 3,800 reels = **$57k-$153k**. With the ~500 possible extra reels (~4,300): $65k-$173k.
  - $0.02-0.05 a frame x 4.6M frames = **$92k-$229k**.

  These are scan costs only. They exclude film duplication or access fees: NSHS lends reels by ILL at about $10 a
  reel and sells copies. They also exclude NSHS's permission to digitize its film, which we have not asked for. OCR
  and page segmentation are extra.
- Earlier figure for comparison: `output/print_run_gaps/table4` gives Nebraska "microfilm only" as 1,642 title-years
  and 0.68M pages. That used a thinner universe; the 11,281 film-years here are about 7x that.

## How much of the film is fragmentary

Of the 1,520 undigitized NSHS-film titles whose film dates we know:
- **843 (55%)** have film for every year of the title's 1854-1922 life, each year with at least half a year of issues.
- **272 (18%)** have such film for 50-99% of their years.
- **405 (27%) are fragmentary**: less than half of their years have half a year of issues on film. 148 of them exist
  on film only as single stray issues on NSHS's miscellaneous reels, and 184 are one-year titles. These 405 titles
  hold only **1,411 of the 11,281 film-years (12.5%)**.
- Where USNP issue-level holdings (MARC 866) exist (1,347 titles, 7,155 film-years), **71% of film-years have half a
  year of issues or more**. Gaps inside a year are common, and partial first and last years count as short here.

In short, about a quarter of the filmed titles are fragments, but they are mostly short-lived papers. About 88% of
the film-years belong to substantial runs.

## Sources and method

- **Universe**: `titles_universe.csv` on `origin/claude/analysis-panel` (LoC US Newspaper Directory, OCLC/WorldCat
  bulk MARC of Dec 2024). Nebraska records alive 1854-1922, print plus microfilm-reproduction records (online records
  dropped), deduplicated on (town, normalized title). Result: **2,494 titles, 26,661 title-years**, against
  2,571 / 27,682 in the earlier count; the normalization is slightly different.
- **Digitized** = any record of the title in Chronicling America (`in_ca`), or a NebraskAccess entry
  (`output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv`) in the same town with a similar title
  (similarity >= 0.8) and overlapping years. That gives **622 digitized**, against ~716 before. 165 of the 622 count
  only through thin stray-issue NebraskAccess entries, and partly digitized titles count as digitized. So the
  undigitized count here (1,872) leans low.
- **Holdings**: USNP holdings MARCXML on S3 (`chronam-bib.s3.amazonaws.com/holdings/2025-09-02/...`, 10 files,
  streamed and discarded). For each holding we kept the institution (852 $a), the 007 (`h` = microfilm), the call
  number (852 $i) and the 866 issue ranges. **NHT is History Nebraska**: its 852 $i call numbers are the NSHS call
  numbers in the reel inventory (e.g. `B22b` Bancroft Blade). Of the NE records' 6,739 holdings, 5,975 are NHT (5,722
  film). Other film holders (MXM, CRL, NYPL and three others) together hold 11 undigitized titles that NSHS does not.
- **History Nebraska reel inventory**: "Nebraska Newspapers on Microfilm" PDFs, A-Y (2017 lists, posted 2022-10-31),
  `history.nebraska.gov/wp-content/uploads/2022/10/NEBRASKA-NEWSPAPERS-ON-MICROFILM-<L>-2017-<L>.pdf`. They were found
  through the site's public WordPress media API, because the inventory HTML page sits behind a Cloudflare challenge;
  that challenge was not bypassed. The PDFs were served directly. Parsed with `pdftotext -layout`: 22,385 reel rows,
  1,918 town x call-number units, 8,226 reels starting 1854-1922. ~170 rows were lost to wrapped lines. NSHS says it
  holds 3,500+ titles; the inventory lists one current title per call number, and title changes share a call.
- **Linking** directory titles to NSHS reels: by NHT call number (1,326 undigitized titles), else by same town plus
  title similarity >= 0.8 plus overlapping years (175). 257 undigitized titles count as NSHS film from the NHT
  holding alone, with no reel matched.
- Format categories are exclusive, in this order: NSHS film (reel or NHT film holding), other film, original paper
  only, none. An NHT holding without a microfilm 007 counts as "original".
- Caveats:
  - "No known holdings" means no USNP holding and no NSHS reel matched. Some will be matching failures (directory
    place differs from NSHS town, e.g. Waverly watchman under Havelock), so 64 titles is an upper bound.
  - USNP holdings reflect the 1980s-2000s project. Local libraries and county societies may hold paper that is not
    reported.
  - The code (`build.py`, `summary.py`, `parse_nshs.py`) ran in a scratch directory and is not committed (this is a
    data/notes-only push). The steps above are enough to rebuild it.
