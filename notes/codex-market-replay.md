# Codex market reader and replay

## Recommendation

Keep the legacy runner as the default until the paired Codex replay shows lower
allowance per verified row without losing reports or changing their price, unit,
grade, or buying/selling accuracy. The managed runner is opt-in. Do not make a
model change based on the runner comparison.

The managed reader uses GPT-6.1 Sol at medium reasoning. Feeder-side prefetch
runs after the existing OCR filters and uses the same LoC limiter and IIIF crop
code as the legacy reader. Fully screened empty issues still cost no model call.
On the normal path a fresh Codex invocation receives all the issue's cropped
images and metadata at once, reads inline rules taken from the canonical spec,
and returns one schema-constrained response. The runner persists and validates
the unchanged market_local/v1 result and submits it before taking more work.

Additional images are requested by page, box, and reason. The runner accepts only
small targeted requests on supplied evidence, with up to six extra crops per
issue and two invalid-response retries. A missing-OCR page gets an overview in
the first batch. Images and request logs stay outside the submitted directory.
On a failed submission the issue remains assigned and the validated result is
reused on retry. Identical already-acknowledged remote results are idempotent,
and a conflicting result is refused.

The old CLI also supports `finish ID --who NAME --next --wait 300`. It only hands
off after a successful submission. The managed reader doesn't call this as a
model tool because its Python loop already owns both actions.

## What is verified

The local tests use checked fixture JSON, fixture image bytes, simulated Codex
responses and a fake queue. They cover the single-batch path, short inline
rules, no-model completion, clipped and missing-OCR requests, refusal of
unrelated crops, validation repair, failed fetches, failed submission, successful
handoff, lane resume, duplicate acknowledgements, model catalog filtering, and
reference scoring. The six replay fixtures have 126 reference local rows.
The clipped and missing-OCR scenarios are deliberate stress variants of checked
issues. The preparation step freezes both OCR selections and initial crop bytes
before either model sees them. Legacy arms use byte-identical starting zooms and
overviews via a file cache so LoC transfer latency does not create a runner win.
Extra crop requests can still use LoC and are included in timed reading.

| Measurement | Legacy | Managed |
|---|---:|---:|
| Normal path in local tests | Model owns next, crop fetch, output and finish | One batched request and one result, no reader-side coordinator or fetch command |
| Live Codex allowance per 100 verified reference rows | Not measured | Not measured |
| Live token proxy, model turns, retries and wall time | Not measured | Not measured |
| Live transcription recall and accuracy | Not measured | Not measured |

The Windows execution workspace used for the implementation did not have a
standalone Codex CLI on PATH. The host shell also could not resolve
`tile.loc.gov`. No live Codex run or subscription meter claim was made. No test
claimed, submitted, or released production issues.

## Unattended recovery

Transport failures on a managed read or submission use a bounded backoff. The
runner retries the same issue and reuses any validated result rather than
making another model call after a failed upload. Usage limits cool down the
affected lane. A blocked or invalid issue parks its lane with evidence and
result intact. Healthy lanes continue. During shutdown, only a lane with an
existing assignment may restart to finish it. A second supervisor failing the
feeder run lock cannot stop the first one.

Hard permission and authentication failures are not retried in a loop or
bypassed. Check the lane log, correct the authorization once, and restart with
the same worker name so the existing lease can resume. The tests simulate
network loss and verify healthy lanes are still allowed to run. No live
queue-state or repository writes were part of these tests.

## Twelve efficiency ideas and their test results

These results are from 21 passing offline tests. Model responses and downloads
are simulated. The comparisons measure control flow, bytes or requests, not
actual model tokens, transcription accuracy, or plan allowance.

| # | Idea | Offline result | Live question |
|---:|---|---|---|
| 1 | Keep the existing zero-model path for unflagged issues | One screened empty issue completed via done-many with zero image requests and no reader handoff | Does the real mix change? Screening is unchanged |
| 2 | Prefetch evidence in the feeder | All two flagged crops and one missing-OCR overview were fetched before READY | Does the feeder keep up at the intended lane count? |
| 3 | Resolve the IIIF service once per page and cache crops | Three images used two cold service lookups. A warm reopen used zero lookups and zero downloads | How much end-to-end latency does this save on the real image mix? |
| 4 | Attach every crop in one batch | Three images went into one simulated Codex request with no per-crop model tool call | Does actual Codex use one response round and preserve recall? |
| 5 | Inline rules from the canonical spec | Rules alone use 1,477 bytes versus 8,425 for the whole file. Metadata and schema are additional | What is the net token delta after metadata and schema? |
| 6 | Skip optional integrations | The fixture CLI negotiates advertised controls and rejects API-key billing for the subscription test | How many tool definitions disappear on the real installed CLI? |
| 7 | Disable the reader's shell and image tool when advertised | Controls differ between managed and legacy modes. Managed CLI argv is read-only, with no added directories | Are residual built-ins exposed, and what do they cost? |
| 8 | Return structured fields instead of having the model write the output | The runner generated and validated market_local/v1 from one clean fixture response. No fallback metadata leaked into the file | Does schema overhead outweigh fewer file-tool calls? |
| 9 | Combine validation, submit and handoff | A validation failure and a failed push each kept the current issue. Success released exactly one next issue. A duplicate did not resubmit | How much does runner ownership reduce live round trips? |
| 10 | Fetch only the requested fallback evidence | Two valid requests fetched two additional crops. Unrelated, duplicate and full-page requests were refused | What fraction of issues need a fallback, and is its recall comparable? |
| 11 | Reuse verified output after a submission interruption | One failed submission and one successful retry used a single simulated model read | How often does this avoid repeat paid-in-allowance reads? |
| 12 | Sweep vision-capable GPT models and reasoning efforts separately | Catalog filtering and plan separation tested. No live model run or ranking was possible here | Which eligible model gives the most verified rows per allowance point? |

## Tool controls

The managed candidate uses `--sandbox read-only` with no added directories or
network-enabled sandbox override. It sets `project_doc_max_bytes=0` for the
inline workflow. The stripped arms use `exec --ignore-user-config` to skip
the user MCP and plugin settings, disable web search, and request disablement
of relevant feature names actually reported by `codex features list`. The
model-owned legacy workflow still needs shell, file edit and image
capabilities, so the tools-only arm leaves those in place.

`--ignore-user-config` is not `--ignore-rules`. The runner does not disable
execpolicy or grant additional access. A CLI release can expose built-ins
such as patch or planning tools without a disable switch. The public CLI
does not have a universal allowlist for all tools or a JSON dump of the full
model-visible tool schema. The appeal to feature discovery is a real CLI
configuration change, not a prompt request, but the remaining built-in tool
inventory and cost must be checked on the installed release. The replay logs
the selected controls and tool actions. Zero tool actions alone does not prove
zero tool definitions. Long context and overhead are accounted for by the real
token and meter comparison, not by estimated tool-schema savings.

- [Codex exec CLI implementation](https://github.com/openai/codex/blob/main/codex-rs/exec/src/cli.rs)
- [Codex App Server protocol](https://learn.chatgpt.com/docs/app-server)

## Reproduce the meter comparison

Use a terminal in the checkout with a Codex CLI logged in through ChatGPT,
Pillow, and access to Library of Congress. Use one account and plan throughout
and do not run other Codex work against its allowance during the measured
arms. On PowerShell, run:

```powershell
python -X utf8 -m unittest discover -s scripts/models -p test_codex_market.py -v
python scripts/models/replay_codex_market.py prepare --fixtures work/codex_replay/frozen
python scripts/models/replay_codex_market.py run --fixtures work/codex_replay/frozen --arm baseline --dir work/codex_replay/baseline --plan Pro
python scripts/models/replay_codex_market.py run --fixtures work/codex_replay/frozen --arm tools --dir work/codex_replay/tools --plan Pro
python scripts/models/replay_codex_market.py run --fixtures work/codex_replay/frozen --arm flow --dir work/codex_replay/flow --plan Pro
python scripts/models/replay_codex_market.py run --fixtures work/codex_replay/frozen --arm combined --dir work/codex_replay/combined --plan Pro
```

Each arm writes `report.json` to a new destination. The baseline uses the legacy
six-issue prompt, the tools arm changes only the integration configuration and
keeps required tools, the flow arm changes the batching/ownership but keeps the
default optional integrations, and the combined arm applies both. The model,
medium reasoning, and plan remain fixed. The sandbox mode differs for the
managed workflow because it does not need reader-side writes. Replays use a
synthetic queue and cannot send results to production. Repeat with new
destination names in reverse order. Compare percentage-point consumption per
100 exact reference matches for each unchanged meter window. A meter that
remains at the same rounded reading is not proof of zero usage.

If no matching rollout window is available, record the two readings from the
same window manually. The command below is an example for 13% to 15% weekly.
Replace the numbers with the observed readings and use it on each arm's report.

```powershell
python scripts/models/replay_codex_market.py meter --report work/codex_replay/baseline/report.json --window seven_day --before 13 --after 15
```

Input, cached-input and output tokens are logged separately as usage proxies,
not allowance. CLI turns are distinct from tool actions and rollout-derived
model response rounds. The quality report counts exact local rows with matching
commodity, price, unit, grade and side, and reports each field's matches
separately. It also reports local and distant report recall, false positives,
misses and extra rows. Reference labels should be adjudicated against the scan
where a disagreement affects the decision. Do not promote a run that fails a
fixture, misses reports or returns fewer verified rows.

## Separate GPT model sweep

Once the runner arms are compared, run this separately with the same frozen
evidence and ChatGPT login. It enumerates that plan's selectable GPT models
through the Codex catalog, skips ones explicitly lacking image support, and
runs each model at medium if offered (otherwise its advertised default).
`--all-efforts` tries every advertised setting instead. This consumes the plan's
Codex allowance but does not use API-key billing or change production model
eligibility. Reuse the same sweep directory to resume completed arms.

```powershell
python scripts/models/replay_codex_market.py sweep --fixtures work/codex_replay/frozen --dir work/codex_replay/sweep --plan Pro --all-efforts
```

After the quality and allowance gates pass, the candidate can be enabled with
`python scripts/lanes.py --engine codex --codex-reader managed --lanes 1 --who
"Your Name (GPT-6.1 Sol, medium)"`. That last command is for production and
must not be used as a benchmark.

