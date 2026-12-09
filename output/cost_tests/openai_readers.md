# Codex readers for local market prices

## Status

The harness is ready for a signed-in CLI run. No Codex newspaper reads succeeded, so there is no measured accuracy, variance, weekly usage, or model recommendation. The screen, full sweep, tuning trials, and 1880s–1910s validation remain unrun. Do not use this checkpoint to change production defaults.

The Cloud checkout used Python 3.12.14 and Codex CLI 0.172.0-alpha.2, based on `claude/adjudicate-cheap` at `5ccd1d5a023157d1b415bd7a328f237e161729dd`. All 13 input manifests and crops were prepared using the repository's image helpers. The standard CLI home was read-only. With runtime state in a writable directory, the ChatGPT backend returned HTTP 401 on a text-only GPT-6.1 Sol medium probe. The CLI reported that the access token could not be refreshed. `codex login status` alone had reported “Logged in using ChatGPT.” There was no readable 5-hour or weekly baseline. No paid API or production queue was used.

## Resume on the account being measured

Use a normal writable Codex CLI home and a dedicated ChatGPT plan session. Finish other activity on that account before measuring. Run a tiny headless text probe first to verify authentication and create a fresh session log with both limit windows. Record the advertised vision model IDs and supported effort settings from that login. The CLI tested here did not advertise an image-detail flag in `codex exec --help`.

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
```

The screen is the same three issues as the earlier Opus lean screen. Use a new `--rep` for variance or meter batches. Omit `--screen` to extend the same arm and replicate to all 13 issues without re-reading completed issues. Run one arm at a time and score separately so that readers stay blind. The single arm uses the shared no-local-call prompt, image attachments, a neutral working directory, and a read-only sandbox. It captures JSONL stdout and the final TSV separately. The lean arm uses the production CLI flags with an offline one-issue TSV prompt, workspace access for images and additional zoom fetching, and no queue directory or live work. Thus lean is a test of tool-assisted reading, not a measurement of production lane startup amortized over multiple issues.

Raw attempt records and outputs go under ignored `work/cost_tests/openai/`. A failed CLI call stops the arm. A successful call that produces invalid TSV gets one retry if the meter permits. Inspect incomplete attempts before clearing an item for a retry. The baseline is shared across arms and the runner checks both windows before each call. It stops before launching another call when the weekly budget is reached, either meter is missing or has reset, or the 5-hour window reaches 99%. A call already in flight can move the meter past the threshold. The runner records input, cached-input, output, and reasoning counts when available and does not estimate absent counters. It suppresses weekly projections until observed movement reaches three percentage points. For close arms, sum multiple same-window replicates before interpreting rounded meter deltas. The score JSON gives both the brief's accuracy-weighted issues per week and the actual estimate of matched rows per week.

## Next measurements

Screen the supported model × effort × structure combinations before selecting finalists. Track per-issue crop count and pixel area, OCR price-line proxy, and reference size for the effort and completeness trials. Compare caching from reported cached-input counts and observable meter changes, not assumed token discounts. Validate the winner on separate later-year issues with independent readings before proposing a production change.

The comparison targets are Opus lean at 218–219/225 and Claude Sonnet single at 202–214/225. These existing Claude figures use the earlier strict price scorer and API list prices. Re-score the stored readings with the same canonical price comparison before making direct accuracy claims. API dollars per issue do not establish a ChatGPT plan usage rate.

Offline checks cover the budget gate, normalization and alignment, and the retry/resume path. The scoring-stage reconstruction from the committed adjudication CSV verifies both denominators and the four price corrections.
