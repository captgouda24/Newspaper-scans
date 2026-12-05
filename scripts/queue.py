#!/usr/bin/env python3
"""Shared work queue for collaborators on Newspaper-scans.

State lives on the orphan branch `queue-state` (small, separate from main):
  tasks/tasks.csv          task_id,type,status,priority,est_minutes,params   (status: ready | held | pilot)
                           pilot tasks are claimed only with --pilot (the owner's own validation runs)
  claims/<task_id>.json    who claimed it, when, from which session
  done/<task_id>.json      completion record (who, when, item counts, main commit used)
  results/<type>/<task_id>/  task outputs (small JSON/CSV only; never images)
  collaborators/<who>.json setup-check heartbeats
  STATUS.md                generated summary

Claims are made safe by git itself: each claim adds a new file at a fixed path and is pushed.
If two people claim the same task at once, the second push conflicts on that path and the script
moves on to a different task. A claim with no done record after STALE_HOURS can be taken again.

Usage (from the repo root on main):
  python3 scripts/queue.py check  --who "Jane Doe"
  python3 scripts/queue.py claim  --who "Jane Doe" [--type ads_transcribe]
  python3 scripts/queue.py done   --who "Jane Doe" --id T000123 --results path/to/outdir [--items N] [--notes "..."]
  python3 scripts/queue.py release --who "Jane Doe" --id T000123 [--notes "why"]
  python3 scripts/queue.py status
  python3 scripts/queue.py calibrate       --who "Jane Doe" --type ads_transcribe
  python3 scripts/queue.py calibrate-score --who "Jane Doe" --type ads_transcribe --results path/to/outdir

Calibration: a task type with a gold set in work/gold/<type>/ (params.json, answers/, score_cmd.txt) requires each
collaborator to transcribe that set and pass its scorer before claiming open tasks of that type. Results are recorded in
calibration/<who>__<type>.json on the queue branch.
"""
import argparse, csv, datetime as dt, json, os, random, re, shutil, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

REPO_URL = os.environ.get("QUEUE_REPO_URL", "https://github.com/captgouda24/Newspaper-scans.git")
BRANCH = "queue-state"
STALE_HOURS = 48
ROOT = Path(__file__).resolve().parent.parent
WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
TRAILER = ("\n\nCo-Authored-By: Claude <noreply@anthropic.com>")


def sh(*args, cwd=WT, check=True, quiet=False):
    r = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
    if check and r.returncode != 0:
        if not quiet:
            sys.stderr.write(f"$ {' '.join(args)}\n{r.stdout}{r.stderr}")
        raise RuntimeError(f"command failed: {' '.join(args)}")
    return r


def now():
    return dt.datetime.now(dt.timezone.utc)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "anon"


def session_id():
    for k in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "SESSION_ID"):
        if os.environ.get(k):
            return os.environ[k]
    return "unknown"


def main_commit():
    r = sh("git", "rev-parse", "HEAD", cwd=ROOT, check=False)
    return r.stdout.strip()


def ensure_worktree():
    if not (WT / ".git").exists():
        if WT.exists():
            shutil.rmtree(WT)
        sh("git", "clone", "--quiet", "--depth", "50", "--branch", BRANCH, "--single-branch", REPO_URL, str(WT), cwd=Path.home())
    sh("git", "config", "user.name", os.environ.get("GIT_AUTHOR_NAME", "newspaper-queue"))
    sh("git", "config", "user.email", os.environ.get("GIT_AUTHOR_EMAIL", "queue@users.noreply.github.com"))
    sync()


def sync():
    sh("git", "fetch", "--quiet", "--depth", "50", "origin", BRANCH)
    sh("git", "reset", "--quiet", "--hard", f"origin/{BRANCH}")
    sh("git", "clean", "-fdq")


def push_change(paths, message, retries=6):
    """Commit `paths` and push; on rejection rebase and retry. Returns False if our change conflicts."""
    sh("git", "add", "-A", *paths)
    sh("git", "commit", "--quiet", "-m", message + TRAILER)
    for _ in range(retries):
        if sh("git", "push", "--quiet", "origin", f"HEAD:{BRANCH}", check=False).returncode == 0:
            return True
        sh("git", "fetch", "--quiet", "--depth", "50", "origin", BRANCH)
        if sh("git", "rebase", "--quiet", f"origin/{BRANCH}", check=False).returncode != 0:
            sh("git", "rebase", "--abort", check=False)
            sync()
            return False
    sync()
    return False


def load_tasks():
    f = WT / "tasks" / "tasks.csv"
    if not f.exists():
        return []
    with open(f, newline="") as fh:
        return list(csv.DictReader(fh))


def read_json(p):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def task_state(t):
    tid = t["task_id"]
    if (WT / "done" / f"{tid}.json").exists():
        return "done"
    c = read_json(WT / "claims" / f"{tid}.json")
    if c:
        age = (now() - dt.datetime.fromisoformat(c["claimed_at"])).total_seconds() / 3600
        return "claimed" if age < STALE_HOURS else "stale"
    return t["status"]  # ready | held


def write_status():
    tasks = load_tasks()
    by_type = {}
    for t in tasks:
        s = task_state(t)
        d = by_type.setdefault(t["type"], {"ready": 0, "held": 0, "pilot": 0, "claimed": 0, "stale": 0, "done": 0})
        d[s] = d.get(s, 0) + 1
    who = {}
    for p in (WT / "done").glob("*.json"):
        d = read_json(p) or {}
        who.setdefault(d.get("who", "?"), [0, 0])[0] += 1
        who[d.get("who", "?")][1] += int(d.get("items") or 0)
    lines = [f"# Queue status (generated {now():%Y-%m-%d %H:%M} UTC)", "",
             "| Task type | Ready | Held | Pilot (owner only) | In progress | Stale claims | Done |", "|---|---:|---:|---:|---:|---:|---:|"]
    for k, d in sorted(by_type.items()):
        lines.append(f"| {k} | {d['ready']} | {d['held']} | {d['pilot']} | {d['claimed']} | {d['stale']} | {d['done']} |")
    lines += ["", "| Collaborator | Tasks done | Items |", "|---|---:|---:|"]
    for k, (n, i) in sorted(who.items()):
        lines.append(f"| {k} | {n} | {i} |")
    (WT / "STATUS.md").write_text("\n".join(lines) + "\n")
    return "\n".join(lines)


def cmd_check(a):
    ensure_worktree()
    ok = True
    # Probe real resources. Any HTTP response from the server means the host is reachable (tile.loc.gov's bare
    # root answers 403 although images work); only connection-level errors, including a proxy refusing the tunnel, fail.
    probes = ["https://www.loc.gov/",
              "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:jan1910v167p1:0300/info.json",
              "https://huggingface.co/"]
    for url in probes:
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "newspaper-scans-queue"}), timeout=60)
            print(f"ok      network {url}")
        except urllib.error.HTTPError as e:
            print(f"ok      network {url} (server answered HTTP {e.code}; host reachable)")
        except Exception as e:
            ok = False
            print(f"FAILED  network {url}: {e}")
    rec = {"who": a.who, "checked_at": now().isoformat(), "session": session_id(), "main_commit": main_commit()}
    d = WT / "collaborators"
    d.mkdir(exist_ok=True)
    (d / f"{slug(a.who)}.json").write_text(json.dumps(rec, indent=1))
    if push_change(["collaborators"], f"queue: setup check by {a.who}"):
        print("ok      can push to the queue branch")
    else:
        ok = False
        print("FAILED  could not push to the queue branch (do you have write access to captgouda24/Newspaper-scans?)")
    print(write_status())
    print("\nSETUP OK" if ok else "\nSETUP INCOMPLETE: fix the FAILED lines above before claiming work.")
    sys.exit(0 if ok else 1)


def cmd_claim(a):
    ensure_worktree()
    for attempt in range(8):
        tasks = [t for t in load_tasks() if (not a.type or t["type"] == a.type)]
        want = ("pilot",) if a.pilot else ("ready",)
        open_ = [t for t in tasks if t["status"] in want and task_state(t) in (t["status"], "stale")]
        if not a.pilot:
            blocked = sorted({t["type"] for t in open_ if not calibrated(a.who, t["type"])})
            open_ = [t for t in open_ if t["type"] not in blocked]
            if blocked and not open_:
                print("CALIBRATION NEEDED before claiming: " + ", ".join(blocked) +
                      '. Run: python3 scripts/queue.py calibrate --who "<name>" --type <type>')
                sys.exit(5)
        if not open_:
            held = sum(1 for t in tasks if t["status"] == "held")
            print("NO WORK OPEN" + (f" ({held} tasks are held until the pilot is validated)" if held else ""))
            sys.exit(3)
        open_.sort(key=lambda t: (int(t.get("priority") or 9), t["task_id"]))
        t = random.choice(open_[:20])  # spread simultaneous claimers over different tasks
        tid = t["task_id"]
        (WT / "claims").mkdir(exist_ok=True)
        stale = (WT / "claims" / f"{tid}.json").exists()
        if stale:
            (WT / "claims" / f"{tid}.json").unlink()
            sh("git", "commit", "--quiet", "-am", f"queue: drop stale claim {tid}" + TRAILER)
        rec = {"task_id": tid, "type": t["type"], "who": a.who, "claimed_at": now().isoformat(),
               "session": session_id(), "main_commit": main_commit()}
        (WT / "claims" / f"{tid}.json").write_text(json.dumps(rec, indent=1))
        if push_change(["claims"], f"queue: {a.who} claims {tid}"):
            instr = ROOT / "work" / "types" / f"{t['type']}.md"
            params = json.loads(t.get("params") or "{}")
            if "file" in params:  # large params live on the queue branch; copy them to a local working folder
                local = Path(os.environ.get("QUEUE_TASKS_DIR", str(Path.home() / "queue-tasks"))) / tid
                local.mkdir(parents=True, exist_ok=True)
                shutil.copy(WT / params["file"], local / "params.json")
                params = {"params_file": str(local / "params.json"), "workdir": str(local)}
            print(json.dumps({"claimed": tid, "type": t["type"], "params": params,
                              "est_minutes": t.get("est_minutes"), "instructions": str(instr),
                              "results_dir": f"results/{t['type']}/{tid}"}, indent=1))
            return
        print(f"(task {tid} was taken by someone else at the same moment; trying another)", file=sys.stderr)
    print("Could not claim after several attempts; wait a minute and retry.")
    sys.exit(4)


def own_claim(tid, who):
    c = read_json(WT / "claims" / f"{tid}.json")
    if not c:
        sys.exit(f"No claim found for {tid}.")
    if slug(c["who"]) != slug(who):
        sys.exit(f"{tid} is claimed by {c['who']}, not {who}.")
    return c


def cmd_done(a):
    ensure_worktree()
    c = own_claim(a.id, a.who)
    src = Path(a.results).resolve()
    if not src.is_dir():
        sys.exit(f"results directory not found: {src}")
    big = [p for p in src.rglob("*") if p.is_file() and p.stat().st_size > 20 * 1024 * 1024]
    if big:
        sys.exit(f"Refusing files over 20 MB in results (keep images out): {big[:3]}")
    dst = WT / "results" / c["type"] / a.id
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    rec = {"task_id": a.id, "type": c["type"], "who": a.who, "claimed_at": c["claimed_at"], "done_at": now().isoformat(),
           "session": session_id(), "main_commit": main_commit(), "items": a.items, "notes": a.notes}
    (WT / "done").mkdir(exist_ok=True)
    (WT / "done" / f"{a.id}.json").write_text(json.dumps(rec, indent=1))
    write_status()
    if not push_change(["results", "done", "STATUS.md"], f"queue: {a.who} finished {a.id}"):
        # conflicts can only come from STATUS.md; regenerate and retry once
        ensure_worktree()
        shutil.copytree(src, dst, dirs_exist_ok=True)
        (WT / "done" / f"{a.id}.json").write_text(json.dumps(rec, indent=1))
        write_status()
        if not push_change(["results", "done", "STATUS.md"], f"queue: {a.who} finished {a.id}"):
            sys.exit("Push failed twice; results are still in your local directory. Retry `done` in a minute.")
    print(f"DONE {a.id}: results pushed to branch {BRANCH} at results/{c['type']}/{a.id}")


def cmd_release(a):
    ensure_worktree()
    own_claim(a.id, a.who)
    (WT / "claims" / f"{a.id}.json").unlink()
    (WT / "released").mkdir(exist_ok=True)
    with open(WT / "released" / "log.csv", "a", newline="") as fh:
        csv.writer(fh).writerow([now().isoformat(), a.id, a.who, a.notes or ""])
    if push_change(["claims", "released"], f"queue: {a.who} releases {a.id}"):
        print(f"RELEASED {a.id}; it is open for others again.")
    else:
        sys.exit("Release push failed; retry in a minute.")


def gold_dir(tp):
    d = ROOT / "work" / "gold" / tp
    return d if (d / "params.json").exists() and (d / "score_cmd.txt").exists() else None


def calibrated(who, tp):
    if not gold_dir(tp):
        return True  # no gold set yet for this type: nothing to pass
    r = read_json(WT / "calibration" / f"{slug(who)}__{tp}.json")
    return bool(r and r.get("pass"))


def cmd_calibrate(a):
    ensure_worktree()
    g = gold_dir(a.type)
    if not g:
        print(f"NO CALIBRATION SET for {a.type} yet; you may claim tasks of this type directly.")
        return
    local = Path(os.environ.get("QUEUE_TASKS_DIR", str(Path.home() / "queue-tasks"))) / f"CAL_{a.type}"
    if local.exists():
        shutil.rmtree(local)
    local.mkdir(parents=True)
    shutil.copy(g / "params.json", local / "params.json")
    print(json.dumps({"calibration_for": a.type, "params": {"params_file": str(local / "params.json"), "workdir": str(local)},
                      "instructions": str(ROOT / "work" / "types" / f"{a.type}.md"),
                      "then": f'python3 scripts/queue.py calibrate-score --who "{a.who}" --type {a.type} --results <your output folder>'}, indent=1))


def cmd_calibrate_score(a):
    ensure_worktree()
    g = gold_dir(a.type)
    if not g:
        sys.exit(f"No calibration set for {a.type}.")
    cmd = (g / "score_cmd.txt").read_text().strip().format(gold=str(g), results=str(Path(a.results).resolve()))
    r = subprocess.run(cmd, shell=True, cwd=ROOT, text=True, capture_output=True)
    print(r.stdout)
    if r.returncode not in (0, 1):
        sys.exit(f"Scorer failed:\n{r.stderr}")
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        sys.exit("Scorer did not end with a JSON line.")
    rec = {"who": a.who, "type": a.type, "scored_at": now().isoformat(), "session": session_id(),
           "main_commit": main_commit(), "pass": bool(res.get("pass")), "summary": res}
    (WT / "calibration").mkdir(exist_ok=True)
    (WT / "calibration" / f"{slug(a.who)}__{a.type}.json").write_text(json.dumps(rec, indent=1))
    if not push_change(["calibration"], f"queue: calibration {a.type} for {a.who}: {'pass' if rec['pass'] else 'fail'}"):
        sys.exit("Could not record the calibration result; retry in a minute.")
    print("CALIBRATION PASSED: you can now claim tasks of this type." if rec["pass"] else
          "CALIBRATION NOT PASSED: do not claim tasks of this type. Tell the person running this session, and include the summary above.")


def cmd_status(a):
    ensure_worktree()
    print(write_status())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "claim", "done", "release", "status", "calibrate", "calibrate-score"):
        q = sp.add_parser(name)
        if name != "status":
            q.add_argument("--who", required=True)
        if name in ("calibrate", "calibrate-score"):
            q.add_argument("--type", required=True)
        if name == "calibrate-score":
            q.add_argument("--results", required=True)
        if name == "claim":
            q.add_argument("--type")
            q.add_argument("--pilot", action="store_true", help="claim owner-run pilot tasks instead of open ones")
        if name in ("done", "release"):
            q.add_argument("--id", required=True)
            q.add_argument("--notes", default="")
        if name == "done":
            q.add_argument("--results", required=True)
            q.add_argument("--items", type=int, default=0)
    a = p.parse_args()
    {"check": cmd_check, "claim": cmd_claim, "done": cmd_done, "release": cmd_release, "status": cmd_status,
     "calibrate": cmd_calibrate, "calibrate-score": cmd_calibrate_score}[a.cmd](a)
