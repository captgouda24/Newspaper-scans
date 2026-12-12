#!/usr/bin/env python3
"""One pass of the swarm babysitter: look at the run, do what the rules allow, write one log line.
Usage: nd/tools/babysit.py [--cards 3] [--replacements 4] [--credit-floor 1.0] [--rent-above 2.0] [--min-left 150]
                           [--prefix night] [--log ~/.nd-vast/night.log] [--dry-run]
Run it every 30 minutes while rented cards work (cron, a systemd timer, or a scheduled Claude check that runs it and
reads its last line). It handles the common cases, so whoever watches has nothing to do most of the time:

  finished      no main stretch is queued or leased: release every rented card and write FINISHED
  credit low    Vast credit under --credit-floor: release every rented card (a volunteer machine keeps working)
  broken card   release it and, if work for an hour or more remains, credit is above --rent-above and fewer than
                --replacements cards were replaced so far (counted in the log), rent the cheapest offer on another host.
                A card is broken when it is not "running" 12 minutes after it was rented; or running and not reachable
                over ssh in this pass and the pass before; or its worker log is over 25 minutes old; or the log's last
                lines say the worker stopped or a model server stopped
  too few       fewer than --cards working, more than --min-left tasks left, credit above --rent-above, replacement
                limit not reached: rent one
  own worker    the service of the volunteer worker on this machine is not active: start it

Anything else it only reports: a parked stretch, a coordinator that does not answer, a tunnel that is down. A line with
ATTENTION in it means someone has to look. It never edits files of the repository, never touches a Docker container,
and names rented cards only <prefix>-r<N>. Rules as run by hand in the night of 2026-12-10 (see nd/EDITIONS.md).
Needs: the vastai CLI logged in, sqlite3 access to the coordinator's database, nd/tools/vast_workers.sh beside it."""
import json, os, re, sqlite3, subprocess, sys, time
from pathlib import Path

A = sys.argv[1:]
opt = lambda n, d: type(d)(A[A.index(n) + 1]) if n in A else d
CARDS, REPL, FLOOR, RENT, MIN_LEFT = opt("--cards", 3), opt("--replacements", 4), opt("--credit-floor", 1.0), opt("--rent-above", 2.0), opt("--min-left", 150)
PREFIX = opt("--prefix", "night"); LOG = Path(opt("--log", str(Path.home() / ".nd-vast/night.log"))).expanduser(); DRY = "--dry-run" in A
DB = os.environ.get("ND_DB", str(Path.home() / "src/docker/nd/data/nd.sqlite3")); HERE = Path(__file__).resolve().parent
STATE = LOG.with_suffix(".state.json")                  # what the pass before saw: {instance id: {"ssh_failed": bool}}
UNIT = os.environ.get("ND_OWN_WORKER_UNIT", "nd-blazar-worker"); OWN = Path(os.environ.get("ND_OWN_WORKER_HOME", str(Path.home() / ".nd-worker-blazar")))
SSH = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=12", "-o", "LogLevel=ERROR", "-o", "BatchMode=yes"]


def sh(cmd, timeout=900, inp=None):
    try: r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=inp); return r.returncode, r.stdout
    except (subprocess.TimeoutExpired, OSError): return 1, ""


def vast(*args):
    rc, out = sh(["vastai", *args, "--raw"])
    try: return json.loads(out)
    except ValueError: return None


def progress():
    """(tasks done, tasks in all, per-edition text, main stretches queued or leased, tasks in the last hour, parked)"""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); now = time.time()
    eds = con.execute("""SELECT c.edition_date, SUM(c.n_tasks), SUM(COALESCE((SELECT SUM(end_idx - start_idx) FROM stretches
                         WHERE chain_id = c.id AND kind = 'main' AND status = 'done'), 0)) FROM chains c GROUP BY 1""").fetchall()
    open_main = con.execute("SELECT COUNT(*) FROM stretches WHERE kind = 'main' AND status IN ('queued', 'leased')").fetchone()[0]
    rate = con.execute("SELECT COALESCE(SUM(s.end_idx - s.start_idx), 0) FROM submissions sub JOIN stretches s ON s.id = sub.stretch_id WHERE sub.submitted_at > ?", (now - 3600,)).fetchone()[0]
    parked = [f"{k} stretch {i} parked ({(e or '')[:60]})" for i, k, e in con.execute("SELECT id, kind, last_error FROM stretches WHERE status = 'parked'")]
    todo = [f"{e[:4]}: {d}/{n}" for e, n, d in eds if d < n]
    return sum(d for _, _, d in eds), sum(n for _, n, _ in eds), ", ".join(todo) or "all editions done", open_main, rate, parked


def card_state(x, before):
    """('ok' | 'starting' | 'broken', why) for one rented instance; records an ssh failure for the next pass."""
    age = (time.time() - (x.get("start_date") or time.time())) / 60; st = x.get("actual_status") or "none"
    if st != "running": return ("broken", f"{st} after {age:.0f} min") if age > 12 else ("starting", st)
    p = (x.get("ports") or {}).get("22/tcp") or [{}]; ip, port = x.get("public_ipaddr"), p[0].get("HostPort")
    rc, out = sh(SSH + ["-p", str(port), f"root@{ip}", 'f=/root/.nd-worker/logs/run.out; echo "$(( ($(date +%s) - $(stat -c %Y $f 2>/dev/null || echo 0)) / 60 ))"; tail -n 3 $f 2>/dev/null'], 40) if ip and port else (1, "")
    if rc or not out.strip():
        x["_ssh_failed"] = True
        return ("broken", "not reachable over ssh twice in a row") if before.get(str(x["id"]), {}).get("ssh_failed") else ("ok", "ssh failed once")
    lines = out.strip().splitlines(); mins = int(lines[0]) if lines[0].isdigit() else 0; tail = " ".join(lines[1:])
    if mins > 25 and age > 25: return "broken", f"worker log {mins} min old"
    if re.search(r"worker (has )?stopped|server .* (stopped|exited)|giving up|could not start", tail, re.I) and not re.search(r"restart(ed|ing)|is ready", tail, re.I):
        return "broken", "log: " + tail[-80:]
    return "ok", ""


def main():
    LOG.parent.mkdir(parents=True, exist_ok=True); before = json.load(open(STATE)) if STATE.is_file() else {}
    done, total, eds, open_main, rate, parked = progress(); left = total - done
    insts = [x for x in (vast("show", "instances") or []) if (x.get("label") or "") == "nd-worker"]
    user = vast("show", "user") or {}; credit = float(user.get("credit") or 0)
    used = len(re.findall(r"\breplaced\b", LOG.read_text())) if LOG.is_file() else 0
    did, note = [], list(parked); states = {x["id"]: card_state(x, before) for x in insts}
    working = [i for i, (s, _) in states.items() if s in ("ok", "starting")]

    def down(x, why):
        did.append(f"released {x['id']} ({why})")
        if not DRY: sh([str(HERE / "vast_workers.sh"), "down", str(x["id"])], 300)

    def rent(avoid, word):
        rc, out = sh([str(HERE / "vast_workers.sh"), "offers"], 120)
        cands = [l.split() for l in out.splitlines() if "RTX 5060 Ti" in l]
        hosts = {str(x.get("host_id")) for x in insts}                                  # one card per host, and not a host just released
        offers = vast("search", "offers", "gpu_name=RTX_5060_Ti") or []
        host_of = {str(o["id"]): str(o.get("host_id")) for o in offers}
        pick = next((c[0] for c in cands if host_of.get(c[0]) not in hosts | avoid), None)
        if not pick: note.append("ATTENTION no offer to rent"); return
        n = 1 + max([int(m) for m in re.findall(rf"{PREFIX}-r(\d+)", LOG.read_text() if LOG.is_file() else "")] + [0])
        did.append(f"{word} with {PREFIX}-r{n} (offer {pick})")
        if not DRY: sh([str(HERE / "vast_workers.sh"), "up", pick, f"{PREFIX}-r{n}"], 900)

    if open_main == 0 and left <= len(parked) * 5:                                     # finished (parked stretches aside)
        for x in insts: down(x, "run finished")
        did.append("FINISHED")
    elif credit < FLOOR:
        for x in insts: down(x, f"credit ${credit:.2f}")
        note.append("ATTENTION credit below the floor, rented cards released")
    else:
        hours_left = left / rate if rate else 99
        for x in insts:
            s, why = states[x["id"]]
            if s != "broken": continue
            down(x, why); working = [i for i in working if i != x["id"]]
            if hours_left >= 1 and credit > RENT and used < REPL and len(working) < CARDS:
                rent({str(x.get("host_id"))}, "replaced"); used += 1; working.append("new")
        if len(working) < CARDS and left > MIN_LEFT and credit > RENT and used < REPL and insts:
            rent(set(), "added a card:")
        elif len(working) < CARDS and left > MIN_LEFT and used >= REPL: note.append("ATTENTION replacement limit reached, fewer cards than wanted")
    rc, out = sh(["systemctl", "--user", "is-active", UNIT], 20)
    if out.strip() != "active" and (OWN / "nd-worker").is_file():
        did.append("started the own-machine worker")
        if not DRY:
            lg = OWN / "logs/run.out"
            sh(["systemd-run", "--user", f"--unit={UNIT}", "--collect", "-p", f"StandardOutput=append:{lg}", "-p", f"StandardError=append:{lg}",
                "-p", "Restart=on-failure", f"--setenv=ND_HOME={OWN}", str(OWN / "nd-worker"), "run"], 60)
    rc, out = sh(["curl", "-s", "-o", "/dev/null", "-m", "10", "-w", "%{http_code}", os.environ.get("ND_SERVER", "https://nd.tteles.dev") + "/healthz"], 20)
    if out.strip() != "200": note.append(f"ATTENTION coordinator answers {out.strip() or 'nothing'}")
    json.dump({str(x["id"]): {"ssh_failed": bool(x.get("_ssh_failed"))} for x in insts}, open(STATE, "w"))
    line = " | ".join([time.strftime("%Y-%m-%d %H:%M"), eds, f"{rate} tasks/h", f"{len(working)} cards working", f"credit ${credit:.2f}",
                       ("DRY RUN: " if DRY else "") + ("; ".join(did) or "no action")] + (["; ".join(note)] if note else []))
    if not DRY: open(LOG, "a").write(line + "\n")
    print(line)


if __name__ == "__main__":
    main()
