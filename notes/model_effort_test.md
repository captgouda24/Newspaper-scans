# Model and effort test (2026-12-05/06)

Question: which Claude model and effort level should collaborators use? Can Haiku or Sonnet do the work?

## Dun Reference Book: held-out test

**Test pages.** Two pages that appear in no prompt, calibration set or earlier test:
- Ohio, January 1905 (`jan1905v147p2` image 171, left page, columns 2–3): 232 entries, small towns, on the light 1905 reel.
- Indiana, January 1920 (`jan1920v207p1` image 317, left page, columns 2–3): 290 entries, city section, small-scale reel.

**Answer key.** Two independent Opus-high passes per page, with every disagreement checked against the full-resolution scan.
- 1905: the passes agreed on all 232 rows; the only difference was a crop-overlap duplicate.
- 1920: they disagreed on 8 cells, resolved against the scan. Three cells could not be read even at full resolution and are excluded from scoring.

The keys are in `data/dun/model_test/gold_*.csv`.

**Isolation.** Each run had its own folder containing only a copy of the prompt and its 6 crops. Log searches confirmed that no run opened the answer keys, the hand-check files or another run's output.

**Earlier test is contaminated.** The calibration gold (Jan 1910 Iowa p.16) shares 3–4 lines with the prompt's worked examples, so results on it are not clean evidence.

### Results

Counting runs on adequate-resolution crops: 1905 at the standard crops; 1920 at full resolution (see below). Each cell is pooled / Wilson 95% lower bound / worst single run.

| Model | Runs | Capital code | Credit code | Firm name | Town | Mean tokens per 6 crops |
|---|---|---|---|---|---|---|
| Opus 5.5, low effort | 3 | 99.9% / 99.3% / 99.7% | 99.9% / 99.3% / 99.7% | 99.5% / 98.7% / 99.0% | 100% | 84k |
| Sonnet 5.5 | 5 | 95.1% / 93.7% / 85.4% | 94.9% / 93.6% / 85.9% | 99.4% | 100% | 83k |
| Haiku 5.5 | 5 | 98.2% / 97.3% / 96.1% | 98.2% / 97.3% / 95.3% | 97.6% / 96.6% / 94.8% | 96.9% / – / 83.6% | 131k |

**Resolution matters as much as the model.** On the small-scale 1920 reel, the standard half-resolution crops are only about 310 px per column.
- At that size every model was unreliable: Opus low scored 93%; Sonnet and Haiku 85–93%, except runs that fetched full-resolution images themselves.
- With full-resolution crops, Opus low scored 99.7–100% (2 runs).
- `scripts/dun/crops.py` now writes full-resolution crops automatically whenever columns are narrower than 360 px at half resolution.

**Instruction following.** 3 of 5 Haiku runs broke the output-format rules: two named files `*.jpg.txt`, one wrote into the wrong folder. No Opus or Sonnet run did.

**Opus effort levels on the calibration page** (280 rows; contaminated, as noted above). Capital and credit accuracy was 99.6–100% at every level. Cost by level:

| Effort | Tokens | Time |
|---|---|---|
| low | 80k | 1.5 min |
| medium | 101k | 2.7 min |
| high | 109k | 3 min |
| xhigh | 134k | 6 min |
| max | 188k | 14.5 min |

**Conclusion for Dun.** Use Opus low, with the full-resolution rule in `crops.py`.
- **Sonnet** is not reliable: one run in five got about one rating in seven wrong, even at full resolution.
- **Haiku** is close on the ratings but mis-assigns towns and breaks format rules, and it used more tokens, not fewer.

**Caveat:** subscription usage may weight models differently per token. The token counts here are what the runs consumed, not a measure of plan usage.

## Ads: effort and model comparison

**Setup.**
- 20 new 1910 ads from 20 papers, none in the pilot; the same crops for every run.
- Instructions: `ads_transcribe` v2.
- No hand-checked key. Agreement is with the majority across the 7 runs (`scripts/ads_effort/compare.py`), and the total items and prices are reported.

| Run | Items | Priced items | Tokens | Time |
|---|---|---|---|---|
| Opus low | 236 | 200 | 131k | 2.5 min |
| Opus medium | 278 | 211 | 184k | 6 min |
| Opus high | 285 | 209 | 232k | 9 min |
| Opus xhigh | 264 | 207 | 280k | 15 min |
| Opus max | 282 | 209 | 334k | 22 min |
| Sonnet | 234 | 197 | 147k | 3 min |
| Haiku | 225 | 189 | 179k | 4 min |

**Reading.** Low effort, Sonnet and Haiku drop about 15–20% of items, mostly in long price lists; on one 90-item ad, low recorded 70. Medium matches high and max at about 40% less than high.

**Recommendation for ads:** Opus medium. The owner has not decided yet; the collaborator page says medium for ads in the meantime.
