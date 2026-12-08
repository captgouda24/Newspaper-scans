# loc_prep on GitHub Actions

Long jobs started in a cloud session die when the session idles and its machine is reclaimed (the LoC chain stopped
after 2 batches that way on 2026-12-08). `.github/workflows/loc_prep.yml` runs the LoC download-and-prepare chain
(`scripts/markets/loc_prep.py`: pre-locate a batch from LoC's bulk OCR, upload `market_local/bulk_regions/<batch>.jsonl.gz`
to Hugging Face, commit it to `data/markets/bulk_regions/` on main, stage the batch's rank-0 market page images with
`bulk_images.py`) on GitHub's runners instead. Standard runners are free for public repositories.

## What a run does

- Starts every 2 hours (cron `17 */2 * * *`) and on demand. `concurrency: loc-prep` lets one run at a time; a run that
  is due while another is going waits, so with the 300-minute budget the runs follow each other back to back.
- Checks out main, installs `requests pillow huggingface_hub`, checks `HF_TOKEN` (without printing it), then runs
  `python -I scripts/markets/loc_prep.py --one-shot --max-minutes 300`: plans (queue-state checkout, same ranking as
  the chain), skips batches already on HF or main or claimed by another machine, and works batch after batch. No batch
  is started with under 45 minutes left; the images step gets the remaining time (`bulk_images.py --hours`, which uploads
  partial work to `_partial/` for the next run). Every local file of a batch is deleted after upload (runner disk ~14 GB).
- Commits on main come from `github-actions[bot]` with a `Workflow run:` link; pushes rebase onto a fresh main and retry.
- LoC limits are as in the code: `scripts/loc_rate.py` pacing, honest User-Agent, a machine-wide pause of
  max(Retry-After, 2 min) on 403/429. If LoC refuses the runner (403/429 on the start-up probe, twice on a bulk download,
  or a second 429/CAPTCHA within the hour in `bulk_images.py`), the run logs `LOC BLOCKED` and exits 0; the next
  scheduled run tries again. If that keeps happening, disable the workflow.
- Logs: the run's page in the Actions tab, plus the artifact `loc_prep-logs-<run id>` (chain.log, steps.tsv, bulk logs).

## Claims (no duplicate work with the cloud chain)

Before a batch, a machine commits `claims/<batch>.json` to the branch `loc-prep-claims` and pushes it. Git refuses a
non-fast-forward push, so if two machines claim at once one wins; the other re-reads the claim and skips the batch.
A claim records owner (`gha:<run id>` or `host:<hostname>`), status (`working`, `done`, `failed`, `released`), time and
fails. A `working` claim older than 6 hours (`LOC_PREP_CLAIM_TTL_H`) is stale; 3 fails on any machine give a batch up.
After winning a claim the machine re-checks HF and main, and right before uploading, `bulk_prelocate.py` and
`bulk_images.py` check HF again and never overwrite an existing file. The cloud chain (`loc_prep_start.sh`) uses the
same code, so it claims too once it runs this version (`touch work/loc_prep/restart` reloads it after its current batch).

## Run, watch, stop

- **Run now:** Actions tab -> `loc_prep` -> Run workflow (branch main). Inputs: time budget, max batches, images on/off,
  dry run (plan, skip and claim logic only; no downloads).
- **Stop:** Actions tab -> `loc_prep` -> `...` -> Disable workflow (cancel a running run from its page). Enable again
  the same way.
- **Needs:** the repository secret `HF_TOKEN` (Settings -> Secrets and variables -> Actions -> New repository secret), a
  Hugging Face token with write access to `captgouda24/newspaper-ads-data`. Without it the run fails at "Check setup".
  The workflow uses no other secret besides the default `GITHUB_TOKEN` (`permissions: contents: write`).
- Scheduled workflows run only from the default branch, so the workflow is active once merged to main.

## Locally

```bash
python3 -I scripts/markets/loc_prep.py --one-shot --dry-run            # plan, skips, claim + release of one batch
python3 -I scripts/markets/loc_prep.py --one-shot --max-minutes 60 --max-batches 1
```
