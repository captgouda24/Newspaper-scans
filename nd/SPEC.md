# nd: distributed Dun Reference Book transcription

Two parts. `nd/server/` is a small coordinator that runs behind Caddy at https://nd.tteles.dev. `nd/worker/` is what a
volunteer with an NVIDIA GPU (12 GB or more) installs with one command. The worker asks the server for work, runs the
small-model Dun pipeline (`scripts/smallmodel/dun_run.py`) on it, and sends the rows back. The server only stores
results; nothing is submitted to the project's queue by this system.

## Units of work
- **Task**: the project's unit, 2 consecutive scan images of one volume (`loc_id`), named `D<loc_id>_<first image 4 digits>`.
- **Chain**: a run of consecutive tasks of one `loc_id` with the same `state_hint`. Towns carry from one page to the
  next, so the tasks of a chain must be done in order. Different chains are independent.
- **Stretch**: the next `stretch_tasks` (default 5) tasks of a chain, handed to one worker at a time. A chain has at
  most one stretch out at any moment. When a stretch comes back, the server keeps the town and city in effect at its
  end (`carry_town`, `carry_city`) and hands them out with the chain's next stretch.

## HTTP API (JSON; every `/api/*` and `/dl/*` request carries `Authorization: Bearer <worker token>`)
`GET /api/hello` -> `{"worker": name, "worker_version_min": "0.1.0", "models": [{"name", "path", "sha256", "bytes"}],
"settings": {"pieces": 2, "stretch_tasks": 5}}`. `models[].path` is relative to `/dl/`.

`POST /api/claim` body `{"worker_version", "gpu", "vram_gb"}` ->
`{"stretch_id": int, "loc_id", "edition_date", "state_hint", "first_image": int, "last_image": int, "per_task": 2,
"carry_town": str|null, "carry_city": str|null, "lease_seconds": 3600}` or `{"wait_seconds": 300, "reason": str}`.
A worker that claims again while it still holds a live lease gets that same stretch back.

`POST /api/heartbeat` body `{"stretch_id", "tasks_done": int, "note": str}` -> `{"ok": true, "cancel": bool}`. Extends
the lease. `cancel` true means stop and drop the stretch (lease lost or stretch withdrawn).

`POST /api/submit/<stretch_id>` multipart: `results` = a `.tar.gz` (at most 50 MB) holding one folder per task with
`rows.csv`, `review.csv`, `check_report.txt`, `carry.json`, plus `run_log.jsonl` and `city_headings.json` at the top;
`summary` = JSON `{"tasks": [{"task", "rows", "hard_errors", "review_lines", "sec"}], "carry_town", "carry_city",
"worker_version", "gpu", "seconds"}` -> `{"ok": true}`. Stored at `data/results/<stretch_id>/<attempt>/`.

`POST /api/fail/<stretch_id>` body `{"reason": str}` -> `{"ok": true}`. The stretch goes back to the queue; after 3
failures it is parked for the admin.

`GET /dl/<path>` -> file from `data/dl/` (model archives, the worker archive). Supports `Range`. Also accepts
`?token=` in place of the header so plain `curl` works.

Public, no token: `GET /` (one short page saying what this is), `GET /install.sh` (the worker installer),
`GET /healthz`.

Admin, `Authorization: Bearer <admin token>` or `?key=`: `GET /admin` (HTML: progress per edition and chain, workers with
last seen, tasks done, rows, hard errors; parked stretches), `GET /admin/export.zip` (all accepted results, one folder
per task, plus `manifest.csv`), `POST /admin/requeue/<stretch_id>`.

## Server rules
- A lease not renewed for `lease_seconds` is dropped and the stretch can be claimed again.
- Verification: with probability `verify_rate` (default 0.05) a submitted stretch is queued once more, for a different
  worker, with the same carry. The second result is stored beside the first and does not move the chain; the admin page
  shows the share of rows that agree (same image, side, column, firm name, capital and credit code).
- A submit is rejected if the archive is malformed, a task folder is missing or `rows.csv` lacks the project's header.
- Tokens are random 32-byte URL-safe strings stored hashed (SHA-256). Admin CLI:
  `python -m ndserver.admin add-worker <name>` prints a token once; `list-workers`; `revoke <name>`;
  `load-tasks <tasks.csv> --editions 1905-01,1910-01 [--stretch-tasks 5]` builds chains from the project's task list
  (rows of type `dun_refbook_pages`; `params` is JSON with `loc_id`, `images`, `edition_date`, `state_hint`);
  `status`.
- State in one SQLite file `data/nd.sqlite3` (WAL). No other services.

## Worker
- One command installs it: `curl -fsSL https://nd.tteles.dev/install.sh | sh -s -- <token>`. Linux x86-64 with an NVIDIA
  driver (WSL2 counts). It installs `uv` if missing, makes `~/.nd-worker/` with a Python 3.12 environment holding
  `vllm`, `rapidocr`, `onnxruntime`, `pillow`, `numpy`, unpacks the worker archive, downloads the two fine-tuned
  readers from `/dl/` (checked against `sha256`) and the released `zai-org/GLM-OCR` from Hugging Face, and prints how
  to start: `~/.nd-worker/nd-worker run`.
- `nd-worker run`: checks the GPU (at least 11 GB total), starts three local model servers on 127.0.0.1 (released
  GLM-OCR for city headings; fine-tuned GLM-OCR `dun`; fine-tuned OvisOCR3 `dunb`), waits until they answer, then
  loops: claim, run `dun_run.py` on the stretch with the carry it was given, heartbeat every minute, submit, repeat.
  Ctrl-C finishes cleanly: servers stopped, stretch reported as failed with reason "stopped by user".
- Memory shares are picked from the card's size so the three servers fit: on 12 GB about 0.20 / 0.30 / 0.26 of the card;
  on 24 GB and more, larger caches and more requests in flight.
- `nd-worker status`, `nd-worker stop`, `nd-worker update` (fetches the current worker archive).
- No Docker, no root, nothing outside `~/.nd-worker/` and the Hugging Face cache.

## Additions after the first version

- `GET /install.ps1`: the Windows installer, public like `/install.sh`.
- `settings` in the hello reply is read from `data/dl/settings.json`. Keys in use: `llamacpp_windows_url`,
  `llamacpp_linux_cuda_urls`, `llamacpp_linux_vulkan_url` (where each installer gets llama.cpp), and
  `llamacpp_windows_rdna2_dll` (`path` under `/dl`, `sha256`, `bytes`, `for_url`): a replacement `ggml-vulkan.dll`
  that `install.ps1` installs on Radeon RX 6000 cards when `for_url` equals `llamacpp_windows_url`.
- 2026-12-10, settings keys read by workers from 0.3.6: `llamacpp_linux_server_lib` (`{path, sha256, bytes, for_urls}`: a
  replacement `libllama-server-impl.so` under `/dl/`, installed by `install.sh` when the llama.cpp archive came from one of
  `for_urls`) and `dun_models` (`{"dun": stem, "dunb": stem}`: the reader models to serve, in place of the built-in
  `ft_glm_dun_v1` / `ft_ovis_dun_v1`; set by `nd/server/tools/use_models.py`). vLLM mode is allowed from 16 GB.
- 2026-12-10, `GET /results` (public): random scan strips next to the rows written for them, from
  `data/pages/samples.json` and `data/pages/samples/` (made by `nd/server/tools/make_samples.py`).
