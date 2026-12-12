"""Self-update for the long-running volunteer processes (scripts/lanes.py, scripts/markets/feeder.py run).

`queue.py claim` already pulls main before each claim (update_main), so a volunteer's checkout is current on disk; but
a process started days ago still runs the code it loaded at its start. These helpers let it notice that main moved
(and touched the pipeline: queue.PIPELINE_PATHS) and restart itself with the same command line, logging "updated to
<sha>". The restart hands the feeder's claimed and prepared issues to the new process instead of releasing them
(scripts/markets/feeder.py, HANDOFF; MARKET_HANDOFF=0: the old drain-and-release restart).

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


def split_who(who_model):
    """("gpt-6.1-sol", "medium") from the bracket of a Codex --who ("GPT-6.1 Sol, medium"); "" where not given"""
    m = norm_model((who_model or "").split(",")[0])
    e = (who_model.split(",")[1].strip().lower().split() or [""])[0] if "," in (who_model or "") else ""
    return m, e


def pretty_model(m):
    """gpt-6.1-terra -> GPT-6.1 Terra (the form --who labels use); other names as given"""
    p = (m or "").split("-")
    if len(p) >= 2 and p[0].lower() == "gpt":
        return "GPT-" + p[1] + "".join(" " + x.title() for x in p[2:])
    return m or ""


def who_label(who, model, effort):
    """the queue's --who for a Codex lanes.py run: the person's name and the model and setting actually run
    ("Jane" or "Jane (GPT-6.1 Sol, medium)" with gpt-6.1-terra, xhigh -> "Jane (GPT-6.1 Terra, xhigh)"), so the queue's
    records and the dashboard's per-model stats say what really read each issue"""
    import re
    name = re.sub(r"\s*\(.*$", "", who or "").strip() or "anon"
    return f"{name} ({pretty_model(model)}, {effort})"


def norm_model(s):
    return "-".join((s or "").lower().replace(",", " ").split()[:3]) if s else ""


KEYS = ("structure", "model", "effort", "lean_model")
FLAG = {"structure": "--reader", "model": "--model", "effort": "--effort", "lean_model": "--lean-model"}


def effective(engine, cli, pin, who_model="", defaults=None):
    """The reader settings a lane runs, and notices for the log.
    cli: the volunteer's flags {"structure", "model", "effort"} (None = not given). defaults(structure) -> the built-in
    {"model", "effort", "lean_model"} of a reader structure. The central settings (reader_settings.json) win unless
    pin; with --pin the volunteer's flags win, and a structure other than the central one takes that structure's own
    default model. A model and setting named in a Codex --who count as the volunteer's --model/--effort: kept with
    --pin, else overridden by the central setting (with a notice); lanes.py then records the model actually run in the
    queue's --who label (who_label)."""
    defaults = defaults or (lambda st: {})
    c = reader_settings(engine)
    if engine == "codex" and pin and who_model:
        wm, we = split_who(who_model)
        cli = dict(cli, model=cli.get("model") or wm or None, effort=cli.get("effort") or we or None)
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
        # the central setting wins over a model named in --who (unless --pin: then the --who's model and setting are the
        # volunteer's flags, see split_who); lanes.py records the model actually run in the queue's --who label
        wm, we = split_who(who_model)
        if not pin and ((wm and out.get("model") and norm_model(out["model"]) != wm) or
                        (we and out.get("effort") and out["effort"].lower() != we)):
            notes.append(f"--who names {who_model}; the central setting {out.get('model')}, {out.get('effort')} "
                         "(scripts/reader_settings.json) is used and recorded in the queue; add --pin to keep yours")
    return out, notes
