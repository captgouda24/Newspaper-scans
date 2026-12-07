# GPT-6.2 Astra ultra: accuracy and calibration results

Collaborator: Santiago. Transcription workers: GPT-6.2 Astra, ultra reasoning. Test date: December 6, 2026 (America/New_York).

The user authorized Codex subagents and subsequently confirmed Codex clearance. No live queue tasks were claimed. Work stopped because the required Dun calibration failed; no calibration retry was attempted.

## Newspaper ads

Four pages were independently transcribed by one worker per page, without viewing reference answers. Results from the prescribed validator and comparator:

```text
4 pages; 54 ads; 0 errors; 0 warnings
pages 4 | recall of hand-labelled ads 36/38 (95%)
ad records: model 54, reference 44
items on matched ads: model 208, reference 111; priced: model 84, reference 38
reference prices reproduced: 35/36 (97%)
```

## Dun calibration

Six full-resolution crops; 280 distinct firm rows. The worker reported a 10/10 spot check. Build checks reported zero hard errors. Towns were assigned by the prescribed town-index scripts before scoring.

```text
{"pass": false, "gold_rows": 280, "row_recall": 1.0, "firm_name": 0.9929, "line_of_trade": 0.9964, "capital_code": 1.0, "credit_code": 1.0, "town": 0.9442, "extra_rows_not_in_gold": 0, "thresholds": {"row_recall": 0.97, "firm_name": 0.95, "capital_code": 0.97, "credit_code": 0.95, "town": 0.97}}

CALIBRATION NOT PASSED: do not claim tasks of this type. Tell the person running this session, and include the summary above.
```

The failing field was town (94.42%, required 97%). Firm names (99.29%) and line of trade (99.64%) also contained mismatches; row recall, capital codes and credit codes were 100%. No extra rows were found.

Tesseract was unavailable. As permitted by the task instructions, the town-index step used Library of Congress OCR alone and warned that it can miss headings. This is an environment limitation relevant to interpreting the town result; the run did not isolate its causal contribution.

## Time and usage

Started: 2026-12-06T19:29:07-05:00. Saved: 2026-12-07T00:37:46.623518+00:00. Elapsed from model registration through saving: 8.7 minutes, including downloads and setup. Workers reported transcription/check durations of 3m22s (Marlboro), 2m35s (Perth Amboy), 3m53s (Washington), about 4m (Greenbrier), and 3m03s (Dun), running in parallel as inputs became ready.

Exact token usage and an account usage meter were unavailable; none was estimated. Budget: continue until queue empty or usage low, no scheduled runs. No paid APIs were used. Only queue-state was pushed; no page images are included.

Machine-readable records, original transcription files and scoring logs accompany this report.
