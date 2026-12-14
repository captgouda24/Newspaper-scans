# bluebook_routes: held-out accuracy test (Sonnet vs Opus vs Fable), 2026-12-14

**Status of the answers: MODEL-ADJUDICATED, NOT HUMAN-CHECKED.** No person has looked at these pages. The reference
answers are an Opus reading of each task, with every disagreement between readers decided by an Opus pass that looked
at the page image (and Fable, where Fable read the task). Data: `data/maps/bluebook_eval/`.

## Why

Until this test, the only accuracy evidence for `bluebook_routes` was the 2-task calibration set
(`work/gold/bluebook_routes/`, 1917 vol. 5, Des Moines; 9 routes, 93 places). That set was built by Claude and never
checked by a person, and the "restart at 0.0" rule was tuned on it. So it is in-sample and covers a single format.
The Blue Books are a national road dataset, so this test samples the whole set of volumes evenly. It is not weighted
toward the focus states or tier 1.

## Design

**Test set.** 16 tasks from the queue index (`tasks/sources/index_bluebook_routes.tsv.gz` on `queue-state`), none
from the gold volume, seed 20261214 (`data/maps/bluebook_eval/test_tasks.csv`). Each volume contributed one random
shard with at least 2 headers in the OCR hint; volumes without an OCR index contributed any shard.

| Stratum | Tasks | Volumes (region) |
|---|---|---|
| early 1908–1910 | 3 | 1908 v2 (New England, tier 4, no OCR index); 1910 v1 (NY); 1910 v3 (PA/South) |
| 1911–1920 | 6 | 1911 v4 (Middle West); 1914 v2 (New England); 1917 v4 (MI); 1919 v6 (Southeast); 1920 v8 (AZ/NM); 1920b v1 (NY, tier 4) |
| 1921–1923 | 4 | 1921 v9 (Pacific NW); 1921 v1 (NY); 1923 v2 (East and South) ×2 |
| Goodrich 1915–16 | 3 | New York 1916; Northern California 1915 (two books) |
| (tier 4, no OCR index) | 5 | 1908 v2, 1920b v1, the 3 Goodrich books |

No Scarborough book is sharded, so none was tested. The open volumes run 1908–1923: nothing from 1901–1907 or
1924–1929 is in the queue.

**Readers.** All three ran the lane's own single-shot path: `scripts/markets/single_reader.py`
`rail_content` + `single_call`, which is one `claude -p` call with the `bluebook_tasks.RULES` prompt and every page as
two half-images (`bluebook_tasks.prepare`, archive.org `_w1600` pages). An invalid reply was sent back once with the
validator's errors. Every reader was blind to the others.
- Sonnet, effort medium: the lane setting (`reader_settings.json` `pages_model`). No fleet readings of these tasks
  existed yet.
- Opus, effort high: all 16 tasks.
- Fable, effort high: 5 tasks spread over the formats (1908 v2, 1919 v6, 1923 v2 n0604, Goodrich NY, Goodrich N. Cal.).

**Adjudication.**
- 28 disputed items (`adjudication_log.csv`) were decided on the page image.
- The rules applied:
  - A named place passed by the road, with its own figure, counts. This holds even inside running prose.
  - Places given with a distance off the road are left out.
  - A place named twice is listed once.
  - Names printed as stations ("X Sta.", "X Station") are left out, per the current rule. The exception is a name that
    is also a place on the route.
  - A place with no figure of its own has mi null and counts for recall only.
- The adjudicated answer is the Opus reading with 5 edits.

**Scoring** (`scores.json`):
- Routes are keyed by number and occurrence.
- Places are matched by normalised name within the route, taking the closest miles among same-name places.
- Miles are scored only where the reference has a figure, within ±0.15.
- Wilson 95% intervals treat places as independent. Places cluster by task, so the true uncertainty is wider,
  especially for the strata with 1–3 tasks.

## Results

| Reader | Stratum | Tasks | Routes found | Totals | Place recall | Place precision | Precision, stations neutral | Miles | Valid replies |
|---|---|---|---|---|---|---|---|---|---|
| **Sonnet** | **all** | 16 | 97/98 (+1 extra) | 77/77 | 815/868 **93.9%** (92.1–95.3) | 815/830 98.2% (97.0–98.9) | 99.2% | 809/811 99.8% (99.1–99.9) | 15/16 |
| Sonnet | early 1908–1910 | 3 | 9/10 (+1 extra) | 8/8 | 94/142 **66.2%** (58.1–73.5) | 99.0% (94.3–99.8) | 99.0% | 94/94 100% | 3/3 |
| Sonnet | 1911–1920 | 6 | 30/30 | 30/30 | 248/251 98.8% (96.5–99.6) | 97.6% (94.9–98.9) | 98.8% | 245/247 99.2% (97.1–99.8) | 5/6 |
| Sonnet | 1921–1923 | 4 | 37/37 | 37/37 | 355/357 99.4% (98.0–99.9) | 99.7% (98.4–100) | 100% | 353/353 100% | 4/4 |
| Sonnet | Goodrich | 3 | 21/21 | 2/2 | 118/118 100% (96.9–100) | **94.4%** (88.9–97.3) | 97.5% | 117/117 100% | 3/3 |
| Sonnet | tier 4 (no OCR index) | 5 | 29/29 | 9/9 | 177/196 90.3% (85.4–93.7) | 96.2% (92.4–98.2) | 98.3% | 176/176 100% | 5/5 |
| Sonnet | all except 1908–1910 | 13 | 88/88 | 69/69 | 721/726 99.3% | 721/735 98.1% | 99.2% | 715/717 99.7% | 12/13 |
| Opus* | all | 16 | 98/98 | 78/78 | 866/868 99.8% (99.2–99.9) | 866/867 99.9% | 99.9% | 851/851 100% | 15/16 |
| Fable | all (5 tasks) | 5 | 35/35 | 22/22 | 290/291 99.7% (98.1–99.9) | 290/291 99.7% (98.1–99.9) | 99.7% | 281/281 100% (98.7–100) | 5/5 |

\* Opus is the base of the reference answer, so its row is not an independent accuracy. It only counts the 5 points
where the adjudication went against Opus:
- Cannon was omitted.
- "Joyce Sta." was omitted, although Opus kept Joyce on the reverse route.
- A note route got a pseudo-place, "Mileage 48.8".
- 2 null figures did not count.

Fable read blind and agrees with the reference on 290 of 291 places. On every disputed item of its 5 tasks, Fable
sided with Opus, on early prose, stations, and ferry landings without a figure.

Cost of the reader calls (CLI `total_cost_usd`, per task):

| Reader | Cost per task | Tasks | Total |
|---|---|---|---|
| Sonnet | $0.23 | 16 | $3.63 |
| Opus (high) | $0.48 | 16 | $7.65 |
| Fable (high) | $0.86 | 5 | $4.30 |
| Opus gold re-check | — | 2 | $0.94 |
| Sonnet with the draft rules | — | 6 | $1.18 |
| **All reader calls** | | | **$17.70** |

## What goes wrong (Sonnet)

| Error type | Count | Where |
|---|---|---|
| Place inside running prose with a "(10.6 m)" figure omitted | 38 | 1908 v2 (19), 1910 v1 (17, on one long route), 1910 v3 (2) |
| Prose-only route ("general directions and approximate distance only") omitted | 1 route, 9 places | 1910 v1, route 189 |
| Bold place passed inside an entry omitted ("Pass Mona Beach … 3.9", "Vail Gate", "Tortilla Flat", "Mineral Springs P. O.") | 5 | 1917 v4, 1923, 1920 v8, 1910 v1 |
| Station / siding listed as a place ("Bryson Sta.", "Robla Station", "McCONNELL Station", "Cutter Sta.") | 11 | Goodrich (7), 1920 v8 (3), 1921 v9 (1) |
| Place off the road listed ("left leads to Ft. Apache one mile") | 1 | 1920 v8 |
| Same place listed twice ("past Sand Lake (over to left)" then "Sand Lake, P. O.") | 3 | 1914 v2, 1910 v3 |
| Miles: the wrong figure of the entry ("Cross RR 19.1. Pass W. Lebanon P. O. (on left—21.7.)" read as 19.1) | 2 | 1914 v2 (the same entry on two routes) |
| Route whose header is on an EXTRA page read | 1 | 1910 v3 |
| Invalid reply: note route from a mileage point ("Note (a) Route 632—Mileage 48.8 to Flagstaff") given no places | 1 task | 1920 v8 (in the lane: released and requeued) |

Not seen:
- **Route-restart handling** is fine: Sonnet got 23/23 places after "follow Route N … reset to 0.0" (1917 v4, 1919 v6,
  1920 v8).
- **Header totals** are 77/77.
- **OCR-index page mismatch**: no shard started or ended in the wrong place. Every tier-4 shard (no OCR index, hint
  "0 headers") had route pages.
- **Misread digits**: none. The only 2 mileage misses took the wrong figure from a line.

Opus's one invalid reply (1910 v1) was a **validator problem**, not a reading error. The book prints "Lake Hill (6.5 m)"
between 14.5 and 19.0. Opus kept it as printed with a note, as the rules say. The validator still rejects any decrease,
although its message invites a note. In the lane that task would be released and requeued over and over.

## Re-check of the 2-task calibration set (Opus, blind, against the images)

There is no transcription error in the gold set. All 9 routes, totals, reverse routes and 92 of 93 place miles agree.
The two in-sample "misses" behind Sonnet's 98.9% are artifacts:
- **Letts (route 976).** The book prints "Pass Letts 1 mile to right at 152.4", so Letts is off the road. Opus and
  Sonnet list it; the gold leaves it out. It is ambiguous under the current rules. The draft rule says to leave it out.
- **Liberty Center (route 980).** Its figure is cut off in the binding ("33."), so the gold's mi is null. The old
  scorer counted a null as a mileage miss. With the scorer fix, Sonnet's calibration reading scores 100% on miles.

Format deviations in the gold, which are not scored:
- Origin and destination lack the printed state abbreviation.
- There are no "rebuilt" notes on the pages whose total column is cut off.

See `gold_recheck.csv`.

## Are format-specific instructions needed?

**Yes, for 1908–1910, and the fix is a general prose rule, not a separate type.**
- The early books put most places inside paragraphs, e.g. "tracks at Olive Branch (10.6 m); keep main thorofare
  through Skokan (15.4 m)". There are only a few marginal bold entries, and Sonnet reads only those.
- A rerun of Sonnet with the draft rules (6 tasks: the 3 early ones plus 1920 v8, Goodrich N. Cal. and 1921 v9) moved
  early place recall from **66% to 96.5%** (137/142), with precision 99.3% and miles 100%.
- The 3 other tasks lost nothing and dropped all their station entries. Two ranch names on 1920 v8 were then omitted.
- Results: `readings/sonnet_fixrules/`, `scores_draft_rules.json`.

Goodrich does not need its own format rule. Its only problem is the station rule: precision is 100% with stations
neutral, and recall and miles are 100%.

## Actions taken

- **Queue: the 438 tasks of the 1908–1910 volumes are held.** These are 1908 v2, 1910 v1, 1910 v2 and 1910 v3.
  1910 v2 was not in the test, but it has the same format.
  - The rows were moved out of `index_bluebook_routes.tsv.gz` into
    `tasks/sources/held_bluebook_routes_1908_1910.tsv.gz`, and `bluebook_routes.json` carries a `held` entry with the
    reason (`queue-state` 3a41e70a0a5).
  - None had been claimed.
  - Put them back into the index, in place, once the draft rules are live.
  - 1911 v1 and 1912 v1 (New York) were not tested. They may share the 1910 v1 prose style, so check a few of their
    finished results first.
- **Goodrich is not held.** Precision of 94.4% is only the station question; the readings are otherwise exact.
- **Draft fixes, not on main:** branch `claude/bluebook-eval-fixes`, to be batched with the scripts push.
  - `bluebook_tasks.RULES`:
    - places inside the prose, with their own figure;
    - prose-only routes;
    - off-road places;
    - stations;
    - duplicates;
    - note routes from a mileage point;
    - a misprint goes in `printed_mi` with a note;
    - check that each header is on a CORE page.
  - `validate`: a place with a note may break the never-decrease check.
  - `score`:
    - routes keyed by number and occurrence;
    - closest-miles matching among same-name places;
    - miles scored only where the gold has a figure;
    - `mi_alt`.
  - The matching text in `work/types/bluebook_routes.md`.
- **Recommendation:** add one 1910-style task to the calibration set, e.g. the adjudicated 1910 v1 n0382, once a person
  has checked it. The current calibration cannot catch the early-format failure.

## Caveats

- 16 tasks, about 870 places. The 1908–1910 and Goodrich strata rest on 3 tasks each.
- The reference is model-made. Where all readers make the same mistake, this test cannot see it.
- The station rule is a definition choice. For a road network, station hamlets on the road might be wanted. In that
  case, add them with `"note": "station"` and change the rule. The current gold set and this test both leave them out.
