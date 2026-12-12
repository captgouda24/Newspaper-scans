# nd web

The website of the nd coordinator: dashboard, row browser, report, samples and the check pages, with their JSON API.
Bun serves the API and the built React app (Vite, Tailwind, shadcn/ui). The only thing it writes is the reviewers'
answers on the check page.

The worker protocol, downloads and admin are in `api/coordinator.ts` and `api/coordinator/` (the Python tests ported
to `bun test`), answered only when `ND_COORDINATOR=1`. Since 2026-12-10 the deployment runs with it on and the reverse
proxy sends every path here. The Python coordinator (`nd/server`) uses the same database and data folder with no
migration, and both can run on it at once, so pointing the proxy back at it is the way back.

    bun install
    bun run build                        # writes dist/
    ND_DATA=/path/to/data bun run server.ts    # http://localhost:3000
    bun run dev                          # Vite dev server; proxies /api/v1 to :3000
    bun test                             # pages and coordinator tests (temporary data folders)
    bun run api/coordinator/admin_cli.ts # add-worker, list-workers, revoke, load-tasks, status, reread

API (all GET, no login, no worker names):

- `/api/v1/progress` totals, per-volume progress, workers by card, the latest results received.
- `/api/v1/events` the same object as a server-sent event (`progress`) whenever something changes.
- `/api/v1/tasks?loc=jan1910v167p1` accepted tasks of a volume.
- `/api/v1/rows?task=Djan1910v167p1_0300` the task's rows.csv as JSON.
- `/api/v1/strip?task=…&image=…&side=L&column=1&segment=1&firm=…` the scan strip a row was read from (the exact box
  when the task has a trace, an approximate area otherwise), what each reader wrote for that firm, and the review notes.
