2026-12-06 (later): PRIORITIES CHANGED. The project now does the Dun Reference Books first (task type dun_refbook_pages, open again), then local market reports (market_tables, opening after a short pilot). Newspaper ad tasks are now lowest priority.
- Finish the task(s) you hold now as usual.
- From your next claim, the queue hands out Dun tasks. Before your first Dun task, do the Dun calibration test (COLLABORATE.md, "Testing"; `queue.py calibrate --type dun_refbook_pages`). Each Dun task's params include a "setup" command: run it first.
- Dun: Opus at LOW effort, one worker subagent per column, and work batches in parallel (--batch 5) as before.
- Market reports (market_tables) are now open too, after Dun in priority. To work them by choice: claim --type market_tables.
- FETCHER FIX (applies to ads_page and market_tables): page images now come from loc.gov's per-page list; before, issues whose image numbers skip got wrong pages. Your checkout updates at each claim/done. If a fetch says the issue lookup failed, wait a few minutes and fetch again: never guess an image address.
