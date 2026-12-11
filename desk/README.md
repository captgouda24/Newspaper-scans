# The desk (prototype): read market prices with no clone, no GitHub account, no write access

A volunteer pastes **one line** into any AI agent that has a shell with `curl` and can open images (Claude Code,
Codex, Gemini CLI, ...):

```
Read https://<desk-address>/join and follow it. My name is <name>.
```

The agent fetches `/join` (plain text: the whole loop and the transcription rules), then repeats: ask `/next` for
an issue, download its pre-fetched images with the command the desk gives, read them, write `result.json`, POST it
to `/submit`, and go again. The desk validates every result with the repository's own validator and answers `OK` or
`FIX NEEDED: <reason>`.

Status: **prototype, not deployed.** Tested end to end on a local copy of the queue with fixture images (below).

## How it works

```
volunteer's agent ──HTTP──> desk/server.py ──(one service identity)──> scripts/queue.py ──git──> queue-state branch
                              │
                              ├─ scripts/markets/feeder.py fill(): claim a batch, pre-locate from OCR, finish
                              │  empty issues, pre-fetch zooms (scripts/markets/prefetch_zooms.py) -> pool
                              ├─ leases: /next hands one pooled issue to one volunteer; expires without /beat
                              └─ /submit: validate_local.py -> hand the claim to "<who> (<model>)" -> queue.py done
```

* **One writer.** Only the desk pushes to `queue-state`, as `DESK_WHO` (default `desk (service)`). Volunteers never
  touch git.
* **No forked logic.** The desk imports `scripts/queue.py` and `scripts/markets/feeder.py` and runs `queue.py`
  commands as subprocesses (so they take the same lock as everyone else). Claiming, pre-location, bulk-OCR
  regions, the page filter, empty-issue handling, zoom pre-fetch, rules text (`prefetch_zooms.RULES_BASE`) and
  validation (`validate_local.py`) are the repository's. A rule change on `main` reaches the desk: `queue.py`
  pulls `main` before each claim, and `/join` is rebuilt from the imported rules on each request (restart the desk
  to reload changed Python code).
* **Volunteer credit and the model gate.** A volunteer states `who` and `model`; the desk's queue name for them is
  `"<who> (<model>)"`, exactly the form `queue.py` expects. `/next` applies `queue.py`'s `model_gate(name,
  "market_local")` (for example a GPT model other than GPT-6.1 Sol medium is refused with queue.py's own message;
  `models_tested.md` statuses apply). When a result is accepted the desk rewrites its claim to the volunteer's name
  (one small commit) and runs `queue.py done --who "<who> (<model>)"`, so the done record carries their name and
  `queue.py`'s **checks mechanism** runs unchanged: a non-Claude reading is put in `checks/` and a Claude re-read
  `<id>_R` becomes a priority -2 task. The desk claims those like any task and offers `_R` issues **only to
  volunteers whose model is Claude**, never to the person whose reading is being re-read.
* **Leases.** `/next` gives a lease (default 15 min, `LEASE_SECONDS`). `/beat` extends it; `/submit` and `/zoom`
  also count as a beat. An expired lease's issue goes back to the front of the pool. A late submit or beat on an
  expired lease is still accepted if nobody has taken the issue since; otherwise `LEASE EXPIRED`. `/release` puts
  the issue back at once. Pool issues older than `POOL_MAX_HOURS` (10; `queue.py` treats a claim never heartbeated as stale after 12 h)
  are released to the queue; at start-up the desk releases any of its claims it has no record of.
* **Recording is asynchronous.** `/submit` answers as soon as the result validates; a background thread records it
  (hand-over commit + `done`), retrying on push failures. Pending records are in `DESK_DATA/desk_state.json` and
  survive a restart (if the disk does).
* **Images** are the pre-fetched, downscaled zooms, served by the desk at `/img/<lease>/<n>.jpg` only while the lease
  is held. `/zoom` fetches one more zoom of a page of the issue from loc.gov (at most 3 per issue; not in fixture mode).

## Endpoints

| | |
|---|---|
| `GET /join` | instructions for an agent: the loop, the rules, the result format (plain text) |
| `POST /next {"who","model"}` | `{"status":"OK","issue","lease","pages","images":[{url,page_seq,page_id,box,kind}],"download"}`; waits up to 50 s for an issue, then `WAIT`; `NO_WORK` when the queue is empty; 400 bad name/model, 403 model gate, 429 limits |
| `GET /img/<lease>/<n>.jpg` | one image of the leased issue |
| `POST /submit {"lease","result","tokens"?}` | 200 `OK: ...`; 422 `FIX NEEDED: <validator's reasons>` (same lease, retry); 410 `LEASE EXPIRED`; 404 unknown lease |
| `POST /beat {"lease"}` / `POST /release {"lease","reason"}` | keep / give back the issue |
| `POST /zoom {"lease","page_id","box"}` | one extra zoom (URL + download command) |
| `GET /status`, `GET /health` | pool, leases, pending records, counts (JSON) / liveness |

`result` is the usual `market_local/v1` content without `schema`, `issue` and `screen` (the desk adds them):
`{"pages_checked": [...], "reports": [...], "notes": ...}`.

## Configuration (environment variables)

| Variable | Default | |
|---|---|---|
| `GITHUB_TOKEN` | – | token for pushing to `queue-state` (secret). Passed to git as an HTTP auth header via `GIT_CONFIG_*` env, never in a URL or a command line, so failed git commands that queue.py prints cannot leak it |
| `QUEUE_REPO_URL` | `https://github.com/captgouda24/Newspaper-scans.git` | where `queue-state` lives |
| `PORT` | 7860 | |
| `PUBLIC_URL` | from the `Host` header | base URL used in links (set it behind a proxy, e.g. `https://<user>-<space>.hf.space`) |
| `TRUST_PROXY` | 0 (1 in the Dockerfile) | take the client address from `X-Forwarded-For` for per-address limits |
| `DESK_DATA` | `~/.newspaper-desk` | desk state, queue worktree, work dirs (`QUEUE_WORKTREE`, `QUEUE_TASKS_DIR`, `MARKET_FEED_DIR` default under it) |
| `DESK_WHO` | `desk (service)` | the desk's own queue name (claims, empty issues) |
| `DESK_BATCH` / `DESK_LOW_WATER` | 6 / 3 | claim this many when fewer than LOW_WATER issues are ready |
| `LEASE_SECONDS`, `POOL_MAX_HOURS` | 900, 10 | |
| `DESK_MAX_LEASES_WHO` / `_IP` | 4 / 8 | open issues per volunteer name / per address |
| `DESK_NEXT_PER_HOUR`, `DESK_SUBMIT_PER_HOUR` | 120, 300 | per name (and 2x per address) / per address |
| `DESK_MAX_BODY`, `DESK_MAX_ATTEMPTS`, `DESK_MAX_ZOOMS`, `DESK_NEXT_WAIT` | 200000, 6, 3, 50 | |
| `DESK_FIXTURES` | – | tests only: serve pre-fetched fixture issues instead of pre-locating from loc.gov |

## Deploying (what the owner would do; nothing here is deployed)

**1. A token that can push to the queue, and nothing else if possible.** GitHub → Settings → Developer settings →
Fine-grained tokens → Generate: *Repository access*: only `captgouda24/Newspaper-scans`; *Permissions*: **Contents:
Read and write** (Metadata: read is added automatically); nothing else; an expiry (e.g. 90 days). Fine-grained
tokens cannot be limited to one branch, so this token could also push to `main`. To contain that, either
(a) add a ruleset on `main` (Settings → Rules → Rulesets: target `main`, *Restrict updates* / *Require a pull
request*, no bypass for the token's user), or, cleaner, (b) move `queue-state` to its own repository (e.g.
`Newspaper-scans-queue`), scope the token to that repository only, and point everyone at it with `QUEUE_REPO_URL`
(queue.py already reads it). Better still is a GitHub App installed on that one repository, but a token is enough
for a trial.

**2. A free host.** Hugging Face Space, Docker SDK, CPU basic (free):
1. New Space → SDK *Docker* → blank. Add `desk/Dockerfile` as the Space's `Dockerfile` (it clones the public
   repository's `scripts/`, `work/types/` and `desk/` at build time; set `ARG REF` to a tag to pin a version), and a
   README with `app_port: 7860` in its front matter.
2. Space → Settings → *Variables and secrets*: secret `GITHUB_TOKEN`; variable `PUBLIC_URL` =
   `https://<user>-<space>.hf.space`. Optional: `DESK_WHO`, limits.
3. Check `https://<user>-<space>.hf.space/join` and `/status`; do one issue yourself with the one-line join.

Free Spaces sleep after 48 h without visitors and lose their disk on restart: the desk then releases its claims
(start-up orphan release; otherwise queue.py's 12 h staleness of unworked claims frees them) and any accepted-but-unrecorded results
in its outbox are lost (rare: recording takes seconds). Persistent storage (paid) or any small VM avoids that; the
same image runs on Fly.io, Render, Cloud Run or a home machine (`docker run -p 7860:7860 -e GITHUB_TOKEN=...`).
Space logs are visible only to people with write access to the Space; the desk never logs the token.

**3. Tell volunteers the one line.** COLLABORATE.md / README could carry it once the desk is live (not changed by
this prototype).

## Risks and what the prototype does about them

* **Abuse of the token** (the main risk): the token lives only in the host's secret store; it is never in a URL,
  command line, log or response; the desk only runs queue.py. Scope it as above (separate queue repository is best).
* **Spam / junk submissions.** Body size limit (200 kB), per-name and per-address rate limits, at most 4 open issues
  per name and 8 per address, at most 6 submit attempts per lease, a desk-side shape check (≤ 40 reports, ≤ 600 rows,
  short text fields) before `validate_local.py`, and a submission is only accepted for an issue the desk actually
  leased to that caller. Validation proves the *shape*, not the *truth*: a confident liar can submit plausible wrong
  prices. Mitigations already in the queue: non-Claude readings get Claude re-reads (all of a model's first 40, then
  1 in 8) and the owner compares them (`scripts/models/compare_checks.py`); every done record carries the name, model,
  and "via desk". Not yet done: re-reads for Claude volunteers via the desk (anyone can *claim* to be Claude; the
  desk cannot verify the model). A cheap extension: treat every desk volunteer's first N issues as checked
  (`checks/`) whatever model they state, or sample 1 in K desk results for a Claude re-read.
* **Names are public.** `/join` says so; names are limited to 60 plain characters (no brackets, no markup).
* **Hogging / denial of service.** Leases expire; the pool is small (6 by default), so an abandoned lease delays an
  issue by at most 15 minutes; `/next` long-polls at most 50 s per request. A determined attacker with many
  addresses can still exhaust the pool; a shared secret in the join line (e.g. `/join?k=...`) or a per-day cap per
  name would be the next step.
* **loc.gov load** is unchanged: the desk pre-fetches through the same shared limiter (`scripts/loc_rate.py`) and
  bulk-OCR regions as the feeder; volunteers never contact loc.gov (images come from the desk).
* **Bad rule drift.** `/join` embeds `prefetch_zooms.RULES_BASE`; the result format text in `/join` is the desk's
  own (it matches `OUTPUT_JSON` minus the fields the desk adds) and must follow any change to the schema.

## Tests (local, no real queue, no loc.gov)

```
python3 desk/tests/test_desk.py                 # scripted volunteers against a fixture queue copy: 30+ checks
desk/tests/run_agent.sh /tmp/desk-agent 2       # one real `claude -p` agent given only the one-line join
python3 desk/tests/agent_stats.py /tmp/desk-agent/agent.jsonl
```

First results (2026-12-07): the scripted test passes all checks (also from a copy holding only `scripts/`,
`work/types/` and `desk/`, the Dockerfile's layout). A `claude -p` agent (Claude Opus 5.5) given only "Read
<desk>/join (curl it) and follow it. My name is Desk Tester. Do 3 issues, then stop." did 3 issues, all accepted
on the first submit, in 103 s: 15 API calls in all (1 for /join), 2 to 5 per issue, about 5-14k new tokens (input
+ cache writes + output) per issue, $0.58 for the session. It needed no help; in an earlier run before /next
long-polled, it wasted 6 calls trying to sleep between WAIT replies (Claude Code blocks foreground `sleep`). One
issue's pre-fetched zoom cut off the top of a market column; the agent asked `/zoom`, which fixture mode refuses,
so it got 20 of 62 rows: in real mode `/zoom` fetches the missing part.

`setup_fixture_queue.py` makes a bare clone of a local `queue-state` checkout (default `~/.newspaper-queue`; the
real remote is never contacted), re-opens a few issues whose zooms were already pre-fetched under
`work/queue-tasks/`, and puts them first in the queue copy. In fixture mode (`DESK_FIXTURES`) the desk replaces only
the two network steps of `feeder.fill` (bulk-OCR region lookup and zoom pre-fetch) with those fixtures, and the page
filter with a no-op; everything else (claims, empties, validation, hand-over, done, checks, re-reads) is the real code
against the copy.
