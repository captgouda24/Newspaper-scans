# The Claude Platform API as a reader engine (2026-12-10)

Branch `claude/api-lane`. A third reader engine, `--engine api`, for `scripts/lanes.py`: the same Sonnet single-shot
reader as the Claude lanes (`scripts/markets/single_reader.py`), sent through the Anthropic Python SDK instead of the
`claude -p` CLI, and paid from a Console organization's **API credits** instead of a Claude plan's usage.

## Why

The owner's Ultra plan includes $200 a month of Claude Platform API credits. They cover the Claude API only, not
Claude Code, so the plan lanes cannot spend them. The credits expire at the end of each billing cycle (no rollover)
and are spent before any purchased credits, so the question each month is only how many issues they can read.
Volunteers on Max, Team or Ultra plans with the same kind of credit can use the engine too.

## What it is

- `single_reader.py --engine api`: `one_issue()` builds the ONE user message the Claude lanes build (the cached rules
  block, the issue's text, every pre-fetched zoom as a base64 JPEG, the tail) and sends it with
  `client.messages.create(model=..., max_tokens=16000, system=SYS, messages=[...], thinking={"type": "adaptive"},
  output_config={"effort": effort})`. The prompts, the format check, the one retry on an invalid reply, the MORE
  re-read with enlarged zooms and `feeder.py finish` are the same code, so the outputs are comparable with the plan
  lanes' readings. Haiku 4.5 takes neither `thinking` nor `output_config.effort`, so neither is sent for `haiku*`.
- The rules block's `cache_control: {"type": "ephemeral"}` marker is honoured by the API directly (no
  `DISABLE_PROMPT_CACHING` / `FORCE_PROMPT_CACHING_5M` games): the first call in 5 minutes writes it, the others read it
  at 0.1x.
- `scripts/markets/api_models.py` holds the model ids, prices, the client and the spend ledger; `haiku_screen.py`
  shares it, so the feeder's Haiku page screen can go through the API too (`MARKET_SCREEN_API=1`, set by lanes.py for
  the api engine): the same five images and system prompt, one plain call (no thinking, effort or cache marker),
  `max_tokens` 256.
- Every call appends one JSON line to the **spend ledger** `work/lanes/api_spend.jsonl` (`LANES_LOG_DIR` moves it):
  `{"ts", "who", "tid", "model", "usage": {in, cache_read, cache_write, out, think}, "cost", "calls", "kind"}` with
  `kind` "read" (the reader) or "screen" (a page of the Haiku screen). The cost is computed from the response's
  `usage` at the list prices below.
- The queue records the issues under `"<name> (Claude Sonnet 5 API, <effort>)"`: the model actually run (the CLI alias
  resolved) and "API", and the word "Claude", so `scripts/queue.py non_claude()` stays False and the readings count as
  Claude readings (second readings by other models are still offered on them as on any Claude reading).

## How to run it

From the repository root, after `python3 scripts/doctor.py --who "Your Name"` says READY (the doctor checks the
claude CLI; the api engine's own check is one free `models.list` call at start, and `api-test` below):

```
python3 scripts/lanes.py --who "Trey Shaffer" --engine api --auto --lanes 8 --max-usd 190
```

- `--max-usd X`: stop (gently: no new lanes, running readers finish, unread issues released) when the ledger shows X
  USD spent since this run started. `--month-cap` (default 200) stops it when the ledger's total since the first of
  the month reaches the credit. The ledger is read every 5 minutes with the meter check, so a run can overshoot by a
  few minutes of reading (at 8 lanes well under a dollar). The engine has no plan meter, so it needs at least one of
  `--max-usd`, `--max-issues`, `--hours`, `--until`.
- `--auto` / `--sprint` work as for Codex (unmetered): the lane count is kept, lowered on errors; nothing paces it.
- A tiny live test first: `python3 scripts/lanes.py --who "Trey Shaffer" --engine api --lanes 2 --max-issues 3
  --max-usd 1`.
- One real call to check the credentials (well under a cent): `python3 scripts/markets/single_reader.py api-test`.

## How to check spend

- `python3 scripts/markets/single_reader.py spend` (or `spend --since 2026-12-01`): total USD, calls and issues since
  the date (default: the first of this month), split into reading and page screen.
- platform.claude.com/spending/billing: "Promotional credits" shows what is left of the monthly credit; the Console's
  usage page shows the organization's spend by model.
- lanes.py logs `API spend: $X this run of --max-usd ..., $Y this month of --month-cap ...` every half hour.

## What it cannot do (first readings only)

There is no Claude Code on the API, so the engine has no lean (agent) reader, and lanes.py runs its feeder with
`--no-rereads` (`feeder.py run --no-rereads` -> `queue.py claim --no-rereads`): **first readings only**, no `<id>_R`
check readings (they need the Opus agent reader, which can fetch more zooms). What would go to the lean reader on a
Claude lane is given back for a Claude Code lane instead, and the lane goes on with its next issue: an issue handed out
with no pre-fetched zooms, a reply still invalid after the retry, a refusal or a reply cut off at `max_tokens`, and a
FIX NEEDED from `finish`. The lane leaves no issue.tsv (and puts the placeholder out/issue.json back when finish had
already converted an invalid reply), then calls `feeder.py finish --why "api lane: needs the Opus agent reader
(<reason>)"`, which prints NO READING and releases the issue with that note (`finish --why` is new; its default is the
old text). The lane log says `<tid>: released for a Claude Code lane (<reason>)`. When the model calls themselves fail
(5xx twice, no network), finish prints NO READING with the default note and the lane stops, as before, so lanes.py
notices lanes exiting at once.

Rescue re-reads (`"reread": "rescue"`) would be read by the single shot as on the Claude lanes, but with
`--no-rereads` none is claimed.

## Rate limits

A freshly linked Console organization is on the Start tier, with low requests-per-minute and tokens-per-minute limits
for Sonnet. Each read issue is one request of roughly 20-60k input tokens. Start with 8 lanes and raise `--lanes`
while the lane logs show no `API rate limit (429): waiting N s` lines. On a 429 the SDK retries twice with backoff by
itself; after that the reader sleeps the `retry-after` header (capped at 120 s, default 30 s) and tries again, up to 4
times, logging each wait, then fails the call. lanes.py treats lanes that exit at once with a rate-limit message in
their log as it treats Codex's usage limit: no new lanes for 15, 30, 60 minutes, then it tries again (`API RATE LIMIT
hit`).

## Models and prices

CLI alias -> API model id, measured 2026-12-10 with `claude -p --model <alias>` (so the API lane reads with the same
model as the plan lanes; `api_models.ALIASES`): `sonnet` -> `claude-sonnet-5`, `haiku` -> `claude-haiku-4-5-20251001`,
`opus` -> `claude-opus-5-5`. A full model id passes through unchanged. The organization can call: claude-fable-5-2,
claude-haiku-5-5, claude-sonnet-5-5, claude-opus-5-5, claude-fable-5-1, claude-opus-5, claude-sonnet-5, claude-fable-5,
claude-opus-4-8, claude-opus-4-7, claude-sonnet-4-6, claude-opus-4-6, claude-opus-4-5-20251101,
claude-haiku-4-5-20251001.

USD per million tokens (input, 5-minute cache write, cache read, output), platform.claude.com/docs/en/about-claude/pricing,
2026-12-10 (`api_models.PRICES`):

| model | input | cache write | cache read | output |
|---|---|---|---|---|
| claude-sonnet-5 | 2.00 | 2.50 | 0.20 | 10.00 |
| claude-sonnet-5-5 | 2.00 | 2.50 | 0.10 | 10.00 |
| claude-haiku-4-5-20251001 | 1.00 | 1.25 | 0.10 | 5.00 |
| claude-haiku-5-5 (prompts up to 100k tokens) | 0.10 | 0.125 | 0.01 | 0.50 |
| claude-opus-5-5 | 4.00 | 5.00 | 0.20 | 20.00 |
| claude-opus-5 | 5.00 | 6.25 | 0.50 | 25.00 |

An unknown model's cost is recorded as 0 with one warning in the lane log (add it to the table).

The model and effort come from the Claude lanes' central settings (`scripts/reader_settings.json`, key `claude`:
single, sonnet, medium). If the central structure is ever `lean`, the api engine still runs the single shot (with that
structure's model and effort) and logs that it has no agent lane.

## Credentials

The client is `anthropic.Anthropic(api_key=os.environ.get("MARKET_API_KEY") or None, max_retries=2, timeout=900)`:

- `MARKET_API_KEY`, a project-specific variable for people who prefer a key: an API key of the Console organization
  that holds the credits. Nothing in the project ever requires or sets `ANTHROPIC_API_KEY`: `scripts/doctor.py`
  fails when it is set, because the `claude` CLI would then bill the API instead of the plan.
- Else the SDK's own resolution (anthropic 0.112.0, `anthropic/lib/credentials/_chain.py`): `ANTHROPIC_API_KEY`,
  then `ANTHROPIC_AUTH_TOKEN`, then the profile selected by `ANTHROPIC_PROFILE` / the `active_config` pointer, then
  workload identity federation variables, then the default profile on disk. `ant auth login` (the Anthropic CLI)
  writes that profile under `~/.config/anthropic/` (`configs/default.json`, `credentials/default.json`), bound to the
  Console organization chosen at login ("Trey's Individual Org" here).
- **Token refresh.** The owner's profile is `authentication.type = user_oauth` with a `client_id`, and its credentials
  file holds `access_token`, `refresh_token` and `expires_at` (about 8 hours). With a `client_id` the SDK's
  `CredentialsFile._call_user_oauth` (`_providers.py`) runs the `refresh_token` grant itself when the access token is
  expired, and `TokenCache` (`_cache.py`) refreshes proactively 120 s before expiry (mandatorily 30 s before) and
  writes the new token back to the file. So an unattended run longer than the 8-hour token lifetime does NOT need
  `MARKET_API_KEY`: the SDK refreshes the profile's token as long as the refresh token stays valid. `ant auth status`
  does not show the refresh token's own lifetime; if a long run ever stops with LOGIN EXPIRED, run `ant auth login`
  again or set `MARKET_API_KEY`.
- A 401/403 from the API stops every lane as a dead CLI login does (`reader_auth.login_failed` path: marker, release
  of the claimed issues, exit 10) with the fix text "`ant auth login` (the Anthropic CLI; or set MARKET_API_KEY to a
  key of the Console organization that holds the credits)". The API's 400 "credit balance is too low" stops them the
  same way with "API credits exhausted in the Console organization: wait for the next monthly credit or buy credits
  at platform.claude.com/spending/billing".

## Expected cost per issue (an estimate until the ledger measures it)

The plan lanes measured about $0.05 a read issue for the Sonnet single shot plus about $0.02 for the Haiku screen of
the issues claimed for it (notes/optimization.md, COLLABORATE.md: about $0.07 a read issue at API prices). At that
rate $200 is roughly 2,500-3,000 read issues a month. The ledger will say: after the first hundred issues, compare
`single_reader.py spend` with the number of issues read under the API label on the dashboard.

## Tests

`python3 scripts/tests/test_api_single.py`: a fake `anthropic` module (no network, no credits): the request shape, the
cost arithmetic against the price table, the retry and the MORE re-read, refusal and max_tokens, the error chain
(401/403, credits, 429 waits, 5xx and connection errors), the ledger and `spend`, one_issue's release paths with a
fake feeder, reader_auth's api texts, lanes.py's `lane_cmd` / `api_label` / `budget_state` / `api_preflight` /
argument checks, one live lanes.py run with a fake feeder and reader stopping at `--max-usd`, and the Haiku screen's
API path.

## Files

`scripts/markets/api_models.py` (new), `scripts/markets/single_reader.py` (engine api, `spend`, `api-test`),
`scripts/markets/reader_auth.py` (api fix texts, credits), `scripts/markets/feeder.py` (`finish --why`, `run
--no-rereads`), `scripts/markets/haiku_screen.py` (`MARKET_SCREEN_API`), `scripts/lanes.py` (`--engine api`,
`--max-usd`, `--month-cap`), `scripts/tests/test_api_single.py`.
