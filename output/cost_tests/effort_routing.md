# Effort levels, size routing and a completeness re-read for single-shot local-market readers (2026-12-09)

Owner's hypothesis: most reader errors are omissions (rows not entered), not misreads; Opus's advantage may come from
thinking longer rather than seeing better; big crops with many items need more thinking, so route big issues to
more effort (or Opus). Tested on the 13 adjudicated issues (`adjudication.md`) and on 16 new validation issues
(1880s-1910s) whose two production readers agree.

Script: `scripts/experiments/effort_routing.py` (run / nudge / score / tables / size_table / select / pick /
prepare_val). Per-arm, per-issue scores, sizes, completeness checks and every reply: `effort_routing_results.json`.
Validation issues and their quasi-reference: `effort_routing_val/`.

## Headline (for the switch to Sonnet single-shot)

- **Use Sonnet at `--effort medium` (or low). Higher effort buys nothing.** On the 13 + 16 issues (730 reference rows,
  content scoring) every Sonnet and Opus effort level lands within ±4 rows of the others:

  | model / effort | runs | main /225 | validation /505 | pooled /730 | $/issue (main / val) | thinking tok/issue (val) |
  |---|---|---|---|---|---|---|
  | Sonnet low | 1 + 2 | 212 | 480, 481 | ~693 (94.9%) | 0.022 / 0.027 | ~490 |
  | **Sonnet medium** | 3 + 2 | 214, 215, 214 | 484, 484 | **~698 (95.6%)** | **0.021 / 0.029** | ~970 |
  | Sonnet high | 2 + 2 | 212, 210 | 483, 480 | ~693 (94.9%) | 0.023 / 0.037 | ~1840 |
  | Sonnet xhigh | 1 + 2 | 216 | 482, 485 | ~700 (95.8%) | 0.039 / 0.061 | ~4200 |
  | Opus low | 1 + 1 | 214 | 482 | 696 | 0.050 / 0.061 | 417 |
  | Opus medium | 1 + 1 | 210 | 486 | 696 | 0.062 / 0.064 | 1466 |
  | Opus high | 1 + 1 | 213 | 485 | 698 | 0.051 / 0.076 | 2011 |
  | Haiku medium | 1 + 1 | 211 | **321** | 532 | 0.0035 / 0.0053 | 7182 |

  Production Opus lean: 219/225 adjudicated (same main set, earlier scorer; it fetches extra zooms itself), $0.072.
- **Higher effort does not cut misses on big issues.** Big issues (>= 30 reference rows, 11 of 25 with local rows):
  missed 2.6% for Sonnet medium, 2.7% high, 3.2% xhigh, 3.5% low; Opus 2.4-2.7% at every effort. Thinking tokens
  rise 4x from medium to xhigh with no gain.
- **The owner is right that what is lost is mostly rows, not digits, but the rows are not lost by under-thinking:**
  - **Input gaps (the largest content loss, the same for every model and effort).** 5 of the ~6 rows every arm
    misses on the main set and 11 of the ~14 on the validation set lie outside the pre-fetched zooms: Ravenna's top
    lines (above y 0.757), the top of the Hillsboro table (y 0.06-0.104), and the head of Canton's "Retail Prices"
    (p7 y 0.388-0.421, a gap between two zooms). Beyond these shared rows, each run misses only 0-7 rows of 730.
    **Fix: pad zooms and close small gaps between zooms on a page (prefetch_zooms.py), not more effort.**
  - **Format failures (the largest strict loss, Sonnet only).** Sonnet's replies as written score 147-214/225 and
    438-476/505. Most of it comes back with deterministic repairs (content column):
    - Sonnet writes the **image number as page_seq** (`P 1`, `R 1` for an image of page 3) in every run at every
      effort; Opus never. Share of reports with a wrong page: low 28-71%, medium 17-46%, high 9-37%, xhigh 9-23%
      (main / validation). This is the one thing effort improves, and a deterministic repair removes it entirely.
      Rows on the wrong page are lost by any box-based step.
    - TAB shifts (section/commodity/grade one field off; bbox written with TABs), an inverted bbox, rows without
      commodity: 1 invalid file per 13-16 issues per run, even after one validator retry.
    - Bboxes a few lines off the printed report (box mapping alone lost whole local reports; the scorer matches rows
      wherever they are).
  - Misreads: 2-11 rows per run of 730, no trend with effort.
- **Completeness re-read: not worth it.** The OCR check (rows vs OCR price lines inside the reader's boxes, and OCR
  price lines in zooms outside every box) flags 2-6 issues per run, mostly false alarms (ads, distant tables, an issue
  with no local report). Re-reading flagged issues (+$0.001-0.009/issue) changed 0-2 rows per run; a forced re-read of
  every issue (+$0.027/issue, doubling Sonnet's cost) gained 0 on main and +1 on validation, and one re-read reply was
  unparseable. Its one real catch: Sonnet runs that skipped the Tama City lumber list re-read it (+22 rows), which
  matters only if lumber lists are in scope. A re-read cannot fix input gaps (the rows are not in the images).
- **Routing by size: no rule helps.** Size predictors that are known before reading (crops, Mpx) hardly track report
  size (Spearman with reference rows 0.18-0.20); OCR price tokens/lines track it (0.63-0.68) but no model x effort does
  better on big issues than Sonnet medium. The only size effect is **Haiku**, which is fine on small issues (main
  set 211/225 content, $0.0035) and collapses on big ones (29.6% of big-issue rows missed; 5 invalid files of 16;
  whole 60-88-row reports dropped). A Haiku-small / Sonnet-big rule would save about $0.02 on small issues, but the
  13-issue main set has too few small issues with prices to trust it; not recommended without a larger test.

## Recommendation for the Sonnet single-shot production reader
1. `--effort medium`. Low is about as good on content and a little cheaper, but writes the wrong page on most
   reports and had the most misreads (11 in one validation run); medium had the lowest variance. Do not route by
   size; do not use high/xhigh.
2. **Validator rule + repair for page_seq**: every R line's page_seq must be a page shown in the images; if it is not,
   map it by the bbox (the image whose box holds the report centre) or by image number k -> image k's page, or send it
   back. Without this, 17-46% of Sonnet medium's reports in these tests carry the wrong page.
3. Keep `local_tsv_fix` (TAB re-alignment) and the bbox-with-TABs / inverted-bbox repairs before validation, plus one
   retry.
4. Spend on inputs instead: pad pre-fetched zooms (a few lines above and below) and merge or bridge zooms whose gap on
   a page is small. That recovers the rows every reader misses (~2% of rows here).
5. No completeness re-read. If lumber/building-material dealer lists are in scope, say so in the prompt rather than
   re-reading.

Cost at 288,419 issues: Sonnet medium about $0.024-0.029 an issue = **$7-8k**, against $20.8k for Opus lean;
xhigh would double it for nothing.

## Set-up
- **Reader**: `no_local_call.py`'s prompt and message (copied from the claude/adjudicate-cheap work in progress):
  every market report is transcribed with its market town, no local/distant decision; one message with all
  pre-fetched zooms, `--tools ""`; only `--model` and `--effort` change; one automatic retry with the validator's
  errors if the reply is invalid (counted in $/issue). The 3 Sonnet medium, 1 Opus medium and 1 Haiku medium runs on
  the main set are no_local_call.py's own runs (same prompt and command), imported.
- **Main set**: the 13 issues of `cheap_models.md` (inputs `combined_prod`), adjudicated reference of
  `adjudication.md` (225 local rows; 247 with the Tama City lumber list).
- **Validation set** (`effort_routing_val/`): of the 1,167 queue-state issues with a replicate (`_R`) where both
  readers give local rows, those where the readers agree on >= 95% of rows; seeded draw of 2 big (>= 30 agreed rows) +
  2 small (5-29) per decade 1880s, 1890s, 1900s, 1910s = 16 issues, 505 rows. Readers were mostly GPT-6.1 (codex
  lanes) and Claude lanes. Quasi-reference = the rows both agree on (canonical digits + label), in reader A's report
  layout. Inputs rebuilt with prelocate.py + prefetch_zooms.prefetch (as the feeder does; LoC rate-limited fetcher).
- **Scoring (local/distant ignored)**:
  - *strict* = the reply as written, no_local_call.py's scorer (rows mapped to reference local reports by page + box
    overlap or market name; an invalid file scores 0).
  - *content* (the headline) = repaired reply: an invalid reply goes through `openweight_test.local_tsv_fix`, bbox
    TABs and inverted boxes fixed, page_seq repaired as in recommendation 2; then every reference row is matched
    against **every** transcribed row (exact; label split; same digits with labels that differ only by a
    section/unit word, word order or a typo). Misreads (same label, other price) and extras are counted only among
    rows not in a report that maps to a reference distant report.
- Spend: $12.63 of new calls (main $2.69, validation $8.25, re-reads $1.69), plus $1.66 of imported runs.

## Tables

### Main set: 13 issues, 225 adjudicated local rows (lumber list out of scope)
| model | effort | run | strict matched | content matched | misread (differ) | missed | extra | invalid files (strict) | page numbers repaired | $/issue | output tok/issue | thinking tok/issue |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku | medium | 1 | 192/225 | **211** | 8 | 6 | 1 | 2 | 0 | 0.0035 | 5637 | 4426 |
| opus | low | 1 | 214/225 | **214** | 5 | 6 | 0 | 0 | 0 | 0.0497 | 1225 | 345 |
| opus | medium | 1 | 209/225 | **210** | 9 | 6 | 1 | 0 | 0 | 0.0623 | 1818 | 848 |
| opus | high | 1 | 213/225 | **213** | 6 | 6 | 1 | 0 | 0 | 0.0507 | 2094 | 1188 |
| sonnet | low | 1 | 193/225 | **212** | 8 | 5 | 0 | 0 | 8 | 0.0218 | 1095 | 186 |
| sonnet | medium | 1 | 184/225 | **214** | 6 | 5 | 0 | 1 | 10 | 0.0260 | 1319 | 501 |
| sonnet | medium | 2 | 214/225 | **215** | 4 | 6 | 1 | 0 | 5 | 0.0193 | 1468 | 490 |
| sonnet | medium | 3 | 194/225 | **214** | 5 | 6 | 1 | 0 | 10 | 0.0162 | 1339 | 503 |
| sonnet | high | 1 | 147/225 | **212** | 6 | 7 | 3 | 1 | 8 | 0.0239 | 2109 | 1150 |
| sonnet | high | 2 | 191/225 | **210** | 9 | 6 | 1 | 0 | 11 | 0.0227 | 2046 | 1049 |
| sonnet | xhigh | 1 | 191/225 | **216** | 2 | 7 | 3 | 0 | 7 | 0.0385 | 3317 | 2223 |

With the Tama City lumber list in scope (247 rows): strict | content | misread | missed | extra
| model | effort | run | strict | content | misread | missed | extra |
|---|---|---|---|---|---|---|---|
| haiku | medium | 1 | 212/247 | **231**/247 | 8 | 8 | 3 |
| opus | low | 1 | 231/247 | **231**/247 | 5 | 11 | 5 |
| opus | medium | 1 | 209/247 | **210**/247 | 9 | 28 | 1 |
| opus | high | 1 | 233/247 | **233**/247 | 6 | 8 | 3 |
| sonnet | low | 1 | 193/247 | **212**/247 | 8 | 27 | 0 |
| sonnet | medium | 1 | 184/247 | **214**/247 | 6 | 27 | 0 |
| sonnet | medium | 2 | 236/247 | **237**/247 | 4 | 6 | 1 |
| sonnet | medium | 3 | 215/247 | **235**/247 | 5 | 7 | 2 |
| sonnet | high | 1 | 168/247 | **233**/247 | 6 | 8 | 4 |
| sonnet | high | 2 | 211/247 | **230**/247 | 9 | 8 | 3 |
| sonnet | xhigh | 1 | 212/247 | **237**/247 | 2 | 8 | 4 |

### Validation set: 16 issues, 505 rows both production readers agree on
| model | effort | run | strict matched | content matched | misread (differ) | missed | extra | invalid files (strict) | page numbers repaired | $/issue | output tok/issue | thinking tok/issue |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku | medium | 1 | 193/505 | **321** | 33 | 151 | 27 | 5 | 0 | 0.0053 | 9328 | 7182 |
| opus | low | 1 | 481/505 | **482** | 9 | 14 | 4 | 0 | 0 | 0.0607 | 1859 | 417 |
| opus | medium | 1 | 485/505 | **486** | 7 | 12 | 5 | 0 | 0 | 0.0642 | 2914 | 1466 |
| opus | high | 1 | 474/505 | **485** | 7 | 13 | 26 | 0 | 0 | 0.0762 | 3515 | 2011 |
| sonnet | low | 1 | 438/505 | **480** | 11 | 14 | 8 | 0 | 41 | 0.0287 | 1925 | 501 |
| sonnet | low | 2 | 463/505 | **481** | 6 | 18 | 11 | 0 | 37 | 0.0244 | 2098 | 485 |
| sonnet | medium | 1 | 465/505 | **484** | 6 | 15 | 10 | 1 | 21 | 0.0283 | 2482 | 1003 |
| sonnet | medium | 2 | 461/505 | **484** | 7 | 14 | 14 | 0 | 26 | 0.0300 | 2764 | 942 |
| sonnet | high | 1 | 448/505 | **483** | 8 | 14 | 12 | 0 | 6 | 0.0349 | 3262 | 1732 |
| sonnet | high | 2 | 476/505 | **480** | 11 | 14 | 13 | 0 | 9 | 0.0401 | 3703 | 1951 |
| sonnet | xhigh | 1 | 453/505 | **482** | 8 | 15 | 15 | 0 | 7 | 0.0567 | 5274 | 3777 |
| sonnet | xhigh | 2 | 462/505 | **485** | 6 | 14 | 11 | 0 | 5 | 0.0662 | 6382 | 4605 |

### Miss rate vs size (content scoring, both sets, runs pooled; issues with no local rows left out)
Spearman(ref_rows, crops) over 25 issues with local rows: 0.20
Spearman(ref_rows, mpx) over 25 issues with local rows: 0.18
Spearman(ref_rows, ocr_price_tokens) over 25 issues with local rows: 0.68
Spearman(ref_rows, ocr_price_lines) over 25 issues with local rows: 0.63


big = ref rows >= 30: 11 big, 14 small issues
| model | effort | runs | small: missed | small: misread | small rows | big: missed | big: misread | big rows | big: missed % | $/issue |
|---|---|---|---|---|---|---|---|---|---|---|
| haiku | medium | {'main': 1, 'val': 1} | 6 | 4 | 220 | 151 | 37 | 510 | 29.6 | 0.0044 |
| opus | low | {'main': 1, 'val': 1} | 6 | 4 | 220 | 14 | 10 | 510 | 2.7 | 0.0552 |
| opus | medium | {'main': 1, 'val': 1} | 6 | 7 | 220 | 12 | 9 | 510 | 2.4 | 0.0633 |
| opus | high | {'main': 1, 'val': 1} | 6 | 6 | 220 | 13 | 7 | 510 | 2.5 | 0.0634 |
| sonnet | low | {'main': 1, 'val': 2} | 5 | 5 | 331 | 32 | 20 | 904 | 3.5 | 0.0250 |
| sonnet | medium | {'main': 3, 'val': 2} | 17 | 9 | 549 | 29 | 19 | 1136 | 2.6 | 0.0240 |
| sonnet | high | {'main': 2, 'val': 2} | 13 | 12 | 440 | 28 | 22 | 1020 | 2.7 | 0.0304 |
| sonnet | xhigh | {'main': 1, 'val': 2} | 7 | 2 | 331 | 29 | 14 | 904 | 3.2 | 0.0538 |


big = OCR price lines >= 50: 9 big, 16 small issues
| model | effort | runs | small: missed | small: misread | small rows | big: missed | big: misread | big rows | big: missed % | $/issue |
|---|---|---|---|---|---|---|---|---|---|---|
| haiku | medium | {'main': 1, 'val': 1} | 23 | 23 | 333 | 134 | 18 | 397 | 33.8 | 0.0044 |
| opus | low | {'main': 1, 'val': 1} | 8 | 4 | 333 | 12 | 10 | 397 | 3.0 | 0.0552 |
| opus | medium | {'main': 1, 'val': 1} | 8 | 7 | 333 | 10 | 9 | 397 | 2.5 | 0.0633 |
| opus | high | {'main': 1, 'val': 1} | 8 | 6 | 333 | 11 | 7 | 397 | 2.8 | 0.0634 |
| sonnet | low | {'main': 1, 'val': 2} | 12 | 6 | 497 | 25 | 19 | 738 | 3.4 | 0.0250 |
| sonnet | medium | {'main': 3, 'val': 2} | 24 | 6 | 835 | 22 | 22 | 850 | 2.6 | 0.0240 |
| sonnet | high | {'main': 2, 'val': 2} | 18 | 11 | 666 | 23 | 23 | 794 | 2.9 | 0.0304 |
| sonnet | xhigh | {'main': 1, 'val': 2} | 12 | 2 | 497 | 24 | 14 | 738 | 3.3 | 0.0538 |

### Per issue, main set (content: missed/misread; strict missed in brackets when different, I = invalid file)
| issue | crops | Mpx | OCR price tokens | OCR price lines | ref rows | H medium 1 | O low 1 | O medium 1 | O high 1 | S low 1 | S medium 1 | S medium 2 | S medium 3 | S high 1 | S high 2 | S xhigh 1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sn84024207_18700526e1 | 3 | 2.28 | 23 | 20 | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84027183_18700414e1 | 3 | 2.67 | 63 | 44 | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn85038121_18700421e1 | 1 | 0.78 | 3 | 2 | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn87075001_18700114e1 | 1 | 0.59 | 24 | 16 | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84028490_18700713e1 | 1 | 1.16 | 8 | 7 | 6 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 (6) |
| sn83035595_18701230e1 | 2 | 3.17 | 23 | 19 | 11 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 (I11) | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84024207_18700113e1 | 4 | 3.16 | 54 | 37 | 18 | 0/0 (I18) | 0/2 | 0/6 | 0/3 | 0/1 | 0/2 | 0/1 | 0/1 | 0/1 | 0/3 (1) | 0/0 |
| sn83035083_18700113e1 | 2 | 2.14 | 67 | 48 | 24 | 5/2 | 5/1 | 5/1 | 5/1 | 5/1 (24) | 5/1 (24) | 6/0 | 5/0 (24) | 5/1 (24) | 5/1 (24) | 5/1 (24) |
| sn87058333_18700825e1 | 2 | 1.74 | 72 | 45 | 24 | 0/2 | 0/0 | 0/0 | 0/2 | 0/3 (1) | 0/0 | 0/0 | 1/1 | 1/2 (3) | 1/2 (3) | 1/1 |
| sn83035174_18700413e1 | 3 | 2.57 | 127 | 103 | 26 | 1/0 | 1/1 | 1/0 | 1/0 | 0/0 | 0/1 | 0/1 (1) | 0/1 | 1/0 | 0/2 | 1/0 |
| sn85038121_18700120e1 | 2 | 1.57 | 66 | 52 | 30 | 0/3 | 0/1 | 0/2 | 0/0 | 0/2 | 0/2 (2) | 0/2 (2) | 0/2 | 0/2 | 0/1 | 0/0 |
| sn82015486_18700113e1 | 1 | 0.95 | 56 | 22 | 40 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84027239_18700223e1 | 1 | 2.09 | 45 | 29 | 46 | 0/1 (1) | 0/0 | 0/0 | 0/0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 (I46) | 0/0 | 0/0 |

### Per issue, validation set
| issue | crops | Mpx | OCR price tokens | OCR price lines | ref rows | H medium 1 | O low 1 | O medium 1 | O high 1 | S low 1 | S low 2 | S medium 1 | S medium 2 | S high 1 | S high 2 | S xhigh 1 | S xhigh 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sn84038095_19080916e1 | 1 | 1.0 | 6 | 2 | 5 | 0/0 (I5) | 0/0 | 0/0 | 0/0 | 0/0 (5) | 0/0 (5) | 0/0 (5) | 0/0 (5) | 0/0 | 0/0 | 0/0 | 0/0 |
| 2018270203_18980715e1 | 2 | 1.64 | 10 | 9 | 8 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn87057928_18980721e1 | 2 | 2.05 | 64 | 35 | 8 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn87058308_18861125e1 | 1 | 1.61 | 94 | 53 | 9 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 (9) | 0/0 (9) | 0/0 (I9) | 0/0 (9) | 0/0 (9) | 0/0 | 0/0 | 0/0 |
| sn86053634_18800616e1 | 1 | 0.69 | 42 | 29 | 14 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84038306_19050719e1 | 1 | 0.67 | 28 | 19 | 18 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn96076776_19150521e1 | 1 | 1.03 | 28 | 22 | 21 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn84028262_19180920e1 | 1 | 0.8 | 21 | 17 | 28 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| sn85026421_18810421e1 | 3 | 2.93 | 131 | 69 | 31 | 2/0 | 0/0 | 0/0 | 0/0 | 1/0 | 1/0 | 1/0 | 1/0 | 1/1 | 0/1 | 1/0 | 0/1 |
| sn85038161_19130619e1 | 1 | 0.74 | 46 | 26 | 31 | 18/7 (21) | 3/1 | 3/0 | 3/0 | 3/0 | 4/0 | 4/0 | 3/0 | 3/0 (9) | 3/0 | 3/0 (31) | 3/0 (8) |
| sn85038161_19130717e1 | 2 | 1.23 | 72 | 43 | 31 | 0/11 (I31) | 0/0 | 0/0 | 0/0 (3) | 0/0 | 0/0 | 0/0 (2) | 0/0 | 0/0 | 0/1 | 0/0 | 0/0 |
| sn87076843_18961121e1 | 2 | 1.44 | 160 | 112 | 31 | 0/2 | 0/2 | 0/2 | 0/3 | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 | 0/3 | 0/3 | 0/2 |
| sn85032575_18841219e1 | 1 | 1.83 | 87 | 60 | 43 | 0/6 (I43) | 0/3 (3) | 0/3 (1) | 0/1 (1) | 0/2 (5) | 1/2 (2) | 0/3 (5) | 0/2 (4) | 0/3 (6) | 1/3 (6) | 1/2 | 0/2 |
| sn84028297_18951128e1 | 5 | 3.74 | 210 | 123 | 62 | 60/0 (I62) | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 1/0 |
| sn84028490_19061228e1 | 2 | 1.53 | 216 | 152 | 77 | 9/6 (I77) | 1/2 (2) | 0/2 | 0/1 | 0/2 | 3/1 (6) | 1/1 | 0/3 (9) | 0/2 | 0/3 | 0/2 | 0/1 |
| sn84028490_19071126e1 | 3 | 2.69 | 179 | 99 | 88 | 62/1 | 10/1 | 9/0 | 10/2 | 10/5 (11) | 9/1 | 9/0 | 10/0 | 10/0 | 10/0 | 10/1 (11) | 10/0 |

### Completeness re-read
Check: OCR price lines (ALTO lines with a price-like token) inside the pre-fetched zooms. Flag *thin* if the reply's
rows < 0.75 x the OCR price lines inside its report boxes - 2; flag *uncovered* if >= max(8, 30%) of the OCR price
lines lie outside every report box. Re-read = same images + the first reply + "you returned N rows; the OCR finds
about M price lines (K outside every report box you gave); list every printed price line ... reply with the COMPLETE
lines". An invalid re-read is discarded. "forced" = every issue re-read, flagged or not.

| run | issues re-read | forced | content matched | missed | misread | extra | added $/issue | lumber in |
|---|---|---|---|---|---|---|---|---|
| main/opus_low_r1 | re-read 2 | forced False | 214 -> 214 | missed 6 -> 6 | differ 5 -> 5 | extra 0 -> 0 | +$0.0019/issue | lumber in: 231 -> 231
| main/opus_medium_r1 | re-read 3 | forced False | 210 -> 210 | missed 6 -> 6 | differ 9 -> 9 | extra 1 -> 1 | +$0.0052/issue | lumber in: 210 -> 210
| main/sonnet_low_r1 | re-read 4 | forced False | 212 -> 214 | missed 5 -> 5 | differ 8 -> 6 | extra 0 -> 0 | +$0.0042/issue | lumber in: 212 -> 234
| main/sonnet_medium_r1 | re-read 4 | forced False | 214 -> 216 | missed 5 -> 5 | differ 6 -> 4 | extra 0 -> 0 | +$0.0043/issue | lumber in: 214 -> 237
| main/sonnet_medium_r2 | re-read 3 | forced False | 215 -> 215 | missed 6 -> 6 | differ 4 -> 4 | extra 1 -> 1 | +$0.0028/issue | lumber in: 237 -> 237
| main/sonnet_medium_r3 | re-read 13 | forced True | 214 -> 214 | missed 6 -> 5 | differ 5 -> 6 | extra 1 -> 1 | +$0.0262/issue | lumber in: 235 -> 235
| main/sonnet_high_r2 | re-read 2 | forced False | 210 -> 210 | missed 6 -> 6 | differ 9 -> 9 | extra 1 -> 1 | +$0.0013/issue | lumber in: 230 -> 230
| val/sonnet_low_r1 | re-read 6 | forced False | 480 -> 480 | missed 14 -> 14 | differ 11 -> 11 | extra 8 -> 8 | +$0.0093/issue |
| val/sonnet_low_r2 | re-read 5 | forced False | 481 -> 480 | missed 18 -> 19 | differ 6 -> 6 | extra 11 -> 12 | +$0.0073/issue |
| val/sonnet_medium_r1 | re-read 16 | forced True | 484 -> 485 | missed 15 -> 14 | differ 6 -> 6 | extra 10 -> 11 | +$0.0268/issue |
| val/sonnet_medium_r2 | re-read 4 | forced False | 484 -> 483 | missed 14 -> 14 | differ 7 -> 8 | extra 14 -> 14 | +$0.0076/issue |
| val/sonnet_high_r1 | re-read 4 | forced False | 483 -> 483 | missed 14 -> 14 | differ 8 -> 8 | extra 12 -> 12 | +$0.0085/issue |
| val/sonnet_high_r2 | re-read 4 | forced False | 480 -> 480 | missed 14 -> 14 | differ 11 -> 11 | extra 13 -> 13 | +$0.0086/issue |

## Caveats
- The main set is 13 issues of 1870; the validation reference is two readers' agreement, not truth (errors both
  readers share are invisible; issues where they disagreed were left out, which favours clean issues). Both sets
  give the same picture.
- 1-3 runs per arm. Run-to-run spread of Sonnet content scores is about ±3 rows per set; the differences between
  effort levels are inside it.
- Content scoring credits rows that production would lose without the repairs in recommendations 2-3; those repairs
  are deterministic but not yet in production code.
- The re-read nudge is one wording; a re-read focused on a named missing region (e.g. "the table at y 0.38-0.42")
  was not tried, because the misses are outside the images.
