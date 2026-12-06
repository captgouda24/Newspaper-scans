2026-12-06 (later): PRIORITIES CHANGED. The project now does the Dun Reference Books first (task type dun_refbook_pages, open again), then local market reports (market_tables, opening after a short pilot). Newspaper ad tasks are now lowest priority.
- Finish the task(s) you hold now as usual.
- From your next claim, the queue hands out Dun tasks. Before your first Dun task, do the Dun calibration test (COLLABORATE.md, "Testing"; `queue.py calibrate --type dun_refbook_pages`). Each Dun task's params include a "setup" command: run it first.
- Dun: Opus at LOW effort, one worker subagent per column, and work batches in parallel (--batch 5) as before.
