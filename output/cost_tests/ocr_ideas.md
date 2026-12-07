# Cost tests #2, #3, #6: what LoC's OCR text can and cannot save (market_local)

Date: 2026-12-07. All numbers come from the finished readings in `~/.newspaper-queue/results/market_local/` (labels
and model transcriptions) and LoC ALTO OCR for those issues. The OCR came from local caches or was fetched through
`scripts/loc_rate.py` with the project User-Agent: 169 report pages plus 93 pages of previous issues, and 84 + 94
issue lookups. The real-model trials used 18 headless `claude -p` runs, about $2.40 at list prices.
The scripts are in `scripts/experiments/` (`fetch_ocr.py`, `fetch_prev.py`, `ocr_lib.py`, `ocr_classifier.py`,
`repeat_reports.py`, `ocr_vs_model.py`, `ocr_check_trial.py`). The raw results are the JSON files next to this one.
The OCR cache is in `work/cost_tests/ocr_ideas/`; it is not committed and can be fetched again.

## #2 OCR classifier: skip reads that will find no local report
- Population: 252 issues sent to a reader for which the region-page OCR was available. 180 had a local report and
  72 (29%) had none. A no-local read cost 34k tokens on average and a local read cost 45k.
- Features: OCR lines inside the prelocated regions, the same regions the reader gets (staple words, units, lines
  with a commodity and a price, the town's name next to "market", "corrected", "local/home market", distant-city
  mentions, retail words), plus page-wide town/market headings. Scored with 20 x 5-fold stratified CV
  (out-of-fold probabilities).
- Best model was gradient boosting (AUC 0.94). Logistic regression scored 0.90 and a hand-written score 0.87.

| skip if p < | reads skipped | no-local reads caught | local issues lost | local rows lost | reader tokens saved |
|---|---|---|---|---|---|
| 0.10 | 10% | 35% | 0.6% (1 of 180) | 0.7% | 7% |
| 0.15 | 14% | 47% | 0.6% | 0.7% | 11% |
| 0.20 | 17% | 54% | 1.7% | 1.0% | 15% |
| 0.30 | 21% | 60% | 5.0% | 4.2% | 19% |

The table uses the averaged CV scores. In a single CV repetition, the loss at 0.15 ranged from 0.6% to 3.9% of
local issues. The features and model were tuned while 60 issues were in hand, so there is mild optimism.
**Verdict: worth it at a cautious cut (about 0.10-0.15).** That saves about 10% of reader tokens for about 1% of
local reports. One risk needs an owner decision: a skipped *sample* issue that really had a report could make the
paper-decade screen skip the whole decade. Either apply the classifier only to non-sample issues, or let it skip
only within decades already known to carry reports. Retrain once the queue has about 1,000 labels.

## #3 Repeated reports: read only the lines that changed
- Pairs with two model readings 7-14 days apart (5): 97%, 80%, 76%, 67% and 62% of the later issue's rows were
  unchanged (same commodity, grade and price), a mean of 76%. For four daily pairs (2 days apart), 40-92% of
  matched items were unchanged.
- OCR estimate on 115 more reports, each a local table with its previous issue: 32% of the prices that the OCR
  confirms in this issue are also confirmed in the previous issue's OCR. That is a lower bound. Corrected by the
  OCR's repeat-confirmation rate measured on the truth pairs (31 of 60), it gives **about 62% of prices unchanged**.
  The naive correction by the overall OCR confirmation rate (0.26) goes past 100%, so it is invalid.
- **OCR alone cannot detect "unchanged".** On the truth pairs, the share of numbers shared by the two OCR reports
  (0.05-0.86) does not follow the true unchanged share (0.62-0.97); the correlation is even negative.
- Real trial: 3 issues whose previous issue was read. The model got the previous issue's rows as a draft and
  replied with keep/fix/add only. The control was the same images and rules with a full JSON reply.

| arm (3 issues) | output tokens | cost | rows matching the reference* |
|---|---|---|---|
| full reading, text reply | 12,349 | $0.522 | 95/142 (one report missed) |
| previous-issue diff | 4,442 (-64%) | $0.363 (-30%) | 125/142 |

  *The reference is the 13-issue test reference for one issue and the queue's own reading for two. On the latter,
  the diff and the independent full reading agreed on 54/55 and 41/41 rows. There were no signs of stale prices
  being copied through.
- **Verdict: promising, needs an owner decision.** It saves about 30% of the cost of a local-report issue, which is
  about 20% of reader spend, but only when the previous issue of the same paper is already read. The queue would
  have to read each paper's issues in date order and hand the reader the last reading. Test on about 20 issues
  before adopting.

## #6 OCR transcribes, model checks
- Offline, on 246 local reports (180 issues, 7,634 priced rows): the OCR line for the commodity holds exactly the
  model's price for **26%** of rows. As an upper bound, the price's numbers appear anywhere in the report's OCR for
  52%. The commodity word is found for 81%. Widening the box by 0.03 changed nothing.
- Only **2-6%** of reports are clean enough (at least 80% of prices right and at most 3 wrong) that a model would
  only correct a few prices.
- By OCR quality quartile (share of real English words in the region): exact prices were right 11%, 19%, 35% and
  46% of the time. Even the best quartile has 7% of reports with few corrections at most.
- Real trial on 4 issues of the 13-issue test set (65 reference rows):

| arm | output tokens | cost | matched / differs / missed |
|---|---|---|---|
| normal compact reading (Write) | 9,962 | $0.596 | 60 / 4 / 1 |
| same, but reply as text (control) | 8,572 | $0.475 | 61 / 4 / 0 |
| OCR draft + corrections only | 7,668 | $0.448 | 63 / 2 / 0 |

  The model kept only 6 of 38 OCR draft rows as they were: it fixed 28, dropped 4 and added 31 that the OCR missed.
  Nearly all of the saving over "normal" (20%) comes from answering in text instead of a Write call. The OCR draft
  adds about 6% more.
- **Verdict: OCR drafts are not worth it, since the OCR is too poor.** Owner decision on a side finding: having
  readers return issue.json as their reply (in lanes or the feeder) instead of writing it with a tool cost 20% less
  on these 4 issues. It is small-sample, but it fits the extra turn and re-sent context that a Write costs.

Model usage: Opus 5.5 via `claude -p --agent scan-worker --permission-mode dontAsk --settings .claude/settings.json
--output-format stream-json --verbose`. The cost is the CLI's list-price `total_cost_usd`; output tokens make up
about a third of a compact reading's cost.
