---
name: dun-new-edition
description: Bring one edition of the R. G. Dun reference book through the small-model pipeline, from Opus-labelled sample tasks to a checked upload. Use when asked to "do a new book", "run edition 19xx", or to continue such a run.
---

# A new Dun edition, end to end

You supervise the run so the owner does not have to. Work through the stages in order; each leaves files that say
it is done, so a later session can pick up where an earlier one stopped. The reference for every command is
`nd/EDITIONS.md`; this page is the order of work, the checks between stages, and what went wrong before.

`ED` is the edition (`1912-01`), `W=output/smallmodel_test/dun/editions/$ED`, `PY` a Python with numpy and Pillow
(the worker's own: `~/.nd-worker-blazar/venv/bin/python`), `DATA` the coordinator's data folder
(`~/src/docker/nd/data`). Model servers: on a volunteer machine through its tunnel (ports 18101 GLM-OCR, 18104 `dun`,
18105 `dunb`), on a rented card 8101, 8104, 8105.

Long steps go in the background (project `CLAUDE.md`). Start anything that must outlive the session detached
(`setsid nohup ... &`) and write its output to a file.

## Before you start

- The edition's tasks must be in `$DATA/tasks.csv` (it lists every edition from 1900 to 1924).
- Nothing else of yours is reading: `nd/tools/night_check.sh`.
- Tell the owner which edition, how many tasks, and the expected time and cost. A volunteer machine alone does about
  33 tasks an hour; a rented 16 GB card about 30, at about $0.002 a task.

## 1. Sample tasks (5 minutes)

```bash
$PY scripts/smallmodel/dun_edition.py plan $W --edition $ED --train 6 --holdout 2 --tasks-csv $DATA/tasks.csv
```

Done when `$W/plan.json` exists and every task has 60 crops. Then check that no sampled task is a bank directory,
map or other non-listing: read their running heads (no need to look at images yourself):

```bash
$PY - <<'E'
import sys, glob; sys.path.insert(0, "scripts/smallmodel"); import dun_heads
for d in sorted(glob.glob("output/smallmodel_test/dun/editions/ED/D*")):          # put the edition in
    print(d[-19:], {k: dun_heads.parse_head(v) or v[:24] for k, v in dun_heads.read_heads(d + "/crops", "glm-ocr", "http://127.0.0.1:18101/v1").items()})
E
```

Every page should name a state or a city. A task headed "BANKS AND BANKERS" (1912: the first Iowa sample) is swapped
in `plan.json` for a listing task nearby, with its crops cut by `dun_crops_local.make_crops`. Both held-out tasks
must be ordinary listings.

## 2. Labels from Claude Opus (15 minutes, about 1.8 million tokens)

```bash
python3 scripts/smallmodel/dun_edition.py brief $W --todo      # one JSON line per scan image, with the brief
```

Write each brief to a file and dispatch one `scan-worker` per image (model `opus`, effort `low`, as the task guide
says), all at once: "Your task brief is in the file <file>. Read it and follow it exactly." Then:

```bash
python3 scripts/smallmodel/dun_edition.py check $W             # rows and hard errors per labelled task
```

Dispatch again any image `brief --todo` still lists. Done when it lists none. A handful of hard errors per task is
normal.

## 3. Measure the current readers (15 minutes)

Run `dun_run.py` on each sampled task into `$W/_run_zero/<task>` (command in `nd/EDITIONS.md`, step 3), then

```bash
python3 scripts/smallmodel/dun_edition.py score $W $W/_run_zero --label zero
```

**The bar:** full rows (firm name, capital code, credit code all equal to the labels) at 98% or more and rating codes
at 99% or more, on the two held-out tasks. January 1913 passed without training; January 1920 did not.

- At or over the bar: skip to stage 5.
- Under it: stage 4. Say so to the owner, with the scores, before spending on a card.

## 4. Fine-tune (only if stage 3 says so; its own step, never straight to the swarm)

Follow `nd/EDITIONS.md` steps 4 and 5: `ftdata`, `ft_train.py` once per reader on a rented 24 GB card (about 15
minutes), then score the new readers on the held-out tasks **of every edition done so far**. Keep them only if
nothing got worse. Release the card.

Publishing new readers changes what every worker runs. Do it (`use_models.py`, `nd/worker/build_image.sh`, upload to
`captgouda24/dun-reader-models`) only after you have read the scores yourself and written them down for the owner.
Before training, check whether `dun_make_ft_data.py` still labels slices of full-width city headings as full town
lines; that teaches the readers to invent headings ("SILICON VALLEY") and should be fixed first.

## 5. Run

```bash
docker exec nd-web bun run api/coordinator/admin_cli.ts load-tasks /data/tasks.csv --editions $ED
```

Start the volunteer worker if it is not running; rent cards only if the owner asked for speed
(`nd/tools/vast_workers.sh fleet N`; the Vast credit is the owner's own money and the spend cap). Start the
babysitter detached, one pass every 30 minutes until it writes FINISHED:

```bash
nd/tools/babysit.py --log ~/.nd-vast/run-$ED.log
```

A log line with ATTENTION needs you: read `nd/tools/night_check.sh` and act. Known stalls: the volunteer machine's
tunnel wants a fresh login (only the owner can approve it); a stretch parked after three failures (find the cause in
the worker's stretch log before requeueing; never just requeue).

Packages build themselves as results arrive (`nd-packager` container). Nothing to do unless a rule changes; then
raise `PACKAGER` in `nd/server/tools/package_tasks.py` and restart the container.

When the babysitter has written FINISHED, package everything once more, so that every task has seen the running heads
of its neighbours (a task packaged before the next one was read could not look past its last page):

```bash
docker exec nd-packager python3 /repo/nd/server/tools/package_tasks.py /data --again --jobs 3
```

## 6. Quality check (30 minutes, about 2 million tokens)

```bash
$PY nd/tools/qa/qa_prepare.py $DATA $W/qa --editions ${ED%-*}      # sample, lists, images (two downloads at a time)
```

Dispatch one `scan-worker` (model `opus`) per list in `$W/qa` with the brief of its kind
(`nd/tools/qa/BRIEF_ROWS.md` for `page_*`, `BRIEF_EMPTY.md` for `empty_*`, `BRIEF_NOCROP.md` for `nocrop_*`), ten at
a time. Save each reply as `$W/qa/answers/<list name>`, then `python3 nd/tools/qa/qa_tally.py $W/qa`.

Compare with the first run (January 1913 and 1920): rating codes wrong on under 0.5% of rows, trade 0.9%, firm name
1.6%, town 2.4% on a sample that takes the hardest rows; every empty task rightly empty; three short last pages
missed by the cutter. Also look, without any model, at the forty largest towns per edition and at the rows with no
town: a big city under a small town's name, or a firm's name as a town, is the fault that hid for a whole day in the
first run.

Fix what the check finds before publishing: a page the readers never saw is read again
(`admin_cli.ts reread --loc <volume> --tasks <task>`); a rule fault is fixed in `scripts/smallmodel/dun_towns.py`
with a test in `test_dun_heads.py`, then everything is rebuilt and the page checked again.

## 7. Confirm with the owner, then publish

Show the owner the tally and the known faults. Only on their yes:

- add the edition's figures to `nd/hf/DATASET_README.md`;
- `HF_TOKEN=... setsid nohup $PY nd/tools/hf_upload.py $DATA --editions ${ED%-*} > upload.log 2>&1 &`
  (the owner gives the token through a private prompt; never write it to a file or a log).

The tasks are **not** claimed in the project queue and nothing is pushed to the queue branch; that is a separate
decision of the owner's.

## What not to do

- Do not fetch from `tile.loc.gov` faster than two or three downloads at a time from one address: it answers HTTP 429
  for about an hour (it did after 1,400 requests at eight at a time).
- Do not make more than a few commits an hour to the Hugging Face dataset: upload 100 tasks per commit.
- Do not push a large upload from the owner's line without asking; `nd/tools/upcap on` caps the image upload.
- Do not trust a count of rows as a sign of quality. Look at the towns.
- Do not stop a run, a container or a machine you did not start, and release every rented card you did.
