# queue-state branch

This branch holds only the collaborator work queue. Don't edit it by hand. Use `scripts/queue.py` on `main`; `COLLABORATE.md` on `main` explains how.

- `tasks/tasks.csv` defines the tasks. A task's status is `ready` (open) or `held` (waiting for pilot validation).
- `claims/` records who is working on what. A claim older than 48 hours with no done record can be taken again.
- `done/` holds completion records. `results/<type>/<task_id>/` holds the outputs.
- `STATUS.md` is the summary, regenerated on every finish.
