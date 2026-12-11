"""Download-and-prepare from the Library of Congress for the market_local reading run, batch after batch, unattended.
Runs no readers. Started and kept alive by scripts/markets/loc_prep_start.sh (supervisor, pidfile, heartbeat).

  python3 -I scripts/markets/loc_prep.py [--no-images] [--min-free-gb 6] [--once]
  python3 -I scripts/markets/loc_prep.py --one-shot --max-minutes 300      # CI: batches until the budget, then exit 0
  python3 -I scripts/markets/loc_prep.py --one-shot --dry-run              # plan, skip and claim logic; no downloads
  python3 -I scripts/markets/loc_prep.py --status status.json              # read-only: work left and LoC block, as JSON

Order: LoC batches with the most market_local issues the queue would hand out now (not claimed or done, not held
back by the paper-decade screen: scripts/queue.py _gated on a fresh queue-state checkout) first; recomputed every
--replan-min minutes, since the open set changes as screens finish. Feeders prefer pre-located batches. For each batch:
 1. pre-locate (bulk_prelocate.process: one bulk OCR download + one bag manifest, paced by loc_rate) unless
    market_local/bulk_regions/<batch>.jsonl.gz is already on Hugging Face or on main. Never rewrites an existing file,
    so it cannot collide with fix_bulk_iiif.py; batches named by a running fix_bulk_iiif.py are deferred.
 2. commits the new bulk_regions file to main (data/markets/bulk_regions/, read first by feeder.py) from a separate
    worktree (PUSH_WT), then deletes the local copy;
 3. with images on (default; LOC_PREP_IMAGES=0 or --no-images turns it off): stages the batch's rank-0 market pages with
    bulk_images.py --batches <batch> (readers use them through staged_images.py / prefetch_zooms.py); skipped when
    market_local/page_images/<batch>.tar is already on HF.
Weekly fill (scope_order.py --weekly, index layers 4 and 5 of the focus states; notes/weekly_thickening.md): the images
step also stages the fill issues the queue will still hand out (unread, not held back by the screen, i.e. in open
paper-decades), as shards <batch>.fill4 / <batch>.fill5 (bulk_images.py --ranks 4|5 --issues <ids>), for a batch with at
least LOC_PREP_FILL_MIN (10) such issues. A shard is never rewritten, so fill issues whose decade opens later are not
staged (readers fetch those from LoC). Image steps go in claim order: each shard (rank 0, fill 4, fill 5 of a batch)
sorts by the median queue position of its open issues (index order, non-commercial papers last, deprioritised decades
after everything), which puts the focus states' monthly issues first, then twice-a-month fill, then the other weeks,
then the other states (rank-0 shards of batches with no open rank-0 issue last). With the national fill
(scope_order.py --fill-others) the other states' twice-a-month fill shards come after all of that (they are at the end
of the queue); their weekly (layer 5) issues are not staged (LOC_PREP_NATIONAL_FILL, default "4"). Pre-locating keeps the most-open-tasks-first order (bulk_regions cover every issue of a batch,
fill included).
Modes (--mode, or LOC_PREP_MODE): both (default: the cloud chain), prelocate (step 1-2 only: the GitHub Actions
matrix, many jobs at once; pre-locating is mostly CPU), images (step 3 only, for batches already pre-located on HF:
one job at a time, since image staging is paced per client and must not be multiplied across addresses).
--shard I/N (matrix job I of N) starts with every N-th batch of the plan from position I, then takes the rest, so
parallel jobs rarely race for the same claim.
Claims (several machines, e.g. this chain in a cloud session and .github/workflows/loc_prep.yml on GitHub's runners):
before a step, the machine commits claims/<kind>/<batch>.json (kind prelocate or images) to the branch loc-prep-claims
(LOC_PREP_CLAIMS_BRANCH) and pushes it; git refuses a non-fast-forward push, so of several machines claiming at once
one wins; the others re-read the branch (retried with growing random jitter, for ~16 concurrent pushers) and skip a
step someone else holds. A claim is {"batch", "kind", "owner", "status": working|done|failed|released, "unix",
"fails"}; a working claim older than LOC_PREP_CLAIM_TTL_H hours (6) is stale; 3 fails (on any machine) give the step
up; "done" is a record only (what is left to do is read from HF and main). Claims written by older code
(claims/<batch>.json) still count, for both kinds. OWNER (LOC_PREP_OWNER) must differ between parallel jobs.
Right before uploading, bulk_prelocate and bulk_images re-check HF and never overwrite.
LoC blocks: a 403/429 storm (bulk_prelocate.LocBlocked, bulk_images exit 75, or the start-up probe) makes the machine
write block.json {"until": unix, ...} on the claims branch (LOC_PREP_BLOCK_MIN minutes, 90) and stop: a --one-shot run
exits 0, the long-running chain waits. Every machine reads block.json at each plan and before each step and backs off
(one-shot: exits 0) until then.
Below --min-free-gb free disk it waits (--one-shot: stops). Heartbeat: work/loc_prep/heartbeat (JSON, every 60 s). Log:
work/loc_prep/chain.log; one line per finished step in work/loc_prep/steps.tsv (for rates).
"""
import argparse, csv, gzip, json, os, random, shutil, socket, subprocess, sys, threading, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))
import bulk_prelocate  # noqa: E402

ROOT = Path(HERE).parents[1]
W = ROOT / "work" / "loc_prep"
INDEX = W / "index_markets_local.tsv.gz"
PUSH_WT = Path(os.environ.get("LOC_PREP_PUSH_WT", str(ROOT.parent / "ns-prep-push")))
REPO = "captgouda24/newspaper-ads-data"
TRAILER = os.environ.get("LOC_PREP_TRAILER") or (
    "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
    "Claude-Session: https://claude.ai/code/session_014M8YDhc7RDrcxZBpqb34wr")
STATE = {"phase": "starting", "batch": None, "since": time.time(), "steps": 0}
CLAIMS_BRANCH = os.environ.get("LOC_PREP_CLAIMS_BRANCH", "loc-prep-claims")
CREF = f"refs/remotes/origin/{CLAIMS_BRANCH}"
CLAIM_TTL = float(os.environ.get("LOC_PREP_CLAIM_TTL_H", "6")) * 3600
OWNER = os.environ.get("LOC_PREP_OWNER") or f"host:{socket.gethostname()}"   # stable across restarts
DEPTH = os.environ.get("LOC_PREP_GIT_DEPTH")      # set on shallow CI checkouts (e.g. 1) so fetches stay shallow


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(W / "chain.log", "a") as f:
        f.write(line + "\n")


def beat():
    while True:
        d = dict(STATE, pid=os.getpid(), time=time.strftime("%Y-%m-%dT%H:%M:%S%z"), unix=int(time.time()))
        tmp = W / "heartbeat.tmp"
        tmp.write_text(json.dumps(d) + "\n")
        tmp.replace(W / "heartbeat")
        time.sleep(60)


def phase(p, batch=None):
    STATE.update(phase=p, batch=batch, since=time.time())


def git(*a, cwd=ROOT, check=True, inp=None, env=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=check, input=inp,
                          env=env).stdout


def fetch(*branches, cwd=ROOT):
    """Fetch these branches into refs/remotes/origin/* (explicit refspecs: CI checkouts fetch only one branch)."""
    git("fetch", "-q", *([f"--depth={DEPTH}"] if DEPTH else []), "origin",
        *[f"+refs/heads/{b}:refs/remotes/origin/{b}" for b in branches], cwd=cwd)


# ---------------------------------------------------------------- claims (branch loc-prep-claims)
KINDS = ("prelocate", "images")
BLOCK_MIN = float(os.environ.get("LOC_PREP_BLOCK_MIN", "90"))
PUSH_TRIES = int(os.environ.get("LOC_PREP_PUSH_TRIES", "30"))


def claims_fetch():
    """Fetch the claims branch; False when it does not exist yet."""
    if not git("ls-remote", "--heads", "origin", CLAIMS_BRANCH).strip():
        git("update-ref", "-d", CREF, check=False)
        return False
    fetch(CLAIMS_BRANCH)
    return True


def claims_read():
    """({kind: {batch: claim}} for kinds prelocate, images and legacy (claims/<batch>.json, older code: both kinds),
    block.json or None), from a fresh fetch; one git call for all files."""
    out = {k: {} for k in (*KINDS, "legacy")}
    if not claims_fetch():
        return out, None
    ents = [ln.split(None, 3) for ln in git("ls-tree", "-r", CREF).splitlines()]
    ents = [(e[2], e[3]) for e in ents if len(e) == 4 and e[3].endswith(".json")
            and (e[3].startswith("claims/") or e[3] == "block.json")]
    if not ents:
        return out, None
    raw = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, capture_output=True, check=True,
                         input="\n".join(sha for sha, _ in ents).encode() + b"\n").stdout
    block, i = None, 0
    for _, path in ents:
        j = raw.index(b"\n", i)
        size = int(raw[i:j].split()[2])
        try:
            d = json.loads(raw[j + 1:j + 1 + size])
        except ValueError:
            d = None
        i = j + 1 + size + 1
        parts = path.split("/")
        if d is None:
            continue
        if path == "block.json":
            block = d
        elif len(parts) == 2:
            out["legacy"][Path(path).stem] = d
        elif len(parts) == 3 and parts[1] in KINDS:
            out[parts[1]][Path(path).stem] = d
    return out, block


def claim_active(c):
    """True when someone else holds a live claim, or the step was given up (3 fails). "done" does not block:
    whether a batch still needs work is read from HF and main (a time-budget stop can leave images partial)."""
    if not c:
        return False
    if c.get("fails", 0) >= 3:
        return True
    return c.get("status") == "working" and c.get("owner") != OWNER and time.time() - c.get("unix", 0) < CLAIM_TTL


def held(claims, kind, batch):
    return claim_active(claims[kind].get(batch)) or claim_active(claims["legacy"].get(batch))


def branch_write(rel, decide, msg):
    """Read <rel> from the freshly fetched claims branch, let decide(current or None) return the new content (or None:
    leave it), commit it on top and push. A rejected push (another machine wrote meanwhile; with ~16 jobs that is
    common) is retried from a fresh fetch after a random, growing pause. Returns (new or None, current). No checkout:
    plumbing with a private index file."""
    idx = W / "claims.index"
    for k in range(PUSH_TRIES):
        try:
            exists = claims_fetch()
            cur = None
            if exists:
                r = subprocess.run(["git", "show", f"{CREF}:{rel}"], cwd=ROOT, capture_output=True, text=True)
                if r.returncode == 0:
                    try:
                        cur = json.loads(r.stdout)
                    except ValueError:
                        cur = None
            new = decide(cur)
            if new is None:
                return None, cur
            blob = git("hash-object", "-w", "--stdin", inp=json.dumps(new, indent=1) + "\n").strip()
            env = dict(os.environ, GIT_INDEX_FILE=str(idx))
            if idx.exists():
                idx.unlink()
            if exists:
                git("read-tree", CREF, env=env)
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env)
            tree = git("write-tree", env=env).strip()
            commit = git("commit-tree", tree, *(["-p", CREF] if exists else []), "-m", msg).strip()
            git("push", "-q", "origin", f"{commit}:refs/heads/{CLAIMS_BRANCH}")
            if k:
                log(f"{rel}: written on try {k + 1}")
            return new, cur
        except subprocess.CalledProcessError as e:
            err = (e.stderr or "").strip().replace("\n", " ")
            if k >= 3 or "rejected" not in err and "fetch first" not in err:
                log(f"{rel}: write failed ({err[:200]}); retry {k + 1}")
            time.sleep(random.uniform(0.5, 2.5) * min(k + 1, 10))
    raise RuntimeError(f"cannot write {rel} on {CLAIMS_BRANCH}")


def _claim(kind, batch, status, cur, **extra):
    c = {"batch": batch, "kind": kind, "owner": OWNER, "status": status,
         "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "unix": int(time.time()),
         "fails": (cur or {}).get("fails", 0)}
    run = os.environ.get("GITHUB_RUN_ID")
    if run:
        c["run"] = f"{os.environ.get('GITHUB_SERVER_URL')}/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{run}"
    c.update(extra)
    return c


def claim(kind, batch):
    """Take a step of the batch; False when another machine holds it (or older code's claim does, or it is given up)."""
    try:
        legacy = claims_read()[0]["legacy"].get(batch)
        if claim_active(legacy):
            log(f"{batch}: claimed by {legacy.get('owner')} (older claim, {legacy.get('time')}); skipped")
            return False
        new, cur = branch_write(f"claims/{kind}/{batch}.json",
                                lambda cur: None if claim_active(cur) else _claim(kind, batch, "working", cur),
                                f"claim {kind} {batch} ({OWNER})")
    except RuntimeError as e:
        log(f"{e}; skipping the batch")
        return False
    if new is None:
        log(f"{batch}: {kind} claimed by {cur.get('owner')} ({cur.get('status')}, {cur.get('time')}, "
            f"{cur.get('fails', 0)} fails); skipped")
    return new is not None


def release(kind, batch, status, note=""):
    """End our claim: done, failed (counts towards 3 fails) or released (try again later)."""
    def decide(cur):
        if cur and cur.get("owner") != OWNER and cur.get("status") == "working":
            return None                     # our claim went stale and another machine took over: leave theirs
        c = _claim(kind, batch, status, cur, note=note)
        if status == "failed":
            c["fails"] = (cur or {}).get("fails", 0) + 1
        return c
    try:
        branch_write(f"claims/{kind}/{batch}.json", decide, f"{status} {kind} {batch} ({OWNER})")
    except RuntimeError as e:
        log(f"{e} (release as {status})")


def block_left(block):
    """Seconds until block.json's "until", or 0."""
    return max(0, (block or {}).get("until", 0) - time.time())


def blocked():
    """Seconds every machine should still back off (fresh read of block.json on the claims branch), or 0."""
    try:
        return block_left(claims_read()[1])
    except subprocess.CalledProcessError as e:
        log(f"cannot read block.json ({(e.stderr or '').strip()[:200]}); carrying on")
        return 0


def block_set(reason, minutes=BLOCK_MIN):
    """Tell every machine LoC is refusing us: block.json until now + minutes (extends, never shortens)."""
    until = int(time.time() + minutes * 60)

    def decide(cur):
        if cur and cur.get("until", 0) >= until - 60:
            return None
        return {"until": until, "until_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(until)),
                "by": OWNER, "reason": reason[:300], "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        branch_write("block.json", decide, f"LoC blocked until {time.strftime('%H:%M', time.gmtime(until))}Z "
                     f"({OWNER})")
        log(f"block.json set: every machine backs off until {time.strftime('%Y-%m-%d %H:%M', time.gmtime(until))}Z")
    except RuntimeError as e:
        log(f"{e} (block marker)")


def shard_order(todo, shard):
    """Matrix job I of N: every N-th entry from position I first (keeps the priority order within the job), then the
    rest, so parallel jobs start on different batches."""
    if not shard:
        return todo
    i, n = shard
    return [t for k, t in enumerate(todo) if k % n == i] + [t for k, t in enumerate(todo) if k % n != i]


def free_gb():
    return shutil.disk_usage(ROOT).free / 1e9


def hf_files():
    from huggingface_hub import HfApi
    for k in range(5):
        try:
            return set(HfApi().list_repo_files(REPO, repo_type="dataset"))
        except Exception as e:
            log(f"HF listing failed ({e}); retrying")
            time.sleep(60 * (k + 1))
    raise RuntimeError("cannot list the HF dataset")


QWT = Path(os.environ.get("LOC_PREP_QUEUE_WT", str(ROOT.parent / "ns-prep-queue")))   # read-only queue-state checkout
FILL_MIN = int(os.environ.get("LOC_PREP_FILL_MIN", "10"))   # open fill issues a batch needs for a .fill4/.fill5 shard
FILL_GROUPS = ("4", "5")        # index layers of the weekly fill (scope_order.py --weekly) -> shards <batch>.fill4/.fill5
# National fill (scope_order.py --fill-others: every other state's weekly fill, at the end of the queue): only these
# layers are staged for the other states (default "4", twice a month; their weekly layer 5 is read from LoC directly).
# Their shards sort after every monthly-sample shard with open issues anyway (median queue position), so staging them
# never delays the monthly sample, and it runs at the images job's usual LoC pace.
NATIONAL_FILL_STAGE = tuple(x for x in os.environ.get("LOC_PREP_NATIONAL_FILL", "4").split(",") if x)
LATER_POS = 10 ** 9             # queue position offset of deprioritised rows (screen_state "later": after all open work)


def shard_name(batch, group):
    """page_images shard of a batch's image group: "0" (monthly sample, rank 0) -> <batch>; "4"/"5" -> <batch>.fill4/5."""
    return batch if group in ("0", None) else f"{batch}.fill{group}"


def image_groups(positions, fill_ids, fill_min=None):
    """{(batch, group): (sort key, [fill issue ids])} for the image steps, from positions {(batch, g): [queue position of
    each open issue]} (g "0" rank 0, "4"/"5" weekly fill, "*" every open issue) and fill_ids {(batch, g): [ids]}.
    Rank 0: every batch with open issues, keyed by its open rank-0 issues (a batch with none, whose rank-0 images no
    reader needs any more, goes after everything); fill: batches with at least fill_min open fill issues of the layer.
    Key: (median position, batch, group); smaller = handed out sooner."""
    fill_min = FILL_MIN if fill_min is None else fill_min
    med = lambda v: sorted(v)[len(v) // 2]
    out = {}
    for (b, g), v in positions.items():
        if g == "*":
            r0 = positions.get((b, "0"))
            out[(b, "0")] = ((med(r0) if r0 else 2 * LATER_POS + med(v), b, "0"), [])
        elif g in FILL_GROUPS and len(fill_ids.get((b, g), ())) >= fill_min:
            out[(b, g)] = ((med(v), b, g), list(fill_ids[(b, g)]))
    return out


def plan():
    """[(batch, open tasks, all issues)], most open tasks first, {batch: {issue: row}}, and the image groups
    (image_groups). Open = what the queue would hand out now: not claimed or done and not held back by the paper-decade
    screen (scripts/queue.py screen_state "gate", run on a fresh queue-state checkout), so batches are pre-located in the
    order readers can actually use them."""
    for k in range(5):
        try:
            fetch("main", "queue-state")
            if not QWT.exists():
                git("worktree", "add", "-q", "--detach", str(QWT), "origin/queue-state")
            git("checkout", "-q", "-f", "--detach", "origin/queue-state", cwd=QWT)
            break
        except subprocess.CalledProcessError as e:
            log(f"git fetch/checkout failed ({(e.stderr or '').strip()[:200]}); retrying")
            time.sleep(60 * (k + 1))
    shutil.copy(QWT / "tasks" / "sources" / "index_markets_local.tsv.gz", INDEX)
    os.environ["QUEUE_WORKTREE"] = str(QWT)
    import importlib.util
    spec = importlib.util.spec_from_file_location("ns_queue", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    return open_plan(q, QWT)


def open_plan(q, wt):
    """plan() on a loaded scripts/queue.py module q whose worktree is wt."""
    src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
    eras = q.era_status(src)
    taken = {p.stem for d in ("claims", "done") for p in (wt / d).glob("*.json")}
    n_open, rows, pos, fill = {}, {}, {}, {}
    nat = q.national_fill_lccns() if hasattr(q, "national_fill_lccns") else set()
    for i, r in enumerate(q.defer_noncommercial(q._source_rows(src))):     # the queue's order (source_candidates)
        tid = q._source_tid(r, 1, src)
        b = r["batch"]
        rows.setdefault(b, {})[tid] = r
        if tid in taken:
            continue
        st = q.screen_state(r, eras, tid, src)
        if st == "gate":
            continue
        n_open[b] = n_open.get(b, 0) + 1
        p = i + (LATER_POS if st == "later" else 0)
        pos.setdefault((b, "*"), []).append(p)
        if r.get("month_rank") == "0" or r.get("screen") == "1":
            pos.setdefault((b, "0"), []).append(p)
        elif r.get("layer") in FILL_GROUPS and (r["lccn"] not in nat or r["layer"] in NATIONAL_FILL_STAGE):
            pos.setdefault((b, r["layer"]), []).append(p)
            fill.setdefault((b, r["layer"]), []).append(tid)
    order = sorted(n_open, key=lambda b: -n_open[b])
    return [(b, n_open[b], len(rows[b])) for b in order], rows, image_groups(pos, fill)


def iiif_busy():
    """Batches named on the command line of a running fix_bulk_iiif.py (another agent may be rewriting them)."""
    busy = set()
    for p in Path("/proc").iterdir():
        try:
            cmd = (p / "cmdline").read_bytes().split(b"\0")
        except (OSError, ValueError):
            continue
        if any(c.endswith(b"fix_bulk_iiif.py") for c in cmd):
            busy |= {c.decode() for c in cmd if b"_ver" in c}
    return busy


def push_main(batch):
    """Commit data/markets/bulk_regions/<batch>.jsonl.gz to main from PUSH_WT; True when pushed."""
    src = ROOT / "data" / "markets" / "bulk_regions" / f"{batch}.jsonl.gz"
    if not src.exists():
        log(f"{batch}: no local bulk_regions copy to commit")
        return False
    if not PUSH_WT.exists():
        git("worktree", "add", "-q", "--detach", str(PUSH_WT), "origin/main")
    rel = f"data/markets/bulk_regions/{batch}.jsonl.gz"
    for k in range(10):
        try:
            fetch("main", cwd=PUSH_WT)
            git("checkout", "-q", "--detach", "-f", "origin/main", cwd=PUSH_WT)
            if git("ls-tree", "--name-only", "HEAD", rel, cwd=PUSH_WT).strip():
                log(f"{batch}: already on main; not overwriting it")
                src.unlink()
                return True
            shutil.copy(src, PUSH_WT / rel)
            git("add", rel, cwd=PUSH_WT)
            n = len(git("ls-tree", "--name-only", "HEAD", "data/markets/bulk_regions/", cwd=PUSH_WT).split()) + 1
            git("commit", "-q", "-m", f"bulk_regions: {batch} pre-located ({n} batches in the repo; loc_prep.py)"
                + TRAILER, cwd=PUSH_WT)
            git("push", "-q", "origin", "HEAD:main", cwd=PUSH_WT)
            log(f"{batch}: committed to main ({git('log', '--oneline', '-1', cwd=PUSH_WT).strip()[:60]})")
            src.unlink()
            return True
        except subprocess.CalledProcessError as e:
            log(f"{batch}: push to main failed ({(e.stderr or '').strip()[:200]}); retry {k + 1}")
            time.sleep(random.uniform(5, 20) * min(k + 1, 5))      # jitter: many matrix jobs push to main
    return False


def verify(batch, n=3):
    """Spot-check the new file's IIIF addresses: share well-formed (fix_bulk_iiif.good) and info.json of n random
    pages (paced by loc_rate). Returns a short summary for the log and steps.tsv."""
    import gzip as gz, random, requests, fix_bulk_iiif, loc_rate
    src = ROOT / "data" / "markets" / "bulk_regions" / f"{batch}.jsonl.gz"
    pages = [p for line in gz.open(src, "rt") for p in json.loads(line)["pages"]]
    good = [p for p in pages if fix_bulk_iiif.good(p.get("iiif_base"))]
    ok = 0
    for p in random.Random(batch).sample(good, min(n, len(good))):
        url = p["iiif_base"] + "/info.json"
        loc_rate.wait(url)
        try:
            st = requests.get(url, timeout=60, headers={"User-Agent": bulk_prelocate.UA}).status_code
        except Exception as e:
            st = type(e).__name__
        if st == 429:
            loc_rate.backoff(url)
        ok += st == 200
    msg = f"iiif {len(good)}/{len(pages)} well-formed, info.json {ok}/{min(n, len(good))} ok"
    if len(good) < 0.9 * len(pages) or ok < min(n, len(good)):
        msg = "IIIF CHECK FAILED: " + msg
    return msg


def step_log(*f):
    with open(W / "steps.tsv", "a") as fh:
        fh.write("\t".join(str(x) for x in (time.strftime("%Y-%m-%dT%H:%M:%S"), *f)) + "\n")


def wait_disk(min_gb, one_shot=False):
    """Wait until min_gb is free; a one-shot run gives up instead (returns False)."""
    while free_gb() < min_gb:
        phase(f"paused: {free_gb():.1f} GB free < {min_gb} GB", STATE["batch"])
        log(STATE["phase"])
        if one_shot:
            return False
        time.sleep(300)
    return True


def loc_probe(batch):
    """One HEAD request (paced, honest User-Agent) for a batch's bulk OCR file: the HTTP status, or None if no answer.
    403/429 here means LoC is refusing this address."""
    import loc_rate
    url = bulk_prelocate.URL.format(batch)
    loc_rate.wait(url)
    r = subprocess.run(["curl", "-sS", "-I", "-A", bulk_prelocate.UA, "--max-time", "60", "-o", "/dev/null",
                        "-w", "%{http_code}", url], capture_output=True, text=True)
    code = (r.stdout or "").strip()[-3:]
    if code in ("403", "429"):
        loc_rate.backoff(url)
    return int(code) if code.isdigit() and code != "000" else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("both", "prelocate", "images"), default=os.environ.get("LOC_PREP_MODE", "both"),
                    help="both (default), prelocate only (matrix jobs) or images only (one job at a time)")
    ap.add_argument("--shard", help="I/N: this is matrix job I of N (0-based); spreads parallel jobs over the plan")
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--min-free-gb", type=float, default=6.0)
    ap.add_argument("--replan-min", type=float, default=30)
    ap.add_argument("--once", action="store_true", help="stop after one batch (testing)")
    ap.add_argument("--one-shot", action="store_true",
                    help="CI mode: do batches until --max-minutes or nothing is left, then exit 0 (never sleeps an "
                         "hour; on a LoC block, low disk or an empty plan it exits)")
    ap.add_argument("--max-minutes", type=float, default=0,
                    help="time budget: no batch is started with less than --reserve-min left (0: no budget)")
    ap.add_argument("--reserve-min", type=float, default=45,
                    help="minutes one batch may need (pre-locate + images); default 45")
    ap.add_argument("--max-batches", type=int, default=0, help="stop after this many batches (0: no limit)")
    ap.add_argument("--batches", nargs="*", help="only these batches (testing)")
    ap.add_argument("--dry-run", action="store_true",
                    help="plan, list HF / main / claims / block.json and print what would be done; claims and releases "
                         "the first batch (status released) to exercise the claim; downloads nothing")
    ap.add_argument("--status", metavar="FILE",
                    help="read-only: plan, read HF / main / claims / block.json, write {\"prelocate\", \"images\", "
                         "\"block_left_s\", ...} (work left that nobody holds) as JSON to FILE and exit; claims nothing "
                         "and does not contact LoC (the keepalive job of .github/workflows/loc_prep.yml uses it)")
    a = ap.parse_args()
    do_pre = a.mode in ("both", "prelocate")
    do_img = a.mode == "images" or (a.mode == "both" and not a.no_images
                                    and os.environ.get("LOC_PREP_IMAGES", "1") != "0")
    shard = None
    if a.shard:
        i, n = (int(x) for x in a.shard.split("/"))
        if not 0 <= i < n:
            ap.error("--shard I/N needs 0 <= I < N")
        shard = (i, n)
    one_shot = a.one_shot or a.dry_run
    t_start = time.time()

    def left_min():
        return a.max_minutes - (time.time() - t_start) / 60 if a.max_minutes else float("inf")

    W.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=beat, daemon=True).start()
    fails_f = W / "failed.json"
    fails = json.loads(fails_f.read_text()) if fails_f.exists() else {}
    log(f"start: owner {OWNER}; mode {a.mode}" + (f", shard {shard[0]}/{shard[1]}" if shard else "")
        + f"; claims branch {CLAIMS_BRANCH}; " + (f"budget {a.max_minutes:.0f} min; " if a.max_minutes else "")
        + ("one-shot" if one_shot else "chain") + (" (dry run)" if a.dry_run else ""))

    def back_off(left, why):
        """LoC is refusing someone: one-shot exits (returns True), the chain sleeps it out (returns False)."""
        log(f"LOC BLOCKED ({why}): backing off {left / 60:.0f} min. "
            + ("Exiting 0; a later run tries again." if one_shot else "Waiting."))
        if one_shot:
            return True
        phase(f"backing off: LoC blocked ({why})")
        time.sleep(left + random.uniform(0, 120))
        return False

    n_done, probed = 0, False
    tried = set()          # image shards this run already ran bulk_images for: not again (e.g. it found nothing to do)
    while True:
        phase("planning")
        order, rows, groups = plan()
        if a.batches:
            n_of = {b: (n, m) for b, n, m in order}
            order = [(b, *n_of.get(b, (0, len(rows.get(b, {}))))) for b in a.batches if b in rows]
        on_hf = hf_files()
        main_has = {Path(p).name.removesuffix(".jsonl.gz")
                    for p in git("ls-tree", "--name-only", "origin/main", "data/markets/bulk_regions/").split()}
        pre = {Path(f).name.removesuffix(".jsonl.gz") for f in on_hf if f.startswith("market_local/bulk_regions/")}
        img = {Path(f).name.removesuffix(".tar") for f in on_hf
               if f.startswith("market_local/page_images/") and f.endswith(".tar") and "_partial" not in f}
        claims, block = claims_read()

        def needs_pre(b):
            return do_pre and b not in pre and b not in main_has and fails.get(b, 0) < 3 and not held(claims, "prelocate", b)

        def needs_img(b, g="0"):   # bulk_images reads bulk_regions from HF (rank 0 would pre-locate itself otherwise)
            s = shard_name(b, g)
            return (do_img and s not in img and s not in tried and (b in pre or (a.mode == "both" and g == "0"))
                    and not held(claims, "images", s))
        n_of = {b: (n, m) for b, n, m in order}
        img_items = [(b, g, len(ids) if g != "0" else n_of[b][0], n_of[b][1])          # claim order (image_groups)
                     for (b, g), (_, ids) in sorted(groups.items(), key=lambda kv: kv[1][0]) if b in n_of]
        if a.mode == "images":         # every image step, in claim order
            todo = [t for t in img_items if needs_img(t[0], t[1])]
        else:                          # whole batches (pre-locate, then rank-0 images); then (both) the fill shards
            todo = shard_order([(b, None, n, m) for b, n, m in order if needs_pre(b) or needs_img(b)], shard)
            todo += [t for t in img_items if t[1] != "0" and needs_img(t[0], t[1])]
        n_pre = sum(1 for b, _, _ in order if b not in pre and b not in main_has)
        n_img = sum(1 for b, _, _ in order if b in pre and b not in img)
        n_fill = sum(1 for b, g, _, _ in img_items if g != "0" and b in pre and shard_name(b, g) not in img)
        nxt = ", ".join(f"{shard_name(b, g)} ({n})" for b, g, n, _ in todo[:8])
        n_held = sum(1 for b, _, _ in order if any(held(claims, k, b) for k in KINDS))
        log(f"plan: {len(order)} batches with open tasks; {n_pre} not pre-located "
            f"({sum(t[1] for t in order if t[0] not in pre and t[0] not in main_has):,} open tasks), {n_img} pre-located "
            f"without images, {n_fill} weekly-fill image shards to stage; mode {a.mode} (images {'on' if do_img else 'off'}); "
            f"{sum(len(v) for v in claims.values())} claims on {CLAIMS_BRANCH}, {n_held} of these batches held elsewhere "
            f"or given up; {len(todo)} to do here; next: {nxt}")
        if a.status:            # work left, whatever --mode says, that no live claim holds and was not given up
            st = {"batches_open": len(order), "not_prelocated": n_pre, "prelocated_without_images": n_img,
                  "prelocate": sum(1 for b, _, _ in order if b not in pre and b not in main_has
                                   and not held(claims, "prelocate", b)),
                  "images": sum(1 for b, g, _, _ in img_items if b in pre and shard_name(b, g) not in img
                                and not held(claims, "images", shard_name(b, g))),
                  "fill_images": n_fill,
                  "held": n_held, "block_left_s": round(block_left(block)), "block": block}
            Path(a.status).write_text(json.dumps(st) + "\n")
            log(f"status: {json.dumps(st)}")
            return 0
        if block_left(block):
            log(f"block.json: {block}")
            if back_off(block_left(block), f"marker by {block.get('by')}: {block.get('reason')}"):
                return 0
            continue
        if not todo:
            if one_shot:
                log("nothing to do; exiting")
                return 0
            phase("idle: nothing left")
            time.sleep(3600)
            continue
        if one_shot and not probed:
            code = loc_probe(todo[0][0])
            probed = True
            log(f"LoC probe ({bulk_prelocate.URL.format(todo[0][0])}): HTTP {code}")
            if code in (403, 429):
                if not a.dry_run:
                    block_set(f"HTTP {code} on the start-up probe ({OWNER})")
                log(f"LOC BLOCKED: HTTP {code} on the first request; not asking again this run. Exiting 0 (nothing "
                    "was claimed).")
                return 0
            if code is None:
                log("LoC UNREACHABLE on the first request; exiting 0 (nothing was claimed).")
                return 0
        if a.dry_run:
            for b, g, n_open, n_all in todo[:20]:
                if g not in (None, "0"):
                    log(f"dry run: would stage weekly-fill shard {shard_name(b, g)}: {n_open} open fill issues "
                        f"(batch: {n_all} issues); claims {claims['images'].get(shard_name(b, g))}")
                    continue
                log(f"dry run: would do {b}: {n_open} open of {n_all} issues; pre-locate "
                    f"{'yes' if needs_pre(b) else 'skip (on HF)' if b in pre else 'skip (on main)' if b in main_has else 'skip'}; "
                    f"images {'yes' if needs_img(b) else 'skip'}; "
                    f"claims {[claims[k].get(b) for k in (*KINDS, 'legacy') if claims[k].get(b)]}")
            b = shard_name(todo[0][0], todo[0][1])
            kind = "prelocate" if todo[0][1] is None and needs_pre(b) else "images"
            ok = claim(kind, b)
            log(f"dry run: claim {kind} {b}: {'won' if ok else 'not won'}; second claim by the same owner: "
                f"{'won (renewed)' if ok and claim(kind, b) else 'n/a'}")
            if ok:
                release(kind, b, "released", "dry run")
                log(f"dry run: released {kind} {b}; now {claims_read()[0][kind].get(b)}")
            return 0

        def run_prelocate(b, n_open, n_all):
            t0 = time.time()
            try:
                found = bulk_prelocate.process(b, rows[b], max_time=min(7200, max(600, (left_min() - 5) * 60)))
            except bulk_prelocate.LocBlocked:
                raise
            except Exception as e:
                log(f"{b}: prelocate error {type(e).__name__}: {e}")
                found = None
            finally:
                for f in (bulk_prelocate.WORK / f"{b}.tar.bz2", bulk_prelocate.WORK / f"{b}.jsonl.gz"):
                    if f.exists():
                        f.unlink()
            if found is None:
                fails[b] = fails.get(b, 0) + 1
                fails_f.write_text(json.dumps(fails, indent=1))
                log(f"{b}: prelocate failed ({fails[b]} of 3)")
                return "failed", "prelocate failed"
            pre.add(b)
            try:
                chk = verify(b)
            except Exception as e:
                chk = f"IIIF CHECK FAILED: {type(e).__name__}: {e}"
            log(f"{b}: {chk}")
            phase("push", b)
            note = "" if push_main(b) else "on HF but not committed to main"
            dt = time.time() - t0
            step_log("prelocate", b, n_all, n_open, round(dt), chk)
            log(f"{b}: pre-located {n_all} issues ({n_open} open tasks) in {dt:.0f} s")
            return "done", note

        def run_images(s, b, g, n_open, n_all):
            """Stage shard s (batch b, group g: "0" rank 0, "4"/"5" the weekly fill issues still open)."""
            t0 = time.time()
            cmd = [sys.executable, "-I", str(ROOT / "scripts/markets/bulk_images.py"), "--batches", b,
                   "--ranks", g, "--workers", "4", "--index", str(INDEX)]
            if g != "0":
                ids = W / f"issues_{s}.txt"
                ids.write_text("\n".join(groups[(b, g)][1]) + "\n")
                cmd += ["--issues", str(ids)]
            if a.max_minutes:
                cmd += ["--hours", f"{max(0.2, (left_min() - 3) / 60):.2f}", "--reserve-min", "10"]
            r = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, LOC_BLOCK_EXIT="1") if one_shot else None)
            if g != "0":
                (W / f"issues_{s}.txt").unlink(missing_ok=True)
            if r.returncode == 0:
                shutil.rmtree(bulk_prelocate.WORK / "images" / s, ignore_errors=True)
            img.add(s)
            tried.add(s)
            step_log("images", s, n_all, n_open, round(time.time() - t0), r.returncode)
            log(f"{s}: images step ended (exit {r.returncode}) in {time.time() - t0:.0f} s")
            if r.returncode == 75:
                raise bulk_prelocate.LocBlocked("bulk_images: repeated 429/CAPTCHA from LoC")
            return ("done", "") if r.returncode == 0 else ("failed", f"images exit {r.returncode}")

        def step(kind, b, fn, *args):
            """Claim, re-check, run, release. Returns the status, or None when the step was not ours to do."""
            if not claim(kind, b):
                return None
            status, note = "released", "not needed after all"
            try:
                if kind == "prelocate":       # re-check: another machine may have finished it since the plan
                    fetch("main")
                    if git("ls-tree", "--name-only", "origin/main", f"data/markets/bulk_regions/{b}.jsonl.gz").strip():
                        main_has.add(b)
                    if bulk_prelocate.on_hf(f"market_local/bulk_regions/{b}.jsonl.gz"):
                        pre.add(b)
                    if b in pre or b in main_has:
                        return None
                elif bulk_prelocate.on_hf(f"market_local/page_images/{b}.tar"):
                    img.add(b)
                    return None
                phase(kind, b)
                status, note = "released", "interrupted"
                status, note = fn(b, *args)
                return status
            except bulk_prelocate.LocBlocked as e:
                status, note = "released", f"LoC blocked: {e}"
                raise
            finally:
                if one_shot:     # a CI runner keeps nothing between runs: drop every local file of the batch
                    shutil.rmtree(bulk_prelocate.WORK / "images" / b, ignore_errors=True)
                release(kind, b, status, note)

        t_plan = time.time()
        for b, g, n_open, n_all in todo:
            if time.time() - t_plan > a.replan_min * 60:
                break
            if left_min() < a.reserve_min:
                log(f"budget: {left_min():.0f} min left < {a.reserve_min:.0f} min reserve; {n_done} batches done; "
                    "exiting")
                return 0
            if a.max_batches and n_done >= a.max_batches:
                log(f"--max-batches {a.max_batches} reached; exiting")
                return 0
            if b in iiif_busy():
                log(f"{b}: fix_bulk_iiif.py is working on it; deferred")
                continue
            if not wait_disk(a.min_free_gb, one_shot):
                log("not enough disk for a batch; exiting")
                return 0
            left = blocked()
            if left:
                if back_off(left, "block.json on the claims branch"):
                    return 0
                break
            did = None
            try:
                if g is None and needs_pre(b):
                    did = step("prelocate", b, run_prelocate, n_open, n_all)
                    if did == "failed":
                        time.sleep(120)
                        continue
                g = g or "0"
                if needs_img(b, g) and b in pre:     # pre-located on HF (now, or by the step above)
                    if did and blocked():
                        break
                    did = step("images", shard_name(b, g), run_images, b, g, n_open, n_all) or did
            except bulk_prelocate.LocBlocked as e:
                block_set(f"{e} ({OWNER}, {b})")
                if back_off(BLOCK_MIN * 60, str(e)):
                    return 0
                break
            if not did:
                continue
            n_done += 1
            STATE["steps"] += 1
            if (W / "restart").exists():
                (W / "restart").unlink()
                log("restart requested (work/loc_prep/restart); exiting so the supervisor reloads the code")
                return 0
            if a.once or (a.max_batches and n_done >= a.max_batches):
                log(f"{n_done} batches done; exiting")
                return 0


if __name__ == "__main__":
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass
    sys.exit(main())
