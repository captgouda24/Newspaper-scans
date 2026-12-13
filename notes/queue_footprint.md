# The queue folder's size: sparse checkout (done) and compacting queue-state (proposal) (2026-12-10)

A collaborator on OpenAI Codex Cloud couldn't set up. Their filesystem has 524,288 inodes. A full checkout of
`queue-state` needed 574,963 files and 90,657 folders (665,620 entries), so `git clone` ran out of inodes half-way
with 4.3 GB still free. Their report also found four more problems:
- the doctor checked only free bytes;
- the clone failure showed up as a generic exception;
- `reader_auth` crashed the doctor on "No usable temporary directory found";
- `codex_cloud()` missed the current Codex Cloud image, so the doctor said "running inside Codex".

## What the branch holds (origin/queue-state, 2026-12-10 00:53 UTC)

| Folder | Files | Folders |
|---|---:|---:|
| results/market_local | 179,213 | 89,611 |
| tasks/params | 97,344 | |
| tasks/virtual | 97,273 | |
| claims | 95,662 | |
| done | 89,925 | |
| results/ads_page | 8,544 | 334 |
| checks | 3,508 | |
| results/dun_refbook_pages | 1,882 | 33 |
| results/market_tables | 816 | 598 |
| other results (ads_transcribe, map_edges, ...) | 582 | ~55 |
| model_tests, collaborators, calibration, wip, released, tasks/sources, root files | ~140 | ~15 |

It grows by about 6 to 7 entries per issue read, which is about 250,000 entries a day at 40,000 issues a day:
- a done record;
- a claim;
- the task's params and virtual row;
- issue.json and regions.json, in their own folder.

The 90,950 done records are from 2026-12-05 to 2026-12-10. 82,000 of them are from the last two days.

## Which operations read what

Every operation that hands out or counts work reads history, so nothing can be left out of the clone. Only the
checkout can be trimmed.

| Operation | Reads | Writes |
|---|---|---|
| claim / claim_many / claim_one | tasks/tasks.csv, every tasks/virtual (load_tasks), every claims and done name (taken, task_state), tasks/sources (index, titles), checks/, done/<id> `who` (second readings), and, for the paper-decade screen (era_status, _fallback_due), results/market_local/<every finished issue>/issue.json and regions.json | claims/<id>, tasks/params/<id>, tasks/virtual/<id>, summaries; reads tasks/params/<id> back |
| done / done-many | claims/<id>, done/<id>; trial_check: checks/, tasks/virtual, tasks/params/<id> | results/<type>/<id>/, done/<id>, checks/<id>, tasks/params/<id>_R, tasks/virtual/<id>_R; removes wip/<id> |
| release, feeder release-left | claims/<id> | deletes claims/<id> and wip/<id>; appends released/log.csv |
| status | status.json, STATUS.md | none |
| status --refresh (write_status) | everything: every tasks/virtual, claims and done file; results of every finished task (person_units, local_market_progress, issues_done); tasks/params; collaborators, calibration, released | summaries |
| materialize, reread_kind | tasks/sources titles; checks/<id> | tasks/params, tasks/virtual |
| feeder usual_pages | results/market_local/*/issue.json (all) | none |
| disk_guard | results/<type>/<id> exists | none |
| single_reader | checks/<id> | none |
| rescreen_closed, compare_checks, commodities, price_side, spots, weekly_analysis, repeat_check | done/, results/market_local/*, tasks/params | none |
| month_sample, scope_order, rebuild_screen, fullcheck | tasks/sources | tasks/sources |
| loc_prep | its own full `git worktree` of queue-state (unchanged) | none |

## Stage A: sparse queue folders (merged)

New queue folders are sparse cone-mode checkouts, made with `git clone --depth 50 --sparse` and then
`sparse-checkout set`. They check out only these:
- tasks/sources;
- collaborators, calibration, released, wip, checks, model_tests;
- the root files and tasks/tasks.csv.

That is 3,742 entries out of 665,620. The blobs of everything else are in the clone's pack files, the same depth-50
clone as before. Those files are marked skip-worktree in the index.

`queue.WT` is now a `QPath` (scripts/queue_view.py). It looks like a `pathlib.Path`. For a file that isn't checked
out, it answers `exists`, `read_text`, `glob` and `iterdir` from the index (`git ls-files -s -t`) and the objects (one
long-running `git cat-file --batch`). So every operation above runs unchanged and reads the same history. Nothing is
excluded from the clone.

Writes and deletes outside the cone work like this:
- A write is a real file until it is pushed. `git add -A --sparse` stages it.
- After the push, `settle_sparse()` removes the file and sets skip-worktree.
- A delete is an index update (`git update-index --force-remove`).
- Rebase, reset and clean work as before. A conflict outside the cone is refused and the folder resets clean.

Speed on the real tree (index of 557k entries), sparse against a warm full clone:

| Step | Sparse | Full |
|---|---|---|
| load_tasks | 2.3 s | 2.8 s |
| claims+done scan | 0.3 s | 2.4 s |
| era_status | 8.2 s | 8.8 s |
| source_candidates | 3.4 s | 4.5 s |
| write_status | 26 s | not measured |

Analysis scripts read through `view_path()`: commodities, price_side, spots, compare_checks and weekly_analysis.
repeat_check refuses a sparse folder and says how to get a full one. `QUEUE_FULL_CHECKOUT=1` makes a new clone full,
and `git -C <folder> sparse-checkout disable` makes an existing one full.

Existing full clones keep working. They change only in these cases:
- `queue.py sparse` converts a clone in place.
- The doctor converts it when fewer than 150,000 inodes are free.
- A clone that never finished (no index) is removed and cloned again, sparse.

Tests: scripts/tests/test_queue_sparse.py and scripts/tests/test_setup_inodes.py.

## Stage B: compact queue-state (built 2026-12-10)

The owner approved Stage B with a safer design than the proposal further down: **done/ markers stay where they are,
one per issue.** Code that decides "already done" from done/ (every client, old or new) can never hand out a
finished issue again, whatever else moves.

### What was built

- **scripts/queue_compact.py** packs the other files of tasks finished more than 6 hours ago into immutable hourly
  files on queue-state, and removes the loose files in the same commit:
  - `archive/<kind>/<YYYYMMDDHH>[-n].jsonl.gz`, where kind is claims, virtual, params/<type> or results/<type>.
    Each line is `<path>\t<content>`. The content is a JSON string for UTF-8 files, else `=` and base64.
  - `archive/index/<part>.tsv.gz`: one line per archived item (kind, task id, result file names).
  - `archive/FORMAT` (1).

  The hour is the hour of done_at (UTC). A part is never rewritten: a later part of an hour that already has one is
  named `<hour>-1`, `-2`, and so on. At most 30,000 files go in one commit, so the first compaction is many commits.
  Before the commit that removes a file, its record must decode to exactly git's blob: the same bytes and the same
  blob id. After the push, every archived file is read back through QPath. Any mismatch stops the run, and nothing
  is pushed. Part files are deterministic (sorted, gzip mtime 0). Two copies that race either write identical files
  or lose the push race (push_change refuses a conflict) and start over from the new branch. The concurrency test
  runs two copies at once. A claim made after its task was finished is never archived; the watchdog handles it.
  It runs only once origin/main's queue_view.py reads the archive format. It replaces queue_archive_claims.py.
- **The watchdog** (same script, `--watch-only` for just this) compares the live claims with the full done set:
  live done/ plus every task id in the archive index. It releases at once any claim of a finished task made after
  that task was finished, or any live claim of an archived task. It deletes the claim and any wip, appends a
  "watchdog: duplicate claim of a finished task ..." row to released/log.csv, and prints it.
- **Where it runs:** the GitHub Action `.github/workflows/queue_compact.yml`. It runs hourly (cron :41) and by
  Run workflow, with one run at a time. It works on a sparse clone and pushes with the workflow's GITHUB_TOKEN
  (contents: write), as loc_prep does. One run does the following, in order:
  1. the watchdog;
  2. the compaction;
  3. the watchdog again;
  4. the watchdog every 5 minutes until the run is 50 minutes old.

  A keepalive job then dispatches the next run. GitHub fires hourly schedules irregularly (loc_prep's fired twice
  in two days). Set the repository variable QUEUE_COMPACT_CHAIN=0, or disable the workflow, to stop it. On an owner
  machine instead: `QUEUE_WORKTREE=~/queue-compact python3 scripts/queue_compact.py --apply` every hour. Use a
  folder of its own, so it doesn't hold the reading run's queue lock.
  From 2026-12-10 to 12-13 the keepalive was skipped in every run: its condition `vars.QUEUE_COMPACT_CHAIN != '0'`
  is false while the variable is unset (null and '0' both compare as the number 0). It now reads
  `format('{0}', vars.QUEUE_COMPACT_CHAIN) != '0'`; scripts/tests/test_queue_compact_keepalive.py checks it.
- **Readers.** scripts/queue_view.py (QPath) reads through to the archive, in full and in sparse folders. A path
  that is neither a file nor (sparse) in git's index, but is archived, exists, reads, globs and lists as before.
  - A live file always wins.
  - A results folder with any live file hides its archived files: a re-finished task replaces its results whole.
  - Archive files are read once per process into a cache bounded by QUEUE_ARCHIVE_CACHE_MB (default 96).
  - `read_texts` / `iter_texts` / `read_bytes_many` read each archive file once, whatever the order of the paths.

  The bulk scans go through them:
  - era_status, via `issue_facts` and `haiku_many`, which also remember the facts of archived issues per process;
  - local_market_progress;
  - issues_done, which now reads params only for whole-page types;
  - own_open_claims;
  - commodities, price_side, spots, compare_checks, rescreen_closed and repeat_check.

  repeat_check now reads sparse folders too, and fullcheck reads through QPath. These read through WT unchanged:
  claim, done, done-many, release, status, materialize, reread_kind, trial_check, the feeder (usual_pages already
  batched), disk_guard, single_reader, weekly_analysis (done names only) and loc_prep (queue.py on its own full
  worktree).
- **Gate.** `queue.py claim` refuses (exit 12, "pull main") when archive/FORMAT is newer than the code reads.
  Compaction started only after this code was on main. Clients older than that still work: done/ is intact, so
  they see every archived task as done. The test runs cf4715f874's claim against a compacted branch.
- Tests: scripts/tests/test_queue_archive.py.

### Measured (2026-12-10, the real queue-state before and after the first compaction)

The first compaction ran as the GitHub Action (run 48464508137, dispatched by hand) at 03:28 to 03:33 UTC. It made
17 commits (15 of up to 30,000 files, then 2 small ones for tasks that turned 6 hours old meanwhile). It archived
84,471 tasks and 432,336 files into 110 hourly parts: 546 files under archive/, 52 MB in all.

An independent check read all 432,336 files of the pre-compaction tree that are no longer loose back through QPath
from a fresh clone and compared them with the old blob ids. None was missing and none differed. All 93,976 done
markers are still there.

Old code (cf4715f874) on the compacted branch built a claim pool of 2,035 candidates, none of them done.

The timings come from two sparse clones, one at the pre-compaction commit and one after. A batch claim of 24 and a
done-many of those 24 ran with fetch and push stubbed and the status rebuild off; every other local step ran for
real. The runs were interleaved, two of each.

| | Before | After |
|---|---:|---:|
| tree entries (files + folders) | 706,792 | 191,313 |
| git index entries / size | 600,811 / 73.8 MB | 180,081 / 20.1 MB |
| clone (depth 50, sparse) pack | 211 MB | 143 MB |
| claim --batch 24 | 31.5-34.3 s | 25.2-26.5 s |
| done-many (24) | 4.6-5.2 s | 1.7 s |
| status --refresh (write_status) | 32-33 s | 30-33 s |
| peak memory of a claim | 0.87 GB | 0.94 GB |

Rough rule for what is left on the branch: done/ holds 95,658 markers, half of the remaining tree. The rest is about
6 hours of finished tasks plus open work.

A local trial on a copy had compacted 82,454 tasks in 15 commits in 218 s, at a peak of 1.1 GB.

### What it would take to drop the one-file-per-issue done/ markers

Do this once no client older than the archive code is running. Check that no claim or done on queue-state carries a
main_commit from before the archive merge for, say, a week. Then:
1. **Bump archive/FORMAT to 2.** Clients at FORMAT 1 then refuse to claim (the gate above), so a stale client stops
   rather than re-claiming.
2. **Archive the done records too.** Either add a `done` kind to the hourly parts, or make done an append-only log,
   `done/<YYYY-MM-DD>.csv`: one line per finish (task id, type, who, claimed_at, done_at, items, the rest as JSON),
   with `merge=union` in .git/info/attributes, as released/log.csv has (`UNION_FILES`). A finish appends a line
   instead of writing done/<id>.json. Union merge keeps two machines' appends without a conflict.
3. **Change the readers.** These read done/ by name: task_state, taken/done_ids in the claim pool,
   `_done_with_prefix`, era_status, done-many's ALREADY check, `_own_first_reading`, write_status, rescreen_closed,
   weekly_analysis and spots. They would go through one `done_set()` / `done_record(tid)` built from the log files
   plus the archive (QPath can present done/<id>.json virtually from them, as it does for the archive now).
4. **Handle a duplicate finish.** With the log, two finishes of one task could both land: the union merge keeps both
   lines. The rule would be that the first line wins. The watchdog would flag the second and release or ignore its
   results, which done/<id>.json's add/add conflict prevents today.
5. **Rotate the old daily logs** into the hourly archive by the compactor, so the log files stay small.

That takes the live tree to roughly open claims, wip and 6 hours of finished tasks: about 50,000 entries instead of
today's ~190,000 (93,000 of which are done markers).

### The original proposal (kept for the record)


Even sparse, every clone carries the full index. It is 68 MB at 557k entries, and git rewrites it on every add,
commit, reset and rebase. `git add` plus `write-tree` costs 1.3 s against 0.03 s for a 3,000-entry index. Each queue
commit also rewrites 5 to 6 MB trees: done, claims, tasks/params, tasks/virtual and results/market_local. At about
250,000 entries a day, the index will pass 2 million entries within a week. That will slow every claim and finish on
every machine and feed push contention, which is about 3 commits a minute now.

#### Proposal

1. **Archive by the hour.** A compactor runs hourly from one owner machine, under the queue lock, with
   push_change's retries. It packs tasks that finished more than **6 hours** ago. Finished tasks are immutable;
   second readings and checks only read them. For each kind it writes one immutable file per hour:
   - `archive/done/<YYYY-MM-DDTHH>.jsonl.gz`: the done records.
   - `archive/tasks/<hour>.jsonl.gz`: the params and virtual row of each finished task.
   - `archive/results/<type>/<hour>.jsonl.gz`: per task, `{"task_id", "files": {name: content}}`.

   It then deletes the loose files in the same commit. It deletes claims of finished tasks, which
   queue_archive_claims.py already does. The hourly files are never rewritten, so the repository doesn't bloat
   with re-versions of a growing daily file.
2. **An archive index.** `archive/index.tsv.gz` maps task_id to hour, rewritten each hour at a few MB. Loading it
   gives `taken` and `done_ids` without opening anything else.
3. **Readers go through the view.** QPath gets a third layer: a path like done/<id>.json, tasks/params/<id>.json or
   results/<type>/<id>/... that is in neither the folder nor the index is looked up in the archive. Archive files are
   read once per process and cached per hour file. Then most code needs no change: claim, done, release, status, the
   screen, the feeder and disk_guard all read through `WT`. The places to change are:
   - the bulk scans: `glob("*.json")` on done, claims and tasks/virtual, and write_status; these should iterate the
     archive index and not expand every record;
   - the analysis scripts that open files themselves: commodities, price_side, spots, compare_checks, rescreen_closed,
     weekly_analysis, repeat_check, fullcheck;
   - loc_prep's own worktree, which should load queue.py on it;
   - queue_archive_claims, which gets folded into the compactor.
4. **Version gate first.** A client that doesn't know the archive would see archived tasks as never done and hand
   them out again. So:
   - queue-state gets `archive/FORMAT` (1).
   - queue.py refuses to claim when FORMAT is newer than it knows, and says "pull main".
   - The reader code ships first. Compaction starts only once no claim or done from an older main commit has been
     pushed for 24 hours. Claims and done records already carry `main_commit`.

#### Estimates

At 40,000 issues a day with a 6-hour window, the live tree holds:
- open claims, about 2,000;
- 6 hours of finished tasks, about 10,000 issues × 7 entries, or 70,000;
- about 24 archive files a day per kind.

That is roughly **80,000 to 100,000 entries, flat**, instead of 665k today and growing by 250k a day. With 24-hour
retention it would be about 300k, flat. The index would be about 10 MB instead of 68 MB and growing. `git add` plus
commit should be about 10 times cheaper, and reset/clean proportionally cheaper. The 5 MB trees shrink to a few
hundred KB, so each push and fetch carries less tree data.

The clone shrinks by more than the trees: the 90,000 small results folders become a few hundred archive blobs, and a
JSONL stream compresses better than separate zlib objects. The depth-50 pack is 490 MB today; expect about 150 to
250 MB, and it should stop growing with the queue.

A full checkout would fit in any sandbox. Sparse would be optional.

#### Risks to coordination, and how to avoid losing history

- **Old clients re-claiming finished tasks.** Use the version gate above, and verify after the first compaction: no
  claim of an archived id.
- **A huge first commit**, removing about 500k files. A rebase over it is slow for everyone once, and the compactor
  might keep losing races. Run it in a quiet hour, or in chunks of one day's tasks per commit.
- **Concurrent writes.** Only tasks finished more than 6 hours ago are moved, so no queue command writes those
  paths. A late `done` retry for an archived id must answer ALREADY: done-many checks done/<id> through the view, so
  it sees the archive.
- **Losing data.** Nothing is lost. git history keeps every loose file. The compactor checks, before committing, that
  every archived record decodes to byte-identical content, and aborts on any mismatch. The archive files are
  append-only and never rewritten. To undo, revert the compactor commits.
- **Lost speed in the screen.** era_status reads issue.json of every finished market_local issue. Reading them from
  cached hour files costs about the same as the 89k separate files read now.

The owner approved Stage B on 2026-12-10, with done/ kept in place (above).
