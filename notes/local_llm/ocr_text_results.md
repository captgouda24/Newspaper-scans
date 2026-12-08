# OCR-text-only transcription of local market reports (no images)

Date: 2026-12-08. Branch: `claude/local-llm-markets`. This is part of the local/open-weight LLM evaluation
(`notes/local_llm/PROGRESS.md`).

**Question.** Can a text-only model transcribe local market reports from LoC's own OCR of the located regions, with
no images? That would allow small text models, CPU inference and no image fetches.

**Answer: no.** For every model, OCR text is much worse than the images of the same regions:

- Row recall drops by half to two thirds (Qwen4-35B-A3B 47.6 → 14.3; Claude Haiku via the CLI 56.3 → 19.9).
- The cause is the prices. LoC's OCR prints only about **48% of the reference prices** verbatim in these regions, so
  even a perfect text reader cannot get far past half the rows.
- OCR text is also **not cheaper**. Each issue's text prompt is about 3,450 tokens; the images it replaces cost
  about 1,600–3,000.
- The one thing text does as well as images is **finding** the report: issue recall is 80–98%.

## Pipeline

- `scripts/markets/local_llm/ocr_text.py` builds the text, writing `data/markets/local_llm_eval/ocr_text/<id>.json`.
  It fetches the ALTO OCR of each zoom's page from tile.loc.gov through the shared LoC rate limiter (280 pages, cached
  in `work/local_llm/alto/`, 346 MB, not committed). Then it keeps the words whose centre lies inside the zoom box and
  rebuilds the lines:
  - Each TextLine fragment is assigned to one of the page's printed columns, found from its body-text TextBlocks.
  - Fragments on the same printed row of the same column are joined.
  - Columns are read left to right, each top to bottom.
  - A first version clustered columns inside the zoom only. It interleaved a neighbouring column's edge with the
    market table ("Corn, per cwt …" / "shoes, and a" / "Oats, …"), so it was replaced. The old version scored within
    noise of the new one on the issues run with both, and those runs are not reported.
- `run_text.py` sends the production rules plus the compact TSV spec, the same as `run_transcribe.py`. Two rule
  lines are changed:
  - bbox: estimate it from the region's page box.
  - The text is noisy OCR: fix misspelled commodity names, but never guess digits.
  
  Each zoom is sent as `Text of image k: page s, page_id, box [...]` followed by its OCR text. The default tag is
  `text_<model>`.
- `run_text_cli.py` sends the same prompt through the headless Claude Code CLI. Claude models are not called via
  OpenRouter, so the text-only Claude baseline is `text_claude_cli_haiku`. Its vision counterpart is
  `claude_cli_haiku`.
- `compare_text.py` scores text against vision on the issues both runs have, overall and split by OCR quality.
  Scoring is `score_transcribe.py`'s.

All 210 eval issues have OCR text for every zoom.

## OCR-quality figures (per issue, over the zoom text)

| figure | what it is | spread on the 210 issues | correlation with the price hit rate (170 positive issues) |
|---|---|---|---|
| `q` | Dictionary quality: `ocr_quality.page_quality`'s real-word share (relative to the language ceiling) × clean-token share, without the page word-count scaling | 195 good (≥0.6), 14 fair, 1 poor; median 0.81 | 0.40 |
| `mean_wc` | Mean ALTO word confidence | 47 issues have WC=1.0 on every word, which carries no information; the other 163 range from 0.28 to 0.99 | −0.01 (135 issues with informative WC) |
| `ref_price_hit` | Share of the reference rows whose normalised price_text appears in the normalised OCR text of that page's zooms. It uses the reference, so it is an analysis figure, not something available in production | mean 0.48, median 0.49, row-weighted 0.48; commodity hit 0.68 | — |

- The dictionary score barely separates issues: almost all are "good", because the words around the table read fine
  even when its digits do not.
- ALTO WC is useless here: it differs by OCR vendor and batch, and is uncorrelated with whether the prices survived.
- The price hit rate is the useful figure. **On half the rows, the right price string is not in the text at all.**

## Results: text vs vision, same model, same issues

Scored on all of each run's issues against the reference. "F1" is row F1; "price | commodity" is the share of
commodity-matched rows whose price also matches. The vision runs of the four OpenRouter models were still filling in
(142 issues); the no-reasoning Qwen4 and the CLI Haiku comparisons use all 210.

| model | issues (positive) | input | row recall | row precision | F1 | commodity recall | price \| commodity | issue recall | false local on negative issues | valid strict | $/issue | s/issue |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen3.5-9B | 142 (116) | vision | 12.7 | 8.0 | 9.8 | 15.8 | 80.8 | 69.8 | 15.4 | 52.1 | 0.0016 | 39 |
| | | **OCR text** | 6.0 | 2.2 | 3.2 | 16.7 | 36.2 | 81.9 | 19.2 | 36.6 | 0.0013 | 17 |
| Qwen4-35B-A3B (reasoning) | 142 (116) | vision | 47.6 | 59.4 | 52.8 | 59.0 | 80.6 | 87.1 | 7.7 | 63.4 | 0.0027 | 38 |
| | | **OCR text** | 14.3 | 35.4 | 20.4 | 30.3 | 47.1 | 64.7 | 0.0 | 38.0 | 0.0037 | 51 |
| Qwen4-35B-A3B (reasoning off) | 210 (170) | vision | 35.5 | 39.8 | 37.5 | 46.0 | 77.1 | 88.2 | 5.0 | 37.1 | 0.0004 | 5 |
| | | **OCR text** | 13.7 | 16.3 | 14.9 | 33.0 | 41.4 | 80.0 | 0.0 | 35.7 | 0.0005 | 5 |
| Gemma 4 26B-A4B | 142 (116) | vision | 9.4 | 5.7 | 7.0 | 16.9 | 55.3 | 88.8 | 7.7 | 47.9 | 0.0006 | 11 |
| | | **OCR text** | 6.5 | 6.6 | 6.5 | 17.8 | 36.2 | 93.1 | 7.7 | 57.0 | 0.0007 | 7 |
| Mistral Small 3.2 24B | 142 (116) | vision | 21.9 | 18.3 | 19.9 | 38.7 | 56.5 | 96.6 | 15.4 | 84.5 | 0.0006 | 25 |
| | | **OCR text** | 10.5 | 5.4 | 7.1 | 32.1 | 32.6 | 95.7 | 15.4 | 72.5 | 0.0007 | 36 |
| Claude Haiku 5.5 (CLI) | 210 (170) | vision | 56.3 | 66.0 | 60.8 | 63.9 | 88.0 | 95.3 | 10.0 | 71.4 | 0.0035 | 28 |
| | | **OCR text** | 19.9 | 27.1 | 22.9 | 51.5 | 38.6 | 98.2 | 12.5 | 75.2 | 0.0055 | 38 |

The text runs on all 210 issues (`score_transcribe.py`, bootstrap 95% CIs):

| run | row recall | row precision | row F1 | failed replies | cost (210 issues) |
|---|---|---|---|---|---|
| text_qwen_qwen3.5-9b | 7.3 [5.2–10.1] | 2.7 [1.7–4.3] | 3.9 | 13 (58 hit the 16k-token limit) | $0.29 |
| text_qwen_qwen4-35b-a3b | 17.0 [13.1–21.1] | 40.2 [34.5–45.6] | 23.9 | 42 (50 hit the limit) | $0.75 |
| text_qwen4-35b-a3b_noreason | 13.7 [10.5–17.1] | 16.3 [10.7–23.2] | 14.9 | 0 | $0.10 |
| text_google_gemma-4-26b-a4b-it | 8.4 [6.0–11.2] | 9.1 [5.5–14.5] | 8.8 | 0 | $0.15 |
| text_mistralai_mistral-small-3.2-24b-instruct | 12.5 [9.6–15.6] | 6.9 [4.4–10.7] | 8.9 | 0 | $0.15 |
| text_claude_cli_haiku | 19.9 [16.6–23.4] | 27.1 [23.3–30.8] | 22.9 | 0 | $1.15 (CLI list price) |

What these show:

- **Prices are what break.** Commodity recall falls only a little: Haiku 63.9 → 51.5, Mistral 38.7 → 32.1, and Gemma
  and Qwen3.5 stay level. The share of matched commodities whose price is also right falls from 55–88% to 33–47% for
  every model.
- **Qwen's reasoning fails on noisy text.** With reasoning on, Qwen4 runs out of its 16k-token budget on 20% of the
  text issues (42 empty replies), against about 4% with images. Qwen3.5-9B does the same.
- **Text gives the most hallucinated rows on negative issues.** Qwen3.5-9B produced 1,427 rows on 40 negative issues
  and Mistral 400. The garbled text looks like a price list to them.
- **Finding reports works.** Issue recall stays at 80–98%, so OCR text could serve a screening or detection stage,
  but not transcription.
- The prompt is longer than with images: about 3,450 input tokens against 1,600 (Gemma) to 3,000 (Qwen4) for the
  zoom images. The time per issue is not lower either.

## Breakdown by OCR quality (positive issues; each cell is vision / OCR text)

Split on the price hit rate (≥ 0.5 vs < 0.5), the figure that matters:

| model | price hit ≥ 0.5: row recall | price hit < 0.5: row recall | price hit ≥ 0.5: price \| commodity | price hit < 0.5: price \| commodity |
|---|---|---|---|---|
| Qwen3.5-9B (51 / 65 issues) | 11.4 / 9.9 | 14.0 / 2.4 | 87.9 / 49.9 | 76.1 / 17.3 |
| Qwen4-35B-A3B, reasoning (51 / 65) | 52.9 / 20.6 | 42.5 / 8.2 | 86.5 / 62.9 | 74.6 / 29.3 |
| Qwen4-35B-A3B, reasoning off (85 / 85) | 31.6 / 19.2 | 39.9 / 7.3 | 82.2 / 53.7 | 72.9 / 24.6 |
| Gemma 4 26B-A4B (51 / 65) | 9.3 / 10.5 | 9.4 / 2.6 | 63.9 / 47.7 | 49.0 / 18.8 |
| Mistral Small 3.2 (51 / 65) | 20.7 / 16.0 | 23.0 / 5.2 | 59.8 / 44.6 | 54.0 / 18.3 |
| Claude Haiku (CLI) (85 / 85) | 56.1 / 29.5 | 56.5 / 8.9 | 92.0 / 51.4 | 83.9 / 19.9 |

Split at the median of the dictionary score q (0.81), which needs no reference:

| model | q ≥ 0.81: row recall | q < 0.81: row recall |
|---|---|---|
| Qwen4-35B-A3B, reasoning (50 / 66) | 53.2 / 22.9 | 44.3 / 9.2 |
| Qwen4-35B-A3B, reasoning off (80 / 90) | 42.5 / 25.1 | 31.2 / 6.7 |
| Mistral Small 3.2 (50 / 66) | 26.0 / 18.6 | 19.4 / 5.8 |
| Claude Haiku (CLI) (80 / 90) | 65.5 / 31.2 | 50.7 / 13.0 |

- With good OCR, text-only recall reaches 20–31% for the stronger models, about half their vision score. With poor
  OCR it collapses to 2–9%.
- Vision recall hardly moves with OCR quality: Haiku scores 56% on both halves of the price hit split.
- So text loses less on good OCR, but **even the best OCR half stays far below vision**. A router that sent
  "good-OCR" issues to a text model would still lose about half their rows.
- The ALTO WC split is in `compare_text.py`'s output. It goes the wrong way for most models (low-WC issues score
  higher), which confirms that WC is not a usable quality signal.

## Three failure examples

**1. A clean-looking OCR digit is wrong, and every text model copies it** (`ML_sn82015854_18750429e1`, Knoxville
Market, 1875; price hit 0.73, q 0.85).

- The OCR is unusually readable: `Corn, bu  85`, `Beeswax, lb...,„„  26`, `Cheese, lb ......  26`. The print says
  35, 25 and 25.
- Gemma, Qwen3.5 and CLI Haiku all wrote Corn 85, Beeswax 26 and Cheese 26, each marked legible.
- These are confident wrong numbers, the failure the rules call "worse than a missing one", and nothing in the text
  can reveal them.
- The vision run of Qwen4 (no reasoning) read 35, 25 and 25.
- Qwen4's text run (no reasoning) went the opposite way: it emitted the R line, a note ("OCR is very noisy …") and
  **zero rows**, against 41 reference rows.

**2. Garbled words: rows lost and TSV fields misaligned** (`ML_sn84028297_18970527e1`, Napoleon, 1897; price hit
0.69).

- The OCR of "Apples, green, per bu 60" is `Apuled.nreei, ueioij a CO`; "Honey 10@12" is `Ujiiey 1UM1`;
  "Potatoes 20" is `fowtopf", zu`.
- Qwen4's text run (no reasoning) wrote 50 rows, almost all with price `?` and legible 0. It also shifted fields:
  `Sheep  ?  per head  2.00@3.00` puts the price in the side column.
- Result: 3 exact rows of 62. The same model with the image read 46: green apples 60, honey 10@12, potatoes 20,
  salt 1 50, and so on.

**3. Poor OCR, and prices missing from the text entirely** (`ML_sn87076794_18700415e1`, Tiffin and Bellevue
markets, 1870; price hit 0.15, q 0.57, band fair).

- In the Tiffin table, the OCR turns prices into `...'ill ti) i`, `I'T-tiJii` and `5 uito.'. 'm`.
- In the Bellevue table, the price column is absent from the OCR: `Flour, 1st iuality peebl?.........`,
  `Corn, ol.l...`, `Oats` and `Kye :` have no numbers at all.
- The text model invents commodities from the noise ("Cheese", "Lath", "Castings", "Borers"), puts ? for nearly
  every price, and matches 0 of 54 rows.
- With images, the same model matched 43.

## Verdict

- OCR text cannot replace the zoom images for transcription. Even on the issues whose OCR kept most prices, text
  recall is about half of vision recall.
- On the poorer half it is nearly nothing. A wrong but clean OCR digit also gets copied with confidence, an error the
  text gives no way to detect.
- The text is no cheaper in tokens, and reasoning models loop on it.
- The one place it could help is as a **pre-screen**: does this issue have a local report? Issue recall is 80–98%
  with few false locals for the stronger models. `prelocate.py` already does that job without an LLM.

## Spend and housekeeping

- OpenRouter spend, all well under the $2-per-model cap. The figure for each model is this run's total; in brackets
  are earlier calls that were discarded:
  - Qwen3.5-9B: $0.29 (+$0.04).
  - Qwen4-35B-A3B: $0.75 with reasoning, plus $0.10 with reasoning off (+$0.04).
  - Gemma 4 26B: $0.15 (+$0.04).
  - Mistral Small 3.2: $0.15 (+$0.01).
- Claude Haiku via the CLI: $1.15 at list price.
- An `anthropic/claude-haiku-5.5` text run via OpenRouter was started before the owner's instruction not to call
  Claude models through OpenRouter. It completed 116 issues ($0.24) and was then withdrawn: it is not in `runs/` and
  is not reported. The CLI run replaces it.
- Files:
  - Scripts: `scripts/markets/local_llm/{ocr_text,run_text,run_text_cli,compare_text}.py`.
  - OCR text: `data/markets/local_llm_eval/ocr_text/` (210 files, 1.8 MB).
  - Replies: `data/markets/local_llm_eval/runs/text_*/` (6 runs × 210 issues).
  - None of this is committed yet.
