# Proposed edit to `COLLABORATE.md` and `work/types/README.md` on `main` (not applied)

Not pushed: pushing to `main` from the maps session was blocked. The queue itself is already reordered on `queue-state`: 192 `map_edges` tasks at priority 0, so `claim` hands them out before Dun. Only the guide still says Dun comes first.

## COLLABORATE.md, "What is open now"
Replace the first paragraph of that section with:

> The owner set the order: **road maps first, then Dun Reference Books, then local market reports, then newspaper ads.** `claim` follows it automatically.
> 0. **Road maps (`map_edges`)**: the top priority now.
>    - A task is one tile of Clason's 1926 road atlas. Read every road link between adjacent towns, with its surface class and printed mileage.
>    - This feeds a national year-by-year road and rail network used to measure each newspaper town's market access.
>    - 192 tiles are queued (NY, New England, NJ/eastern PA, MD/DE, VA, WV), and more states follow.
>    - Each task's params include a `setup` command that fetches the instructions (`work/types/map_edges.md`) and the runner from branch `claude/maps`. Run it first.
>    - Use Opus at default effort, one subagent per tile, and work the tiles in parallel. No calibration is needed.

Then change "1. **Dun Reference Books (`dun_refbook_pages`)**: the priority." to "...: next after road maps."

## work/types/README.md
Set the status of the `map_edges` row to: **Open, top priority.** Instructions and runner are fetched from branch `claude/maps` by each task's `setup`.

## Bug found in `scripts/queue.py release` (main)
`release` runs `git add -A claims released wip ...`. This fails with "pathspec 'wip' did not match any files" when `queue-state` has no `wip/` folder, so a collaborator cannot release a task. Fix: add only paths that exist, or create `wip/.keep` on `queue-state`.
