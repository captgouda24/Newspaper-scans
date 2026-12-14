"""The Advantage Archives fetch shared among volunteers' machines (owner, 2026-12-13: one client needed 16 days for
Iowa alone). A queue task type, adv_fetch, claimed through scripts/queue.py like readings: one task = one host and a
block of title-months of data/portal/adv/sample.tsv.gz, in the fetch order of adv_scrape.py (Nebraska, Iowa, then
the other states by expected yield; within a state the town-decade screen's tiers A, B, W, C).

  python3 scripts/portal/adv_fetch.py work --who "<name>" [--hours 4]     # a volunteer's machine (or the Actions job)
  python3 scripts/portal/adv_fetch.py blocks --out blocks.jsonl.gz [--max-blocks 400]
  python3 scripts/portal/adv_fetch.py publish --who "<name>"              # blocks, then queue.py adv-publish

The rules the server sees (all hosts are one server, 20.9.56.175), wherever a client runs:
  * at most queue.py ADV_FETCH_CAP clients at once across everyone (5, ~1.7 requests/s in all at 3 s each, owner
    2026-12-13; claims beyond it are refused: CLAIM CAP), one
    per host; GitHub Actions' adv job is one of them;
  * each client: one request at a time, BLOCK_PACE (3 s) apart, User-Agent "newspaper-scans research collector
    (https://github.com/captgouda24/Newspaper-scans)" (adv_scrape.py fetch-block);
  * any 429, 503, answer slower than BLOCK_SLOW (10 s), no answer, 403, challenge page or redirect off the platform:
    the client ships what it has, releases its claim and pauses every client (queue.py adv-signal: 15 min, doubling
    per further signal within 6 h, at most 6 h); running clients see the pause at their next heartbeat (every
    HEARTBEAT_S) and stop too.
Shards go to Hugging Face in the Actions job's layout (portal/adv/{pages,ocr,regions,done}/<shard>, shard name
<time>_<n>_<task hash>). A volunteer uploads them to their OWN public HF dataset, <their HF user>/newspaper-scans-shards
(adv_scrape.ship_repo; created on first use), with their own write token (HF_TOKEN or `huggingface-cli login`); no
volunteer ever needs, or gets, write access to a captgouda24 repository. The task's done record on queue-state carries
the shard names ("shards") and repo, path, sha256 and size of every file ("uploads"), plus adv_fetch/pending/<id>.json;
scripts/portal/adv_mirror.py (GitHub Actions, the project's token) checks each sha256, copies the files into
captgouda24/newspaper-ads-data portal/adv/ and moves the record to adv_fetch/mirrored/. The Actions job itself uploads
straight to captgouda24/newspaper-ads-data. `work` checks for a token with write access first and stops before
claiming if there is none (a machine without one still does reading tasks: those never need a token).
ADV_SHIP_DIR=<folder> writes the shards to a local folder instead (tests).
"""
import argparse, collections, csv, gzip, hashlib, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = sys.executable or "python3"
QUEUE = ROOT / "scripts" / "queue.py"
SCRAPE = HERE / "adv_scrape.py"
WORK = ROOT / "work" / "portal" / "adv" / "af"

EST_REQ = {"G": 12, "A": 12, "B": 12, "C": 12, "M": 12, "W": 36}  # requests per unit (2026-12-13: 11.9 per issue; a rest-of-
                                                         # month unit is ~3 more issues)
BLOCK_REQ = 480          # requests per block: ~24 min at 3 s, well inside the 45-minute claim expiry between heartbeats
MAX_BLOCKS = 400         # blocks published at once (~2.5 days of work at cap 5); republished when few are left
REPUBLISH_OPEN = 50      # republish when fewer open blocks than this remain, or the list is older than REPUBLISH_H
REPUBLISH_H = 12
HEARTBEAT_S = 300        # the worker heartbeats its claim, and checks for a pause, this often


def _q():
    """scripts/queue.py as a module (for its paths and readers; every change goes through its commands)."""
    import importlib.util
    name = "adv_fetch_queue"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, QUEUE)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def _scrape():
    sys.path.insert(0, str(HERE))
    import adv_scrape
    return adv_scrape


def block_id(host, units):
    h = hashlib.sha1("\n".join(u if isinstance(u, str) else u["unit"] for u in units).encode()).hexdigest()[:10]
    return f"AF_{host.split('.')[0]}_{h}"


def make_blocks(todo, max_blocks=MAX_BLOCKS, budget=BLOCK_REQ):
    """[(tier, unit)] in fetch order -> blocks: per host, consecutive units up to `budget` estimated requests, ordered
    by their first unit's place in the fetch order (so the queue keeps the state and tier order)."""
    open_, out = {}, []
    for pos, (tier, u) in enumerate(todo):
        b = open_.get(u["host"])
        if b is None:
            b = open_[u["host"]] = {"pos": pos, "host": u["host"], "group": int(u.get("group") or 0),
                                    "state": u.get("state") or "Nebraska", "tiers": collections.Counter(),
                                    "units": [], "req": 0}
        b["units"].append(u["unit"] if tier != "W" else
                          {"unit": u["unit"], "first_issue": u["first_issue"], "usual_pages": u.get("usual_pages", "")})
        b["tiers"][tier] += 1
        b["req"] += EST_REQ.get(tier, 12)
        if b["req"] >= budget:
            out.append(open_.pop(u["host"]))
    out += open_.values()
    out.sort(key=lambda b: b["pos"])
    return [{"task_id": block_id(b["host"], b["units"]), "host": b["host"], "group": b["group"], "state": b["state"],
             "tier": "".join(sorted(b["tiers"])), "est_requests": b["req"], "units": b["units"]}
            for b in out[:max_blocks]]


def build_blocks(out, max_blocks=MAX_BLOCKS, sample_path=None):
    """Plan as adv_scrape.py fetch (HF done lists, town-decade screen) and write the first blocks to `out`."""
    S = _scrape()
    import weekly as WK
    done, n = S.hf_done()
    try:
        done.update(pending_done())
    except Exception as e:      # the queue folder may be missing (blocks run by hand): plan without them
        print(f"(pending volunteer shards not read: {e})", file=sys.stderr)
    with gzip.open(sample_path or S.D / "sample.tsv.gz", "rt") as f:
        units = list(csv.DictReader(f, delimiter="\t"))
    todo, st = S.weekly_plan(units, done, WK.load_results("adv"))
    todo = S.group_order(todo)
    blocks = make_blocks(todo, max_blocks)
    meta = {"meta": {"published_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()), "units_done": len(done),
                     "units_to_go": len(todo), "blocks": len(blocks),
                     "tiers": dict(collections.Counter(t for t, _ in todo))}}
    with gzip.open(out, "wt") as f:
        f.write(json.dumps(meta) + "\n")
        for b in blocks:
            f.write(json.dumps(b) + "\n")
    print(f"blocks: {len(blocks)} written to {out} ({len(todo)} units to go, {len(done)} done, {n} shards on HF)")
    return blocks


def queue(*args, check=False):
    r = subprocess.run([PY, str(QUEUE), *args], capture_output=True, text=True)
    sys.stderr.write(r.stderr[-2000:])
    return r


def last_json(text):
    """The last JSON object printed (queue.py prints a note line before it)."""
    i = text.rfind("\n{")
    i = 0 if i < 0 and text.lstrip().startswith("{") else i + 1 if i >= 0 else -1
    try:
        return json.loads(text[i:]) if i >= 0 else {}
    except ValueError:
        return {}


def published_meta():
    q = _q()
    f = q.WT / q.ADV_DIR / "blocks.jsonl.gz"
    if not f.exists():
        return None
    try:
        return json.loads(gzip.decompress(f.read_bytes()).decode().split("\n", 1)[0]).get("meta")
    except (ValueError, OSError):
        return None


def open_blocks():
    q = _q()
    return sum(1 for b in q.adv_blocks() if not (q.WT / "done" / f"{b['task_id']}.json").exists())


def maybe_publish(who, force=False):
    q = _q()
    meta = published_meta()
    age_h = 1e9
    if meta:
        try:
            age_h = (q.now() - q.dt.datetime.fromisoformat(meta["published_at"])).total_seconds() / 3600
        except (KeyError, ValueError):
            pass
    if not force and meta and age_h < REPUBLISH_H and open_blocks() >= REPUBLISH_OPEN:
        return False
    WORK.mkdir(parents=True, exist_ok=True)
    out = WORK / "blocks.jsonl.gz"
    build_blocks(out)
    r = queue("adv-publish", "--who", who, "--file", str(out))
    print(r.stdout.strip())
    return r.returncode == 0


def hf_target():
    """(repo, "") where this machine's shards will go, or ("", why not): needs a Hugging Face token with write access
    (a "read" token is refused) to the volunteer's own dataset (adv_scrape.ship_repo creates it if missing)."""
    if os.environ.get("ADV_SHIP_DIR"):
        return "local:" + os.environ["ADV_SHIP_DIR"], ""
    try:
        from huggingface_hub import HfApi
        me = HfApi().whoami()
    except ImportError:
        return "", "the Python package huggingface_hub is not installed (pip install huggingface_hub)"
    except Exception as e:
        return "", f"no Hugging Face token ({type(e).__name__})"
    role = ((me.get("auth") or {}).get("accessToken") or {}).get("role", "")
    if role == "read":
        return "", "the Hugging Face token is read-only (make one with the 'write' role)"
    try:
        return _scrape().ship_repo(), ""
    except Exception as e:
        return "", f"cannot create or write the shard dataset ({e})"[:300]


def has_hf_write():
    return bool(hf_target()[0])


def pending_done():
    """{unit: issue or "empty"} of shards on volunteers' own HF datasets not yet mirrored into the project's dataset
    (adv_fetch/pending/): their done lists, read from those public datasets, so a new block list never asks for them
    again while they wait for adv_mirror.py."""
    q = _q()
    d = q.WT / q.ADV_DIR / "pending"
    out = {}
    if not d.exists():
        return out
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        return out
    for f in sorted(d.iterdir()):
        rec = q.read_json(f) or {}
        for u in rec.get("uploads") or []:
            if not str(u.get("path", "")).startswith("portal/adv/done/"):
                continue
            try:
                txt = Path(hf_hub_download(rec["shard_repo"], u["path"], repo_type="dataset", token=False)).read_text()
            except Exception:
                continue
            for line in txt.splitlines():
                unit, _, what = line.partition("\t")
                if unit:
                    out[unit] = what
    return out


def run_block(who, c, log=print):
    """Fetch one claimed block in a child process; heartbeat it and watch for a pause meanwhile. Returns the
    child's exit code after finishing, signalling or releasing the claim on queue-state."""
    q = _q()
    tid = c["claimed"]
    d = WORK / tid
    res = d / "results"
    d.mkdir(parents=True, exist_ok=True)
    (d / "block.json").write_text(json.dumps({"task_id": tid, **c["params"]}))
    child = subprocess.Popen([PY, "-I", str(SCRAPE), "fetch-block", "--block", str(d / "block.json"),
                              "--results", str(res)])
    last_hb = time.time()
    while child.poll() is None:
        time.sleep(5)
        if time.time() - last_hb >= HEARTBEAT_S and child.poll() is None:
            last_hb = time.time()
            r = queue("heartbeat", "--who", who, "--id", tid)
            if "LOST" in r.stdout:
                log(f"{tid}: claim lost (expired and taken?); stopping the fetch")
                child.terminate()
            elif q.adv_pause():
                log(f"{tid}: another client signalled the server; stopping for the pause")
                child.terminate()
    rc = child.wait()
    summ = q.read_json(res / "summary.json") or {}
    if rc == 0:
        r = queue("done", "--who", who, "--id", tid, "--results", str(res), "--items", str(summ.get("issues", 0)),
                  "--notes", "shards: " + ",".join(summ.get("shards", [])))
        log(r.stdout.strip())
    elif rc == 75:
        s = q.read_json(res / "signal.json") or {}
        r = queue("adv-signal", "--who", who, "--id", tid, "--code", str(s.get("code", "error")),
                  "--seconds", str(s.get("seconds", 0)), "--url", str(s.get("url", "")),
                  "--retry-after", str(s.get("retry_after", 0)))
        log(r.stdout.strip())
    else:
        why = {76: "paused by another client's signal"}.get(rc, f"fetch-block exit {rc}")
        r = queue("release", "--who", who, "--id", tid, "--notes", f"adv_fetch: {why}; shipped "
                  + (",".join(summ.get("shards", [])) or "nothing"))
        log(r.stdout.strip())
    return rc


def work(who, hours, max_blocks=0, publish=False):
    log = lambda m: print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)
    repo, why = hf_target()
    if not repo:
        sys.exit(f"adv_fetch needs your own Hugging Face token with write access ({why}): make a free account and a "
                 "'write' token at https://huggingface.co/settings/tokens, then `huggingface-cli login` (or HF_TOKEN). "
                 "Shards go to your own public dataset <your HF user>/newspaper-scans-shards; the project copies them. "
                 "Nothing was claimed; reading tasks do not need a token.")
    log(f"shards go to Hugging Face dataset {repo}")
    q = _q()
    t_end = time.time() + hours * 3600 if hours else float("inf")
    n = 0
    if publish:
        q.ensure_worktree()
        maybe_publish(who)
    while time.time() < t_end - 600 and (not max_blocks or n < max_blocks):
        r = queue("claim", "--who", who, "--type", "adv_fetch", "--no-status")
        out = last_json(r.stdout)
        if r.returncode not in (0,):
            log(f"claim failed (exit {r.returncode}): {r.stdout.strip()[-400:]}")
            return r.returncode
        if out.get("claimed"):
            n += 1
            log(f"claimed {out['claimed']} ({out['params']['host']}, {len(out['params']['units'])} units, slot "
                f"{out.get('slot')} of {out.get('cap')})")
            run_block(who, out, log)
            continue
        if out.get("paused_until"):
            wait = (q.dt.datetime.fromisoformat(out["paused_until"]) - q.now()).total_seconds() + 30
            log(f"paused for everyone until {out['paused_until']}; waiting")
            time.sleep(max(60, min(wait, t_end - time.time())))
            continue
        if "cap" in out:
            log(f"all {out['cap']} adv_fetch slots are taken; waiting 10 minutes")
            time.sleep(600)
            continue
        if maybe_publish(who, force=True) and open_blocks():
            continue
        log("no adv_fetch work open")
        if not open_blocks():
            (ROOT / "work" / "portal" / "adv").mkdir(parents=True, exist_ok=True)
            (ROOT / "work" / "portal" / "adv" / "ALL_DONE").touch()
        return 0
    return 0


def work_parallel(who, hours, n, publish=False, stagger=45):
    """n `work` loops at once (child processes), each holding at most one claim: n slots of the global cap. The block
    list is (re)published once first. Children start `stagger` s apart so their claims do not race each other."""
    repo, why = hf_target()
    if not repo:
        return work(who, hours)         # prints the reason and exits
    if publish:
        _q().ensure_worktree()
        maybe_publish(who)
    t_end = time.time() + hours * 3600 if hours else 0
    kids = []
    for i in range(n):
        if i:
            time.sleep(stagger)
        left = max(0.0, (t_end - time.time()) / 3600) if t_end else 0
        if t_end and left * 3600 < 900:
            break
        kids.append(subprocess.Popen([PY, str(Path(__file__).resolve()), "work", "--who", who, "--hours",
                                      f"{left:.3f}"]))
    rcs = [k.wait() for k in kids]
    print(f"work --parallel {n}: workers exited {rcs}")
    return max(rcs) if rcs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["work", "blocks", "publish"])
    ap.add_argument("--who", default="")
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--max-blocks", type=int, default=0, help="work: stop after this many blocks; blocks: list size")
    ap.add_argument("--publish", action="store_true", help="work: republish the block list first if it is old")
    ap.add_argument("--out", default="")
    ap.add_argument("--parallel", type=int, default=1,
                    help="work: run this many workers (claims) at once from this machine, each its own capped claim "
                         "at the fixed 3 s pace; the GitHub Actions job runs 3 so Nebraska keeps its old pace (~1 "
                         "request/s) with no volunteer, inside the global cap")
    a = ap.parse_args()
    if a.cmd == "blocks":
        build_blocks(a.out or str(WORK / "blocks.jsonl.gz"), a.max_blocks or MAX_BLOCKS)
    elif a.cmd == "publish":
        if not a.who:
            sys.exit("--who is required")
        _q().ensure_worktree()
        sys.exit(0 if maybe_publish(a.who, force=True) else 1)
    else:
        if not a.who:
            sys.exit("--who is required")
        if a.parallel > 1:
            sys.exit(work_parallel(a.who, a.hours, a.parallel, a.publish))
        sys.exit(work(a.who, a.hours, a.max_blocks, a.publish))


if __name__ == "__main__":
    main()
