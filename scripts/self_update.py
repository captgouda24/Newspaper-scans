"""Self-update for the long-running volunteer processes (scripts/lanes.py, scripts/markets/feeder.py run).

`queue.py claim` already pulls main before each claim (update_main), so a volunteer's checkout is current on disk; but
a process started days ago still runs the code it loaded at its start. These helpers let it notice that main moved
(and touched the pipeline: queue.PIPELINE_PATHS) and restart itself with the same command line once its readers have
finished, logging "updated to <sha>".

- pending(start): the new HEAD if HEAD differs from `start` and the change touches pipeline paths, else None.
  Never while the checkout has local pipeline changes (queue.code_changes(): such a machine is refused work anyway,
  and restarting it would only run the local edits). A HEAD change that touches no pipeline path moves `start` on
  (no restart), so the same change is never looked at twice; and a process restarts only on a real HEAD change, so
  it cannot loop.
- pull(): `git pull --ff-only origin main` (as queue.update_main), for a process that is idle and claims nothing.
- reexec(new): os.execv with the same interpreter and argv; the new process sees SELF_UPDATED_FROM / _TO and logs
  "updated to <sha>" (announce()).

Central reader settings (which model and effort the readers run) are in scripts/reader_settings.json: see
reader_settings().
"""
import importlib.util, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = Path(os.environ.get("READER_SETTINGS", str(ROOT / "scripts" / "reader_settings.json")))
UPDATE_EVERY = int(os.environ.get("SELF_UPDATE_EVERY", "600"))     # seconds between checks
ENABLED = os.environ.get("SELF_UPDATE", "1") != "0"                # SELF_UPDATE=0 turns it off (development)
PULL = os.environ.get("SELF_UPDATE_PULL", "1") != "0"              # tests: no pull, HEAD is moved by hand
_Q = {}


def _git(*args, timeout=60):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None


def head():
    r = _git("rev-parse", "HEAD")
    return r.stdout.strip() if r is not None and r.returncode == 0 else ""


START = os.environ.get("SELF_UPDATED_TO") or head()   # the commit this process's code came from


def _queue():
    if "q" not in _Q:
        spec = importlib.util.spec_from_file_location("queue_su", ROOT / "scripts" / "queue.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _Q["q"] = m
    return _Q["q"]


def pipeline_paths():
    return tuple(getattr(_queue(), "PIPELINE_PATHS", ("scripts/",)))


def local_changes():
    try:
        return _queue().code_changes()
    except Exception:
        return ["(could not check)"]


def pull():
    """Bring the checkout up to main, as queue.update_main does (fast-forward only; never over local changes)."""
    if not PULL or local_changes():
        return False
    r = _git("pull", "--ff-only", "--quiet", "origin", "main", timeout=180)
    return r is not None and r.returncode == 0


def pending(state, do_pull=False):
    """state: {"start": sha, "checked": time}. The new HEAD if main moved past state["start"] with a pipeline change
    and the checkout is clean; else None. Checks at most every UPDATE_EVERY seconds."""
    if not ENABLED or time.time() - state.get("checked", 0) < UPDATE_EVERY:
        return None
    state["checked"] = time.time()
    if do_pull:
        pull()
    h, start = head(), state.get("start") or START
    if not h or not start or h == start:
        return None
    if local_changes():
        return None             # local edits: this machine is refused work until they are gone; don't restart into them
    r = _git("diff", "--name-only", start, h)
    if r is None or r.returncode != 0:
        files = ["?"]           # start commit unknown here (shallow clone?): treat as a pipeline change
    else:
        files = r.stdout.split()
    if not any(f == "?" or f.startswith(pipeline_paths()) for f in files):
        state["start"] = h      # data only (bulk_regions, notes): nothing to restart for
        return None
    return h


def reexec(new, log=print):
    """Restart this process with the same interpreter and arguments, on the code now on disk."""
    log(f"restarting on main {new[:10]} (was {(START or '?')[:10]})")
    env = dict(os.environ, SELF_UPDATED_FROM=START or "", SELF_UPDATED_TO=new)
    argv = [sys.executable] + list(getattr(sys, "orig_argv", [sys.executable] + sys.argv)[1:])
    sys.stdout.flush(); sys.stderr.flush()
    if os.name == "nt":
        # Windows has no real exec: start the new process and leave (its lock waits for ours: lock_retry_seconds)
        subprocess.Popen(argv, env=env, cwd=os.getcwd())
        os._exit(0)
    os.execve(sys.executable, argv, env)


def announce(log=print):
    """In a restarted process: log the update once."""
    if os.environ.get("SELF_UPDATED_TO"):
        log(f"updated to {os.environ['SELF_UPDATED_TO'][:10]} (from {os.environ.get('SELF_UPDATED_FROM', '')[:10]}): "
            "main changed, restarted with the same command line")


def lock_retry_seconds():
    """A restarted process may briefly find its predecessor's lock still held (Windows): wait this long for it."""
    return 120 if os.environ.get("SELF_UPDATED_TO") else 0


# ---------------------------------------------------------------- central reader settings
def reader_settings(engine):
    """{"model", "effort", "structure", "instructions_version"} for an engine ("claude" / "codex"), from
    scripts/reader_settings.json (read fresh each call: a pulled change applies to the next lane started)."""
    try:
        d = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    v = d.get(engine)
    return dict(v) if isinstance(v, dict) else {}


def norm_model(s):
    return "-".join((s or "").lower().replace(",", " ").split()[:3]) if s else ""


KEYS = ("structure", "model", "effort", "lean_model")
FLAG = {"structure": "--reader", "model": "--model", "effort": "--effort", "lean_model": "--lean-model"}


def effective(engine, cli, pin, who_model="", defaults=None):
    """The reader settings a lane runs, and notices for the log.
    cli: the volunteer's flags {"structure", "model", "effort"} (None = not given). defaults(structure) -> the built-in
    {"model", "effort", "lean_model"} of a reader structure. The central settings (reader_settings.json) win unless
    pin; with --pin the volunteer's flags win, and a structure other than the central one takes that structure's own
    default model. A Codex --who names its model (the queue records it): if the central model differs from it, the
    --who's model is kept and a notice says to change --who."""
    defaults = defaults or (lambda st: {})
    c = reader_settings(engine)
    notes = []
    out = dict(c)
    if pin:
        st = cli.get("structure") or c.get("structure")
        base = c if st == c.get("structure") else {}
        for k in KEYS:
            out[k] = cli.get(k) or base.get(k) or defaults(st).get(k) if k != "structure" else st
    else:
        st = c.get("structure") or cli.get("structure")
        for k in KEYS:
            v = c.get(k) if k != "structure" else st
            out[k] = v or cli.get(k) or (defaults(st).get(k) if k != "structure" else None)
            if cli.get(k) and c.get(k) and cli[k] != c[k]:
                notes.append(f"{FLAG[k]} {cli[k]} overridden by the central setting {c[k]} "
                             "(scripts/reader_settings.json); add --pin to keep yours")
    if engine == "codex" and who_model:
        # the queue records the model and setting named in --who: run what it names, and say how to switch
        wm = norm_model(who_model.split(",")[0])
        we = (who_model.split(",")[1].strip().lower().split() or [""])[0] if "," in who_model else ""
        if out.get("model") and wm and norm_model(out["model"]) != wm:
            notes.append(f"central Codex model {out['model']} differs from the model in --who ({who_model}): keeping "
                         f"{cli.get('model') or wm}; restart with the new model in --who to switch")
            out["model"] = cli.get("model") or wm
            if out.get("lean_model") and norm_model(out["lean_model"]) != norm_model(out["model"]):
                out["lean_model"] = out["model"]
        if we and out.get("effort") and out["effort"].lower() != we:
            notes.append(f"central Codex effort {out['effort']} differs from the setting in --who ({who_model}): "
                         f"keeping {cli.get('effort') or we}; restart with the new setting in --who to switch")
            out["effort"] = cli.get("effort") or we
    return out, notes
