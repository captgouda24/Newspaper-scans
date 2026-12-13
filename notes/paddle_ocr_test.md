# PaddleOCR-VL-1.8 test (2026-12-09)

An outside expert suggested PaddleOCR-VL-1.8. We tested whether it could replace or help two parts of the pipeline:
the LoC OCR text that locates market sections and screens issues, and the vision reader lanes (~$0.08 an issue).

## Short answer

- **Paddle reads prices much better than LoC's OCR.** On the same crops:
  - 89% of the readers' price numbers appear in Paddle's text, against 67% in LoC's text.
  - Fed to the same cheap parser (Haiku), Paddle's text recovers **89%** of the readers' local prices exactly; LoC's
    text recovers **50%**.
  - A second human-style reader recovers 99%, so Paddle is good but not reader-grade.
- **Recommendation: hybrid, not replacement.**
  - Use Paddle text plus the Haiku parser as a cheap independent second reading (about $0.002 an issue for the
    parser, plus GPU time).
  - Send an issue to a vision reader only where the two disagree.
  - Don't replace the reader lanes outright.
- **Locating and screening is where Paddle could matter most, but it was only tried on 3 pages.**
  - 10 of 12 known "reader misses" were really *locating* misses: the report was never in the regions LoC's OCR
    flagged.
  - On 3 full pages, Paddle text plus our keyword screen found the missed section on 2, where the LoC-based screen
    found it on none. That sample is far too small to rely on.
  - Full-page Paddle OCR is costly: about 5–30 CPU-minutes a page here, roughly $2k of rented A100 time for the whole
    corpus.
  - Worth a GPU pilot aimed at issues called empty in paper-decades that do print markets. Not worth running on
    every page.
- **CPU is not a production route.** About 45 s median per crop here (mean 90 s while the machine was shared).
  Production would have to run on a GPU.

## Route and version

- **Model:** local inference of `PaddlePaddle/PaddleOCR-VL-1.8` (the 0.9B recognizer, HF revision 104b2c07) with
  Hugging Face transformers 5.25.0 and torch 2.15.0+cpu. Element-level OCR with the prompt `OCR:`, as on the model
  card. No PP-DocLayoutV4 layout stage was used.
- **Hardware:** 4-core Xeon with AMX, shared with the reading run; 3–4 threads at `nice 19`.
- **Settings that matter:**
  - **bfloat16:** prefill 12 s at 1M pixels against 39 s in float32, with identical text.
  - **`use_cache=True`:** the checkpoint's `generation_config.json` ships `use_cache: false`. Without it decoding
    takes 3.8 s a token instead of 0.05 s.
- **Not tried:**
  - The online demo Space.
  - The GGUF/llama.cpp route. GitHub release downloads are refused by the proxy, and building llama.cpp from source was
    refused in this session.
- **Crop handling:** crops are the feeder's region boxes, fetched unannotated from LoC IIIF through the shared rate
  limiter. An image over the 1M-pixel budget is cut into bands at blank pixel rows, so the text stays at native size.

## Sample

63 issues from the queue-state readings. Second readings are the `<id>_R` folders. The queue-state branch holds 3,456
double readings:
- 1,145 where both readers found local prices;
- 180 where one reader called the issue empty and the other found prices;
- 2,131 where both called it empty.

| Group | Issues | What |
|---|---|---|
| quasi-gold | 40 | both readers found prices and agree on ≥95% of them; 8 per decade, 1870s–1910s; half from the worst-OCR pages |
| known misses | 12 | one reader empty, the other found local prices |
| both empty | 8 | |
| mixed columns | 3 | Beatrice NE 1914-03-16 p3 (local block under Kansas City/Chicago tables) + 2 gold issues where local and distant sit in one column |

**Scope as run:** a container restart cut the run short, so Paddle was run on all 40 quasi-gold issues and the 3 mixed
columns (48 crops) and on 3 full pages. The empty and missed-report crops were not OCR'd.

## Results

Prices are compared as numbers: "3 55@3 75" becomes (3.55, 3.75) and "12½c" becomes (12.5). Rows are matched as
multisets within an issue. The reference is the first reader's local rows in the OCR'd crops. The scripts are
`scripts/paddle_test/evaluate.py` and `screen_eval.py`; the outputs are in `output/paddle_test/`.

| Quasi-gold, 40 issues, 893 reader prices | Paddle + Haiku | LoC OCR + Haiku | 2nd reader |
|---|---|---|---|
| reader prices recovered exactly | **88.9%** | 50.2% | 99.2% |
| … with the commodity matching too | 81.7% | 43.8% | 97.3% |
| extra or wrong local rows | 33 (4%) | 223 (25%) | 7 |
| issues with ≥95% of prices recovered | 23 / 40 | 1 / 40 | 40 / 40 |
| price numbers present anywhere in the OCR text | 88.6% | 67.3% | – |
| whole prices (every number) present in the text | 85.7% | 62.6% | – |
| parser cost per issue (Haiku) | $0.0020 | $0.0024 | – |

By decade, share of reader prices recovered:

| Decade | Paddle | LoC | 2nd reader |
|---|---|---|---|
| 1870s | 98.7% | 61.3% | 100% |
| 1880s | 74.2% | 41.3% | 98.7% |
| 1890s | 93.5% | 43.3% | 98.5% |
| 1900s | 93.0% | 57.3% | 99.3% |
| 1910s | 84.8% | 48.5% | 100% |

Mixed columns (3 issues, 15 local prices): Paddle + Haiku recovered all 15 and LoC + Haiku 10 (67%). Both kept 5–10
extra rows. On Beatrice, Haiku listed the "Furnished by the Beatrice Poultry and Cold Storage Co." prices as local and
the Kansas City and Chicago tables as distant.

### Screening on full pages (only 3 pages; read as anecdotes)

| Page | LoC: market-like candidates / hit | Paddle: market-like candidates / hit | Prices on page in LoC / Paddle text | Paddle time |
|---|---|---|---|---|
| Der Westbote, Columbus OH, 1885-03-19 p3, German "Grocery- und Produkten-Markt" (missed) | 0 / no | 0 / no | 58 / 41 of 66 | 29 min (repetition loops) |
| The Press, Stafford Springs CT, 1886-08-26 p3 "RETAIL PRICES." (missed) | 0 / no | 1 / **yes** | 40 / 45 of 51 | 6 min |
| Beatrice 1914-03-16 p3, local block under national tables | 2 / no | 5 / **yes** | – | 5 min |

- **German page:** both screens fail. The keyword screen is English-only (German papers go to Haiku), and Paddle fell
  into repetition loops (three bands hit the 1,500-token cap).
- **"RETAIL PRICES." page:** LoC's text holds most of the prices, but its lines are too garbled for the locator to form
  any candidate on the page. Paddle's clean lines form one.

### The locator finding (from the readings alone, no Paddle needed)

In 10 of the 12 known misses, the missed report was **never inside the regions** that the LoC-OCR locator flagged. The
first reader never saw it. The second reader found it because second readings showed quarter-page regions. So most
"reader misses" are locating misses. Better locating is where the gain is: better OCR text for the locator, or a cheap
look at whole pages.

## Wins and failures

**Wins (Paddle | LoC on the same crop):**

Lewiston (ID) 1879, sugar price:
```
Paddle: Cr, Sugar per lb ...... $ 15½          LoC: Cr, Sugar per lb ........ .$ 154
Paddle: ing: C. " " ...... 14                   LoC: No 1. Island " ...... * 124
```
Medina (OH) 1918, Medina Markets (Paddle 28/28 prices, LoC 6/28):
```
Paddle: Butter ...... .45 / Eggs ...... .44 / Lard, best per pound ...... .27 1-4
LoC:    rj ruwi ... SR.OO to $10.00 / ilium ........ T - 1 mn a / Pigs T. ...V. $18-50
```
Abilene (KS) Weekly Reflector, 1895 (Paddle 17/18, LoC 1/18):
```
Paddle: Flour per 100 lbs.....1 90 @ 2 20 / Steers per 100 lbs.....2 50 @ 3 35 / Wheat, No. 2, soft.....50
LoC:    Flour per loo Iba 1 18 20 / Steers per 100 lb tMJ / Wheat, No. J, soft
```
The full-page screen found "RETAIL PRICES. / Meal......$1.15 / Wheat bran......$6.00 / Corn.......65" on a page where
the LoC screen formed no candidate at all.

**Failures:**
- **Crop geometry** (Wichita 1886, 0 of 40):
  - The region box ends mid-line, so the crop holds the commodity names but not the price column. Paddle reads only
    what is in the crop: "steers. / and heifers. / MULES."
  - LoC's line text spans past the box edge, so it carries garbled prices.
  - Readers fetch another zoom when a report runs off the edge. A Paddle pipeline would need wider crops: pad across,
    or take the full column.
- **Dropped price column** (Democratic Banner, Mt. Vernon OH, 1919 "LOCAL PRODUCE", 0 of 9): Paddle output the item names ("Fresh Eggs,
  Country Butter, Hens…") but none of the dot-leader prices beside them.
- **Fractions:**
  - Paddle sometimes writes ⅞ or ⅝ as "%" ("78%").
  - It sometimes writes fractions in LaTeX ("\(97\frac{7}{8}\)"). The scorer handles LaTeX; a production parser would
    need to as well.
- **Interleaved slivers:** without the layout stage, slivers of neighbouring columns come out as fragment lines mixed
  into the text ("nation / adher- / Ma"). Haiku mostly ignores them.
- **Runaway output:** on dense or non-English pages the model loops to the token cap (29 minutes for one German page on
  CPU).
- **Parser glitches:** Haiku sometimes drops a tab field (the scorer tolerates this) or, on a long distant-heavy crop,
  labels everything distant.

## Cost and throughput

| | Measured here (CPU) | Estimate on GPU |
|---|---|---|
| one region crop (~1.3k vision tokens, ~810 output tokens) | 45 s median, 90 s mean (shared CPU) | A100: ~2–4 crops/s (model card: 4.34 benchmark pages/s) |
| one full newspaper page (3 strips, 6–9 calls) | 5–29 min | ~2–5 s |

**Volume and price for 300k issues:**
- From 44,872 readings, 48% of issues have at least one flagged region (0.74 crops per issue on average). That is
  about 220k crops for 300k issues.
- **Paddle on the located crops:**
  - 220k crops is about 15–30 A100-hours, roughly **$30–75** of rented GPU time.
  - The Haiku parser on the 144k flagged issues is about **$300**.
  - Compare the reader lanes at ~$0.08 a flagged issue, about **$11.5k**.
- **Full-page screening of all 300k issues:**
  - About 2M pages, roughly 1,000 A100-hours (**~$2k**).
  - Not affordable on CPU at all.
- **Free options:**
  - GitHub Actions CPU (no AMX, so float32 at about 3 min a crop): ~220k crops is about 450 job-days, or 3 weeks at 20
    parallel jobs. Possible only for the crop route, and it would compete with loc_prep for the runners.
  - Kaggle or Colab T4 (~0.5–1 crop/s): 60–120 GPU-hours, so 2–4 weeks of free quota.

## Recommendation

1. **Not a reader replacement.** 89% exact price recovery (23 of 40 issues ≥95%) against 99% between two readers is
   too far apart for the price panel.
2. **Hybrid second reading.** Run Paddle + Haiku on the crops of every flagged issue and compare with the vision
   reading.
   - Where they agree (about half of issues here), accept it as an independent check at roughly $0.002.
   - Where they disagree, use a vision second reading.
   - This replaces most of the paid second readings and audits all issues, not 1 in 50.
3. **Locating and screening pilot on GPU.** The biggest error source is locating, and Paddle's text is cleaner for the
   locator.
   - Pilot full-page Paddle on a rented GPU or a Kaggle T4.
   - Target issues called empty in paper-decades that print local markets, plus pages without LoC OCR.
   - Measure recall against the second-reading quarter-page finds before adopting it.
   - Keep LoC OCR for everything else.
   - Pad crops more across (Wichita failure) if Paddle text is used for transcription.
4. Keep using the transformers route with `use_cache=True` and bf16. vLLM on a GPU is the documented fast path.

## Files

- **Scripts** in `scripts/paddle_test/`:
  - `pairs.py`, `make_sample.py`: sample;
  - `fetch.py`: crops, ALTO and pages via the shared LoC limiter;
  - `paddle_ocr.py`: OCR;
  - `page_strips.py`: full-page strips;
  - `loc_text.py`: LoC text in the same boxes;
  - `parse_rows.py`: Haiku parser;
  - `evaluate.py`, `screen_eval.py`: scoring.
- **Outputs** in `output/paddle_test/`:
  - `summary.json`, `per_issue.json`, `screen.json`;
  - `sample.json`;
  - Paddle and LoC texts: `paddle_crops.jsonl`, `paddle_pages.jsonl`, `loc_text.jsonl`;
  - parsed rows: `parsed_*.jsonl`.
- Images and the model were scratch and have been deleted. They can be re-fetched with the scripts.
