# Running `scripts/markets/bulk_images.py` as a scheduled GitHub Actions job (example only)

This is documentation, not an active workflow: nothing in `.github/workflows/` runs it. The owner has not chosen where
the image staging runs (their computer, a university cluster, or Actions). To use Actions, copy the YAML below into
`.github/workflows/bulk_images.yml`.

How it fits Actions' limits:

- A job may run at most 6 hours. `--hours 5.5` stops before that: no new pages after 5.5 h minus 20 minutes
  (`--reserve-min`), then the pages in flight finish and the unfinished batch is uploaded to
  `market_local/page_images/_partial/<batch>.tar`. The next job downloads that file and carries on, so nothing is
  lost between runners.
- Finished batches are listed on Hugging Face (`market_local/page_images/<batch>.tar`), and every run skips them, so
  the schedule can fire every 6 hours until the sample is done. `concurrency` keeps two runs from overlapping:
  LoC's limit is per address, and `scripts/loc_rate.py` only paces processes on one machine.
- Disk: a hosted runner has about 14 GB free; one batch needs at most a few GB (JPEGs plus the tar), and the bulk
  OCR tarball (about 1-1.5 GB) when a batch has no `bulk_regions` file yet.
- The token: add a repository secret `HF_TOKEN` (a Hugging Face token with write access to
  `captgouda24/newspaper-ads-data`). Never put its value in the workflow file.

```yaml
name: bulk market page images
on:
  schedule:
    - cron: "17 */6 * * *"     # every 6 hours
  workflow_dispatch: {}
concurrency:
  group: bulk-images            # one run at a time (LoC's limit is per address)
  cancel-in-progress: false
jobs:
  stage:
    runs-on: ubuntu-latest
    timeout-minutes: 355
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 1
      - name: fetch the market_local index (branch queue-state)
        run: git fetch --depth 1 origin queue-state
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install requests pillow huggingface_hub
      - name: stage images
        env:
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
        run: python3 -I scripts/markets/bulk_images.py --hours 5.5
      - name: keep the log
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: images-log-${{ github.run_id }}
          path: work/bulk/images_log.txt
```

Notes:

- Add `--ranks 0 1 2` once all rank-0 batches are done (the log says `0 shards to do`), to stage the month's
  fall-back issues where the sample issue has no market page.
- Pillow's manylinux wheels include OpenJPEG, so JPEG 2000 decodes without extra packages.
- On a cluster or a laptop, run the same command without `--hours` (for example under `nohup` or a batch scheduler);
  a restart resumes from `work/bulk/images/` or from the partial upload.
