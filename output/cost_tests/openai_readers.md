# Codex readers for local market prices

## Status

The fresh ChatGPT device sign-in resolved the HTTP 401. The headless probe and first real arm completed on Codex CLI 0.172.0-alpha.2 and Python 3.12.14, based on `claude/adjudicate-cheap` at `5ccd1d5a023157d1b415bd7a328f237e161729dd`. All 13 input manifests and crops were prepared with the repository helpers. No paid API or production queue was used.

<!-- measured-results:start -->

| Arm | Issues | Matched excluding lumber | Matched including lumber | Differ / missed / extra / invalid | Weekly points observed | Weekly %/issue | Issues/week | Matched rows/week | Seconds/issue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `completeness_gpt-6.1-terra_low_single_r1` | 2 | 28/30 | 28/30 | 2 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 10.2 |
| `completeness_gpt-6.1-terra_xhigh_single_r1` | 2 | 28/30 | 28/30 | 2 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 17.6 |
| `gpt-5.6-luna_high_single_r1` | 3 | 47/96 | 47/96 | 9 / 40 / 0 / 1 | 0.0 | unresolved | unresolved | unresolved | 143.5 |
| `gpt-5.6-luna_low_single_r1` | 3 | 38/96 | 38/96 | 1 / 57 / 0 / 2 | 0.0 | unresolved | unresolved | unresolved | 62.5 |
| `gpt-5.6-luna_medium_single_r1` | 3 | 46/96 | 46/96 | 9 / 41 / 1 / 1 | 0.0 | unresolved | unresolved | unresolved | 72.1 |
| `gpt-5.6-luna_xhigh_single_r1` | 3 | 24/96 | 24/96 | 6 / 66 / 0 / 2 | 0.0 | unresolved | unresolved | unresolved | 240.3 |
| `gpt-6-astra_high_single_r1` | 3 | 92/96 | 92/96 | 4 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 42.9 |
| `gpt-6-astra_low_single_r1` | 3 | 93/96 | 93/96 | 3 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 30.8 |
| `gpt-6-astra_medium_single_r1` | 13 | 211/225 | 227/247 | 9 / 5 / 1 / 0 | 1.0 | unresolved | unresolved | unresolved | 26.0 |
| `gpt-6-astra_xhigh_single_r1` | 3 | 93/96 | 93/96 | 2 / 1 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 100.6 |
| `gpt-6-luna_high_single_r1` | 3 | 61/96 | 61/96 | 9 / 26 / 0 / 1 | 0.0 | unresolved | unresolved | unresolved | 80.3 |
| `gpt-6-luna_low_single_r1` | 3 | 85/96 | 85/96 | 11 / 0 / 19 / 0 | 0.0 | unresolved | unresolved | unresolved | 29.2 |
| `gpt-6-luna_medium_single_r1` | 3 | 84/96 | 84/96 | 11 / 1 / 21 / 0 | 0.0 | unresolved | unresolved | unresolved | 27.6 |
| `gpt-6-luna_xhigh_single_r1` | 3 | 84/96 | 84/96 | 11 / 1 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 171.3 |
| `gpt-6-sol_high_single_r1` | 3 | 88/96 | 88/96 | 7 / 1 / 0 / 0 | 1.0 | unresolved | unresolved | unresolved | 52.3 |
| `gpt-6-sol_low_single_r1` | 3 | 90/96 | 90/96 | 5 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 30.6 |
| `gpt-6-sol_medium_single_r1` | 3 | 89/96 | 89/96 | 5 / 2 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 44.4 |
| `gpt-6-sol_xhigh_single_r1` | 3 | 89/96 | 89/96 | 6 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 62.0 |
| `gpt-6.1-sol_high_single_r1` | 3 | 92/96 | 92/96 | 3 / 1 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 54.2 |
| `gpt-6.1-sol_low_single_r1` | 3 | 91/96 | 91/96 | 5 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 36.7 |
| `gpt-6.1-sol_medium_single_r1` | 13 | 207/225 | 223/247 | 13 / 5 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 27.9 |
| `gpt-6.1-sol_xhigh_single_r1` | 3 | 93/96 | 93/96 | 2 / 1 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 110.0 |
| `gpt-6.1-terra_high_single_r1` | 3 | 93/96 | 93/96 | 3 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 26.8 |
| `gpt-6.1-terra_low_single_r1` | 13 | 212/225 | 234/247 | 7 / 6 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 16.7 |
| `gpt-6.1-terra_low_single_r2` | 13 | 213/225 | 231/247 | 6 / 6 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 16.8 |
| `gpt-6.1-terra_low_single_r3` | 13 | 195/225 | 212/247 | 5 / 25 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 16.4 |
| `gpt-6.1-terra_medium_single_r1` | 3 | 91/96 | 91/96 | 4 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 23.2 |
| `gpt-6.1-terra_xhigh_single_r1` | 13 | 213/225 | 229/247 | 6 / 6 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 24.7 |
| `gpt-6.1-terra_xhigh_single_r2` | 13 | 213/225 | 228/247 | 6 / 6 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 25.8 |
| `gpt-6.1-terra_xhigh_single_r3` | 13 | 214/225 | 228/247 | 5 / 6 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 25.2 |
| `gpt-6.2-astra_high_single_r1` | 3 | 94/96 | 94/96 | 1 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 50.3 |
| `gpt-6.2-astra_low_single_r1` | 13 | 211/225 | 225/247 | 9 / 5 / 1 / 0 | 0.0 | unresolved | unresolved | unresolved | 26.9 |
| `gpt-6.2-astra_medium_single_r1` | 13 | 214/225 | 231/247 | 6 / 5 / 1 / 0 | 1.0 | unresolved | unresolved | unresolved | 39.0 |
| `gpt-6.2-astra_xhigh_single_r1` | 3 | 93/96 | 93/96 | 2 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 79.5 |
| `gpt-6.2-sol_high_single_r1` | 3 | 93/96 | 93/96 | 2 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 60.5 |
| `gpt-6.2-sol_low_single_r1` | 3 | 92/96 | 92/96 | 4 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 28.8 |
| `gpt-6.2-sol_medium_single_r1` | 3 | 92/96 | 92/96 | 4 / 0 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 37.8 |
| `gpt-6.2-sol_xhigh_single_r1` | 3 | 93/96 | 93/96 | 2 / 1 / 0 / 0 | 0.0 | unresolved | unresolved | unresolved | 86.3 |

A displayed zero is below the meter's resolution, not zero billed usage. See the JSON for per-issue attempts, cached and uncached input, reasoning, differ rows, and input-gap misses.
A separate scanning pipeline ran during the benchmark. If it used the same Codex account, the observed meter points include its activity. Per-arm token and accuracy results are still valid.
- `gpt-6.1-terra_low_single` full-run matches /225: 212, 213, 195. Mean 206.7, sample standard deviation 10.1.
- `gpt-6.1-terra_xhigh_single` full-run matches /225: 213, 213, 214. Mean 213.3, sample standard deviation 0.6.

| Arm | Total input tokens/issue | Cached input tokens/issue | Output tokens/issue | Reasoning tokens/issue |
|---|---:|---:|---:|---:|
| `completeness_gpt-6.1-terra_low_single_r1` | 19066 | 14720 | 367 | 30 |
| `completeness_gpt-6.1-terra_xhigh_single_r1` | 19065 | 14720 | 748 | 418 |
| `gpt-5.6-luna_high_single_r1` | 27649 | 13653 | 7620 | 5882 |
| `gpt-5.6-luna_low_single_r1` | 34063 | 21333 | 3076 | 879 |
| `gpt-5.6-luna_medium_single_r1` | 28262 | 17067 | 3697 | 1700 |
| `gpt-5.6-luna_xhigh_single_r1` | 27848 | 3413 | 12971 | 11136 |
| `gpt-6-astra_high_single_r1` | 18720 | 12288 | 1887 | 852 |
| `gpt-6-astra_low_single_r1` | 18327 | 10581 | 1290 | 256 |
| `gpt-6-astra_medium_single_r1` | 18955 | 12849 | 982 | 269 |
| `gpt-6-astra_xhigh_single_r1` | 18327 | 12288 | 4606 | 3575 |
| `gpt-6-luna_high_single_r1` | 30888 | 16427 | 4124 | 2326 |
| `gpt-6-luna_low_single_r1` | 24331 | 7765 | 1273 | 0 |
| `gpt-6-luna_medium_single_r1` | 24320 | 11648 | 1217 | 0 |
| `gpt-6-luna_xhigh_single_r1` | 25126 | 2389 | 9220 | 7796 |
| `gpt-6-sol_high_single_r1` | 18274 | 12672 | 2683 | 1716 |
| `gpt-6-sol_low_single_r1` | 17879 | 2389 | 1483 | 502 |
| `gpt-6-sol_medium_single_r1` | 18271 | 12672 | 2272 | 1316 |
| `gpt-6-sol_xhigh_single_r1` | 17878 | 4736 | 3226 | 2255 |
| `gpt-6.1-sol_high_single_r1` | 17878 | 12288 | 2499 | 1496 |
| `gpt-6.1-sol_low_single_r1` | 18782 | 12416 | 1310 | 307 |
| `gpt-6.1-sol_medium_single_r1` | 19018 | 12948 | 1175 | 467 |
| `gpt-6.1-sol_xhigh_single_r1` | 18783 | 12416 | 5279 | 4278 |
| `gpt-6.1-terra_high_single_r1` | 18720 | 8192 | 1267 | 307 |
| `gpt-6.1-terra_low_single_r1` | 18771 | 13410 | 707 | 8 |
| `gpt-6.1-terra_low_single_r2` | 18954 | 14720 | 696 | 5 |
| `gpt-6.1-terra_low_single_r3` | 18954 | 13214 | 680 | 0 |
| `gpt-6.1-terra_medium_single_r1` | 18722 | 12288 | 1078 | 99 |
| `gpt-6.1-terra_xhigh_single_r1` | 18681 | 13036 | 1124 | 442 |
| `gpt-6.1-terra_xhigh_single_r2` | 18954 | 13588 | 1203 | 515 |
| `gpt-6.1-terra_xhigh_single_r3` | 18953 | 13588 | 1178 | 486 |
| `gpt-6.2-astra_high_single_r1` | 20154 | 11776 | 2157 | 1137 |
| `gpt-6.2-astra_low_single_r1` | 20296 | 12337 | 715 | 10 |
| `gpt-6.2-astra_medium_single_r1` | 21874 | 15025 | 906 | 120 |
| `gpt-6.2-astra_xhigh_single_r1` | 20152 | 13952 | 3465 | 2443 |
| `gpt-6.2-sol_high_single_r1` | 19151 | 0 | 2835 | 1832 |
| `gpt-6.2-sol_low_single_r1` | 19150 | 11051 | 1249 | 229 |
| `gpt-6.2-sol_medium_single_r1` | 19149 | 0 | 1662 | 630 |
| `gpt-6.2-sol_xhigh_single_r1` | 19150 | 2859 | 4100 | 3069 |

Cached input is a subset of input, and reasoning is a subset of output. Totals include format retries. These are measured counts, not plan-price estimates.

- Sonnet single, no local call, run 1 under matching report alignment and digit rules: 93/96 on the screen, 185/225 overall. API cost $0.026/issue, not a ChatGPT meter equivalent.
- Sonnet single, no local call, run 2 under matching report alignment and digit rules: 93/96 on the screen, 215/225 overall. API cost $0.019/issue, not a ChatGPT meter equivalent.
- Sonnet single, no local call, run 3 under matching report alignment and digit rules: 93/96 on the screen, 195/225 overall. API cost $0.016/issue, not a ChatGPT meter equivalent.
- Opus lean (re-run) under matching report alignment and digit rules: 93/96 on the screen, 218/225 overall. API cost $0.081/issue, not a ChatGPT meter equivalent.

Held-out validation for `validation_gpt-6.1-terra_low_single_r1` completed 25 of 25 issues with 0 invalid files.
- Stored reading 1: 438/453 price rows matched, 2 local reports with no mapped rows.
- Stored reading 2: 437/454 price rows matched, 2 local reports with no mapped rows.

<!-- measured-results:end -->

The GPT-6.1 Sol medium and all tested GPT-6.2 Sol screens passed format validation on their first attempts. The weekly meter displayed 52% both before and after these arms. This does not establish a zero usage cost. No 5-hour window was returned for this account and request, so the runner checks the weekly budget and treats a CLI rate-limit response as a stop. The single-shot screen, six full-set comparisons, four variance repeats, OCR-triggered rereads, and 25-issue held-out validation are complete.

The lean preflight fails before inference on this managed executor. Nested Codex's sandbox sees its app-server socket directory masked with permissions `000`. A real lean attempt could not write TSV through either shell or file tools. Those attempts are kept locally as infrastructure diagnostics, not scored as reader errors. Single-shot uses attached crops and does not need nested tools. The sweep tests only one arm at a time, with up to three issues from that arm in flight and a single before/after meter measurement for the batch.

## Resume on the account being measured

Use a normal writable Codex CLI home and a dedicated ChatGPT plan session. Finish other activity on that account before measuring. Run a tiny headless text probe first to verify authentication and create a fresh session log with the weekly limit window. Record the 5-hour window when the CLI reports it. Record the advertised vision model IDs and supported effort settings from that login. The CLI tested here did not advertise an image-detail flag in `codex exec --help`.

```sh
codex --version
codex login status
codex -a never exec --sandbox read-only --json -m gpt-6.1-sol \
  -c 'model_reasoning_effort="medium"' 'Reply with OK only.'
python3 scripts/models/market_local_test.py prepare --compact --tsv \
  --dir work/model_tests/market_local/combined_prod
python3 scripts/experiments/openai_readers.py run gpt-6.1-sol medium single --screen
python3 scripts/experiments/openai_readers.py run gpt-6.1-sol medium lean --screen
python3 scripts/experiments/openai_readers.py score
# Or run the full three-issue screen for all advertised vision arms.
python3 scripts/experiments/openai_sweep.py --full
```

The screen is the same three issues as the earlier Opus lean screen. Use a new `--rep` for variance or meter batches. Omit `--screen` to extend the same arm and replicate to all 13 issues without re-reading completed issues. Run one arm at a time and score separately so that readers stay blind. The single arm uses the shared no-local-call prompt, image attachments, a neutral working directory, and a read-only sandbox. It captures JSONL stdout and the final TSV separately. The lean arm uses the production CLI flags with an offline one-issue TSV prompt, workspace access for images and additional zoom fetching, and no queue directory or live work. Thus lean is a test of tool-assisted reading, not a measurement of production lane startup amortized over multiple issues.

Raw attempt records and outputs go under ignored `work/cost_tests/openai/`. A failed CLI call stops the arm. A successful call that produces invalid TSV gets one retry if the meter permits. Inspect incomplete attempts before clearing an item for a retry. The baseline is shared across arms. The runner stops before launching another call when the weekly budget is reached, the weekly meter is missing or has reset, or a reported 5-hour window reaches 99%. If the short window is not reported, the runner continues on the weekly meter and still stops on a CLI rate-limit error. A call already in flight can move the meter past the threshold. The runner records input, cached-input, output, and reasoning counts when available and does not estimate absent counters. It suppresses weekly projections until observed movement reaches three percentage points. For close arms, sum multiple same-window replicates before interpreting rounded meter deltas. The score JSON gives both the brief's accuracy-weighted issues per week and the actual estimate of matched rows per week.

## Tuning and held-out validation

`openai_tuning.py` computes crop pixels and in-crop OCR price-like tokens/lines and compares lower and higher effort on the same full arms when available. `openai_followup.py` applies the completeness reread to the leading two completed full arms and runs held-out confirmation for the leading setting. If the weekly display is below resolution, ranking by uncached-plus-output tokens is only a selection proxy, not a claim about plan charges. The CLI version tested exposes no image-detail setting.

The 25-issue held-out cohort is pinned in `openai_validation_cohort.json` at a read-only queue snapshot. Eligibility requires two stored readings with at least 95% canonical agreement and a local report. The sample spans the 1880s through the 1910s, balances issues above and below 15 rows, and uses distinct titles. Run `openai_validation.py prepare` before the follow-up on a fresh checkout. No reader is given the stored readings.

## Next measurements

Screen the supported model × effort × structure combinations before selecting finalists. Track per-issue crop count and pixel area, OCR price-line proxy, and reference size for the effort and completeness trials. Compare caching from reported cached-input counts and observable meter changes, not assumed token discounts. Validate the winner on separate later-year issues with independent readings before proposing a production change.

The comparison targets are Opus lean at 218–219/225 and Claude Sonnet single at 202–214/225. These existing Claude figures use the earlier strict price scorer and API list prices. Re-score the stored readings with the same canonical price comparison before making direct accuracy claims. API dollars per issue do not establish a ChatGPT plan usage rate.

Offline checks cover the budget gate, normalization and alignment, and the retry/resume path. The scoring-stage reconstruction from the committed adjudication CSV verifies both denominators and the four price corrections.

## Recommendation

Use GPT-6.1 Terra low single-shot as the speed-first pilot, with output validation and explicit monitoring for missing reports. It led the held-out pilot at 438/453 and 437/454 matched rows against the two stored readings, with two local reports receiving no mapped rows. It averaged 16.7 seconds per issue on its first full run, using about 18,771 input tokens, 13,410 cached input tokens, 707 output tokens and 8 reasoning tokens per issue. It was less consistent on the 1870 set (212, 213, 195 out of 225) than Terra xhigh (213, 213, 214), so favor xhigh if stability matters more than speed. This is a single-shot recommendation, not a production lean result or a demonstrated weekly-cost optimum.

The OCR-triggered completeness reread did not recover additional matches for either tested setting (28/30 before and after in each). The two stored held-out readings are agreement references, not independently adjudicated ground truth. No image-detail trial was possible with the tested CLI flags.
