# Newspaper-scans: how the price pipeline works

Snapshot of the shared pipeline doc, 8 Dec 2026.

## Overview

The pipeline turns digitized small-town newspapers into a panel of local market prices: what grain, livestock and produce sold for in each town, 1870–1922. The source is the Library of Congress's Chronicling America collection. Kansas, Nebraska, Iowa, Ohio and Michigan come first. As of today about 42,000 issues have been checked, 11,300 of them carry a local market report, and readers have transcribed about 321,000 local prices from 201 papers.

The flow has five stages:

1. **Sample.** Pick which issues to read: one issue per paper per month, ordered by a paper-by-decade screen.
2. **Prepare.** Download each batch's OCR text in bulk, find the market section on the page, and stage images of those pages.
3. **Read.** Volunteers' Claude and Codex sessions claim issues from a shared queue, look at the page images and transcribe every local price into a fixed format.
4. **Check.** Calibration tasks, repeat reads and audits measure and correct reader error.
5. **Assemble.** Prices are normalized (units, commodities, grades), stored publicly, and linked to Chicago and New York benchmarks, freight costs, market access and railroad arrival dates.

The same machinery reads other sources too: Dun mercantile reference books (local dealers and their credit ratings), and a 500-ad pilot of retail advertisements. This document covers the local-price pipeline.

## Sources and sampling

The target is one issue per paper per month, 1870–1922: about 300,000 issues from 2,872 papers in Chronicling America. A paper-by-decade screen decides the order in which they are read.

- **Monthly issue.** Each month's first issue is read. A backup issue from the same month is read only if the first one has no local market report.
- **Paper-decade screen.** Before the rest of a decade is read, a sample of that paper's issues is read: a few runs of consecutive issues, spread across seasons, years and weekdays. That is 24,513 sample issues across 5,720 paper-decades. A decade whose sample shows local markets opens for full reading.
- **Page screen.** Within an issue, OCR keywords and a small Haiku model check pages for a market section, the usual market pages first, then every other page, before an issue is called empty. Foreign-language papers skip the keywords and get Haiku on every page.

**Being changed now.** Until this week, a decade whose sample showed no local markets was closed and skipped. A re-check of 240 closed decades found that 67 of them (28%) did print local markets. A tested change, about to go live, never skips a decade, only moves it to the back of the queue. It also lets issues whose OCR clearly shows a local market section be read without waiting for their decade's sample. About 11% of sample issues are read so far, and that is what holds back most of the queue.

## Preparation

Preparation finds each issue's market section from OCR text before anyone looks at an image, so readers see only the relevant part of a page. It works batch by batch, a batch being one Library of Congress digitization delivery of several papers.

1. **Bulk OCR.** Download the batch's OCR text in one archive, the Library of Congress's own bulk path.
2. **Pre-locate.** Score each page's text blocks for market-report vocabulary (commodity names next to prices, headings such as "markets") and record the likely local-market regions with their page coordinates.
3. **Distant-market filter.** Drop blocks that are national wire reports (Chicago, New York, Kansas City, Omaha, Liverpool). Known weakness: when a paper prints national quotes and local prices in one column, the local part can be dropped too. A fix that keeps blocks with local cues ("local market", "furnished by", "prices paid") and crops at sub-headings is being tested.
4. **Image staging.** Fetch the market pages' images through the image service and store them, so readers need no lookups of their own.
5. **Store.** Region files and images go to a public Hugging Face dataset; a small index goes to git.

It runs on GitHub Actions: 16 jobs in parallel for pre-location, one job for images. Jobs claim batches on a shared branch so none is done twice. Request rates stay within the Library of Congress's published limits (about 15 lookups and 120 image requests a minute), and every job stops if the Library refuses requests. About 45 batches an hour are prepared; the backlog of about 1,600 batches with open work takes about two days.

## Reading

Reading is done by volunteers running Claude or Codex on their own subscriptions, coordinated through a shared work queue on a git branch. The run currently finishes about 2,100 issues an hour, about 39,000 a day; most issues turn out to have no local report and close quickly.

- **Queue.** Every issue is a task file. A volunteer's machine claims a batch of tasks by pushing a claim commit; an unfinished claim reopens for others after 48 hours. Claims are taken from the front of the queue, so volunteers often collide and retry; a change that picks at random from a wider window is tested and waiting.
- **Feeder.** On each machine, one feeder process claims issues, pre-locates any not prepared in bulk, fetches zoomed crops of the market regions, and closes issues with no market section itself, at no model cost.
- **Reader lanes.** The feeder hands issues to many headless model sessions at once (lanes), typically 20–40. A lane reads all of an issue's crops in one turn and writes one row per local price as printed: commodity, grade or variety, price and unit. It then submits and takes the next issue, about three turns an issue.
- **Cost.** About $0.08 an issue at API prices for Claude lanes. On a Codex plan, about 0.008% of the weekly allowance per issue read.
- **Limits.** Lanes watch the plan's usage meter, pause at the 5-hour limit and stop near the weekly limit. A machine whose code differs from the main branch refuses work, so every reader runs the same instructions.

## Quality control

Reader accuracy is checked in three ways, but transcription accuracy on prices is not yet measured against a hand-coded gold standard.

- **Calibration.** A new volunteer's setup first reads a few known issues; their output is compared before they get live work.
- **Second readings.** Issues where a local report was found are offered for a second, independent reading, and about 1 in 50 issues is re-read as an audit.
- **Known error rates.** A sampling check found readers missed a local report in roughly a quarter of issues they called empty. A test of using a model to compare two readings instead of re-reading caught only 52 of 58 deliberately swapped prices, so second readings stay.

At the data stage, prices are dropped as transcription errors when a town price is below 0.2 or above 2 times the Chicago price for the same commodity and month.

## Outputs and storage

Everything is public: code in the GitHub repository captgouda24/Newspaper-scans, and large files in the Hugging Face dataset captgouda24/newspaper-ads-data. Each dataset's source, date, size and checksum are recorded in a manifest.

| Output | What it holds |
| --- | --- |
| Issue readings | One file per issue: every local price as printed, plus the reader's notes |
| Town price panel | Town × commodity × month, units and commodity names normalized |
| Benchmarks | Chicago monthly prices by commodity; New York for butter and eggs |
| Freight and market access | County freight cost to Chicago and county market access by decade, 1870–1920, from Donaldson and Hornbeck's cost matrices and Haines county populations |
| Rail arrival | Year the railroad reached each of 188,561 places, from Atack's maps, Donaldson–Hornbeck 1920 additions and exact dates where known |
| Regulation | State × year laws on railroad rates and grain elevators, 10 states, 1865–1925 |
| Terminal grades | Chicago grain inspections by grade, 1878–1922 |

First results from the panel: town grain prices follow Chicago closely, about half of a change within the month and nearly all within three months. Local goods (butter, eggs, potatoes) follow less, at 80–86%.

## Open questions for comment

These are the weak points we would most like an expert's view on.

1. **Sampling.** Is one issue per paper per month the right design for price series, or would weekly reads in fewer papers serve research better? How should the screen trade coverage against wasted reads?
2. **Missed reports.** Readers call some issues empty that do have a local report. Is a second reading of a random share of "empty" issues enough, or is a gold-standard hand-coded sample needed?
3. **Accuracy of prices.** What check would convince a referee that transcribed prices are right: a hand-coded sample, agreement between two readers, or comparison with published price series?
4. **Benchmarks.** Chicago quotes are for contract grades at wholesale; town quotes are street prices of mixed grades. How should grade and quality differences be handled when comparing them?
5. **Mixed columns.** Papers often print national and local quotes in one column. Is there a better way to separate them than cue words and sub-heading crops?
6. **What to record.** Beyond commodity, grade, price and unit, which fields would a user of these data want: the dealer quoting, buy versus sell, the date the quotes were corrected?

## Files for a reviewer or their Claude

The repository and the dataset are both public, so a reviewer's Claude can clone or open these files without any login.

| What | Where |
| --- | --- |
| Repository | [github.com/captgouda24/Newspaper-scans](https://github.com/captgouda24/Newspaper-scans) |
| Data (large files) | [huggingface.co/datasets/captgouda24/newspaper-ads-data](https://huggingface.co/datasets/captgouda24/newspaper-ads-data) |
| Dataset list | [data/MANIFEST.md](https://github.com/captgouda24/Newspaper-scans/blob/main/data/MANIFEST.md) |
| Reader instructions | [work/types/market\_local.md](https://github.com/captgouda24/Newspaper-scans/blob/main/work/types/market_local.md) |
| Queue and screen | [scripts/queue.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/queue.py) |
| Feeder | [scripts/markets/feeder.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/markets/feeder.py) |
| Reader lanes | [scripts/lanes.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/lanes.py) |
| Pre-location | [scripts/markets/bulk\_prelocate.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/markets/bulk_prelocate.py), [scripts/markets/prefetch\_zooms.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/markets/prefetch_zooms.py) |
| Preparation on GitHub Actions | [scripts/markets/loc\_prep.py](https://github.com/captgouda24/Newspaper-scans/blob/main/scripts/markets/loc_prep.py), [notes/loc\_prep\_actions.md](https://github.com/captgouda24/Newspaper-scans/blob/main/notes/loc_prep_actions.md) |
| Volunteer guide | [COLLABORATE.md](https://github.com/captgouda24/Newspaper-scans/blob/main/COLLABORATE.md) |
| Live queue status | [status.json on the queue-state branch](https://github.com/captgouda24/Newspaper-scans/blob/queue-state/status.json) |
| Readings so far | results/market\_local/ on the [queue-state branch](https://github.com/captgouda24/Newspaper-scans/tree/queue-state) |

Some results described above are on working branches not yet merged: claude/passthrough, claude/elevator-rents, claude/rail-laws and claude/terminal-grades.
