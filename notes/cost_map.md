# Cost map: reading ONE market_local issue in the current pipeline (2026-12-09)

Owner's question: "Every 'turn' is where the cost is coming from? How many turns are there? What exactly do they do?"

**Short answer.**
- A Claude-lane issue costs about **$0.037 on average at API list prices**. That covers every model call: the Haiku
  screen, the Sonnet reader, re-reads and the Opus check readings.
- An issue makes **1 Sonnet call** in about 80% of reads. About 8% make a second call: a MORE/cut-off re-read or the
  format retry. About 2% make three or more calls or fall back to the Opus agent.
- On top of that, Haiku makes **one call per page it screens**. That is about 2-3 pages on issues that get read and
  about 7 pages on issues that end empty.
- In dollars, cost splits into three roughly equal parts:
  - the **Sonnet single call** (about half of it is image input);
  - the **Opus `_R` check readings** (30% of all dollars from 7.6% of issues);
  - everything else: Haiku 11%, second calls 10%, Opus fallback 5%, and reads that report no tokens 12%.
- **Caching:** the fixed text prefix is about 2.2k tokens, not 4.8k. It is **never** cache-hit across issues.
  `FORCE_PROMPT_CACHING_5M` writes the whole message to the cache at 1.25x the input price. Only a retry or a re-read
  of the same issue reads it back.
- **Fix found:** a live probe showed that marking the rules block with `cache_control` works through `claude -p`. The
  next issue then read 2,247 tokens from the cache.
- **Two data problems.** They matter more than any tuning:
  1. The Haiku screen fails on every issue on two volunteers' machines.
  2. 20% of Claude reads report 0 tokens.

## 1. The steps of one issue, in order

| # | step | model | calls per issue | sends | returns | size / cost |
|---|---|---|---|---|---|---|
| 1 | claim (`feeder.py fill` → `queue.py claim`, a chunk of issues in one git commit) | none | - | - | task params | git + CPU only |
| 2 | OCR pre-location (`bulk_record` from the bulk-OCR batch files, else `prelocate.py` on the page ALTO), `page_filter` (off), `spot_filter` (off), `distant_filter` + local override (on) | none | - | - | `regions.json` | loc.gov ALTO requests only when the batch is not in the bulk files |
| 3 | **Haiku page screen** (`feeder.screen_filter` → `haiku_screen.screen_issue`): for an English paper whose usual pages are known, screens the usual pages first, and every other page only if none of them shows a local report. A foreign-language paper, an unknown paper or an audit issue (1 in USUAL_AUDIT) gets every page. | `claude -p --model haiku`, no tools, prompt caching **off** (`DISABLE_PROMPT_CACHING=1`) | **1 call per screened page**, 4 at once (12 per machine); never retried | 5 grayscale JPEGs of the page, fetched once at 2300 px wide (overview ≤ 1600 px with a grid, plus 4 overlapping quarters of about 1290 × 1750 px), and a ~300-token question | one JSON line: none / local / distant / both, plus quarters | about **16.5k input tokens per page** (≈ 14.5k image tokens), about 60 output tokens. **$0.00182 per page measured** (19,497 pages, $35.44) |
| 4 | finish the empty issues (no regions and no overview pages left): validate, then `submit_empties` in one commit | none | - | - | done record, `tokens 0` | - |
| 5 | zoom pre-fetch (`prefetch_zooms.prefetch`): padded boxes (0.10 above and below), small gaps bridged, tiles past half a page, each saved at 0.75 scale (≤ 1500 px), plus a 1600 → 1200 px overview for each page without OCR or flagged only by Haiku | none | - | loc.gov IIIF or Hugging Face staged images | `zooms.json` | on reads: 2.08 zooms + 1.13 overviews per issue (26% of reads carry overviews, about 4.3 each) |
| 6 | **Sonnet single shot** (`single_reader.read_single` → `single_call`) | `claude -p --model sonnet` (claude-sonnet-5-5), effort medium, no tools, neutral cwd, `FORCE_PROMPT_CACHING_5M=1` | **1** | one user message: [rules + output spec + ISSUE block + image list] (≈ 2.2k tokens with the CLI's own system text), then per image a label and the JPEG (≈ 2k tokens each), then the tail line | the compact TSV lines (P/R/rows/N), possibly a MORE line | a one-call read averages **11.4k tokens** (median 7.8k) |
| 6a | MORE / cut-off re-read: a MORE line, or a note saying a report runs off a zoom's edge, enlarges that zoom (0.15 up/down, 0.08 sideways, tiled) and **re-sends the whole issue** | same | +1 | the same message with the enlarged images | a new full reply | a full call. Its prefix is cached up to the first changed image |
| 6b | format retry: when the reply fails `check()`, the same message plus "Your earlier reply ... failed: ..." | same | +1 (once) | the same message plus the old reply and the errors | the full corrected lines | the whole earlier message is read from the cache (probe: 3,917 of 4,719 tokens read) |
| 6c | no-result retry inside `single_call` (CLI crash, no result event) | same | +1 | the same | | rare |
| 7 | **Opus lean fallback** for a reply still invalid after the retry, an issue whose zooms could not be pre-fetched, or `finish` printing FIX NEEDED | `claude -p --model opus`, tools Read/Write/Bash, an agent loop | **one process, about 4-7 API turns**: each Read of an image, an optional zoom fetch, the Write of issue.tsv and a final line is one request, and **every request re-sends the whole context** (cache-read at 0.05x) | LEAN_SYS + tool definitions (≈ 2.8k), the compact prompt, then every image as a tool result | writes issue.tsv | old lane logs: per issue about 57k cache-read, 18k cache-write and 1.9k output tokens; **≈ $3.6 per million recorded tokens**. `_R` readings: mean 41k tokens (median 40k, p90 119k), **≈ $0.15 an issue** |
| 8 | **`_R` check readings** (Claude re-reads that clear other models: every one of a model's first 40 issues, then 1 in `CHECK_EVERY` = 4) | always the Opus lean reader (step 7) | as step 7 | | | 7.6% of Claude-lane issues, **30% of the dollars** |
| 9 | `feeder.py finish --tokens N`: TSV → JSON, repair, place lookup, validate, then submit | none | - | - | done record | `N` is the **sum over calls of input + output + cache-read + cache-write** (cache reads counted at full weight) |
| - | Codex variant (`--engine codex`): one `codex exec -i <every image>`, GPT-6.1 Terra at xhigh, read-only sandbox. MORE, retry and the Codex agent fallback are the same as for Claude. **No Haiku screen** on machines without the claude CLI. | Terra xhigh | 1 (+ same extras) | the same v2 prompt on stdin | | 1,760 reads, mean **27.4k tokens** (input including cached input, plus output including reasoning); subscription-metered |

## 2. How often each path happens, and its share of the cost

Data: the `queue-state` done records (commit at 2026-12-09 07:03) whose `main_commit` descends from 50d898f, when
Claude lanes switched to the single reader. That is 12,040 records between 00:18 and 07:02 UTC. Of these, **8,265
issues come from Claude lanes** (`lanes.py claude`), joined to their `results/market_local/<id>/regions.json` and
`issue.json`.

The done records do not keep the lane's `how` string (it is only in each volunteer's lane log). So I classified
first readings by their recorded tokens against a fit of tokens on images and rows read. The fit was trimmed to the
one-call band: **1,670 + 3,450 per image + 24 per row**. "Second call" means 1.5-2.5x the prediction, and "2+ extra
calls / Opus fallback" means more than 2.5x.

Dollars are at API list prices:
- Sonnet 5.5: $2.50 per million for a 5-minute cache write, $0.10 for a cache read, $10 for output;
- Opus lean: $3.58 per million recorded tokens, the blended rate of 750 Opus-lane issues on 2026-12-08;
- Haiku: the `cost_usd` the screen recorded.

Raw tokens are the done-record sum plus 16.5k per Haiku page. Haiku tokens are about 20x cheaper than Sonnet's and
about 40x cheaper than Opus's, so the two columns disagree.

| path (Claude lanes, 8,265 issues) | issues | share | reader tokens per issue | share of $ | share of raw tokens |
|---|---|---|---|---|---|
| empty, **no model call at all** | 2,066 + 204 `_R` | 27.5% | 0 | 0 | 0 |
| empty after the **Haiku screen only** (about 7 pages screened each) | 1,287 + 219 `_R` | 18.2% | 0 (Haiku ≈ $0.013 per issue) | ≈ 6% (in the Haiku row below) | ≈ 44% |
| read: **Sonnet, one call** | 2,438 | 29.5% | 11.4k | **31%** ($0.040 each) | 7% (+23% Haiku) |
| read: Sonnet **+ a second call** (MORE re-read or retry) | 506 | 6.1% | 20.9k | 10% | 3% |
| read: Sonnet + **2 or more extra calls / Opus fallback** | 151 | 1.8% | 31.6k | 5.5% | 1% |
| read, **0 tokens reported** (imputed as one call) | 765 | 9.3% | (13.9k imputed) | 12% | - |
| **`_R` check reading, Opus lean** | 629 | 7.6% | 41.3k | **30%** ($0.148 each) | 7% |
| **Haiku screen, all paths** (19,497 pages; ≈ 2.4 pages per read, ≈ 7 per empty) | - | - | - | **11.5%** | **82%** |
| total | 8,265 | | | ≈ $309, **$0.037 per issue** | ≈ 391M |

Notes on the table:
- **"No model call" should be close to 0% in the current pipeline.** The screen runs on every issue. Every one of
  those 2,270 empties carries a Haiku summary with **0 pages screened and $0**: every Haiku call on that issue
  failed, so the empty verdict came from the OCR keyword screen alone.
  - They come from two volunteers: Addison LeClair (1,660 empties, **0 issues ever screened**) and Lea (502, none
    screened). Also 108 from @a_moral_animal, whose other issues screen normally.
  - On those machines, the read issues also go to Sonnet with unscreened OCR regions and every no-OCR page's overview.
    That makes those reads more expensive, and their empties less safe.
  - The cause is probably the `haiku` model alias, a login or a rate limit there. It needs a look on those machines;
    the code swallows the failure (`classify` returns None).
- The 765 zero-token reads are mostly on the same machines (Addison 568, Lea 172, Ame 119 including `_R`). Their cost
  is real but unrecorded.
- **Turns per issue, averaged over Claude-lane reads:**
  - Sonnet: about 1.12 calls per first reading;
  - Opus: about 5 API turns on each `_R` reading and on the ≤ 2% of first readings that fall back;
  - Haiku: about 2.4 calls on read issues and about 7 on empty ones.

## 3. Inside the Sonnet call: what the tokens are

A live probe of `single_reader.content()` with `claude -p --model sonnet --effort medium` cost $0.07 in all. It used
5 calls on 1870 issues: `probe/probe.py` in the scratchpad, results below.

| call | cache write | cache read | output (thinking) | $ |
|---|---|---|---|---|
| issue A (1 image), first | 4,518 | 0 | 137 (0) | 0.0127 |
| issue B (1 image), right after A | 4,053 | **0** | 56 (0) | 0.0107 |
| A again, retry-shaped (old reply + errors appended) | 802 | **3,917** | 137 | 0.0038 |
| issue C, rules block marked `cache_control` | 3,815 | 0 | 443 (288) | 0.0140 |
| issue D, rules block marked, right after C | 4,325 | **2,247** | 1,136 (407) | 0.0224 |

- **The fixed prefix is ≈ 2.2k tokens.** That is the CLI's system text plus SYS, the v2 rules and the output spec
  (4.5k characters), up to "ISSUE". page_skip's "4,800" intercept includes the reply. It is not the rules.
- **Nothing is shared across issues today.** The CLI puts the only cache breakpoint at the end of the message, after
  the images. Every issue writes its whole message at 1.25x and reads 0 (B, and every first read in effort-routing's
  335 stored calls).
  - That write pays off only on a retry (the earlier message is read at 0.05x) and partly on a MORE re-read.
  - That is about 8% of issues. Caching costs about 0.25x the input price on 92% of calls to save 0.95x on 8%: **a
    net loss of roughly 15% of input dollars**.
- **The CLI passes a block-level `cache_control` through.** With the rules block marked, the next issue read
  2,247 tokens from the cache, at the 512-token minimum for Sonnet 5.5. Lanes run continuously, so a 5-minute TTL
  stays warm.
- **Images:** about 2k tokens each. The first probe call held 1 zoom: 4,518 tokens minus ≈ 2.4k of text. On these
  1870 zooms, effort-routing's fit of input on image area gives about 1,300 tokens per megapixel. A production read
  sends 3.2-3.6 images, so **≈ 7k image tokens**.
- **Output:** about 24 visible tokens per transcribed row, plus thinking. At medium effort, thinking is about 40% of
  output (effort-routing: Sonnet medium ≈ 970 thinking tokens per issue on the validation set, low ≈ 490, high
  ≈ 1,840). A production read has 20.9 rows, so roughly 1.5-2.5k output tokens.

**Dollar split of an average one-call Sonnet read (≈ $0.040):**

| part | share |
|---|---|
| image input | ≈ 45% |
| fixed text prefix, written at 1.25x | ≈ 15% |
| visible output | ≈ 25% |
| thinking | ≈ 15% |

Output is billed at 4x the cache-write price, which is why it is ~40% of the dollars on ~15% of the tokens.

## 4. The biggest levers

| # | lever | what it saves | accuracy test? |
|---|---|---|---|
| 1 | **Fix the Haiku screen on the machines where it always fails** (and log why a call fails) | Those machines' reads drop unscreened OCR regions and overviews (they carry most of the 1.13 overviews per read). Their 2,270 "empty" issues get the screen's safety check. On those machines that is probably ~20-30% of reader images. | no: it is the tested pipeline |
| 2 | **`_R` check readings: Opus lean → Sonnet single** (or a lower `CHECK_EVERY` once a model is cleared) | `_R` is 30% of dollars at $0.148 an issue against $0.040 for single. Sonnet for `_R`: **≈ −22% of total dollars**. `CHECK_EVERY` 4 → 8 for cleared models: about −10%. | yes, and an owner decision: clearance is measured against Opus. Gate 2 already has Sonnet at 98.0% against Opus at 98.5% on 1,031 rows. |
| 3 | **Cache the fixed prefix**: mark the rules block (`content()[0]` up to "ISSUE") with `cache_control`, and test whether the trailing write can be dropped (e.g. without `FORCE_PROMPT_CACHING_5M`, keeping the explicit marker) | ≈ $0.0054 a call on the 2.2k prefix, and up to ≈ $0.003 more without the tail write premium. **≈ 13-20% of Sonnet dollars, ≈ 6-9% of the total.** | no: the same bytes reach the model. A 10-issue usage check (`cache_read_input_tokens` ≈ 2.2k) is enough. |
| 4 | **Fewer or smaller images**: <ul><li>`SCALE` 0.75 → 0.6 (−36% image tokens);</li><li>drop the per-page overview on Haiku-local pages where the quarter zoom is sent anyway;</li><li>no overviews for no-OCR pages that Haiku screened as none.</li></ul> | Images are ≈ 45% of Sonnet dollars. `SCALE` 0.6 ≈ −16% of Sonnet dollars; overviews ≈ −5-10% | **yes** for SCALE (small digits and fractions, `[½]`) and for dropping overviews (Haiku's quarter is sometimes the neighbouring one) |
| 5 | **Effort medium → low on the Sonnet single call** | Thinking ≈ 15% of Sonnet dollars, and low halves it: **≈ −7% of Sonnet dollars** | yes. Effort-routing found equal content (pooled 693 against 698 of 730) and more wrong pages, which are now repaired, but the most misreads (11 in one run). |
| 6 | **Haiku screen resolution / pages** (quarters cut from 2300 px wide → 1600; or the overview plus 2 halves; or fewer "every page" passes on empty issues) | Haiku is 11.5% of dollars (but 82% of raw tokens: decisive if a meter counts tokens rather than dollars). Quarters at 1600 px wide ≈ −50% of Haiku tokens, **≈ −6% of dollars** | **yes**: the screen test (notes/screen_test.md: 15/16 local pages, 0 false alarms) must be re-run, because recall on small local blocks is the point |

Not worth it:
- **Bigger default padding to avoid MORE re-reads.** Second calls are 6% of issues and ≈ 5% of dollars of *extra*
  calls. More padding enlarges every image of every read: images are ≈ 45% of Sonnet dollars, so even +10% area costs
  more than all MORE re-reads.
- **Fewer Opus fallbacks.** At most 1.8% of first readings (≈ 5% of dollars, an upper bound that also holds 3-call
  Sonnet reads). A second retry with Sonnet before Opus might halve it: ≈ −2-3%.
- **Page skip** (claude/page-skip): about −1.4% of reading tokens, and loses local cells.

**Instrumentation (cheap, no accuracy risk).** These would let the next cost map measure, not infer:
- pass the lane's `how` string (single / + retry / + enlarged / -> lean) and the usage split (cache write, cache read,
  output, thinking) into `finish --notes`;
- record Haiku call failures in `haiku_screen.json`;
- record the reason when `tokens` is 0.

## 5. Method and reproduction

- Done records and results:
  `git clone --depth 1 --filter=blob:none --no-checkout -b queue-state <repo>`, then a cone sparse checkout of
  `done/` and the 12,040 current-era `results/market_local/<id>` directories.
- "Current era": `main_commit` among `git rev-list 50d898f67d..origin/main`.
- Images per read: `prefetch_zooms.plan(regions)` plus `pages_without_ocr`.
- Haiku pages and $:
  - empties: the finish note ("N pages screened, $X");
  - reads: `regions.json` `haiku_screen`.
- Opus lean turn structure and blended price: `work/lanes/claude-*.log` (Opus lanes, 2026-12-08: 808 result events,
  750 issues finished, 4,885 turns, $206.87 in all).
- Sonnet usage split: `ns-effort` work dir (`effort_routing` raw replies, 335 calls) and the 5-call probe above.

Caveats:
- The path split of first readings is inferred from token totals, not logged. The ±15% band around one call cannot
  tell a cheap second call (a retry read from cache) from a large single call.
- The output share of the production call (13-20%) is estimated, not measured.
- Dollars are API list prices. Volunteers run on subscriptions, whose meters weight models differently from raw
  tokens.
