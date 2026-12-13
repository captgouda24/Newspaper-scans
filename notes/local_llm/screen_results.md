# Open-weight models as the market_local page SCREEN (2026-12-08)

Question: can an open-weight vision model replace the Claude Haiku page screen (`scripts/markets/haiku_screen.py`),
which decides which pages of an issue carry a LOCAL market report?

## Setup

- Pages: all 334 pages of the 50-issue screen test (`notes/screen_test.md`, `data/markets/screen_test/`). Gold =
  full-resolution read, per page in `data/markets/screen_test_scores.csv`: 26 local pages, 53 with any market report.
  One page (ML_sn94055463_19101229e1 p9, gold none) does not exist on loc.gov (the issue has 8 pages), so 333 pages
  were screened; it counts as "not flagged", which is correct.
- Inputs: exactly the production views, `haiku_screen.page_views()` (page at 2300 px, overview at 1600 px with grid +
  four overlapping quarters), built once into `work/local_llm/screen/` (scratch, not committed).
- Prompt: `haiku_screen.SYSTEM`, the image labels and `QUESTION` imported from `haiku_screen` (not copied), one
  request per page, temperature 0, max_tokens 8000, OpenRouter chat completions, images as base64 data URLs.
  Parsed as `classify()` does (JSON object, `market_report` in none/local/distant/both).
- Runner `scripts/markets/local_llm/run_screen.py`, scorer `scripts/markets/local_llm/score_screen.py`. Every reply
  (verdict, raw text, usage incl. cost and reasoning tokens, provider, seconds) is in
  `data/markets/local_llm_eval/screen_runs/<model>/<issue>_p<seq>.json`.
- Haiku baseline: `claude_cli_haiku` = the production call itself (`haiku_screen.classify()`, headless
  `claude -p --model haiku`). `openrouter_anthropic_claude-haiku-5.5` is an earlier run of Haiku 5.5 through
  OpenRouter in the same harness as the open models. It was made before the owner said not to call Claude models
  through OpenRouter. It is kept for comparison only and will not be repeated.
- "Haiku subset" = the 223 pages the earlier low-res Haiku agent run was scored on (16 local; there it got 15/16, 0
  false alarms).
- `__overview_only` = image-token budget variant: only the overview image (1 image instead of 5), with the QUESTION's
  first sentence trimmed to "the whole page." Everything else is unchanged.

Positive = verdict local or both (LOCAL), or anything but none (ANY). False alarms are shown as count / gold-negative
pages. Brackets give Wilson 95% intervals. $/page is the OpenRouter-billed cost (claude CLI: its reported API-price
cost), averaged over the final reply per page. s/page is the wall time of one request at about 8 concurrent requests per model.

## Results

| model | replies ok | LOCAL recall, 334 | LOCAL false alarms, 334 | LOCAL recall, Haiku subset | LOCAL FA, subset | ANY recall, 334 | ANY false alarms, 334 | $/page | s/page | in tok/page | out tok/page | reasoning tok/page |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LoC OCR, non-distant region (screen_test_scores.csv) | - | 19/26 (73%; 54%-86%) | 27/308 | 14/16 (88%; 64%-97%) | 23/207 | 40/53 (75%; 62%-85%) | 14/281 | - | - | - | - | - |
| LoC OCR, any region | - | 21/26 (81%; 62%-91%) | 33/308 | 15/16 (94%; 72%-99%) | 28/207 | 40/53 (75%; 62%-85%) | 14/281 | - | - | - | - | - |
| claude_cli_haiku | 333/334 | 26/26 (100%; 87%-100%) | 4/308 | 16/16 (100%; 81%-100%) | 1/207 | 52/53 (98%; 90%-100%) | 9/281 | 0.00174 | 5.8 | 16,279 (total) | 0 | 0 |
| google_gemma-3-4b-it | 330/334 | 25/26 (96%; 81%-99%) | 295/308 | 15/16 (94%; 72%-99%) | 200/207 | 50/53 (94%; 85%-98%) | 280/281 | 0.00009 | 2.7 | 1,718 | 37 | 0 |
| google_gemma-4-26b-a4b-it | 333/334 | 21/26 (81%; 62%-91%) | 13/308 | 13/16 (81%; 57%-93%) | 8/207 | 41/53 (77%; 64%-87%) | 9/281 | 0.00015 | 2.3 | 1,759 | 23 | 0 |
| mistralai_ministral-3b-2512 | 333/334 | 5/26 (19%; 9%-38%) | 2/308 | 4/16 (25%; 10%-49%) | 2/207 | 7/53 (13%; 7%-25%) | 0/281 | 0.00120 | 3.4 | 12,007 | 29 | 0 |
| qwen_qwen3-vl-8b-instruct | 333/334 | 21/26 (81%; 62%-91%) | 19/308 | 13/16 (81%; 57%-93%) | 10/207 | 50/53 (94%; 85%-98%) | 17/281 | 0.00276 | 4.9 | 11,001 | 21 | 0 |
| qwen_qwen3.5-9b | 333/334 | 26/26 (100%; 87%-100%) | 12/308 | 16/16 (100%; 81%-100%) | 9/207 | 53/53 (100%; 93%-100%) | 8/281 | 0.00129 | 6.3 | 10,957 | 262 | 236 |
| qwen_qwen3.5-9b__overview_only | 329/334 | 17/26 (65%; 46%-81%) | 9/308 | 10/16 (62%; 39%-82%) | 6/207 | 48/53 (91%; 80%-96%) | 12/281 | 0.00030 | 4.7 | 2,219 | 257 | 233 |
| qwen_qwen4-35b-a3b | 333/334 | 25/26 (96%; 81%-99%) | 2/308 | 15/16 (94%; 72%-99%) | 1/207 | 52/53 (98%; 90%-100%) | 3/281 | 0.00078 | 4.8 | 11,019 | 323 | 301 |
| qwen_qwen4-35b-a3b__overview_only | 333/334 | 22/26 (85%; 66%-94%) | 6/308 | 15/16 (94%; 72%-99%) | 3/207 | 47/53 (89%; 77%-95%) | 3/281 | 0.00028 | 4.1 | 2,231 | 412 | 391 |
| openrouter_anthropic_claude-haiku-5.5 | 333/334 | 25/26 (96%; 81%-99%) | 3/308 | 15/16 (94%; 72%-99%) | 1/207 | 52/53 (98%; 90%-100%) | 7/281 | 0.00155 | 2.4 | 14,681 | 161 | 131 |

## Interpretation

- **Qwen4-35B-A3B matches Haiku.** It found 25/26 local pages with 2 false alarms, against 26/26 and 4 for CLI Haiku
  and 25/26 and 3 for OpenRouter Haiku. The CIs overlap almost completely, and the one page it misses (Wichita
  1887-03-23 p8) is the one-sentence news item that every model missed in the original test. It costs about $0.0008 a
  page on OpenRouter (about half of Haiku). It emits about 300 reasoning tokens per page; median 4.4 s, max 19 s.
- **Qwen3.5-9B** found all 26 local pages and all 53 market pages, but raised 12 local false alarms (3-4x Qwen4 and
  Haiku), 6 of them on Wichita 1887 p5, which carries distant reports and which it called "both". As a screen
  that sends flagged pages to a reader, 12 false alarms on 308 negatives is still far better than LoC OCR's 27-33.
  It also reasons (about 240 tokens a page), and runaway reasoning occurs: in the first pass 4-5 pages failed
  (rerun OK), and in the overview-only run 16 of 334 pages hit the 8000-token cap with an empty answer (4 still did after
  one retry; max 140 s for one page in the 5-image run). Production would need a reasoning cap or no-think mode.
- **Gemma 4 26B-A4B** and **Qwen3-VL-8B** both reach 81% local recall with 13 and 19 false alarms, no better than
  LoC OCR on recall. Gemma takes only about 1,760 prompt tokens for the five images, so the provider (or the model's
  fixed-size vision encoder) sees them heavily downscaled. This probably explains the misses. Qwen3-VL-8B mostly
  misses by calling local+distant pages "distant".
- **Gemma 3 4B** is unusable: it says "local" for nearly every page (295/308 false alarms) and sometimes returns an
  invalid value ("local|local"). **Ministral 3B** is unusable the other way: it says "none" for almost everything
  (5/26).
- **Image-token budget (overview only).** Qwen4-35B-A3B drops from 25/26 to 22/26 and from 52/53 to 47/53 ANY, with
  6 local false alarms. Prompt tokens fall from about 11,000 to about 2,200 a page. The misses are mainly pages
  with both local and distant reports called "distant", and small reports. Qwen3.5-9B drops further, to 17/26. So the
  quarters carry real information. Cutting to one 1600 px image costs about 10-30 points of recall, and the
  five-image setup should stay unless an intermediate (e.g. overview + 2 halves, or a larger overview) is tested.
- Haiku reproduces: CLI Haiku 16/16 with 1 false alarm on the original subset (agent run: 15/16, 0); on all 334 pages
  26/26 with 4 false alarms. The two Haiku runs differ only on Wichita 1887-03-23 p8 (CLI said local; OpenRouter said none)
  and one false alarm, i.e. run-to-run noise on borderline pages.
- Recurring hard pages for all models: Wichita 1887 p5 (distant market columns, often called "both"),
  ML_sn85038158_18760420e1 p1 and ML_sn97070614_19071129e1 p5 (Haiku and Qwen4 false alarms), and local+distant pages
  called distant (ML_sn85025948_18720516e1 p3, ML_sn84028194_18721221e1 p2, ML_sn84020109_18730717e1 p3). Worth checking
  against the gold before trusting the false-alarm counts too precisely: some may be gold misses.

## Notes on the runs

- Spend about $3.4 in total (incl. $0.58 CLI Haiku at API prices and $0.52 OpenRouter Haiku). Each per-model figure is
  well under the $3 cap. Costs of failed attempts that were later rerun are overwritten in the cache, so the total is a
  slight undercount (mainly Qwen3.5-9B overview-only: about 12 x $0.0022).
- Qwen3-VL-8B hit upstream 429 rate limits (28 pages in the first pass); the runner now backs off and retries 429/5xx.
- Temperature 0 is not fully deterministic on OpenRouter: Qwen3.5-9B pages that looped the first time answered in
  1-3 s on retry.
- No 402 (credit) errors.

## Failure pages (for inspection)

Issue id = ML_<lccn>_<yyyymmdd>e<edition>; "said" = verdict/confidence. The page views are in
`work/local_llm/screen/<issue>/pages/<page_id>/screen/` while that scratch exists. Gemma 3 4B's list is truncated.

#### claude_cli_haiku
- missed LOCAL pages: none
- LOCAL false alarms (4): ML_sn84038306_19080527e1 p2 (gold none, said local/medium), ML_sn85025948_18720516e1 p1 (gold none, said local/low), ML_sn85038158_18760420e1 p1 (gold none, said local/medium), ML_sn97070614_19071129e1 p5 (gold none, said local/medium)
- no usable reply: 1x 'not run'

#### google_gemma-3-4b-it
- missed LOCAL pages: ML_sn85038115_18701220e1 p3 (gold both, said FAIL)
- LOCAL false alarms (295): ML_2018270201_18890530e1 p2 (gold distant, said local/high), ML_2018270201_18890530e1 p3 (gold none, said local/high), ML_2018270201_18890530e1 p4 (gold none, said local/high), ML_2018270201_18890829e1 p2 (gold distant, said local/medium), ML_2018270201_18890829e1 p3 (gold none, said local/high), ML_2018270201_18890829e1 p4 (gold none, said local/high), ML_2018270201_18890829e1 p5 (gold none, said local/high), ML_2018270201_18890829e1 p6 (gold none, said local/high), ML_2023271001_19080529e1 p1 (gold none, said local/high), ML_2023271001_19080529e1 p2 (gold none, said local/high), ... and 285 more
- no usable reply: 3x 'reply not understood'; 1x 'not run'

#### google_gemma-4-26b-a4b-it
- missed LOCAL pages: ML_sn84020109_18730717e1 p3 (gold both, said none/high), ML_sn84027352_18720523e1 p3 (gold local, said none/high), ML_sn85032490_18870323e1 p8 (gold local, said none/high), ML_sn87057928_19131225e1 p1 (gold local, said distant/high), ML_sn94056415_18940525e1 p7 (gold local, said none/high)
- LOCAL false alarms (13): ML_sn84029696_18991230e1 p4 (gold none, said local/high), ML_sn85026421_18861021e1 p1 (gold none, said local/high), ML_sn85026421_18861021e1 p4 (gold none, said local/high), ML_sn85032490_18870308e1 p5 (gold distant, said both/high), ML_sn85032490_18870309e1 p5 (gold distant, said both/high), ML_sn85032490_18870310e1 p5 (gold distant, said both/high), ML_sn85032490_18870318e1 p5 (gold distant, said local/high), ML_sn85032490_18870319e1 p5 (gold distant, said both/high), ML_sn85032490_18870323e1 p5 (gold distant, said both/high), ML_sn85032490_18870324e1 p5 (gold distant, said both/high), ML_sn85049838_18931130e1 p3 (gold none, said local/high), ML_sn87057928_19131225e1 p5 (gold none, said local/high), ML_sn87076843_19131226e1 p8 (gold none, said local/high)
- no usable reply: 1x 'not run'

#### mistralai_ministral-3b-2512
- missed LOCAL pages: ML_2018270201_18890530e1 p1 (gold local, said none/low), ML_2018270201_18890829e1 p1 (gold local, said none/low), ML_2023271001_19080529e1 p5 (gold local, said none/low), ML_sn82016014_19011231e1 p6 (gold both, said none/high), ML_sn83035565_19141126e1 p8 (gold local, said none/low), ML_sn84020107_19211231e1 p5 (gold both, said none/low), ML_sn84020109_18730717e1 p3 (gold both, said none/high), ML_sn84020109_18800527e1 p3 (gold local, said none/low), ML_sn84027352_18720523e1 p3 (gold local, said none/low), ML_sn84028140_18990831e1 p2 (gold local, said none/low), ML_sn84028194_18721221e1 p2 (gold both, said none/low), ML_sn84028296_18880531e1 p5 (gold local, said none/low), ML_sn85025948_18720516e1 p3 (gold both, said none/low), ML_sn85032490_18870323e1 p8 (gold local, said none/low), ML_sn85038115_18701220e1 p3 (gold both, said none/low), ML_sn85038158_18760420e1 p4 (gold local, said none/low), ML_sn87057928_19131225e1 p1 (gold local, said none/low), ML_sn87076843_19131226e1 p5 (gold local, said none/low), ML_sn88059319_18960828e1 p1 (gold local, said none/low), ML_sn95073194_18851230e1 p3 (gold local, said none/low), ML_sn97070614_19071129e1 p8 (gold local, said none/high)
- LOCAL false alarms (2): ML_sn85032490_18870324e1 p5 (gold distant, said both/high), ML_sn85032490_18870325e1 p5 (gold distant, said local/high)
- no usable reply: 1x 'not run'

#### qwen_qwen3-vl-8b-instruct
- missed LOCAL pages: ML_sn82016014_19011231e1 p6 (gold both, said distant/high), ML_sn84027352_18720523e1 p3 (gold local, said none/high), ML_sn84028194_18721221e1 p2 (gold both, said distant/high), ML_sn85025948_18720516e1 p3 (gold both, said distant/high), ML_sn87076601_19210528e1 p7 (gold both, said distant/high)
- LOCAL false alarms (19): ML_sn84020109_18730717e1 p1 (gold none, said local/high), ML_sn84027352_18720523e1 p4 (gold none, said local/high), ML_sn84028296_18880531e1 p10 (gold none, said local/high), ML_sn84029696_18991230e1 p2 (gold none, said local/high), ML_sn84038306_19080527e1 p2 (gold none, said local/high), ML_sn85026421_18861021e1 p1 (gold none, said local/high), ML_sn85032490_18870308e1 p5 (gold distant, said local/high), ML_sn85032490_18870311e1 p5 (gold distant, said local/high), ML_sn85032490_18870317e1 p5 (gold distant, said local/high), ML_sn85032490_18870320e1 p5 (gold distant, said local/high), ML_sn85038153_18990829e1 p4 (gold none, said local/high), ML_sn85038161_19080528e1 p4 (gold none, said local/high), ML_sn85049838_18931130e1 p3 (gold none, said local/high), ML_sn87057928_19131225e1 p5 (gold none, said local/high), ML_sn87057928_19131225e1 p8 (gold none, said local/high), ML_sn88077272_18870630e1 p3 (gold none, said local/high), ML_sn94055463_19101229e1 p4 (gold none, said local/high), ML_sn94056415_18940525e1 p10 (gold none, said local/high), ML_sn96076642_19211130e1 p5 (gold none, said local/high)
- no usable reply: 1x 'not run'

#### qwen_qwen3.5-9b
- missed LOCAL pages: none
- LOCAL false alarms (12): ML_sn84020109_18800527e1 p4 (gold none, said local/high), ML_sn84038306_19080527e1 p2 (gold none, said local/high), ML_sn85032490_18870309e1 p5 (gold distant, said both/high), ML_sn85032490_18870310e1 p5 (gold distant, said both/high), ML_sn85032490_18870315e1 p3 (gold none, said local/high), ML_sn85032490_18870318e1 p5 (gold distant, said both/high), ML_sn85032490_18870319e1 p5 (gold distant, said both/high), ML_sn85032490_18870322e1 p5 (gold distant, said both/high), ML_sn85032490_18870324e1 p5 (gold distant, said both/high), ML_sn85038158_18760420e1 p1 (gold none, said local/high), ML_sn96076642_19211130e1 p10 (gold none, said local/high), ML_sn97070614_19071129e1 p5 (gold none, said local/high)
- no usable reply: 1x 'not run'

#### qwen_qwen3.5-9b__overview_only
- missed LOCAL pages: ML_sn84028194_18721221e1 p2 (gold both, said distant/high), ML_sn85025948_18720516e1 p3 (gold both, said distant/medium), ML_sn85032490_18870323e1 p8 (gold local, said none/high), ML_sn85038115_18701220e1 p3 (gold both, said distant/high), ML_sn85038161_19080528e1 p2 (gold both, said distant/high), ML_sn85049554_19200830e1 p8 (gold both, said distant/high), ML_sn87057928_19131225e1 p1 (gold local, said none/high), ML_sn94055463_19101229e1 p1 (gold both, said distant/high), ML_sn97070614_19071129e1 p8 (gold local, said none/high)
- LOCAL false alarms (9): ML_sn83040340_18761125e1 p3 (gold none, said local/high), ML_sn84028296_18880531e1 p8 (gold none, said local/high), ML_sn85026421_18861021e1 p1 (gold none, said local/high), ML_sn85032490_18870313e1 p3 (gold none, said local/high), ML_sn85032490_18870322e1 p1 (gold distant, said both/high), ML_sn85038161_19080528e1 p1 (gold none, said local/high), ML_sn85038161_19080528e1 p4 (gold none, said local/high), ML_sn87057928_19131225e1 p8 (gold none, said local/high), ML_sn88077272_18870630e1 p3 (gold none, said local/high)
- no usable reply: 4x 'empty reply'; 1x 'not run'

#### qwen_qwen4-35b-a3b
- missed LOCAL pages: ML_sn85032490_18870323e1 p8 (gold local, said none/high)
- LOCAL false alarms (2): ML_sn84038306_19080527e1 p2 (gold none, said both/low), ML_sn85038158_18760420e1 p1 (gold none, said local/high)
- no usable reply: 1x 'not run'

#### qwen_qwen4-35b-a3b__overview_only
- missed LOCAL pages: ML_sn84020109_18730717e1 p3 (gold both, said distant/high), ML_sn85025948_18720516e1 p3 (gold both, said distant/medium), ML_sn85032490_18870323e1 p8 (gold local, said none/high), ML_sn95073194_18851230e1 p3 (gold local, said none/high)
- LOCAL false alarms (6): ML_sn85032490_18870317e1 p8 (gold none, said local/high), ML_sn85032490_18870319e1 p5 (gold distant, said both/high), ML_sn85049838_18931130e1 p1 (gold distant, said local/medium), ML_sn85049838_18931130e1 p2 (gold distant, said both/medium), ML_sn85049838_18931130e1 p3 (gold none, said local/medium), ML_sn88077272_18870630e1 p4 (gold distant, said both/medium)
- no usable reply: 1x 'not run'

#### openrouter_anthropic_claude-haiku-5.5
- missed LOCAL pages: ML_sn85032490_18870323e1 p8 (gold local, said none/medium)
- LOCAL false alarms (3): ML_sn85025948_18720516e1 p1 (gold none, said local/medium), ML_sn85038158_18760420e1 p1 (gold none, said local/medium), ML_sn97070614_19071129e1 p5 (gold none, said local/low)
- no usable reply: 1x 'not run'

