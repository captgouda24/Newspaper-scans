# nd coordinator (server)

Hands out stretches of Dun Reference Book pages to volunteer workers and stores what they send back. The contract
is `../SPEC.md`. State is one SQLite file, `data/nd.sqlite3`; results are plain folders under `data/results/`.

## Start

```sh
cp .env.example .env            # set ND_ADMIN_TOKEN (without it /admin is 404)
mkdir -p data/dl                # must be writable by uid 1000 (the container user)
docker compose up -d --build    # container nd-coordinator, port 8080, on network webserver-network
```

Caddy reaches it as `nd-coordinator:8080`; no ports are published. Without Docker:
`pip install -r requirements.txt && ND_DATA=./data uvicorn ndserver.api:app --host 0.0.0.0 --port 8080`.

## Admin commands

Run inside the container (`docker compose exec nd-coordinator python -m ndserver.admin ...`) or locally with
`ND_DATA` pointing at the same data folder.

- `add-worker <name>`: prints the worker's token once (only its SHA-256 is stored). Give the volunteer
  `curl -fsSL https://nd.tteles.dev/install.sh | sh -s -- <token>`.
- `list-workers`, `revoke <name>` (its live lease goes straight back to the queue).
- `load-tasks <tasks.csv> --editions 1905-01,1910-01 [--stretch-tasks 5]`: reads the project's `tasks/tasks.csv`
  (copy it into `data/` to reach it from the container), keeps `dun_refbook_pages` rows of those editions,
  skips replicate tasks, and builds chains and stretches. An edition already loaded is skipped.
- `status`: progress per edition and stretch counts.

## Files to put in `data/dl/`

- `install.sh`: served publicly at `/install.sh`.
- `models.json`: `[{"name", "path", "sha256", "bytes"}]`, `path` relative to `data/dl/`; listed by `/api/hello`.
- The model archives and the worker archive named in it. Served at `/dl/<path>` to token holders, with Range.

## Web

- `/admin?key=<ND_ADMIN_TOKEN>`: progress per edition and chain, workers, leases, verification agreement, parked
  stretches (with a Requeue button).
- `/admin/export.zip?key=...`: all accepted results (main stretches, latest submission), one folder per task, a
  `manifest.csv`, and each stretch's `run_log.jsonl`/`city_headings.json` under `_stretches/<id>/`.

## Where results land

`data/results/<stretch_id>/<attempt>/` holds the unpacked archive exactly as submitted (one folder per task plus
`run_log.jsonl` and `city_headings.json`). Verification stretches have their own stretch id; the admin page shows
which original each one checks. Nothing is sent to the project's queue; copy results out with the export zip.

## Tests

```sh
uv venv /tmp/nd-server-venv --python 3.12 && VIRTUAL_ENV=/tmp/nd-server-venv uv pip install -r requirements-dev.txt
/tmp/nd-server-venv/bin/python -m pytest -q
```

Tests that use real data need `/tmp/qs/tasks/tasks.csv` and `/tmp/sm/e2e/`; they skip without them.
