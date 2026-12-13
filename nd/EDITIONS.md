# Bringing a new Dun edition into the small-model pipeline

Research, local only. Inputs: a Claude subscription (for a few labelled sample tasks), a few dollars of rented GPU (or a
24 GB card of your own) and the coordinator. Output: the whole edition transcribed by volunteers' or rented cards.

The loop was run end to end on 2026-12-10 for the January 1920 edition (and, without the training step, for January
1913). Numbers from that run are in the last section.

## The steps

All commands from the repository root. `W` is a work folder for the edition, e.g. `W=work_dun/editions/1920-01`.
`PY` is any Python with numpy and pillow (the worker's own environment will do: `~/.nd-worker/venv/bin/python`).

1. **Sample tasks and cut their crops** (about 5 minutes; downloads the scans from the Library of Congress):
   ```bash
   $PY scripts/smallmodel/dun_edition.py plan $W --edition 1920-01 --train 6 --holdout 2 --tasks-csv <tasks.csv of the queue>
   ```
   Look at one crop per task (or the contact sheet you make from them) before paying for labels: a sampled task can be a
   bank directory or legal text, which is useless as a held-out task. Edit `$W/plan.json` to swap such a task or change
   its role. Both held-out tasks must be ordinary firm listings.

2. **Label them with Claude** (Opus, low effort, the project's own worker brief: one worker per scan image):
   ```bash
   python3 scripts/smallmodel/dun_edition.py brief $W --todo      # one JSON line per image, with the brief to send
   ```
   Dispatch each brief to a `scan-worker` subagent (`model: opus`, `effort: low`). Sixteen workers for eight tasks ran
   at the same time without trouble: 6 to 9 minutes and about 110,000 tokens each. Then:
   ```bash
   python3 scripts/smallmodel/dun_edition.py check $W             # the project's build_rows.py on every labelled task
   ```
   Re-dispatch an image whose files are missing. A handful of hard errors per task is normal.

3. **Measure the current readers on the new edition** before training anything:
   ```bash
   $PY scripts/smallmodel/dun_run.py --loc-id <loc> --edition 1920-01 --first <a> --last <b> --out $W/_run_zero/<task> ... # per task
   python3 scripts/smallmodel/dun_edition.py score $W $W/_run_zero --label zero
   ```
   `full row` (firm name, capital code and credit code all equal to Claude's) at 98% or more and rating codes at 99% or
   more is the level of the editions the readers were trained on. January 1913 was there without any training. In that
   case skip to step 6.

4. **Fine-tune both readers on the labelled tasks**, starting from the current weights (15 minutes on a rented RTX 4090):
   ```bash
   python3 scripts/smallmodel/dun_edition.py ftdata $W            # $W/ft/train.jsonl, train.holdout.jsonl, crops/
   # on the card (24 GB; --grad-ckpt is needed there, without it almost every example runs out of memory):
   python ft_train.py ft/train.jsonl ft/crops out/ft_glm_dun_vN  --model <current GLM-OCR reader folder>  --epochs 3 --lr 1e-5 --grad-ckpt
   python ft_train.py ft/train.jsonl ft/crops out/ft_ovis_dun_vN --model <current OvisOCR3 reader folder> --epochs 3 --lr 1e-5 --grad-ckpt
   ```
   The current reader folders are the `.tar` archives in the coordinator's `data/dl/models/`. The environment the
   worker's installer makes with `ND_BACKEND=vllm` has everything `ft_train.py` needs.

5. **Check the new readers on held-out tasks of every edition done so far**, not only the new one. Serve them with vLLM
   (`vllm serve out/ft_glm_dun_vN --served-model-name dun --port 8104 ...`, the same for `dunb` on 8105 and the released
   `zai-org/GLM-OCR` as `glm-ocr` on 8101), rerun step 3 with `--label ft`, and rerun the older editions' held-out tasks.
   Keep the new version only if it is at least as good everywhere.

6. **Publish and run.**
   ```bash
   scripts/smallmodel/dun_to_gguf.sh <llama.cpp b13070 checkout> <python> out/ft_glm_dun_vN  <dl>/models/ft_glm_dun_vN    # .gguf + .mmproj.gguf
   tar -C out -cf <dl>/models/ft_glm_dun_vN.tar ft_glm_dun_vN                                                           # same for ovis
   python3 nd/server/tools/use_models.py <coordinator data dir> dun=ft_glm_dun_vN dunb=ft_ovis_dun_vN
   docker compose exec -T nd-coordinator python -m ndserver.admin load-tasks --editions 1920-01 /data/tasks.csv
   ```
   Workers (0.5.0 or later) pick up the new readers by themselves; see the next section. One model version serves all
   editions: nothing is edition-specific on the workers.

## Running, checking and publishing the edition

What follows step 6, as done for January 1913 and January 1920 (11 and 12 December 2026).

7. **Run the swarm.** Rent cards (`nd/tools/vast_workers.sh fleet 3`) and run the babysitter every half hour until it
   writes FINISHED:
   ```bash
   nd/tools/babysit.py            # one pass: replaces a broken card, releases all when done or when credit runs low
   ```
   It writes one line per pass to `~/.nd-vast/night.log`; a line with ATTENTION needs a person (or a Claude check
   that reads the line). `nd/tools/night_check.sh` shows the whole picture. The rented-card image must hold the
   current worker: run `nd/worker/build_image.sh` after every worker change (`nd/tools/upcap on` caps its upload).
8. **Packages build themselves.** The `nd-packager` container (`nd/server/tools/package_tasks.py --loop`) builds each
   task's rows again from the stored readings with the rules of this checkout, in page order. From worker 0.6.0 the
   trace of a task holds the running heads of its pages, and from 0.6.2 the city headings, so nothing has to be
   fetched. For older results `nd/server/tools/running_heads.py` reads the heads from the Library of Congress scans
   (slowly: two downloads at a time). After a change of rules, raise `PACKAGER` in `package_tasks.py` and restart the
   container: everything is built again in about ten minutes.
9. **Quality check with Claude Opus** (`nd/tools/qa/`):
   ```bash
   $PY nd/tools/qa/qa_prepare.py <coordinator data dir> $W/qa --editions 1913,1920
   # dispatch one scan-worker (model opus) per list in $W/qa with its brief; save each reply in $W/qa/answers/
   python3 nd/tools/qa/qa_tally.py $W/qa
   ```
   Three checks: rows of 15 sampled pages per edition against the scans, field by field; every task with no rows (is it
   really not a listing?); every page side that got no crops (does it hold listings?). The first run found: rating
   codes wrong on under 0.5% of rows, firm names on 1.6%, towns on 2.4%; all 99 empty tasks rightly empty; and three
   short last pages of states that the page cutter had skipped (fixed in worker 0.6.1, the stretches read again with
   `admin_cli.ts reread`).
10. **Publish**, once the owner has seen the report:
    ```bash
    HF_TOKEN=... setsid nohup $PY nd/tools/hf_upload.py <coordinator data dir> --editions 1913,1920 > upload.log 2>&1 &
    ```
    to the dataset `captgouda24/r-g-dun` (card: `nd/hf/DATASET_README.md`; add the edition's figures to it first).
    Readers go to the model repository `captgouda24/dun-reader-models` (card: `nd/hf/MODEL_README.md`).

What went wrong in that first run, and what the rules now do about it, is in the docstrings of
`scripts/smallmodel/dun_towns.py` and `dun_heads.py`: in short, a page inside a large city names the city only in its
running head, which the readers leave out, so every city took the name of the small town before it until the running
heads were read. Open points: the readers still write made-up town lines for slices of a city heading (the training
labels teach it; `dun_make_ft_data.py` should label such slices as band marks before the next fine-tune), town names
are not spell-checked, and the first firm of a city in a column can land in the town above.

## Publishing a new reader version

From fine-tuned weights to every worker using them. `<dl>` is the coordinator's `data/dl` folder; `N` is a version
number never used before (the tool refuses to put different files under a name it already lists).

1. Make the llama.cpp files from each fine-tuned folder:
   ```bash
   scripts/smallmodel/dun_to_gguf.sh <llama.cpp b13070 checkout> <python> out/ft_glm_dun_vN  <dl>/models/ft_glm_dun_vN
   scripts/smallmodel/dun_to_gguf.sh <llama.cpp b13070 checkout> <python> out/ft_ovis_dun_vN <dl>/models/ft_ovis_dun_vN
   ```
   This writes `<stem>.gguf` and `<stem>.mmproj.gguf` beside each other.
2. Pack the folders for vLLM (the archive must hold the folder itself, with `config.json` inside):
   ```bash
   tar -C out -cf <dl>/models/ft_glm_dun_vN.tar  ft_glm_dun_vN
   tar -C out -cf <dl>/models/ft_ovis_dun_vN.tar ft_ovis_dun_vN
   ```
3. Check first, then publish (the only step that changes anything; the coordinator needs no restart):
   ```bash
   python3 nd/server/tools/use_models.py <coordinator data dir> dun=ft_glm_dun_vN dunb=ft_ovis_dun_vN --dry-run
   python3 nd/server/tools/use_models.py <coordinator data dir> dun=ft_glm_dun_vN dunb=ft_ovis_dun_vN
   ```

That is all. Each worker asks the coordinator again after every stretch (and every few minutes while it waits for
work). When the readers named are not the ones it runs, it finishes the stretch in hand, downloads the new files for its
backend (llama.cpp: the two `.gguf` files of each reader; vLLM: the `.tar`, unpacked), checks their checksums, restarts
its model servers on them and goes on. Then it deletes the old readers' files (never GLM-OCR) unless its `config.json`
has `"keep_old_models": true`. Each result's summary names the readers it was made with (`models`: file name and the
first 16 characters of its checksum), so results from before and after the switch can be told apart.

What a volunteer sees in the worker's window, between two stretches (a few GB to download, so a few minutes):
```
The server names reading models this computer does not have yet (ft_glm_dun_vN and ft_ovis_dun_vN): downloading 4 files, 2.6 GB in all.
Downloading ft_glm_dun_vN.gguf (1.2 GB).
  ft_glm_dun_vN.gguf: 0.4 of 1.2 GB (33%)
Checking ft_glm_dun_vN.gguf.
...
Reading models downloaded and checked.
Switching to the new readers (ft_glm_dun_vN and ft_ovis_dun_vN); the previous ones were ft_glm_dun_vM and ft_ovis_dun_vM.
Stopping the model servers.
Starting model server 1 of 3 (glm-ocr). ...
All model servers are ready.
Now working with the readers ft_glm_dun_vN and ft_ovis_dun_vN.
Deleted the previous readers (ft_glm_dun_vM and ft_ovis_dun_vM), 3.0 GB freed.
```
If something goes wrong the worker says what and keeps working with the readers it has, for example:
`The download of ft_ovis_dun_vN.gguf stopped (timed out); the part already downloaded is kept. Keeping the current
readers (ft_glm_dun_vM and ft_ovis_dun_vM) for now. Trying again in 10 min.` The wait doubles after each failure, up to
3 hours. An interrupted download resumes where it stopped, also after a restart. Not enough disk space is reported the
same way, with the space needed.

Exceptions: workers older than 0.5.0 keep their readers until the volunteer runs `nd-worker update` (or the install
command) and restarts. Workers on the `external` backend (model servers run separately) only log, once, that other
readers are named; whoever runs those servers loads the new readers by hand.

## What it costs

- Claude: 16 Opus workers for 8 tasks, about 1.8 million tokens in all.
- Rented card for training and checking: under an hour of an RTX 4090, about $0.40.
- Running the edition: about $0.002 a task on a 16 GB card with vLLM (see the README), so $1.50 to $2 an edition.

## What the 2026-12-10 run showed

Share of Claude's rows that the pipeline reproduces exactly (firm name, capital code, credit code), per task:

| Tasks (never trained on) | Readers v1 (1905 + 1910 only) | Readers v2 (v1 + six 1920 tasks) |
|---|---|---|
| 1920, Massachusetts, images 527–528 | 95.6% (capital 97.6%, credit 98.1%) | 97.9% (capital 99.5%, credit 99.7%) |
| 1920, Minnesota, images 611–612 | 97.1% (capital 98.2%, credit 98.6%) | 98.5% (capital 99.7%, credit 99.6%) |
| 1913, Mississippi, images 265–266 | 98.9% | 98.9% |
| 1913, New York, images 431–432 | 97.6% | 98.1% |
| 1910, Iowa, images 299–300 (collaborator's rows) | 98.0% | 98.1% |
| 1905, images 197–198 (collaborator's rows) | 98.8% | 99.0% |

- So fine-tuning on six tasks of a new edition repaired that edition and cost nothing on the others: the readers do not
  need to be kept apart by edition.
- 1913 also has two labelled tasks that were not held out (v1: 98.6% and 96.9%).
- What v1 got wrong on 1920: rating codes (about 2% of rows) and one-line entries for very small places read as firms
  (up to 89 extra rows in a task; 5 to 12 after fine-tuning).
- Margin symbols first agreed with Claude on only about 91% of 1920 rows. Cause: 1920 prints marks the brief had no
  character for (a % sign, a dotted C, P, a single bar, an open inverted V), and each Opus worker chose its own stand-in.
  Fixed 2026-12-10: the brief in `dun_edition.py` now names one character per mark (`%`, `G`, `P`, `I`, `Λ`; the hotel
  bracket stays `C` and the cigar slash `✓`, as in 1905 and 1910); 15 Opus workers re-read only the margin marks of the
  1920 sample (3,107 of about 20,000 symbols changed; the labels in `output/smallmodel_test/dun/editions/1920-01` are the
  corrected ones); both readers were retrained from v1 on the corrected labels (**v3**, staged as `ft_glm_dun_v3` and
  `ft_ovis_dun_v3`). Held-out symbols: 99.3% and 99.5% on 1920 (v2 against the same labels: 86.8% and 88.0%). Full rows
  with v3: 1920 98.2% and 98.6%, 1913 99.0% and 98.1%, 1910 98.0%, 1905 98.9%. On 1905 and 1910 symbol agreement with the
  collaborators falls by one to two points (95.5% and 93.9%), because v3 writes `I` for a single bar where their rows
  have `‖`. The 1913 labels still carry the old stand-ins.
- Two crop faults seen on the way, not fixed: on images 547 and 548 of part 2 some columns of the left page are cut so
  that the margin marks fall outside the strip.
- Town agreement is not meaningful in these runs: each task was run on its own, without the town carried in from the page
  before, and Claude's towns are the workers' own reading.
- A survey of one task from each of six other editions (1901, 1908, 1913, 1916, 1920, 1924) found three of the six sampled
  tasks were bank directories, where the readers correctly write no firm lines. Sampling for step 1 has to allow for that.

The labels, plans, scores and training logs are in `output/smallmodel_test/dun/editions/`.

## Picking between the two readers (worker 0.3.10)

Where the two readers differ, `dun_merge.py` used to keep the more confident one. Three rules now come first
(`by_rule`): a reading whose rating fields hold something that is not a rating code loses; when both hold the same text
cut into fields at different places, the one with more of it in the trade and rating fields wins; when one trade is the
start of the other and has no ratings after it, the longer wins. On the 250-line check set the rules settle 99 lines and
change the kept reading on 27. Kept reading equal to Opus's unaided reading: 172 before, 198 after. Against the 63 lines
graded by a person so far: 43 before, 50 after. The rules were written looking at this same set, so the figures are not
an independent test. Differences in the firm name alone (about 45% of the set) are untouched.
