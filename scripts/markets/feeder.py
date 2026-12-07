#!/usr/bin/env python3
"""Rolling, self-pacing pipeline for market_local: keeps the right number of readers busy, no more, no less.

Two limits are balanced at once:
  * usage: spend the person's budget (points of their 5-hour meter) by the deadline, not faster, not slower;
  * wall clock: never leave readers idle for lack of flagged issues, and never start more readers than a
    session runs at once (MAX_WIDTH, measured) or than the Library of Congress feed can supply (one request
    limits per service, enforced machine-wide by scripts/loc_rate.py: about 15 issues a minute per machine).

How the coordinating Claude session uses it (from the repository root):
  1. Start the feeder in the background (Bash run_in_background):
       python3 scripts/markets/feeder.py run --who "<name>" --budget 10        # spend 10 points of the 5-hour meter
       python3 scripts/markets/feeder.py run --who "<name>" --budget window    # use this 5-hour window (stops at 95%)
     It claims issues in batches (one commit each), pre-locates them from the OCR, finishes the issues with nothing
     to read itself (several per commit), queues the flagged ones, and re-reads the usage meter every few minutes to
     set WIDTH, the number of readers that should be running.
  2. Loop:
       python3 scripts/markets/feeder.py next     # prints the issues to start readers for now (WIDTH minus running)
     Start one scan-worker per printed issue, all in one turn, in the background. Each time a worker finishes:
       python3 scripts/markets/feeder.py finish <task_id> --tokens <its token count>
     then run `next` again and start whatever it prints. `next` prints FINISHED when the budget is spent and every
     reader is done; WAIT <s> when nothing is ready yet.
  3. To stop early: python3 scripts/markets/feeder.py stop   (stops claiming, releases unread issues, keeps running readers).
State lives in ~/market-feed/<name>/ (state.json, log.txt).
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
MAX_WIDTH = 24          # 24 readers ran at once in one session in the 2026-12-06 test (the most tested, not a known limit)
START_WIDTH = 8
READER_MIN = 5.0        # typical minutes a reader takes (updated from measurements)
PACE_EVERY = 240        # seconds between usage-meter readings
STOP_AT_PCT = 95.0      # never push the 5-hour meter past this
WEEK_STOP_PCT = 97.0
CLAIM_CHUNK = 12
PRE_PARALLEL = 3   # issues pre-located at once (loc_rate.py keeps the request rate within loc.gov's limits)


def now():
    return dt.datetime.now(dt.timezone.utc)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "anon"


def sdir(who):
    d = Path(os.environ.get("MARKET_FEED_DIR", str(Path.home() / "market-feed"))) / slug(who)
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(d):
    f = d / "state.json"
    return json.loads(f.read_text()) if f.exists() else None


def save(d, s):
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(s, indent=1))
    tmp.replace(d / "state.json")


def log(d, msg):
    line = f"{now().strftime('%H:%M:%S')} {msg}"
    with open(d / "log.txt", "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def q(*args, timeout=600):
    return subprocess.run([sys.executable, str(ROOT / "scripts/queue.py"), *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout)


def meter():
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts/queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.limits_probe()


# ---------------------------------------------------------------- pacing
def pace(s, lim):
    """Set s['width'], the number of readers that should run, from the usage meters and the feed.

    Every meter the account reports (5-hour, weekly) is a constraint: for each, the points left (the person's budget
    on that meter, else up to the stop line) divided by the minutes to its deadline give the burn rate that would use
    exactly that much. The measured burn rate over the last readings is compared with each; the tightest meter decides.
    The width moves by that ratio (at most x2 or /2 per reading; x2 when the meter has not moved at all, i.e. far
    under budget), and never above what the session runs at once or the LoC feed can keep busy."""
    t = now()
    wins = {k: v for k, v in (lim or {}).items() if isinstance(v, dict) and v.get("used_pct") is not None}
    if not wins:
        s["pace_note"] = "no meter reading (no plan limits?): width kept"
        return
    lm = s.setdefault("last_meter", {})
    sp = s.setdefault("spent_by", {})
    for k, w in wins.items():
        p = lm.get(k)
        if p and p.get("reset") == w.get("resets_at"):
            sp[k] = sp.get(k, 0.0) + max(0.0, w["used_pct"] - p["u"])
        elif p:                                # that window reset since the last reading
            sp[k] = sp.get(k, 0.0) + w["used_pct"]
        else:
            sp.setdefault(k, 0.0)
        lm[k] = {"u": w["used_pct"], "reset": w.get("resets_at")}
    s["spent"] = sp.get("five_hour", sp.get("seven_day", 0.0))
    hist = s.setdefault("burn", [])
    hist.append({"at": t.isoformat(), "spent_by": dict(sp)})
    del hist[:-4]
    el = (t - dt.datetime.fromisoformat(hist[0]["at"])).total_seconds() / 60
    factor, notes, stop = 2.0, [], False
    if "five_hour" not in wins and s["budget"] != "window" and s.get("week_budget") is None:
        s["week_budget"] = 1.0    # the 5-hour budget cannot be measured without a 5-hour reading: be cautious
        notes.append("no 5-hour reading: holding to 1 point of the weekly meter (give --week-budget to change)")
    user_deadline = dt.datetime.fromisoformat(s["deadline"]) if s.get("deadline") else None
    for k, w in wins.items():
        u = w["used_pct"]
        reset = dt.datetime.fromisoformat(w["resets_at"]) if w.get("resets_at") else t + dt.timedelta(hours=5)
        line = STOP_AT_PCT if k == "five_hour" else WEEK_STOP_PCT
        room = line - u
        if k == "five_hour" and s["budget"] != "window":
            room = min(room, float(s["budget"]) - sp[k])
        if k == "seven_day" and s.get("week_budget") is not None:
            room = min(room, float(s["week_budget"]) - sp[k])
        deadline = min(reset, user_deadline) if user_deadline else reset
        if k == "seven_day" and s.get("week_budget") is not None and not user_deadline:
            # a weekly budget is spent over one working window (5 hours from the start), not the rest of the week
            deadline = min(reset, dt.datetime.fromisoformat(s.get("started") or t.isoformat()) + dt.timedelta(hours=5))
        if k == "seven_day" and s.get("week_budget") is None and "five_hour" in wins:
            deadline = reset                  # weekly is only a ceiling when the 5-hour meter carries the budget
        mins = max((deadline - t).total_seconds() / 60, 1.0)
        if room <= 0.5:
            stop = True
            notes.append(f"{k} {u:.0f}%: budget reached")
            continue
        want = room / mins
        got = (sp[k] - hist[0]["spent_by"].get(k, 0.0)) / el if el >= 3 else None
        f = 1.0 if got is None else (2.0 if got <= 0 else min(2.0, max(0.5, want / got)))
        factor = min(factor, f)
        notes.append(f"{k} {u:.0f}% (spent {sp[k]:.1f}, room {room:.1f} in {mins:.0f} min, want {want:.3f}/min, "
                     f"got {('%.3f' % got) if got is not None else 'n/a'}/min)")
    w0 = s["width"]
    if stop:
        s["stopping"], s["width"] = True, 0
        s["pace_note"] = "; ".join(notes) + ": stopping"
        return
    if el < 3:
        factor = 1.0
    feed_cap = max(2, round(s.get("flag_rate", 3.0) * s.get("reader_min", READER_MIN) * 1.3))
    s["width"] = int(min(MAX_WIDTH, feed_cap, max(1, round(w0 * factor))))
    s["pace_note"] = "; ".join(notes) + f"; width {w0} -> {s['width']} (session cap {MAX_WIDTH}, feed cap {feed_cap})"


# ---------------------------------------------------------------- background loop
def cmd_run(a):
    d = sdir(a.who)
    s = load(d) or {}
    s.update({"who": a.who, "budget": a.budget, "week_budget": a.week_budget, "deadline": a.deadline, "notes": a.notes, "started": now().isoformat(),
              "stopping": False, "width": s.get("width", START_WIDTH), "spent": s.get("spent", 0.0),
              "ready": s.get("ready", []), "handed": s.get("handed", {}), "finished": s.get("finished", []),
              "empty_done": s.get("empty_done", 0), "flag_rate": s.get("flag_rate", 3.0),
              "reader_min": s.get("reader_min", READER_MIN), "pid": os.getpid()})
    (d / "STOP").unlink(missing_ok=True)
    lim = meter()
    s["start_meter"] = lim
    pace(s, lim)
    save(d, s)
    log(d, f"feeder started: budget {a.budget}; {s.get('pace_note')}")
    last_pace = time.time()
    pre_times = []
    while True:
        s = load(d)
        if (d / "STOP").exists():
            s["stopping"] = True
        if time.time() - last_pace >= PACE_EVERY and not s["stopping"]:
            pace(s, meter())
            last_pace = time.time()
            log(d, s["pace_note"])
            save(d, s)
        if s["stopping"]:
            if s["ready"]:
                for it in s["ready"]:
                    q("release", "--who", a.who, "--id", it["task_id"], "--notes", "feeder stopped before reading")
                log(d, f"released {len(s['ready'])} unread flagged issues")
                s["ready"] = []
                save(d, s)
            if not s["handed"]:
                log(d, "all readers finished: feeder done")
                s["done"] = True
                save(d, s)
                return
            time.sleep(20)
            continue
        lookahead = max(4, 2 * s["width"])
        if len(s["ready"]) >= lookahead:
            time.sleep(10)
            continue
        r = q("claim", "--who", a.who, "--type", "market_local", "--batch", str(CLAIM_CHUNK))
        try:
            txt = r.stdout
            tasks = json.loads(txt[txt.index("{"):]).get("tasks") or []
        except ValueError:
            tasks = []
        if not tasks:
            log(d, "no market_local work open: stopping")
            s = load(d); s["stopping"] = True; save(d, s)
            continue
        empties = []
        from concurrent.futures import ThreadPoolExecutor, as_completed

        def pre(t):
            P, W = t["params"]["params_file"], t["params"]["workdir"]
            t0 = time.time()
            pr = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), P, W],
                                capture_output=True, text=True)
            return t, pr, time.time() - t0

        # several issues at once: the shared limiter (scripts/loc_rate.py) keeps every loc.gov service under its
        # published limit, and one issue's OCR downloads fill the gaps between another's issue lookups
        t_batch = time.time()
        with ThreadPoolExecutor(max_workers=PRE_PARALLEL) as ex:
            for fut in as_completed([ex.submit(pre, t) for t in tasks]):
                t, pr, took = fut.result()
                tid, P, W = t["claimed"], t["params"]["params_file"], t["params"]["workdir"]
                if pr.returncode != 0:
                    log(d, f"prelocate failed for {tid}; releasing: {pr.stderr.strip()[-300:]}")
                    q("release", "--who", a.who, "--id", tid, "--notes", "prelocate failed")
                    continue
                reg = json.load(open(os.path.join(W, "regions.json")))
                if reg["regions"] or reg.get("pages_without_ocr"):
                    s = load(d)
                    s["ready"].append({"task_id": tid, "params_file": P, "workdir": W, "regions": len(reg["regions"]),
                                       "pages_without_ocr": reg.get("pages_without_ocr") or []})
                    save(d, s)
                else:
                    out = os.path.join(W, "out")
                    shutil.copy(os.path.join(W, "regions.json"), out)
                    v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), P, out],
                                       capture_output=True, text=True)
                    if v.returncode == 0:
                        empties.append({"id": tid, "results": out, "items": 0, "tokens": 0,
                                        "notes": "0 regions: nothing to read (feeder)" + (f"; {a.notes}" if a.notes else "")})
                    else:
                        log(d, f"validate failed for empty {tid}; releasing")
                        q("release", "--who", a.who, "--id", tid, "--notes", "validate failed")
        pre_times.append((time.time() - t_batch) / max(len(tasks), 1)); del pre_times[:-10]
        if empties:
            f = d / "empties.json"
            f.write_text(json.dumps(empties))
            r = q("done-many", "--who", a.who, "--file", str(f))
            if r.returncode != 0:
                log(d, f"done-many failed: {r.stdout[-300:]}{r.stderr[-300:]}")
        s = load(d)
        s["empty_done"] += len(empties) if empties else 0
        flagged = len(tasks) - len(empties)
        per_issue = sum(pre_times) / max(len(pre_times), 1)
        # flagged issues produced per minute by the feed (smoothed)
        fr = (flagged / max(len(tasks), 1)) * (60.0 / max(per_issue, 1.0))
        s["flag_rate"] = round(0.7 * s.get("flag_rate", fr) + 0.3 * fr, 2)
        save(d, s)
        log(d, f"batch of {len(tasks)}: {len(empties)} empty finished, {flagged} flagged; ready {len(s['ready'])}, "
               f"running {len(s['handed'])}, width {s['width']}; {per_issue:.0f} s/issue")


# ---------------------------------------------------------------- coordinator commands
PROMPT = ("Transcribe the local market prices in one newspaper issue. Read {root}/work/types/market_local.md, section "
          "\"Worker rules\", and follow it exactly. Params: {P}. Regions: {W}/regions.json. Work dir: {W}. Write "
          "{W}/out/issue.json (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, `issue` "
          "and `screen`). Reply with one line: local reports, local price rows, distant reports.")


def cmd_next(a):
    d = sdir(a.who)
    s = load(d)
    if not s:
        sys.exit("feeder not started: run `feeder.py run` first")
    running = len(s["handed"])
    if s.get("done") or (s["stopping"] and not s["ready"] and running == 0):
        print(f"FINISHED: {len(s['finished'])} issues read, {s['empty_done']} empty issues finished; {s.get('pace_note', '')}")
        return
    k = max(0, s["width"] - running)
    give, s["ready"] = s["ready"][:k], s["ready"][k:]
    for it in give:
        s["handed"][it["task_id"]] = {**it, "at": now().isoformat()}
    save(d, s)
    print(f"WIDTH {s['width']} | running {running} | starting {len(give)} | ready {len(s['ready'])} | "
          f"read {len(s['finished'])} | empty {s['empty_done']} | {s.get('pace_note', '')}")
    for it in give:
        print(f"\nSTART {it['task_id']}  ({it['regions']} regions)\nPROMPT: " +
              PROMPT.format(root=ROOT, P=it["params_file"], W=it["workdir"]))
    if not give:
        print("WAIT 60" if running < s["width"] else "FULL: wait for a worker to finish, then `finish` and `next`")


def cmd_finish(a):
    d = sdir(a.who)
    s = load(d)
    it = s["handed"].get(a.id)
    if not it:
        sys.exit(f"{a.id} was not handed out by this feeder")
    P, W = it["params_file"], it["workdir"]
    shutil.copy(os.path.join(W, "regions.json"), os.path.join(W, "out"))
    v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), P, os.path.join(W, "out")],
                       capture_output=True, text=True)
    print(v.stdout.strip())
    if v.returncode != 0:
        print(v.stderr.strip())
        sys.exit("FIX NEEDED: send the worker back with the validator's message, then run finish again")
    rows = sum(len(r.get("rows") or []) for r in json.load(open(os.path.join(W, "out", "issue.json"))).get("reports", [])
               if not r.get("distant"))
    took = (now() - dt.datetime.fromisoformat(it["at"])).total_seconds() / 60
    r = q("done", "--who", a.who, "--id", a.id, "--results", os.path.join(W, "out"), "--items", str(rows),
          "--tokens", str(a.tokens), "--notes", f"{it['regions']} regions; reader {took:.0f} min; width {s['width']}; feeder"
          + (f"; {a.notes}" if a.notes else "") + (f"; {s['notes']}" if s.get("notes") else ""))
    if r.returncode != 0:
        sys.exit(f"done failed:\n{r.stdout[-500:]}{r.stderr[-500:]}")
    s = load(d)
    s["handed"].pop(a.id, None)
    s["finished"].append(a.id)
    s["reader_min"] = round(0.7 * s.get("reader_min", READER_MIN) + 0.3 * took, 1)
    save(d, s)
    print(f"DONE {a.id}: {rows} local prices. Now run `feeder.py next`.")


def cmd_stop(a):
    d = sdir(a.who)
    (d / "STOP").write_text(now().isoformat())
    print("STOP requested: the feeder stops claiming, releases unread issues, and exits when running readers are finished.")


def cmd_status(a):
    s = load(sdir(a.who)) or {}
    print(json.dumps({k: s.get(k) for k in ("width", "pace_note", "spent", "budget", "stopping", "empty_done",
                                            "flag_rate", "reader_min")} |
                     {"ready": len(s.get("ready", [])), "running": len(s.get("handed", {})),
                      "read": len(s.get("finished", []))}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("run", "next", "finish", "stop", "status"):
        p = sp.add_parser(n)
        p.add_argument("--who", required=True)
        if n == "run":
            p.add_argument("--budget", required=True, help='points of the 5-hour usage meter to spend, or "window"')
            p.add_argument("--week-budget", type=float, default=None, help="points of the weekly meter to spend at most")
            p.add_argument("--deadline", default=None, help="ISO time to spend the budget by (default: the 5-hour reset)")
            p.add_argument("--notes", default="")
        if n == "finish":
            p.add_argument("id")
            p.add_argument("--tokens", type=int, default=0)
            p.add_argument("--notes", default="")
    a = ap.parse_args()
    {"run": cmd_run, "next": cmd_next, "finish": cmd_finish, "stop": cmd_stop, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    main()
