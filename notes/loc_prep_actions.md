# loc_prep on GitHub Actions

Long jobs started in a cloud session die when the session idles and its machine is reclaimed (the LoC chain stopped
after 2 batches that way on 2026-12-08). `.github/workflows/loc_prep.yml` runs the LoC download-and-prepare chain
(`scripts/markets/loc_prep.py`) on GitHub's runners instead. Standard runners are free for public repositories; a
public repository gets about 20 of them at once.

## Two jobs, scaled differently

- **prelocate: a matrix of parallel jobs (default 16).** Each runs `loc_prep.py --one-shot --mode prelocate --shard
  I/N`: per batch one bulk OCR tarball download (LoC's designated bulk-download path; seconds) plus one bag manifest,
  then 15-25 minutes of CPU parsing, upload of `market_local/bulk_regions/<batch>.jsonl.gz` to Hugging Face and a commit
  to `data/markets/bulk_regions/` on main. Pre-locating is mostly CPU, so it scales with the number of runners.
  `--shard I/N` makes job I start with every N-th batch of the plan from position I (then the rest), so jobs rarely
  race for the same batch; the claims branch makes sure no batch is done twice.
- **images: one job at a time.** `--mode images` stages the rank-0 market page images (`bulk_images.py`) of batches
  already pre-located on HF whose `market_local/page_images/<batch>.tar` is missing, in the same open-issues order.
  LoC paces image requests per client (the code keeps to 120 a minute); running this on several runners would
  multiply that across addresses, which we do not do. Readers fetch any page that is not staged themselves, so images
  lagging behind pre-locating costs little.
- **Weekly fill (2026-12-09).** The images job also stages the focus states' weekly-fill issues
  (`scope_order.py --weekly`, index layers 4 and 5; `notes/weekly_thickening.md`) as shards
  `market_local/page_images/<batch>.fill4` / `.fill5` (`bulk_images.py --ranks 4|5 --issues <ids>`): only the fill
  issues the queue will still hand out (unread, in open paper-decades), for batches with at least `LOC_PREP_FILL_MIN`
  (10) of them. Shards are never rewritten, so fill issues of decades that open later are fetched live by readers.
  All image steps (rank 0, fill 4, fill 5) go in claim order: by the median queue position of the shard's open
  issues, which gives the focus states' monthly issues, then twice-a-month fill, then the other weeks, then the other
  states' monthly issues. `staged_images.py` reads all four shard kinds and looks a batch up again every 30 minutes.
  Cost of the ~61k open fill issues (1.06 market pages an issue measured on 17,600 fill issues in 30 focus batches;
  4.5 MB a staged page, 5.6 MB a source jp2): about 65,000 pages, **about 290 GB more on Hugging Face** (page_images held
  61 GB on 2026-12-09), about 65,000 jp2 requests to tile.loc.gov (~365 GB) plus up to one METS request an issue where
  file names are not sequential, at the same pace rules. At the measured 1,400-1,600 pages an hour of the single images
  job, about 43 hours (~2,600 runner minutes; free on a public repository) during which the other states' rank-0 images
  wait.

Both start every hour (cron `17 * * * *`) and on demand. Every shard (`loc-prep-prelocate-<I>`) and the images job
(`loc-prep-images`) has its own concurrency group with `cancel-in-progress: false`: a shard's next run waits until its
running one ends (300-minute budget), so the runs follow each other back to back. GitHub keeps at most one waiting run
per group and cancels the older waiting one when a newer one queues, so hourly runs never pile up; this is why most
hourly runs show as "cancelled" in the Actions tab. That is expected.

## Keepalive (continuous runs)

GitHub never fired the hourly schedule for this workflow: from its creation (2026-12-08 18:09Z) to 2026-12-09 02:10Z
there was not one `schedule` run (`actions/runs?event=schedule` total 0), although the workflow is active, on the
default branch, valid, in a public non-fork repository, and last changed by a push from the owner. GitHub documents
scheduled runs as best effort (delayed or dropped under load); there is no setting to fix this from our side. So the
workflow carries itself on: its last job, `keepalive` ("dispatch the next run"), runs after the others (unless the run
was cancelled, is a dry run, or the repository variable `LOC_PREP_CHAIN` is `0`), waits until the run is at least 30
minutes old (so a fault that ends every job at once cannot make runs spin), runs `loc_prep.py --status` (read-only:
work left that no live claim holds, and `block.json`), and then dispatches the next run with `gh workflow run` and
the `GITHUB_TOKEN` (`actions: write`; `workflow_dispatch` is the documented exception that lets the `GITHUB_TOKEN`
start a run) if: no LoC block is active, work is left for this run's kinds of job, and no other loc_prep run is still
busy (of two runs that are both only in keepalive, the newer one dispatches). The next run gets the same inputs.
Per-job budgets are capped at 300 minutes (timeout 330, GitHub's limit 360). The chain stops by itself when the work
is done or LoC blocks us; the hourly schedule (if GitHub fires it) or Run workflow starts it again. Each run waits for
its slowest shard before dispatching, so runners idle for up to ~30 minutes between runs.

## Matrix size

- Default 16. Change it permanently with the repository variable `LOC_PREP_SHARDS` (Settings -> Secrets and variables
  -> Actions -> Variables -> New repository variable, e.g. `8`); for one manual run, the `shards` input of Run
  workflow. Capped at 19 (one runner left for the images job). With fewer shards, the groups of the higher numbers
  simply stop getting runs.
- Expected rate: a shard does about 11-13 batches in a 300-minute run (no batch is started with under 35 minutes left)
  and gets about 4.5 runs a day, so roughly 50-60 batches a shard a day, **about 800-950 batches a day with 16 shards**
  while there is work (fewer if runner CPUs are slower than the 18-25 minutes a batch measured in cloud sessions).
  On 2026-12-08 the plan held 1,607 batches with open market_local tasks (27,112 open tasks), none pre-located yet, so
  a 16-wide matrix should finish them in about two days; after that the matrix jobs mostly find nothing to do and end
  within a few minutes (new batches open up as screens finish). The
  images job does a batch in about 3-10 minutes (rank-0 pages only), i.e. a few hundred batches a day at most; it keeps
  working through the backlog after pre-locating is done.
- Load on others: per batch, LoC sees one bulk tarball download, one bag manifest and 3 paced IIIF info.json checks; a
  16-wide matrix makes about 50 such batches an hour. Hugging Face gets one commit per batch (~50 an hour), under its
  commit rate limit for a repository; `bulk_prelocate`/`bulk_images` retry on errors. Main gets one commit per batch
  from `github-actions[bot]` (with a `Workflow run:` link); pushes rebase onto a fresh main and retry with jitter.

## Claims (no duplicate work)

Before a step, a machine commits `claims/<kind>/<batch>.json` (kind `prelocate` or `images`) to the branch
`loc-prep-claims` and pushes it. Git refuses a non-fast-forward push, so of machines claiming at once one wins; the
others re-read the branch after a random, growing pause (up to 30 tries) and skip a step someone else holds. Tested
with 16 concurrent pushers: exactly one won a contested batch, all won their own, the slowest needed 14 tries.
A claim records batch, kind, owner (`gha:<run id>:p<shard>`, `gha:<run id>:images` or `host:<hostname>`), status
(`working`, `done`, `failed`, `released`), time, fails and the run link. A `working` claim older than 6 hours
(`LOC_PREP_CLAIM_TTL_H`) is stale; 3 fails on any machine give the step up. Claims from older code
(`claims/<batch>.json`, the cloud chain before it reloads) still count for both kinds. After winning a claim the machine
re-checks HF and main; right before uploading, `bulk_prelocate.py` and `bulk_images.py` check HF again and never
overwrite an existing file.

## LoC blocks

If a job meets a block (403/429 on its start-up probe, twice on a bulk download, or a second 429/CAPTCHA within the
hour in `bulk_images.py`), it writes `block.json` (`{"until", "until_utc", "by", "reason"}`) on the claims branch for 90
minutes (`LOC_PREP_BLOCK_MIN`), releases its claim and exits 0 with `LOC BLOCKED` in the log. Every job reads
`block.json` when it plans and before each step, and exits 0 (the cloud chain waits) until it has expired; the next
hourly run after that tries again. If blocks keep recurring, lower the matrix size or disable the workflow and tell the
owner. To lift a marker early, delete `block.json` from the claims branch.

## Run, watch, stop

- **Run now:** Actions tab -> `loc_prep` -> Run workflow (branch main). Inputs: shards, prelocate on/off, images on/off,
  time budget, max batches per job, dry run (plan, skip and claim logic only; no downloads).
- **Stop:** Actions tab -> `loc_prep` -> `...` -> Disable workflow (or set the repository variable `LOC_PREP_CHAIN` to
  `0`, which stops only the self-dispatching), then cancel running runs from their pages (a job
  that is cancelled leaves a `working` claim, which goes stale after 6 hours, and possibly partial images on HF under
  `_partial/`, which the next images run resumes). Enable again the same way. To stop only the matrix, set
  `LOC_PREP_SHARDS` to 1.
- **Watch:** each job's log, or the artifacts `loc_prep-logs-<run id>-p<shard>` / `-images` (chain.log, steps.tsv,
  bulk logs). Progress shows on `loc-prep-claims` (one commit per claim and release) and as `bulk_regions:` commits on
  main.
- **Needs:** the repository secret `HF_TOKEN` (Settings -> Secrets and variables -> Actions -> New repository secret),
  a Hugging Face token with write access to `captgouda24/newspaper-ads-data`. Without it every job fails at "Check
  setup" with `HF_TOKEN empty`. No other secret besides the default `GITHUB_TOKEN` (`permissions: contents: write`).
- Scheduled workflows run only from the default branch, so changes take effect once merged to main.

## Hung images steps and the shared LoC budget (audit 2026-12-12)

- **Hangs.** Three of the four images jobs from 2026-12-09 to 2026-12-11 stopped making progress right after
  `start:` of a shard and sat there until GitHub killed the job at its 330-minute timeout: run 48368046973
  (mimtptc_chelsea_ver01.fill4, 20:25 -> 23:28), 48691484423 (iahi_feebas_ver01.fill5, 01:58 -> 07:06), 48845187515
  (tu_dottie_ver01, 22:07 -> 23:45). A killed job runs no `finally`, so the claim stayed `working` until it went stale,
  and the job's last hours staged nothing. The hang is transient: tu_dottie_ver01 staged in 70 s from a cloud session
  on 2026-12-12 (now on HF). Fixes: bulk_images.py has a stall watchdog (no log line, LoC answer or finished page for
  `BULK_STALL_MIN` minutes, default 30: it writes every thread's stack to `images_log.txt` and exits 70, pages kept
  for the next run; known long phases such as a LoC back-off pause, an upload or a bulk OCR download extend the
  allowance), and loc_prep.py kills an images step that outlives the job's budget + 10 minutes (exit 124 in
  steps.tsv). The next hang leaves its stack in the job's `-images` artifact; `kill -USR1 <pid>` prints the stacks of
  a running bulk_images.py (e.g. on the server).
- **Budget.** The server that runs scripts/server/run_downloader.sh stages the same market page images (same script,
  its own batch order, no claims; shards on HF are skipped by both, and no shard was uploaded twice) at up to 120
  storage requests a minute. The images job therefore runs at 30 a minute (`LOC_RATE_STORAGE_PER_MIN`, repository
  variable `LOC_PREP_IMAGES_PER_MIN`, can only lower scripts/loc_rate.py's 120), so the two stay within LoC's 150
  together. Measured before the cap: the images job averaged 13-28 pages a minute while downloading (peak shards
  ~50), and HF uploads that came from outside any Actions window (2026-12-10 12:31 - 12-11 01:36, 58 shards, 10,836
  pages) average 14 pages a minute. No page_images shard has been uploaded from outside an Actions window since
  2026-12-11 07:54, although 1,284 pre-located batches still had no images on 12-11 20:28: the server looks stalled
  or stopped (check `journalctl -u loc-download`; a restart picks up the watchdog). While it is stopped the variable
  can go up to 120.
- **Schedule vs LOC_PREP_CHAIN.** `LOC_PREP_CHAIN=0` stops only the keepalive dispatch: the keepalive job was skipped
  in every run since 2026-12-10, while GitHub still fired the hourly schedule four times in three days (12-09 17:57,
  12-10 07:40, 12-11 01:36, 12-11 18:14), each a full 16-job prelocate matrix plus the images job.

## Locally

```bash
python3 -I scripts/markets/loc_prep.py --one-shot --dry-run --mode prelocate --shard 0/4   # plan, skips, one claim
python3 -I scripts/markets/loc_prep.py --one-shot --max-minutes 60 --max-batches 1          # both steps, one batch
```
The cloud chain (`loc_prep_start.sh`, mode `both`) uses the same claims; `touch work/loc_prep/restart` reloads it with
new code after its current batch. Parallel processes need distinct `LOC_PREP_OWNER` values.
