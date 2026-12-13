"""HTTP API (see nd/SPEC.md). Run with: uvicorn ndserver.api:app --host 0.0.0.0 --port 8080"""
import hmac
import json
import re
import shutil
import tempfile
from urllib.parse import quote
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse

from . import config, db, export, results
from .admin_page import render_admin
from . import check_page
from .report_page import render as render_report
from .results_page import render as render_results

app = FastAPI(title="nd coordinator", docs_url=None, redoc_url=None, openapi_url=None)


def get_con():
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


def _bearer(request: Request) -> str:
    h = request.headers.get("authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else ""


def worker_auth(request: Request, con=Depends(get_con)):
    w = db.worker_by_token(con, _bearer(request) or request.query_params.get("token", ""))
    if not w:
        raise HTTPException(401, "invalid or revoked token")
    return w


def admin_auth(request: Request):
    tok = config.admin_token()
    if not tok:
        raise HTTPException(404)
    given = _bearer(request) or request.query_params.get("key", "")
    if not hmac.compare_digest(given.encode(), tok.encode()):
        raise HTTPException(401, "admin token required")
    return given


async def json_body(request: Request) -> dict:
    """The JSON object in the body, whatever the Content-Type says (so plain `curl -d` works); {} if none."""
    try:
        body = json.loads(await request.body() or b"{}")
    except ValueError:
        raise HTTPException(400, "body is not JSON")
    return body if isinstance(body, dict) else {}


# ---------------------------------------------------------------- public

INDEX = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>nd coordinator</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:40em;margin:2em auto;padding:0 16px;background:#fff;color:#222}</style>
</head><body><h1>nd coordinator</h1>
<p>This server hands out pages of the Dun Reference Books (1900s credit directories) to volunteer computers with an
NVIDIA GPU, which transcribe them with small local models and send the rows back.</p>
<p>Taking part needs an invite token from the project owner. With one, the installer command you were given sets
everything up in your home folder.</p>
<p><a href="/results">Results so far</a> · <a href="/report">How it works and how it was checked</a></p></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return INDEX


@app.get("/results", response_class=HTMLResponse)
def results_page(con=Depends(get_con)):
    """Public: random scan strips next to their extracted rows, for spot checks."""
    done, rows = con.execute(
        "SELECT COALESCE(SUM(s.end_idx-s.start_idx),0), COALESCE(SUM((SELECT rows FROM submissions WHERE stretch_id=s.id "
        "ORDER BY id DESC LIMIT 1)),0) FROM stretches s WHERE s.kind='main' AND s.status='done'").fetchone()
    return render_results(done, rows)


DONE_SQL = ("SELECT COALESCE(SUM(s.end_idx-s.start_idx),0), COALESCE(SUM((SELECT rows FROM submissions WHERE "
            "stretch_id=s.id ORDER BY id DESC LIMIT 1)),0) FROM stretches s WHERE s.kind='main' AND s.status='done'")


@app.get("/report", response_class=HTMLResponse)
def report_page(con=Depends(get_con)):
    """Public: the write-up of the method, checks and costs. An optional data/pages/report/symbols.html is inserted."""
    done, rows = con.execute(DONE_SQL).fetchone()
    extra = config.data_dir() / "pages" / "report" / "symbols.html"
    return render_report(done, rows, extra.read_text() if extra.is_file() else "")


@app.get("/report/img/{name}")
def report_image(name: str):
    return results_image(name, "report")


@app.get("/results/img/{name}")
def results_image(name: str, folder: str = "samples"):
    base = (config.data_dir() / "pages" / (folder if folder in ("report", "check") else "samples")).resolve()
    target = (base / name).resolve()
    if target.parent != base or target.suffix != ".jpg" or not target.is_file():
        raise HTTPException(404)
    return Response(target.read_bytes(), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


def check_auth(request: Request):
    """The check pages are open to anyone holding the link: the key travels in the query string."""
    want = check_page.access_key()
    if not want or not hmac.compare_digest(request.query_params.get("k", "").encode(), want.encode()):
        raise HTTPException(404)


@app.get("/check", response_class=HTMLResponse)
def check_index(_=Depends(check_auth)):
    return check_page.render()


@app.get("/check/items")
def check_items(who: str = "", _=Depends(check_auth), con=Depends(get_con)):
    rows = con.execute("SELECT item, answer, correction FROM checks WHERE reviewer=?", (who.strip()[:40],)).fetchall()
    its = check_page.items()
    ids = {i["id"] for i in its}
    rows = [r for r in rows if r[0] in ids]                 # answers to lines since taken out of the set are left out
    return {"items": its, "answers": {r[0]: r[1] for r in rows},
            "corrections": {r[0]: json.loads(r[2]) for r in rows if r[1] == "typed" and r[2]}}


@app.post("/check/answer")
async def check_answer(request: Request, _=Depends(check_auth), con=Depends(get_con)):
    b = await json_body(request)
    who, item, ans = str(b.get("who", "")).strip()[:40], str(b.get("item", "")), str(b.get("answer", ""))
    if not who or ans not in check_page.ANSWERS or item not in {i["id"] for i in check_page.items()}:
        raise HTTPException(400, "bad answer")
    corr = None
    if ans == "typed":
        c = b.get("correction")
        if not isinstance(c, dict):
            raise HTTPException(400, "a typed answer needs the reading")
        corr = json.dumps({f: str(c.get(f, "")).strip()[:200] for f in check_page.FIELDS}, ensure_ascii=False)
    import time
    con.execute("INSERT INTO checks (item, reviewer, answer, at, correction) VALUES (?,?,?,?,?) ON CONFLICT(item, reviewer) DO "
                "UPDATE SET answer=excluded.answer, at=excluded.at, correction=excluded.correction", (item, who, ans, time.time(), corr))
    con.commit()
    return {"ok": True}


@app.get("/check/summary", response_class=HTMLResponse)
def check_summary(_=Depends(check_auth), con=Depends(get_con)):
    return check_page.summary(con.execute("SELECT item, reviewer, answer, correction FROM checks").fetchall())


@app.get("/check/export.csv")
def check_export(_=Depends(check_auth), con=Depends(get_con)):
    body = check_page.export_csv(con.execute("SELECT item, reviewer, answer, correction, at FROM checks").fetchall())
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="dun_check_answers.csv"'})


@app.get("/check/img/{name}")
def check_image(name: str):
    return results_image(name, "check")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/install.sh")
def install_sh():
    p = config.data_dir() / "dl" / "install.sh"
    if not p.is_file():
        raise HTTPException(404)
    return PlainTextResponse(p.read_text(), media_type="text/x-shellscript")


@app.get("/install.ps1")
def install_ps1():
    p = config.data_dir() / "dl" / "install.ps1"
    if not p.is_file():
        raise HTTPException(404)
    return PlainTextResponse(p.read_text(), media_type="text/plain")


# ---------------------------------------------------------------- worker API

@app.get("/api/hello")
def hello(w=Depends(worker_auth), con=Depends(get_con)):
    db.touch_worker(con, w["id"])
    models = []
    mf = config.data_dir() / "dl" / "models.json"
    if mf.is_file():
        try:
            models = [{k: m.get(k) for k in ("name", "path", "sha256", "bytes")} for m in json.loads(mf.read_text())]
        except (ValueError, AttributeError, TypeError):
            models = []
    settings = {"pieces": config.PIECES, "stretch_tasks": config.stretch_tasks()}
    sf = config.data_dir() / "dl" / "settings.json"       # operator's extra settings for workers (e.g. llamacpp_windows_url)
    if sf.is_file():
        try:
            extra = json.loads(sf.read_text())
            if isinstance(extra, dict): settings.update(extra)
        except ValueError:
            pass
    return {"worker": w["name"], "worker_version_min": config.worker_version_min(), "models": models, "settings": settings}


@app.post("/api/claim")
def claim(b: dict = Depends(json_body), w=Depends(worker_auth), con=Depends(get_con)):
    vram = b.get("vram_gb")
    db.touch_worker(con, w["id"], str(b.get("worker_version") or "") or None, str(b.get("gpu") or "") or None,
                    float(vram) if isinstance(vram, (int, float)) else None)
    if not db.version_ok(b.get("worker_version")):
        return {"wait_seconds": config.WAIT_SECONDS,
                "reason": f"worker too old; need {config.worker_version_min()} or newer: run nd-worker update"}
    return db.claim(con, w["id"])


@app.post("/api/heartbeat")
def heartbeat(b: dict = Depends(json_body), w=Depends(worker_auth), con=Depends(get_con)):
    db.touch_worker(con, w["id"])
    try:
        sid = int(b.get("stretch_id"))
    except (TypeError, ValueError):
        raise HTTPException(400, "stretch_id required")
    td = b.get("tasks_done")
    ok = db.heartbeat(con, sid, w["id"], td if isinstance(td, int) else None,
                      str(b["note"])[:500] if b.get("note") is not None else None)
    return {"ok": True, "cancel": not ok}


@app.post("/api/fail/{stretch_id}")
def fail(stretch_id: int, b: dict = Depends(json_body), w=Depends(worker_auth), con=Depends(get_con)):
    db.touch_worker(con, w["id"])
    db.fail(con, stretch_id, w["id"], str(b.get("reason") or "")[:2000])
    return {"ok": True}


@app.post("/api/submit/{stretch_id}")
def submit(stretch_id: int, request: Request, results_file: UploadFile = File(..., alias="results"),
           summary: str = Form(...), w=Depends(worker_auth), con=Depends(get_con)):
    db.touch_worker(con, w["id"])
    s = db.holds(con, stretch_id, w["id"])
    if not s:
        raise HTTPException(409, "this stretch is not leased to you")
    try:
        summ = json.loads(summary)
        if not isinstance(summ, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(400, "summary is not a JSON object")
    task_ids = [t["task_id"] for t in db.stretch_tasks_list(con, s)]
    root = config.data_dir()
    (root / "tmp").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=root / "tmp"))
    try:
        archive = work / "results.tar.gz"
        size = 0
        with open(archive, "wb") as out:
            while chunk := results_file.file.read(1 << 20):
                size += len(chunk)
                if size > config.MAX_ARCHIVE_BYTES:
                    raise HTTPException(413, "archive larger than 50 MB")
                out.write(chunk)
        staging = work / "unpacked"
        try:
            results.safe_unpack(archive, staging)
            counts = results.check_tasks(staging, task_ids)
        except results.Rejected as e:
            raise HTTPException(400, f"rejected: {e}")
        agreement = None
        if s["kind"] == "verify":
            orig = db.accepted_submission(con, s["verify_of"])
            if orig:
                agreement = results.agreement(root / orig["path"], staging, task_ids)
        with db.tx(con):
            s = db.holds(con, stretch_id, w["id"])  # re-check under the write lock
            if not s:
                raise HTTPException(409, "this stretch is not leased to you")
            rel = f"results/{stretch_id}/{s['attempts']}"
            results.move_into_place(staging, root / rel)
            db.accept_submission(con, s, w["id"], s["attempts"], rel, summ, counts, agreement)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"ok": True}


# ---------------------------------------------------------------- downloads

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


def _file_iter(path: Path, start: int, length: int, chunk=1 << 20):
    with open(path, "rb") as f:
        f.seek(start)
        while length > 0:
            data = f.read(min(chunk, length))
            if not data:
                break
            length -= len(data)
            yield data


@app.api_route("/dl/{path:path}", methods=["GET", "HEAD"])
def download(path: str, request: Request, w=Depends(worker_auth)):
    base = (config.data_dir() / "dl").resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(404)
    size = target.stat().st_size
    headers = {"Accept-Ranges": "bytes"}
    start, end, status = 0, size - 1, 200
    rng = request.headers.get("range")
    if rng:
        m = RANGE_RE.match(rng.strip())
        if not m or (m[1] == "" and m[2] == ""):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        if m[1] == "":  # suffix: last N bytes
            start = max(size - int(m[2]), 0)
        else:
            start = int(m[1])
            if m[2]:
                end = min(int(m[2]), size - 1)
        if start >= size or start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    length = end - start + 1 if size else 0
    headers["Content-Length"] = str(length)
    if request.method == "HEAD":
        return Response(status_code=status, headers=headers, media_type="application/octet-stream")
    return StreamingResponse(_file_iter(target, start, length), status_code=status, headers=headers,
                             media_type="application/octet-stream")


# ---------------------------------------------------------------- admin

@app.get("/admin", response_class=HTMLResponse)
def admin(key=Depends(admin_auth), con=Depends(get_con)):
    return render_admin(con, key)


@app.post("/admin/requeue/{stretch_id}")
def admin_requeue(stretch_id: int, request: Request, key=Depends(admin_auth), con=Depends(get_con)):
    ok = db.requeue(con, stretch_id)
    if "text/html" in request.headers.get("accept", ""):
        return RedirectResponse(f"/admin?key={quote(key, safe='')}", status_code=303)
    if not ok:
        return JSONResponse({"ok": False, "error": "no such stretch, or it is done"}, status_code=404)
    return {"ok": True}


TASK_DOWNLOADS = {"rows.csv": "text/csv; charset=utf-8", "review.csv": "text/csv; charset=utf-8",
                  "check_report.txt": "text/plain; charset=utf-8", "carry.json": "application/json",
                  "trace.json.gz": "application/gzip"}


@app.get("/admin/api/tasks")
def admin_tasks(loc: str = "", key=Depends(admin_auth), con=Depends(get_con)):
    """Every accepted task, in book order: who read it, with which worker version, and what is stored for it.
    ?loc=jan1910v167p1 keeps one volume."""
    root = config.data_dir()
    vers = {}
    out = []
    for r in export.accepted(con):
        if loc and not r["task_id"].startswith("D" + loc + "_"):
            continue
        if r["path"] not in vers:
            row = con.execute("SELECT summary FROM submissions WHERE path=? ORDER BY id DESC LIMIT 1", (r["path"],)).fetchone()
            try:
                vers[r["path"]] = json.loads(row[0]) if row and row[0] else {}
            except ValueError:
                vers[r["path"]] = {}
        v = vers[r["path"]]
        out.append({"task": r["task_id"], "stretch_id": r["stretch_id"], "worker": r["worker"],
                    "submitted_at": r["submitted_at"], "rows": r["rows"], "hard_errors": r["hard_errors"],
                    "review_lines": r["review_lines"], "worker_version": v.get("worker_version"), "gpu": v.get("gpu"),
                    "models": v.get("models"), "trace": (root / r["path"] / r["task_id"] / "trace.json.gz").is_file()})
    return {"tasks": out}


@app.get("/admin/api/task/{task_id}/{name}")
def admin_task_file(task_id: str, name: str, key=Depends(admin_auth), con=Depends(get_con)):
    """One stored file of an accepted task: rows.csv, review.csv, check_report.txt, carry.json or trace.json.gz."""
    if name not in TASK_DOWNLOADS or not re.fullmatch(r"[A-Za-z0-9_]+", task_id):
        raise HTTPException(404)
    row = con.execute("""SELECT sub.path FROM task_results tr JOIN submissions sub ON sub.id = tr.submission_id
                         JOIN stretches s ON s.id = sub.stretch_id
                         WHERE tr.task_id=? AND s.kind='main' AND s.status='done'
                           AND sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)""", (task_id,)).fetchone()
    f = (config.data_dir() / row[0] / task_id / name) if row else None
    if not f or not f.is_file():
        raise HTTPException(404)
    return Response(f.read_bytes(), media_type=TASK_DOWNLOADS[name],
                    headers={"Content-Disposition": f'attachment; filename="{task_id}_{name}"'})


@app.get("/admin/export.zip")
def admin_export(key=Depends(admin_auth)):
    return StreamingResponse(export.stream_zip(), media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="nd-results.zip"'})
