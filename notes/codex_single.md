# Codex single-shot reader (2026-12-09)

Branch `claude/codex-single`. This runs Codex lanes the same way the Claude single-shot path from all-markets does
(notes/all_markets.md). Each issue gets one `codex exec` call with every pre-fetched crop attached. The readers run
GPT-6.1 Terra at reasoning effort xhigh.

## Evidence (owner's Codex benchmark, branch codex/openai-reader-test, output/cost_tests/openai_readers.md)
- 13-issue adjudicated set (/225):
  - GPT-6.1 Sol medium (the Codex model in production until now): 207;
  - **Terra xhigh: 213, 213, 214**, about 25 s and about 500 reasoning tokens an issue;
  - Terra low: 212, 213, 195 (one run lost a report);
  - GPT-6.2 Astra medium: 214;
  - Luna models: poor.
- Held-out set (25 issues, 1880-1919): Terra low matched 438/453 and 437/454 rows against the two stored readings.
- The weekly meter barely moved over the whole sweep.
- Xhigh was chosen over the faster low setting because it was stable across the three runs.
- Single-shot worked: images attached with `codex exec -i`, a read-only sandbox, TSV on stdout. The tool-using (lean)
  structure failed in the benchmark's nested sandbox. That was an infrastructure problem: production Codex agent
  lanes run on volunteers' own machines.
- The benchmark used the no-local-call prompt. This reader uses the production v2 prompt (every report, tagged by
  place), the same one the Claude single-shot reader sends.

## What runs
- `scripts/markets/single_reader.py lane --engine codex`, started by `scripts/lanes.py --engine codex`. The
  reader setting is `single`, which is the default from `scripts/reader_settings.json`.
- **One call per issue:**
  `codex -a never exec -m gpt-6.1-terra -c model_reasoning_effort="xhigh" --skip-git-repo-check --json --sandbox read-only --output-last-message <tmp>/reply.txt -i <crop1> -i <crop2> ... -- -`
  - The prompt goes in on stdin. It is the same text as the Claude single-shot prompt: v2 rules, the compact output
    format, and the ISSUE block (paper, near cities, image list). It adds "do not use tools".
  - The call runs in a fresh empty directory, so no AGENTS.md or project files reach it.
- **Reply:** the `--output-last-message` file. If that file is missing, the reader uses the last `agent_message` of
  the `--json` events on stdout.
  - Tokens are counted as input + output from `turn.completed`.
  - The session log is still written, so the lanes' Codex meter probe keeps working.
- **Same steps as the Claude path** (shared code):
  - large zooms are cut into tiles;
  - a `MORE` line, or a note saying a report is cut off at a zoom edge, gets one re-read with that zoom enlarged;
  - `check()` runs compact_tsv parse + repair (bbox, TAB, page number) plus validate_local's checks;
  - an invalid reply gets ONE retry, with the earlier reply and the list of problems added to the prompt;
  - the repaired lines go to `issue.tsv`, and `feeder.py finish` converts them as before.
  - A call that fails (non-zero exit, `turn.failed`, no reply) is repeated once.
- **Fallback (the Opus rules, for Codex):** the Codex agent reader for that one issue. This is `codex exec` with the
  agent lane's workspace sandbox and the JSON prompt the Codex agent lanes used, and it may fetch more zooms. It
  handles:
  - check readings (`_R`);
  - issues without pre-fetched images;
  - replies still invalid after the retry;
  - a `finish` that says FIX NEEDED.

  It uses **the same model** as the single reader, so the model named in `--who` (which the queue records) stays true.
  `--codex-args` replaces its sandbox flags.
- `--reader lean` (with `--pin`) keeps the old Codex agent lanes (Sol medium by default).

## Settings and --who
- `reader_settings.json` codex: `{"structure": "single", "model": "gpt-6.1-terra", "effort": "xhigh"}`.
- `--pin` keeps the volunteer's `--reader/--model/--effort`, as for Claude.
- **A Codex `--who` names the model and setting, and the queue records them.** When the central model or effort
  differs from the `--who`'s, the `--who`'s is kept. Each mismatch logs a NOTICE to restart with the new model in
  `--who`.
  - For example, an existing `"Jane (GPT-6.1 Sol, medium)"` keeps running Sol medium, now single-shot (207/225 in
    the benchmark).
  - The effort check is new: before, a Sol `--who` would have run Sol at the central effort.
- **The queue's model gate** (`queue.py` `GPT_ALLOWED`) now accepts `GPT-6.1 Terra, xhigh` (recommended in its
  messages) and still accepts `GPT-6.1 Sol, medium`.
- The README, AGENTS.md, COLLABORATE.md, doctor and desk examples now say `GPT-6.1 Terra, xhigh`.

## Tests
- `scripts/tests/test_codex_single.py` uses a fake `codex` binary. It covers:
  - the command line, with each crop attached by `-i` in order;
  - the prompt on stdin, in a neutral working directory;
  - stdout and last-message capture, and the token count;
  - the retry, a failed call, and the MORE re-read;
  - the agent fallback command, and the lane loop (single-shot, `_R` to the agent, invalid to the agent);
  - settings resolution and the gate.
- No live Codex run was possible in the cloud container: `codex` is not installed and there is no OpenAI login.

## Validate before merging (owner's machine, Codex logged in)
See the branch's report: a live check of one issue through `single_reader.py`, then the benchmark's 13-issue set with
the production prompt.
