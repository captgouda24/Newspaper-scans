"""Download-and-prepare from the Library of Congress for the market_local reading run, batch after batch, unattended.
Runs no readers. Started and kept alive by scripts/markets/loc_prep_start.sh (supervisor, pidfile, heartbeat).

  python3 -I scripts/markets/loc_prep.py [--no-images] [--min-free-gb 6] [--once]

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
Below --min-free-gb free disk it waits. Heartbeat: work/loc_prep/heartbeat (JSON, every 60 s). Log:
work/loc_prep/chain.log; one line per finished step in work/loc_prep/steps.tsv (for rates).
"""
import argparse, csv, gzip, json, os, shutil, subprocess, sys, threading, time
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
TRAILER = ("\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_014M8YDhc7RDrcxZBpqb34wr")
STATE = {"phase": "starting", "batch": None, "since": time.time(), "steps": 0}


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


def git(*a, cwd=ROOT, check=True):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=check).stdout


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


def plan():
    """[(batch, open tasks, all issues)], most open tasks first, and {batch: {issue: row}}. Open = what the queue would
    hand out now: not claimed or done and not held back by the paper-decade screen (scripts/queue.py _gated, run on a
    fresh queue-state checkout), so batches are pre-located in the order readers can actually use them."""
    for k in range(5):
        try:
            git("fetch", "-q", "origin", "main", "queue-state")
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
    src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
    eras = q.era_status(src)
    taken = {p.stem for d in ("claims", "done") for p in (QWT / d).glob("*.json")}
    n_open, rows = {}, {}
    for r in q._source_rows(src):
        tid = q._source_tid(r, 1, src)
        rows.setdefault(r["batch"], {})[tid] = r
        if tid not in taken and not q._gated(r, eras, tid, src):
            n_open[r["batch"]] = n_open.get(r["batch"], 0) + 1
    order = sorted(n_open, key=lambda b: -n_open[b])
    return [(b, n_open[b], len(rows[b])) for b in order], rows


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
    for k in range(6):
        try:
            git("fetch", "-q", "origin", "main", cwd=PUSH_WT)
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
            time.sleep(20 * (k + 1))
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


def wait_disk(min_gb):
    while free_gb() < min_gb:
        phase(f"paused: {free_gb():.1f} GB free < {min_gb} GB", STATE["batch"])
        log(STATE["phase"])
        time.sleep(300)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--min-free-gb", type=float, default=6.0)
    ap.add_argument("--replan-min", type=float, default=30)
    ap.add_argument("--once", action="store_true", help="stop after one batch (testing)")
    a = ap.parse_args()
    images = not a.no_images and os.environ.get("LOC_PREP_IMAGES", "1") != "0"
    W.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=beat, daemon=True).start()
    fails_f = W / "failed.json"
    fails = json.loads(fails_f.read_text()) if fails_f.exists() else {}
    while True:
        phase("planning")
        order, rows = plan()
        on_hf = hf_files()
        main_has = {Path(p).name.removesuffix(".jsonl.gz")
                    for p in git("ls-tree", "--name-only", "origin/main", "data/markets/bulk_regions/").split()}
        pre = {Path(f).name.removesuffix(".jsonl.gz") for f in on_hf if f.startswith("market_local/bulk_regions/")}
        img = {Path(f).name.removesuffix(".tar") for f in on_hf
               if f.startswith("market_local/page_images/") and f.endswith(".tar") and "_partial" not in f}
        todo = [(b, n, m) for b, n, m in order
                if (b not in pre or (images and b not in img)) and fails.get(b, 0) < 3]
        n_pre = sum(1 for t in todo if t[0] not in pre)
        log(f"plan: {len(order)} batches with open tasks; {n_pre} to pre-locate "
            f"({sum(t[1] for t in todo if t[0] not in pre):,} open tasks); images {'on' if images else 'off'}; "
            f"next: {', '.join(f'{t[0]} ({t[1]})' for t in todo[:8])}")
        if not todo:
            phase("idle: nothing left")
            time.sleep(3600)
            continue
        t_plan = time.time()
        for b, n_open, n_all in todo:
            if time.time() - t_plan > a.replan_min * 60:
                break
            if b in iiif_busy():
                log(f"{b}: fix_bulk_iiif.py is working on it; deferred")
                continue
            wait_disk(a.min_free_gb)
            if b not in pre and b not in main_has:
                phase("prelocate", b)
                t0 = time.time()
                try:
                    found = bulk_prelocate.process(b, rows[b])
                except Exception as e:
                    log(f"{b}: prelocate error {type(e).__name__}: {e}")
                    found = None
                for f in (bulk_prelocate.WORK / f"{b}.tar.bz2", bulk_prelocate.WORK / f"{b}.jsonl.gz"):
                    if f.exists():
                        f.unlink()
                if found is None:
                    fails[b] = fails.get(b, 0) + 1
                    fails_f.write_text(json.dumps(fails, indent=1))
                    log(f"{b}: prelocate failed ({fails[b]} of 3)")
                    time.sleep(120)
                    continue
                pre.add(b)
                try:
                    chk = verify(b)
                except Exception as e:
                    chk = f"IIIF CHECK FAILED: {type(e).__name__}: {e}"
                log(f"{b}: {chk}")
                phase("push", b)
                push_main(b)
                dt = time.time() - t0
                step_log("prelocate", b, n_all, n_open, round(dt), chk)
                log(f"{b}: pre-located {n_all} issues ({n_open} open tasks) in {dt:.0f} s")
            if images and b not in img:
                wait_disk(a.min_free_gb)
                phase("images", b)
                t0 = time.time()
                r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/bulk_images.py"), "--batches", b,
                                    "--ranks", "0", "--workers", "4", "--index", str(INDEX)], cwd=ROOT)
                shutil.rmtree(bulk_prelocate.WORK / "images" / b, ignore_errors=True) if r.returncode == 0 else None
                img.add(b)
                step_log("images", b, n_all, n_open, round(time.time() - t0), r.returncode)
                log(f"{b}: images step ended (exit {r.returncode}) in {time.time() - t0:.0f} s")
            STATE["steps"] += 1
            if (W / "restart").exists():
                (W / "restart").unlink()
                log("restart requested (work/loc_prep/restart); exiting so the supervisor reloads the code")
                return
            if a.once:
                return


if __name__ == "__main__":
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass
    main()
