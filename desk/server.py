#!/usr/bin/env python3
"""The desk: a small HTTP service through which volunteers' AI agents read market_local issues with no clone, no
GitHub account and no write access. The volunteer pastes one line into any agent:

    Read https://<desk>/join and follow it. My name is <name>; you are <model and setting>.

Endpoints (JSON bodies; replies are JSON for /next, one plain-text line or block otherwise):
  GET  /join                 the whole loop for an agent, with the transcription rules (plain text)
  POST /next    {who, model} one issue: id, lease, image URLs, a ready-made download command
  GET  /img/<lease>/<n>.jpg  the issue's pre-fetched zoom images (only while the lease is held)
  POST /zoom    {lease, page_id, box}  one more zoom of a page of the issue (real mode only)
  POST /beat    {lease}      keep the lease (it expires after LEASE_SECONDS without a beat or a submit)
  POST /release {lease, reason}  give the issue back
  POST /submit  {lease, result, tokens?}  validate with scripts/markets/validate_local.py: "OK ..." or "FIX NEEDED ..."
  GET  /status               pool, leases, submissions waiting to be recorded (JSON)

Behind it the desk is ONE queue user (DESK_WHO) with write access to the queue branch. It reuses the repository's
own code, not copies: scripts/markets/feeder.py fill() claims issues in batches with scripts/queue.py, pre-locates
them, finishes the empty ones and pre-fetches the zooms (scripts/markets/prefetch_zooms.py); a pool of ready issues
is kept in the feeder's state file. A volunteer's accepted result is recorded with `queue.py done` under the
volunteer's own name and model, "<who> (<model>)", after the desk hands its claim to that name, so queue.py's model
gate (model_gate / ON_TRIAL) and its Claude re-read checks (checks/, <id>_R tasks offered to Claude only) apply as
for anyone else. Leases that expire go back to the pool; pool issues older than POOL_MAX_HOURS are released.

Config (env): PORT (7860), PUBLIC_URL (base URL in links; default from the Host header), GITHUB_TOKEN (sent to
github.com by git as an auth header; QUEUE_REPO_URL defaults to github.com/captgouda24/Newspaper-scans), QUEUE_REPO_URL,
QUEUE_WORKTREE, QUEUE_TASKS_DIR, MARKET_FEED_DIR, DESK_DATA, DESK_WHO, DESK_BATCH, DESK_LOW_WATER, LEASE_SECONDS,
TRUST_PROXY (1: take the client address from X-Forwarded-For), DESK_FIXTURES (tests: a folder of pre-fetched
fixture issues used instead of loc.gov; see desk/tests/).
"""
import collections, datetime as dt, importlib.util, json, os, re, secrets, shutil, subprocess, sys, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(os.environ.get("DESK_REPO_ROOT") or Path(__file__).resolve().parent.parent)
DATA = Path(os.environ.get("DESK_DATA") or (Path.home() / ".newspaper-desk"))
DATA.mkdir(parents=True, exist_ok=True)

# ---- environment for the repository's scripts (set before importing them: they read it at import time) ----
if os.environ.get("GITHUB_TOKEN"):
    # the token goes to git as an HTTP header through git's env config, never in a URL or on a command line, so it
    # cannot show up in a logged command (queue.py prints failed git commands)
    import base64
    os.environ.setdefault("QUEUE_REPO_URL", "https://github.com/captgouda24/Newspaper-scans.git")
    n = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    os.environ[f"GIT_CONFIG_KEY_{n}"] = "http.https://github.com/.extraheader"
    os.environ[f"GIT_CONFIG_VALUE_{n}"] = "AUTHORIZATION: basic " + base64.b64encode(
        f"x-access-token:{os.environ.pop('GITHUB_TOKEN')}".encode()).decode()
    os.environ["GIT_CONFIG_COUNT"] = str(n + 1)
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
os.environ.setdefault("QUEUE_WORKTREE", str(DATA / "queue-worktree"))
os.environ.setdefault("QUEUE_TASKS_DIR", str(DATA / "queue-tasks"))
os.environ.setdefault("MARKET_FEED_DIR", str(DATA / "market-feed"))
os.environ["QUEUE_NO_LIMITS"] = "1"        # the desk's own usage meter says nothing about volunteers
# whether a volunteer is Claude is decided from the model they state, never from the desk's own environment
for k in [k for k in os.environ if k == "CLAUDECODE" or k.startswith(("CODEX", "GEMINI_CLI"))]:
    del os.environ[k]
os.environ.setdefault("GIT_AUTHOR_NAME", "newspaper-desk")
os.environ.setdefault("GIT_AUTHOR_EMAIL", "desk@users.noreply.github.com")

PORT = int(os.environ.get("PORT", "7860"))
DESK_WHO = os.environ.get("DESK_WHO", "desk (service)")
BATCH = int(os.environ.get("DESK_BATCH", "6"))
LOW_WATER = int(os.environ.get("DESK_LOW_WATER", "3"))
LEASE_SECONDS = int(os.environ.get("LEASE_SECONDS", "900"))
POOL_MAX_HOURS = float(os.environ.get("POOL_MAX_HOURS", "10"))   # queue.py lets others take a claim never heartbeated after 12 h
MAX_BODY = int(os.environ.get("DESK_MAX_BODY", str(200_000)))
MAX_ATTEMPTS = int(os.environ.get("DESK_MAX_ATTEMPTS", "6"))
MAX_LEASES_WHO = int(os.environ.get("DESK_MAX_LEASES_WHO", "4"))
MAX_LEASES_IP = int(os.environ.get("DESK_MAX_LEASES_IP", "8"))
NEXT_PER_HOUR = int(os.environ.get("DESK_NEXT_PER_HOUR", "120"))      # per name and per address
SUBMIT_PER_HOUR = int(os.environ.get("DESK_SUBMIT_PER_HOUR", "300"))  # per address
MAX_ZOOMS = int(os.environ.get("DESK_MAX_ZOOMS", "3"))                # extra zooms per lease
NEXT_WAIT = int(os.environ.get("DESK_NEXT_WAIT", "50"))               # seconds /next waits for an issue before WAIT
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"
FIXTURES = os.environ.get("DESK_FIXTURES")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# loaded by path, under other names: scripts/ on sys.path would let scripts/queue.py shadow Python's `queue`
Q = _load("queue_mod", ROOT / "scripts" / "queue.py")
F = _load("feeder_mod", ROOT / "scripts" / "markets" / "feeder.py")
PZ = F.prefetch_zooms
VALIDATE = ROOT / "scripts" / "markets" / "validate_local.py"
FEED = F.sdir(DESK_WHO)


def now():
    return dt.datetime.now(dt.timezone.utc)


def log(msg):
    print(f"{now().strftime('%H:%M:%S')} desk: {msg}", flush=True)


def qcli(*args, timeout=900):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "queue.py"), *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout)


class QueueLock:
    """The same file lock scripts/queue.py takes around each command, for the desk's own queue change (claim hand-over)."""
    def __enter__(self):
        import fcntl
        self.f = open(str(Q.WT) + ".lock", "a+")
        fcntl.flock(self.f, fcntl.LOCK_EX)

    def __exit__(self, *a):
        self.f.close()


# ---------------------------------------------------------------- fixture mode (tests: no loc.gov)
if FIXTURES:
    FX = Path(FIXTURES)

    def _fx_bulk_record(tid, batch):
        d = FX / tid
        if not d.is_dir():
            return {"pages": [], "regions": [], "pages_without_ocr": []}     # an issue with nothing to read
        reg = json.load(open(d / "regions.json"))
        return {"pages": reg.get("pages") or [], "regions": reg.get("regions") or [],
                "pages_without_ocr": reg.get("pages_without_ocr") or []}

    def _fx_prefetch(P, W):
        tid = json.load(open(P))["task_id"].removesuffix("_R")
        d = FX / tid
        out = []
        for z in json.load(open(d / "zooms.json")):
            dst = Path(W) / z["path"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(d / z["path"], dst)
            out.append({**z, "path": str(dst.resolve())})
        json.dump(out, open(Path(W) / "zooms.json", "w"), indent=1)
        return out

    F.bulk_record = _fx_bulk_record
    F.page_filter = lambda tid, reg: reg
    PZ.prefetch = _fx_prefetch


# ---------------------------------------------------------------- state
LOCK = threading.RLock()
STATE_F = DATA / "desk_state.json"


def _load_state():
    try:
        s = json.loads(STATE_F.read_text())
    except Exception:
        s = {}
    for k, v in (("leases", {}), ("expired", {}), ("outbox", []), ("recorded", []), ("stats", {})):
        s.setdefault(k, v)
    return s


S = _load_state()


def save():
    tmp = STATE_F.with_suffix(".tmp")
    tmp.write_text(json.dumps(S, indent=1))
    tmp.replace(STATE_F)


def feed_state():
    s = F.load(FEED)
    if not s:
        s = {"who": DESK_WHO, "budget": "desk", "solo": True, "width": 1, "spent": 0.0, "notes": "desk",
             "started": now().isoformat(), "stopping": False, "done": False, "ready": [], "handed": {},
             "finished": [], "empty_done": 0, "flag_rate": 3.0, "reader_min": F.READER_MIN, "pace_note": "desk"}
        F.save(FEED, s)
    return s


def pool_take(ok):
    """Take the first ready issue for which ok(item) is true, from the feeder's ready list."""
    with F.locked(FEED):
        s = feed_state()
        for i, it in enumerate(s["ready"]):
            if it.get("zooms") and ok(it):
                s["ready"].pop(i)
                F.save(FEED, s)
                return it
    return None


def pool_put(it, front=True):
    with F.locked(FEED):
        s = feed_state()
        if not any(x["task_id"] == it["task_id"] for x in s["ready"]):
            s["ready"].insert(0 if front else len(s["ready"]), it)
            F.save(FEED, s)


def pool_remove(tid):
    with F.locked(FEED):
        s = feed_state()
        for i, it in enumerate(s["ready"]):
            if it["task_id"] == tid:
                s["ready"].pop(i)
                F.save(FEED, s)
                return it
    return None


def pool_items():
    return feed_state()["ready"]


def lease_expired(L):
    return time.time() - L["beat"] > LEASE_SECONDS


# ---------------------------------------------------------------- volunteers
NAME_RE = re.compile(r"^[\w][\w .,'-]{0,59}$", re.U)
MODEL_RE = re.compile(r"^[\w][\w .,+/:-]{0,59}$", re.U)


def label_of(who, model):
    """The queue name of a volunteer: '<who> (<model>)', as queue.py expects for non-Claude models."""
    who, model = (who or "").strip(), (model or "").strip()
    if not NAME_RE.match(who):
        return None, ("NAME NEEDED: send \"who\": the volunteer's name or handle (letters, digits, spaces, . , ' -; at "
                      "most 60 characters, no brackets). It is recorded publicly with the work.")
    if not MODEL_RE.match(model):
        return None, ("MODEL NEEDED: send \"model\": the exact model and setting you are running, e.g. \"Claude Opus 5.5\" "
                      "or \"GPT-6.1 Terra, xhigh\" (no brackets).")
    return f"{who} ({model})", None


def gate(label):
    g = Q.model_gate(label, "market_local")
    if g:
        g = g.replace("--who", '"model"').replace("Then run check again.", "Then ask /next again.")
    return g


def can_read(label, it):
    """Claude re-reads (<id>_R) go to Claude volunteers only, and never to the person whose reading is re-read."""
    tid = it["task_id"]
    if not tid.endswith("_R"):
        return True
    if Q.non_claude(label):
        return False
    d = Q.read_json(Q.WT / "done" / f"{tid[:-2]}.json") or {}
    return Q.slug(d.get("who", "").split("(")[0]) != Q.slug(label.split("(")[0])


_HITS = collections.defaultdict(collections.deque)


def rate_ok(key, per_hour):
    q, t = _HITS[key], time.time()
    while q and t - q[0] > 3600:
        q.popleft()
    if len(q) >= per_hour:
        return False
    q.append(t)
    return True


# ---------------------------------------------------------------- texts
def join_text(B):
    return f"""NEWSPAPER MARKET DESK: instructions for an AI agent (read all of this, then start)
You will transcribe local market prices (wheat, butter, hogs...) from 1800s newspaper scans (Chronicling America,
public domain) for an open research project. You need only a shell with curl and the ability to open image files.
No account, no install, no repository. Each issue takes a few minutes; do issues one after another until your user
stops you or the desk says NO_WORK.

Your user gave you their NAME (a handle is fine; it is recorded publicly with the work). MODEL is the exact model
and setting you are running, e.g. "Claude Opus 5.5" or "GPT-6.1 Terra, xhigh". Use the same two values every time.
Work in a folder of your own, e.g. ./desk-work (create it).

LOOP
1. curl -s -X POST {B}/next -H 'Content-Type: application/json' -d '{{"who":"NAME","model":"MODEL"}}'
   Reply (JSON): issue, lease, pages, images (url, page_seq, page_id, box = the part of the page it shows) and
   "download", a ready shell command that saves every image under ./desk-work/<issue>/. Run that command.
   status WAIT: just ask /next again (the desk already waited for you). NO_WORK: stop. Anything else (an error
   or a refusal): show it to your user and stop.
2. Open ALL the downloaded images at once (one turn, parallel reads). Transcribe them by the RULES below.
3. Write ./desk-work/<issue>/result.json with ONE write:
   {{"lease": "<lease>", "tokens": <tokens this issue took, or 0>, "result": {{"pages_checked": [...], "reports": [...], "notes": null}}}}
4. curl -s -X POST {B}/submit -H 'Content-Type: application/json' --data @desk-work/<issue>/result.json
   "OK ..."          accepted: go to step 1.
   "FIX NEEDED ..."  fix result.json as it says and submit again (same lease).
   "LEASE EXPIRED"   go to step 1 (someone else has the issue now).
Only if a report is cut off at an image's edge: POST {B}/zoom {{"lease":"...","page_id":"...","box":[x0,y0,x1,y1]}}
(page fractions) returns one more image URL; download and open it. At most {MAX_ZOOMS} per issue.
An issue is yours for {LEASE_SECONDS // 60} minutes; if you need longer, POST {B}/beat {{"lease":"..."}}. If you cannot
finish it, POST {B}/release {{"lease":"...","reason":"..."}}. Never read other files or run other commands.

{PZ.RULES_BASE}

RESULT ("result" in result.json; null where not printed; the desk adds schema, issue id and screen):
{{"pages_checked": [<page_seq of every image you opened>],
 "reports": [{{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS.",
   "market_place": "Oskaloosa", "date_text": "Corrected Wednesday", "source_text": "Corrected by ...", "note": null,
   "rows": [{{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65",
     "per_text": "per bu", "side": "buying", "legible": true}}]}},
  {{"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []}}],
 "notes": "anything odd" or null}}
An issue with no market report: "reports": [].
"""


# ---------------------------------------------------------------- background: refill, janitor, recorder
_WAKE = threading.Event()
EXHAUSTED = {"until": 0.0}


def refill_loop():
    pre_times = []
    try:
        release_orphans()
    except Exception:
        log("orphan release failed:\n" + traceback.format_exc())
    while True:
        try:
            janitor()
            # count only issues anyone may read: Claude re-reads (_R) alone must not starve non-Claude volunteers
            usable = [it for it in pool_items() if it.get("zooms") and not it["task_id"].endswith("_R")]
            if len(usable) < LOW_WATER and time.time() > EXHAUSTED["until"]:
                log(f"pool {len(usable)} < {LOW_WATER}: claiming {BATCH} issues")
                got = F.fill(DESK_WHO, "desk", FEED, pre_times, chunk=BATCH)
                if got == 0:
                    EXHAUSTED["until"] = time.time() + 600
                    log("no market_local work open; trying again in 10 minutes")
                elif got < 0:
                    time.sleep(30)
                continue
        except SystemExit as e:
            log(f"fill stopped: {e}")
            EXHAUSTED["until"] = time.time() + 600
        except Exception:
            log("refill error:\n" + traceback.format_exc())
            time.sleep(30)
        _WAKE.wait(15)
        _WAKE.clear()


def janitor():
    """Expire leases (their issue goes back to the pool) and release pool issues the desk cannot hand out."""
    with LOCK:
        for lease, L in list(S["leases"].items()):
            if lease_expired(L):
                del S["leases"][lease]
                S["expired"][lease] = {"task_id": L["item"]["task_id"], "label": L["label"], "at": time.time(),
                                       "item": L["item"]}
                pool_put(L["item"], front=True)
                log(f"lease of {L['item']['task_id']} by {L['label']} expired; back in the pool")
        for lease, E in list(S["expired"].items()):
            if time.time() - E["at"] > 86400:
                del S["expired"][lease]
        save()
    stamp, drop = False, []
    with F.locked(FEED):
        s = feed_state()
        for it in list(s["ready"]):
            if "pooled_at" not in it:
                it["pooled_at"] = time.time(); stamp = True
            if not it.get("zooms") or time.time() - it["pooled_at"] > POOL_MAX_HOURS * 3600:
                s["ready"].remove(it); drop.append(it)
        if stamp or drop:
            F.save(FEED, s)
    if drop:
        ids = [it["task_id"] for it in drop]
        r = qcli("release", "--who", DESK_WHO, "--id", *ids, "--notes", "desk: no images or too long in the pool")
        log(f"released {len(ids)} pool issues: {r.stdout.strip()[-200:]}")


def release_orphans():
    """At start: release the desk's claims that are in no pool, lease or outbox (a restart lost them)."""
    Q.ensure_worktree()
    known = {it["task_id"] for it in pool_items()} | {L["item"]["task_id"] for L in S["leases"].values()} | \
            {o["task_id"] for o in S["outbox"]}
    mine = [c["task_id"] for c in (Q.read_json(p) or {} for p in (Q.WT / "claims").glob("*.json"))
            if c.get("who") == DESK_WHO and c.get("task_id") not in known]
    if mine:
        r = qcli("release", "--who", DESK_WHO, "--id", *mine, "--notes", "desk restart: claim not in its pool")
        log(f"released {len(mine)} orphan claims: {r.stdout.strip()[-200:]}")


def hand_over(tid, label):
    """Make the desk's claim of tid the volunteer's, so `queue.py done --who <label>` records their name and model."""
    with QueueLock():
        Q.ensure_worktree()
        f = Q.WT / "claims" / f"{tid}.json"
        c = Q.read_json(f)
        if not c:
            return "no claim"
        if c.get("who") == label:
            return "ok"
        if c.get("who") != DESK_WHO:
            return f"claimed by {c.get('who')}"
        c.update(who=label, via="desk", desk_claimed_at=c.get("claimed_at"))
        f.write_text(json.dumps(c, indent=1))
        ok = Q.push_change([f"claims/{tid}.json"], f"queue: desk hands {tid} to {label}")
        return "ok" if ok else "push failed"


def recorder_loop():
    while True:
        with LOCK:
            job = S["outbox"][0] if S["outbox"] else None
        if not job:
            time.sleep(2)
            continue
        try:
            h = hand_over(job["task_id"], job["label"])
            if h == "ok":
                r = qcli("done", "--who", job["label"], "--id", job["task_id"], "--results", job["out"], "--items",
                         str(job["rows"]), "--tokens", str(job["tokens"]), "--notes", job["notes"])
                h = "ok" if r.returncode == 0 else f"done failed: {(r.stdout + r.stderr).strip()[-300:]}"
            if h == "ok" or h.startswith(("no claim", "claimed by")):
                with LOCK:
                    S["outbox"].pop(0)
                    S["recorded"].append({"task_id": job["task_id"], "label": job["label"], "result": h,
                                          "at": now().isoformat()})
                    S["recorded"] = S["recorded"][-500:]
                    save()
                log(f"recorded {job['task_id']} for {job['label']}: {h}")
            else:
                log(f"recording {job['task_id']} failed ({h}); retrying in 60 s")
                time.sleep(60)
        except Exception:
            log("recorder error:\n" + traceback.format_exc())
            time.sleep(60)


# ---------------------------------------------------------------- request handlers
def base_url(h):
    return os.environ.get("PUBLIC_URL", "").rstrip("/") or f"http://{h.headers.get('Host', f'localhost:{PORT}')}"


def images_of(B, lease, it):
    hints = {}
    try:
        for r in json.load(open(os.path.join(it["workdir"], "regions.json"))).get("regions") or []:
            hints.setdefault(r["page_seq"], []).append((r["box"], bool(r.get("distant_hint"))))
    except Exception:
        pass
    out = []
    for i, z in enumerate(it["zooms"], 1):
        d = any(dh and PZ._inside(b, z["box"]) for b, dh in hints.get(z["page_seq"], []))
        out.append({"url": f"{B}/img/{lease}/{i}.jpg", "page_seq": z["page_seq"], "page_id": z["page_id"],
                    "box": z["box"], "kind": z["kind"], **({"distant_hint": True} if d else {})})
    return out


def download_cmd(issue, imgs):
    d = f"desk-work/{issue}"
    return f"mkdir -p {d} && curl -sf " + " ".join(f"-o {d}/{i}.jpg {x['url']}" for i, x in enumerate(imgs, 1))


def h_next(h, body, ip):
    label, err = label_of(body.get("who"), body.get("model"))
    if err:
        return 400, err
    g = gate(label)
    if g:
        return 403, g
    if not rate_ok(("next", label), NEXT_PER_HOUR) or not rate_ok(("next-ip", ip), 2 * NEXT_PER_HOUR):
        return 429, "SLOW DOWN: too many /next requests in the last hour. Wait and try again."
    t_end = time.time() + NEXT_WAIT        # long poll: the agent never has to sleep and retry while the desk prepares
    while True:
        with LOCK:
            mine = [L for L in S["leases"].values() if L["label"] == label]
            if len(mine) >= MAX_LEASES_WHO or sum(L["ip"] == ip for L in S["leases"].values()) >= MAX_LEASES_IP:
                return 429, (f"TOO MANY OPEN ISSUES: {label} holds {', '.join(L['item']['task_id'] for L in mine)}. "
                             f"Submit or release them first.")
            it = pool_take(lambda it: can_read(label, it))
            if it:
                lease = secrets.token_urlsafe(18)
                S["leases"][lease] = {"item": it, "label": label, "ip": ip, "at": time.time(), "beat": time.time(),
                                      "attempts": 0, "zooms": 0}
                save()
                break
        _WAKE.set()
        if time.time() < EXHAUSTED["until"] and not pool_items():
            return 200, {"status": "NO_WORK", "message": "No market_local issues are open now. Thank you!"}
        if time.time() >= t_end:
            return 200, {"status": "WAIT", "message": "The desk is still preparing issues. Ask /next again now "
                                                      "(it waits up to a minute for you; no need to sleep)."}
        time.sleep(2)
    if len(pool_items()) < LOW_WATER:
        _WAKE.set()
    B = base_url(h)
    imgs = images_of(B, lease, it)
    pages = [p["page_seq"] for p in json.load(open(it["params_file"]))["pages"]]
    log(f"lease {it['task_id']} -> {label} ({len(imgs)} images)")
    return 200, {"status": "OK", "issue": it["task_id"], "lease": lease, "lease_seconds": LEASE_SECONDS,
                 "pages": pages, "images": imgs, "download": download_cmd(it["task_id"], imgs),
                 "submit": f"{B}/submit", "rules": f"{B}/join",
                 "note": "Re-read of an earlier reading: read it fresh, as any issue." if it["task_id"].endswith("_R") else None}


def find_lease(lease):
    """(lease record, None) or (None, (code, message))."""
    L = S["leases"].get(lease or "")
    if L:
        return L, None
    E = S["expired"].get(lease or "")
    if E:
        it = pool_remove(E["task_id"])        # expired but nobody took it since: still yours
        if it:
            L = {"item": it, "label": E["label"], "ip": "", "at": time.time(), "beat": time.time(), "attempts": 0,
                 "zooms": 0}
            S["leases"][lease] = L
            del S["expired"][lease]
            return L, None
        return None, (410, "LEASE EXPIRED: this issue went to someone else. Ask /next for a new one.")
    return None, (404, "UNKNOWN LEASE: ask /next for an issue.")


def h_beat(h, body, ip):
    with LOCK:
        L, err = find_lease(body.get("lease"))
        if err:
            return err
        L["beat"] = time.time()
        save()
    return 200, f"OK: lease of {L['item']['task_id']} kept for {LEASE_SECONDS // 60} more minutes."


def h_release(h, body, ip):
    with LOCK:
        L, err = find_lease(body.get("lease"))
        if err:
            return err
        del S["leases"][body["lease"]]
        pool_put(L["item"], front=False)
        S["stats"]["released"] = S["stats"].get("released", 0) + 1
        save()
    log(f"{L['label']} released {L['item']['task_id']}: {str(body.get('reason'))[:200]}")
    return 200, f"RELEASED {L['item']['task_id']}. Thank you; ask /next for another, or stop."


def _check_shape(res):
    """Desk-side limits before the repository's validator: types and sizes (spam and runaway output)."""
    if not isinstance(res, dict):
        return "\"result\" must be an object with pages_checked, reports and notes"
    reps = res.get("reports")
    if not isinstance(reps, list):
        return "result.reports must be a list"
    if len(reps) > 40 or sum(len(r.get("rows") or []) for r in reps if isinstance(r, dict)) > 600:
        return "too many reports or rows for one issue (at most 40 reports, 600 rows)"
    for i, r in enumerate(reps, 1):
        if not isinstance(r, dict) or not isinstance(r.get("rows", []), list):
            return f"report {i} must be an object whose rows is a list"
        for x in r.get("rows") or []:
            if not isinstance(x, dict):
                return f"report {i}: each row must be an object"
            for k, v in x.items():
                if v is not None and not isinstance(v, (str, int, float, bool)) or (isinstance(v, str) and len(v) > 300):
                    return f"report {i}: field {k} must be short text"
    return None


def h_submit(h, body, ip):
    if not rate_ok(("submit-ip", ip), SUBMIT_PER_HOUR):
        return 429, "SLOW DOWN: too many submissions in the last hour."
    with LOCK:
        L, err = find_lease(body.get("lease"))
        if err:
            return err
        it, label = L["item"], L["label"]
        L["attempts"] += 1
        L["beat"] = time.time()
        if L["attempts"] > MAX_ATTEMPTS:
            del S["leases"][body["lease"]]
            pool_put(it, front=False)
            save()
            return 422, f"TOO MANY ATTEMPTS: {it['task_id']} goes back to the pool. Ask /next for another issue."
        save()
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    res = body.get("result")
    if isinstance(res, str):
        try:
            res = json.loads(res)
        except ValueError:
            pass
    bad = _check_shape(res)
    if bad:
        return 422, f"FIX NEEDED: {bad}. Resubmit with the same lease."
    sub = Path(W) / "desk" / body["lease"][:12]          # this attempt's issue.json, validated before it goes anywhere
    shutil.rmtree(sub, ignore_errors=True)
    sub.mkdir(parents=True)
    try:
        base = json.load(open(os.path.join(W, "out", "issue.json")))
    except Exception:
        base = {"schema": "market_local/v1", "issue": tid, "screen": None}
    out = {"schema": base.get("schema", "market_local/v1"), "issue": res.get("issue") or tid,
           "pages_checked": res.get("pages_checked") or [], "reports": res["reports"], "screen": base.get("screen"),
           "notes": res.get("notes")}
    json.dump(out, open(sub / "issue.json", "w"), indent=1, ensure_ascii=False)
    shutil.copy(os.path.join(W, "regions.json"), sub)
    v = subprocess.run([sys.executable, "-I", str(VALIDATE), P, str(sub)], capture_output=True, text=True, timeout=60)
    if v.returncode != 0:
        return 422, "FIX NEEDED:\n" + (v.stdout + v.stderr).strip()[-1500:] + "\nFix result.json and submit again with the same lease."
    rows = sum(len(r.get("rows") or []) for r in out["reports"] if not r.get("distant"))
    try:
        tokens = max(0, min(int(body.get("tokens") or 0), 10_000_000))
    except (TypeError, ValueError):
        tokens = 0
    with LOCK:
        if S["leases"].get(body["lease"]) is not L:
            return 410, "LEASE EXPIRED: this issue went to someone else while you submitted. Ask /next."
        del S["leases"][body["lease"]]
        took = (time.time() - L["at"]) / 60
        S["outbox"].append({"task_id": tid, "label": label, "out": str(sub), "rows": rows, "tokens": tokens,
                            "notes": f"via desk; {it.get('regions', '?')} regions; reader {took:.0f} min; "
                                     f"{L['attempts']} submit(s); {len(it['zooms'])} images"})
        S["stats"]["accepted"] = S["stats"].get("accepted", 0) + 1
        save()
    log(f"accepted {tid} from {label}: {v.stdout.strip()}")
    return 200, f"{v.stdout.strip()}. Accepted {tid}; thank you. Ask /next for the next issue."


def h_zoom(h, body, ip):
    with LOCK:
        L, err = find_lease(body.get("lease"))
        if err:
            return err
        if L["zooms"] >= MAX_ZOOMS:
            return 429, f"ZOOM LIMIT: at most {MAX_ZOOMS} extra zooms per issue. Transcribe what you can see."
        L["zooms"] += 1
        L["beat"] = time.time()
        save()
    it = L["item"]
    pid, box = body.get("page_id"), body.get("box")
    pages = {p["page_id"]: p["page_seq"] for p in json.load(open(it["params_file"]))["pages"]}
    if pid not in pages or not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box)
                                and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        return 400, "page_id must be a page of this issue and box [x0,y0,x1,y1] page fractions with x0<x1, y0<y1"
    if FIXTURES:
        return 501, "NO EXTRA ZOOMS on this test desk: transcribe what the images show and say so in notes."
    line = PZ._run(["--zoom", pid, *map(str, box), it["params_file"], os.path.join(it["workdir"], "pages")])
    m = re.match(r"(\S+\.jpg)\s+\(scale", line or "")
    if not m or not os.path.exists(m.group(1)):
        return 502, "ZOOM FAILED: the image server did not answer. Transcribe what you can see."
    with LOCK:
        it["zooms"].append({"path": os.path.abspath(m.group(1)), "page_seq": pages[pid], "page_id": pid,
                            "box": box, "kind": "zoom"})
        save()
    n = len(it["zooms"])
    url = f"{base_url(h)}/img/{body['lease']}/{n}.jpg"
    return 200, f"{url}\nDownload: curl -sf -o desk-work/{it['task_id']}/{n}.jpg {url}"


def h_status():
    with LOCK:
        pool = pool_items()
        return {"pool": len(pool), "pool_ids": [it["task_id"] for it in pool],
                "leases": [{"issue": L["item"]["task_id"], "who": L["label"],
                            "age_s": round(time.time() - L["at"]), "expires_in_s": round(LEASE_SECONDS - (time.time() - L["beat"]))}
                           for L in S["leases"].values()],
                "outbox": [o["task_id"] for o in S["outbox"]], "recorded": S["recorded"][-20:], "stats": S["stats"],
                "fixture_mode": bool(FIXTURES)}


class Handler(BaseHTTPRequestHandler):
    server_version = "newspaper-desk/0.1"

    def log_message(self, fmt, *a):
        pass

    def ip(self):
        if TRUST_PROXY and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[0].strip()
        return self.client_address[0]

    def send(self, code, payload, ctype=None):
        if isinstance(payload, (dict, list)):
            data, ctype = json.dumps(payload, indent=1).encode(), "application/json"
        elif isinstance(payload, bytes):
            data = payload
        else:
            data, ctype = (payload.rstrip("\n") + "\n").encode(), ctype or "text/plain; charset=utf-8"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            if path in ("/", "/join"):
                return self.send(200, join_text(base_url(self)))
            if path == "/status":
                return self.send(200, h_status())
            if path == "/health":
                return self.send(200, "ok")
            m = re.fullmatch(r"/img/([\w-]{10,40})/(\d{1,3})\.jpg", path)
            if m:
                with LOCK:
                    L = S["leases"].get(m.group(1))
                if not L:
                    return self.send(404, "UNKNOWN OR EXPIRED LEASE")
                zs = L["item"]["zooms"]
                k = int(m.group(2))
                if not 1 <= k <= len(zs) or not os.path.exists(zs[k - 1]["path"]):
                    return self.send(404, "no such image")
                return self.send(200, Path(zs[k - 1]["path"]).read_bytes(), "image/jpeg")
            return self.send(404, f"not found; start at {base_url(self)}/join")
        except Exception:
            log("GET error:\n" + traceback.format_exc())
            return self.send(500, "desk error; try again in a minute")

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self.send(413, f"TOO LARGE: at most {MAX_BODY} bytes per request")
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.send(400, "send a JSON object (Content-Type: application/json)")
        fn = {"/next": h_next, "/beat": h_beat, "/release": h_release, "/submit": h_submit, "/zoom": h_zoom}.get(path)
        if not fn:
            return self.send(404, f"not found; start at {base_url(self)}/join")
        try:
            code, payload = fn(self, body, self.ip())
        except Exception:
            log(f"POST {path} error:\n" + traceback.format_exc())
            code, payload = 500, "desk error; try again in a minute"
        return self.send(code, payload)


def main():
    feed_state()
    threading.Thread(target=refill_loop, daemon=True).start()
    threading.Thread(target=recorder_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0" if os.environ.get("DESK_PUBLIC") != "0" else "127.0.0.1", PORT), Handler)
    log(f"listening on port {PORT}; queue {'fixture copy' if FIXTURES else 'remote'}; worktree {Q.WT}; as {DESK_WHO}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
