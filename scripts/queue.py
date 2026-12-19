#!/usr/bin/env python3
"""Shared work queue for collaborators on Newspaper-scans.

State lives on the orphan branch `queue-state` (small, separate from main):
  tasks/tasks.csv          task_id,type,status,priority,est_minutes,params   (status: ready | held | pilot)
  tasks/sources/<name>.json  a task SOURCE: an ordered index of every issue (e.g. all of Chronicling America), from
                           which tasks are made one at a time as people claim them (too many to list in tasks.csv)
  tasks/virtual/<id>.json  the row of a task made from a source, written when it is first claimed
                           pilot tasks are claimed only with --pilot (the owner's own validation runs)
  claims/<task_id>.json    who claimed it, when, from which session
  done/<task_id>.json      completion record (who, when, item counts, main commit used)
  results/<type>/<task_id>/  task outputs (small JSON/CSV only; never images)
  collaborators/<who>.json setup-check heartbeats
  STATUS.md                generated summary

The local queue folder (~/.newspaper-queue) is a SPARSE checkout by default (2026-12-10): only tasks/sources,
collaborators, calibration, released, wip, checks, model_tests and the root files are checked out (~4,000 of
~665,000 entries); everything else is read from git (WT is a QPath, scripts/queue_view.py; notes/queue_footprint.md).

Claims are made safe by git itself: each claim adds a new file at a fixed path and is pushed.
If two people claim the same task at once, the second push conflicts on that path and the script
moves on to a different task. A claim with no done record can be taken again STALE_HOURS after its last heartbeat,
or STALE_UNWORKED_HOURS after it was claimed if it was never heartbeated.

Usage (from the repo root on main):
  python3 scripts/queue.py check  --who "Jane Doe"
  python3 scripts/queue.py claim  --who "Jane Doe" [--type ads_transcribe]
  python3 scripts/queue.py done   --who "Jane Doe" --id T000123 --results path/to/outdir [--items N] [--notes "..."]
  python3 scripts/queue.py release --who "Jane Doe" --id T000123 [--notes "why"]
  python3 scripts/queue.py status
  python3 scripts/queue.py sync      (only fetch the queue branch into the local queue folder; scripts/doctor.py uses it)
  python3 scripts/queue.py sparse    (make an existing full queue folder sparse: ~4,000 files checked out, not ~575,000)
  python3 scripts/queue.py calibrate       --who "Jane Doe" --type ads_transcribe
  python3 scripts/queue.py calibrate-score --who "Jane Doe" --type ads_transcribe --results path/to/outdir

Calibration: a task type with a gold set in work/gold/<type>/ (params.json, answers/, score_cmd.txt) requires each
collaborator to transcribe that set and pass its scorer before claiming open tasks of that type. Results are recorded in
calibration/<who>__<type>.json on the queue branch.
"""
import argparse, collections, time, csv, datetime as dt, json, os, random, re, shutil, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

def _repo_url():
    """The queue branch's remote: QUEUE_REPO_URL if set; else this checkout's own origin when it is the project's
    repository (in some cloud sandboxes origin is a local proxy address that carries the session's GitHub login,
    while a plain github.com address can only fetch); else github.com."""
    if os.environ.get("QUEUE_REPO_URL"):
        return os.environ["QUEUE_REPO_URL"]
    try:
        u = subprocess.run(["git", "remote", "get-url", "origin"], cwd=Path(__file__).resolve().parent.parent,
                           capture_output=True, text=True, timeout=20).stdout.strip()
        if re.search(r"captgouda24/newspaper-scans(\.git)?/?$", u, re.I):
            return u
    except Exception:
        pass
    return "https://github.com/captgouda24/Newspaper-scans.git"


REPO_URL = _repo_url()
BRANCH = "queue-state"
STALE_HOURS = 48            # a claim whose heartbeat (checkpoint, resume, `heartbeat`) is older than this can be taken again
STALE_UNWORKED_HOURS = 12   # ... and a claim never heartbeated, this long after it was claimed (owner, 2026-12-11: feeder
# claims of a machine that lost its state sat blocked for 48 h; feeders now heartbeat what they prepare and read)
CLAIM_CAP_DEFAULT = 200     # open market_local claims one MACHINE may hold (claim --lanes N: max(CLAIM_CAP_MIN, 4 N))
CLAIM_CAP_MIN = 50
# ... and one PERSON: the sum of the caps of their machines active in the last CLAIM_ACTIVE_MIN minutes, at most
# CLAIM_CAP_PERSON_MAX (capped_batch; 2026-12-13: a person's 4 small-lane machines shared one machine's ~60)
CLAIM_CAP_PERSON_MAX = int(os.environ.get("QUEUE_CLAIM_CAP_PERSON", "256"))
CLAIM_ACTIVE_MIN = float(os.environ.get("QUEUE_CLAIM_ACTIVE_MIN", "30"))
ROOT = Path(__file__).resolve().parent.parent
def _writable(d):
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / f".write-test-{os.getpid()}"
        t.touch(); t.unlink()
        return True
    except OSError:
        return False


def _default_worktree():
    """~/.newspaper-queue, or, where the home folder is read-only (some cloud sandboxes), work/.newspaper-queue in
    this checkout, or the temp folder."""
    if (Path.home() / ".newspaper-queue" / ".git").exists() or _writable(Path.home()):
        return Path.home() / ".newspaper-queue"
    for base in (ROOT / "work", Path(__import__("tempfile").gettempdir())):
        if _writable(base):
            return base / ".newspaper-queue"
    return Path.home() / ".newspaper-queue"


def _load_view_module():
    """scripts/queue_view.py (QPath: reads a sparse queue folder), loaded by path once per process."""
    name = "newspaper_queue_view"
    if name not in sys.modules:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / "queue_view.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


QV = _load_view_module()
QPath = QV.QPath


def view_path(p):
    """A QPath for a folder in a queue folder (sparse or not), else the plain path: for scripts that read results."""
    return QV.view_path(p)


WT = QPath(Path(os.environ.get("QUEUE_WORKTREE") or _default_worktree()))
os.environ.setdefault("QUEUE_WORKTREE", str(WT))
TRAILER = ("\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
PY = "py" if os.name == "nt" else "python3"     # the Python command to show people (Windows: the py launcher)
PROJECT = "captgouda24/Newspaper-scans"
LAST_PUSH_ERROR = ""                             # git's message when the last push was refused (see push_refusal_advice)
LAST_PUSH_KIND = ""                              # why the last push_change failed: "auth", "conflict" or "contention"
# a push that loses races (someone else pushed first: "non-fast-forward", "fetch first", "remote contains work that
# you do not have") is retried, with a fresh fetch + rebase and a jittered, growing pause, until at least
# PUSH_PATIENCE seconds have passed; only a refused login or permission ends it at once
PUSH_PATIENCE = float(os.environ.get("QUEUE_PUSH_PATIENCE", "120"))
AUTH_ERR_RE = re.compile(r"\b(403|401)\b|denied|not allowed|authenticat|could not read (Username|Password)|"
                         r"permission|terminal prompts disabled|no credentials", re.I)
CONTENTION_RE = re.compile(r"non-fast-forward|fetch first|rejected|remote contains work|updates were rejected|"
                           r"cannot lock ref|failed to update ref|stale info|incorrect old value", re.I)


def push_error_kind(err):
    """'auth' (no permission or not logged in: retrying won't help), 'contention' (someone pushed first: fetch,
    rebase and retry) or 'other' (network and the like: also worth retrying)."""
    e = err or ""
    if AUTH_ERR_RE.search(e):
        return "auth"
    if CONTENTION_RE.search(e):
        return "contention"
    return "other"


def push_permission(cwd=None):
    """(True, "") if this machine may push to the queue repository, else (False, git's message). Race-free: a dry-run
    push of HEAD to a new, unused branch name can't be refused as non-fast-forward, but the server still checks the
    login and write access (the receive-pack advertisement needs them)."""
    probe = f"refs/heads/push-probe-{os.getpid()}-{random.randrange(10**6)}"
    try:
        r = subprocess.run(["git", "push", "--dry-run", "--quiet", "origin", f"HEAD:{probe}"], cwd=str(cwd or WT),
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=GIT_NET_TIMEOUT)
    except subprocess.TimeoutExpired:
        return (False, f"git push --dry-run timed out after {GIT_NET_TIMEOUT:.0f} s (network)")
    err = ((r.stderr or "") + (r.stdout or "")).strip()
    return (r.returncode == 0, "" if r.returncode == 0 else err)


def push_refusal_advice(err, who=None):
    """Plain-language next step for a refused push to the queue branch, from git's error text."""
    w = f' --who "{who}"' if who else ' --who "Your Name"'
    again = f"Then run the check again:  {PY} scripts/queue.py check{w}"
    e = err or ""
    if not e.strip():
        return ("The push did not go through after several tries (other people pushing at the same moment, or a "
                "network problem). Wait a minute.\n  " + again)
    if re.search(r"could not read (Username|Password)|terminal prompts disabled|Authentication failed|\b401\b|"
                 r"no credentials|credential", e, re.I):
        return ("Git on this computer is not logged in to GitHub, so it cannot save your work to the queue.\n"
                "  Fix: install the GitHub CLI (https://cli.github.com) and run `gh auth login` (choose HTTPS and "
                "\"authenticate Git\"). In a Claude cloud session, connect GitHub instead (claude.ai Settings > "
                "Connectors).\n  " + again)
    m = re.search(r"Permission to \S+ denied to ([\w-]+)", e)
    acct = f"Your GitHub account ({m.group(1)})" if m else "Your GitHub account"
    if re.search(r"\b403\b|denied|not allowed|permission|forbidden|protected branch|pre-receive", e, re.I):
        return (f"{acct} can read this repository but is not allowed to write to it.\n"
                f"  Fix: send the project owner your GitHub username and ask them to add you as a collaborator on "
                f"{PROJECT}. Accept the invitation from GitHub (by email, or at https://github.com/{PROJECT}/invitations). "
                f"In a Claude cloud session, also make sure its GitHub connection can push to this repository.\n  "
                + again)
    return ("The push to the queue branch failed for a reason this script does not recognise:\n    "
            + e.strip()[-400:].replace("\n", "\n    ") + "\n  Send this message to the project owner. " + again)


def blocked_page(e):
    """True if an HTTP error response is a bot-check page (loc.gov answers some networks with a Cloudflare challenge:
    every lookup fails although the host is reachable)."""
    if getattr(e, "code", 0) not in (403, 429, 503):
        return False
    try:
        body = e.read(20000).decode("utf-8", "replace").lower()
    except Exception:
        body = ""
    hdr = str(getattr(e, "headers", "") or "").lower()
    return any(w in body for w in ("cloudflare", "captcha", "challenge", "just a moment")) or "cf-mitigated" in hdr


def agent_kind():
    """Which agent runs this process, from its environment: "codex", "gemini", "claude" or None (a plain terminal)."""
    env = os.environ
    if env.get("QUEUE_METER") == "codex" or any(k.startswith("CODEX_") for k in env):
        return "codex"
    if env.get("GEMINI_CLI") or any(k.startswith("ANTIGRAVITY") for k in env):
        return "gemini"
    if env.get("CLAUDECODE") or env.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    return None


# A fetch or push over a stalled connection can hang for a very long time, and it runs holding the machine-wide queue
# lock (take_lock), so every claim, finish and release of every lane on the machine waited behind it until the
# feeder's own timeout killed queue.py (leaving the git child running). Network git calls get this limit instead; a
# timed-out call counts as a failed attempt (returncode 124) and push_change retries it like any other.
GIT_NET_TIMEOUT = float(os.environ.get("QUEUE_GIT_TIMEOUT", "180"))


LAST_SH_ERR = [""]     # stderr + stdout of the last failed sh() command


def sh(*args, cwd=None, check=True, quiet=False, timeout=None, input=None):
    cwd = WT if cwd is None else cwd
    try:
        r = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=timeout, input=input,
                           stdin=subprocess.DEVNULL if input is None else None)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        r = subprocess.CompletedProcess(args, 124, out, f"timed out after {timeout:.0f} s: {' '.join(args[:3])}")
    if r.returncode != 0:
        LAST_SH_ERR[0] = (r.stderr or "") + (r.stdout or "")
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


_MACHINE = []


def machine_id():
    """A stable, anonymous id of this computer and checkout (a hash: no host name or path is recorded), so that the
    dashboard counts session hours per machine where no session id is known (a terminal on a volunteer's computer).
    Besides host name and checkout path it hashes a random token kept in this checkout (work/.machine-id, made on first
    use) and, in a Claude Code cloud session, that session's id: every cloud container has the same host name ("vm")
    and checkout path, so before 2026-12-12 (main a8831c776cb) one id covered every cloud session (5 people, 10
    sessions merged into m-1a9090c76518; activity() splits those old records by session: COLLIDED_MACHINE_IDS)."""
    if _MACHINE:
        return _MACHINE[0]
    import hashlib, secrets, socket
    try:
        host = socket.gethostname()
    except OSError:
        host = "?"
    tok = ""
    f = ROOT / "work" / ".machine-id"
    try:
        tok = f.read_text(encoding="utf-8").strip() if f.exists() else ""
        if not tok:
            f.parent.mkdir(parents=True, exist_ok=True)
            tok = secrets.token_hex(16)
            f.write_text(tok + "\n", encoding="utf-8")
    except OSError:
        pass
    cloud = os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID") or os.environ.get("CLAUDE_CODE_CONTAINER_ID") or ""
    _MACHINE.append("m-" + hashlib.sha256(f"{host}|{ROOT.resolve()}|{tok}|{cloud}".encode("utf-8", "replace"))
                    .hexdigest()[:12])
    return _MACHINE[0]


# machine ids recorded before the fix above (main a8831c776cb and earlier) that stood for every Claude Code cloud
# session (host "vm", the cloud's default checkout path, Newspaper-scans or newspaper-scans in its home folder):
# sha256("vm|<path>")[:12]. activity() counts their records per session id instead (_machine_of).
COLLIDED_MACHINE_IDS = frozenset({"m-1a9090c76518", "m-c19c09d6665e"})


def main_commit():
    r = sh("git", "rev-parse", "HEAD", cwd=ROOT, check=False)
    return r.stdout.strip()


PIPELINE_PATHS = ("scripts/", "work/types/", ".claude/", "COLLABORATE.md", "AGENTS.md", "GEMINI.md", "CLAUDE.md")


def code_changes():
    """Files of the pipeline (scripts, instructions, settings) that differ from main in this checkout: edited and not
    committed, or changed by local commits that are not on main. Everyone must run main's code exactly; an agent that
    "fixes" a script locally makes results nobody can reproduce. Returns a sorted list of paths ([] = exact main)."""
    out = set()
    st = sh("git", "status", "--porcelain", "--untracked-files=no", cwd=ROOT, check=False).stdout
    out |= {l[3:].split(" -> ")[-1] for l in st.splitlines() if l.strip()}
    if sh("git", "rev-parse", "--verify", "--quiet", "origin/main", cwd=ROOT, check=False).returncode == 0:
        d = sh("git", "diff", "--name-only", "origin/main...HEAD", cwd=ROOT, check=False).stdout
        out |= set(d.split())
    return sorted(f for f in out if f.startswith(PIPELINE_PATHS))


# ---- sparse queue folder (2026-12-10) ----
# A full checkout of queue-state is ~575,000 files in ~90,000 folders (about 661,000 inodes: more than Codex Cloud's
# 524,288; a collaborator's clone ran out of inodes half-way with 4.3 GB free). Volunteers' queue folders are now
# SPARSE: only these folders are checked out (~4,000 files); tasks/params, tasks/virtual, claims, done and results stay
# in git's object store and WT (a QPath, scripts/queue_view.py) reads them from there. Every queue command works the
# same on a sparse and a full folder (scripts/tests/test_queue_sparse.py). QUEUE_FULL_CHECKOUT=1 makes a new clone
# full (analysis that reads results/ with plain file tools: commodities.py etc. need a full clone, or view_path).
SPARSE_CONE = ("tasks/sources", "collaborators", "calibration", "released", "wip", "checks", "model_tests")
SPARSE_MIN_GIT = (2, 34)        # `git add --sparse` (and a cone mode that `sparse-checkout set` keeps)
# entries (files + folders) of a checkout, for the doctor's inode check when no clone is there to count
# (2026-12-10: 574,963 files + 90,657 folders; grows by ~4 files per issue read)
QUEUE_FULL_ENTRIES_EST = 700_000
QUEUE_SPARSE_ENTRIES_EST = 6_000


class QueueCloneError(RuntimeError):
    """The queue folder could not be created or updated, with a plain reason (out of inodes, out of disk, ...)."""


def sparse_supported():
    return QV.git_version() >= SPARSE_MIN_GIT


def want_sparse():
    """New queue folders are sparse unless QUEUE_FULL_CHECKOUT=1 or git is too old for it."""
    if (os.environ.get("QUEUE_FULL_CHECKOUT") or "").strip().lower() in ("1", "true", "yes", "on"):
        return False
    return sparse_supported()


def is_sparse(wt=None):
    return QV.view(wt or WT).sparse()


def free_inodes(path):
    """Free inodes on the filesystem holding `path` (its nearest existing parent), or None where the filesystem has no
    fixed inode count (Windows, btrfs and others report none)."""
    p = Path(os.path.abspath(os.fspath(path)))
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        st = os.statvfs(p)
    except (AttributeError, OSError):
        return None
    if not st.f_files:
        return None
    return st.f_favail if st.f_favail else st.f_ffree


def tree_entries(rev=None, cwd=None, cone=None):
    """Files + folders a checkout of the queue branch takes (all of it, or with `cone`, a sparse checkout of those
    folders), counted with git ls-tree in a clone; None if there is no clone to count in."""
    cwd = cwd or WT
    if not (Path(os.fspath(cwd)) / ".git").exists():
        return None
    r = sh("git", "-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", rev or f"origin/{BRANCH}", cwd=cwd,
           check=False)
    if r.returncode != 0:
        return None
    files = r.stdout.splitlines()
    if cone is not None:
        def keep(f):
            par = f.rpartition("/")[0]
            return (par == "" or any(f.startswith(d + "/") for d in cone)
                    or any(d.startswith(par + "/") for d in cone))
        files = [f for f in files if keep(f)]
    dirs = set()
    for f in files:
        par = f.rpartition("/")[0]
        while par and par not in dirs:
            dirs.add(par)
            par = par.rpartition("/")[0]
    return len(files) + len(dirs)


def _space_reason(err, where):
    """'inodes' or 'disk' when a git error is an out-of-space one (ENOSPC), from the filesystem's own numbers."""
    if not re.search(r"No space left on device|ENOSPC|Disk quota exceeded|not enough space", err or "", re.I):
        return None
    fi = free_inodes(where)
    try:
        fb = shutil.disk_usage(Path(os.path.abspath(os.fspath(where))).parent).free
    except OSError:
        fb = None
    if fi is not None and fi < 5000 and (fb is None or fb > 200e6):
        return "inodes"
    return "disk"


def space_advice(kind, where):
    fi, need = free_inodes(Path(os.fspath(where)).parent), QUEUE_SPARSE_ENTRIES_EST
    if kind == "inodes":
        return (f"OUT OF INODES (the filesystem's limit on the NUMBER of files, not disk space): the queue folder {where} "
                f"could not be written ({f'{fi:,}' if fi is not None else 'no'} free inodes left). A full checkout of the "
                f"queue branch needs about {QUEUE_FULL_ENTRIES_EST:,}; a sparse one about {need:,}. Fix: pull main "
                f"(this version makes sparse queue folders), delete the partial folder ({where}), and run "
                f"`{PY} scripts/doctor.py --who \"Your Name\"` again."
                + ("" if sparse_supported() else f" Your git is older than {'.'.join(map(str, SPARSE_MIN_GIT))}, "
                   "which a sparse folder needs: update git first."))
    return (f"OUT OF DISK SPACE: the queue folder {where} could not be written (a sparse queue folder needs about "
            "0.5 GB, a full one about 3 GB). Free some space (`python3 scripts/disk_guard.py`), delete the partial "
            f"folder ({where}), and run the doctor again.")


def _clone_queue():
    """Clone queue-state into WT: sparse (SPARSE_CONE only) when want_sparse(), else full. On failure the partial
    folder is removed (it would hold most of the inodes) and QueueCloneError says why."""
    parent = Path(os.fspath(WT)).parent
    parent.mkdir(parents=True, exist_ok=True)
    sparse = want_sparse()
    args = ["git", "clone", "--quiet", "--depth", "50", "--branch", BRANCH, "--single-branch"]
    if sparse:
        args.append("--sparse")       # only the root files at first; the cone is set next
    r = sh(*args, REPO_URL, str(WT), cwd=parent, check=False)
    if r.returncode == 0 and sparse:
        r = _set_cone()
    if r.returncode != 0:
        err = (r.stderr or "") + (r.stdout or "")
        kind = _space_reason(err, WT)
        if Path(os.fspath(WT)).exists():
            shutil.rmtree(WT, ignore_errors=True)
        if kind:
            raise QueueCloneError(space_advice(kind, WT))
        raise QueueCloneError(f"git clone of the queue branch failed: {err.strip()[-500:]}")


def _set_cone(cwd=None):
    cwd = cwd or WT
    if QV.git_version() >= (2, 35):
        return sh("git", "sparse-checkout", "set", "--cone", *SPARSE_CONE, cwd=cwd, check=False)
    r = sh("git", "sparse-checkout", "init", "--cone", cwd=cwd, check=False)
    return r if r.returncode else sh("git", "sparse-checkout", "set", *SPARSE_CONE, cwd=cwd, check=False)


def make_sparse():
    """Turn an existing full queue folder into a sparse one in place (removes ~570,000 checked-out files; the files
    stay in git). Safe to repeat. Returns (files before, files after) checked out."""
    def files_out():
        n = 0
        for dp, dirs, fs in os.walk(WT):
            if dp == os.fspath(WT):
                dirs[:] = [d for d in dirs if d != ".git"]
            n += len(fs)
        return n
    before = files_out()
    _clear_interrupted_git()
    r = _set_cone()
    if r.returncode != 0:
        kind = _space_reason(r.stderr, WT)
        raise QueueCloneError(space_advice(kind, WT) if kind else
                              "git sparse-checkout failed: " + (r.stderr or r.stdout).strip()[-400:])
    after = files_out()
    return before, after


def _broken_clone():
    """True for a queue folder whose first checkout never finished (git ran out of inodes or disk mid-clone): it has a
    .git but no index or no HEAD commit. Such a folder is removed and cloned again (sparse)."""
    g = Path(os.fspath(WT)) / ".git"
    if not g.is_dir():
        return False
    if not (g / "index").exists():
        return True
    return sh("git", "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode != 0


def settle_sparse():
    """In a sparse folder: files a command wrote outside the checked-out folders and that are now committed exactly
    are removed from the folder again and marked skip-worktree (QPath reads them from git). Called after each
    successful push (_mark_clean) and each reset (sync). Cheap: only the few real files outside the cone are walked."""
    v = QV.view(WT)
    if not v.sparse():
        return 0
    root = Path(os.fspath(WT))
    found, folders = [], []
    for dirpath, dirs, files in os.walk(root):
        rel = Path(dirpath).relative_to(root).as_posix()
        rel = "" if rel == "." else rel
        if rel == "":
            dirs[:] = [d for d in dirs if d != ".git"]
        # skip folders checked out in full
        dirs[:] = [d for d in dirs if not any((f"{rel}/{d}" if rel else d) == c or
                                              (f"{rel}/{d}" if rel else d).startswith(c + "/") for c in v.cone())]
        if rel and not any(c.startswith(rel + "/") for c in v.cone()):
            found += [f"{rel}/{f}" for f in files]
            folders.append(dirpath)
    if not found:
        for d in sorted(folders, key=len, reverse=True):     # empty folders left by earlier settles
            try:
                os.rmdir(d)
            except OSError:
                pass
        return 0
    dirty = set()
    for i in range(0, len(found), 200):          # chunks: a command line has a length limit (Windows ~32,000)
        st = sh("git", "-c", "core.quotepath=off", "status", "--porcelain", "-z", "--untracked-files=all", "--",
                *found[i:i + 200], check=False)
        if st.returncode != 0:
            return 0
        dirty |= {e[3:] for e in st.stdout.split("\0") if len(e) > 3}
    clean = [f for f in found if f not in dirty]
    for f in clean:
        try:
            (root / f).unlink()
        except OSError:
            pass
    if clean:
        sh("git", "update-index", "--skip-worktree", "-z", "--stdin", input="".join(f + "\0" for f in clean),
           check=False)
    for d in sorted(folders, key=len, reverse=True):     # folders outside the cone, deepest first, if now empty
        try:
            os.rmdir(d)
        except OSError:
            pass
    return len(clean)


def ensure_worktree():
    global WT
    if not isinstance(WT, QPath):     # set to a plain path from outside (tests, tools): reads must see a sparse folder
        WT = QPath(WT)
    if (WT / ".git").exists() and _broken_clone():
        print(f"note: the queue folder {WT} is a clone that never finished (out of inodes or disk?); removing it and "
              "cloning again", file=sys.stderr)
        shutil.rmtree(WT, ignore_errors=True)
    if not (WT / ".git").exists():
        if Path(os.fspath(WT)).exists():
            shutil.rmtree(WT)
        _clone_queue()
    if _clear_interrupted_git():      # before `git config` below: a stale config.lock would fail it
        _take_clean_mark()            # and sync() then resets the folder fully, as after any interrupted git
    if sh("git", "remote", "get-url", "origin", check=False).stdout.strip() != REPO_URL:
        sh("git", "remote", "set-url", "origin", REPO_URL)
    sh("git", "config", "user.name", os.environ.get("GIT_AUTHOR_NAME", "newspaper-queue"))
    sh("git", "config", "user.email", os.environ.get("GIT_AUTHOR_EMAIL", "queue@users.noreply.github.com"))
    _union_merge_logs()
    try:
        sync()
    except RuntimeError as e:
        if isinstance(e, QueueCloneError):
            raise
        err = str(e) + " " + LAST_SH_ERR[0]
        kind = _space_reason(err, WT)
        if kind:
            raise QueueCloneError(space_advice(kind, WT) + (
                "" if is_sparse() else f" An existing full queue folder can be made sparse in place: "
                f"`{PY} scripts/queue.py sparse`.")) from None
        raise


UNION_FILES = ("released/log.csv", "adv_fetch/signals.csv")     # append-only logs every machine writes to


def _union_merge_logs():
    """Two machines that both append a line to released/log.csv conflicted on the rebase before a push (both add at
    the end of the file), so push_change gave up as a real conflict and the release was retried from scratch. Git's
    built-in union merge keeps both lines; set it for this clone only (.git/info/attributes)."""
    f = WT / ".git" / "info" / "attributes"
    try:
        have = f.read_text() if f.exists() else ""
        add = [f"{x} merge=union" for x in UNION_FILES if f"{x} merge=union" not in have]
        if add:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(have + ("" if not have or have.endswith("\n") else "\n") + "\n".join(add) + "\n")
    except OSError:
        pass


GIT_LOCK_STALE_SECONDS = max(120.0, GIT_NET_TIMEOUT + 60)   # outlasts a live fetch (killed at GIT_NET_TIMEOUT)
GIT_LOCK_FILES = ("index.lock", "shallow.lock", "HEAD.lock", "ORIG_HEAD.lock", "FETCH_HEAD.lock", "config.lock",
                  "packed-refs.lock")


def _clear_stale_git_locks(g):
    """Remove git lock files under the queue folder's .git (`g`) that no live git process can own: all of them while
    this process holds the queue lock, else only those older than GIT_LOCK_STALE_SECONDS. True if any was removed."""
    locks = [g / n for n in GIT_LOCK_FILES]
    try:
        locks += [Path(dp) / f for dp, _, fs in os.walk(os.fspath(g / "refs")) for f in fs if f.endswith(".lock")]
    except OSError:
        pass
    found = False
    now = time.time()
    for lk in locks:
        try:
            if os.path.isfile(lk) and (HAVE_LOCK[0] or now - os.stat(lk).st_mtime > GIT_LOCK_STALE_SECONDS):
                os.unlink(lk)
                print(f"note: removed a stale git lock left by an interrupted git command: {lk}", file=sys.stderr)
                found = True
        except OSError:
            pass
    return found


def _clear_interrupted_git():
    """A queue command killed mid-push (a reader stopped by lanes.py, Ctrl-C) can leave the worktree in the middle of
    a rebase or merge, with summary files unmerged; every later command would then fail. Abort it: the worktree is
    reset to the branch next anyway, and the killed command's change was either pushed already or is redone."""
    g = WT / ".git"
    found = False
    il = g / "index.lock"
    # a command killed mid-git (feeder's 600 s timeout, lanes.py stopping a reader, a cloud container replaced while
    # the session idled) leaves a lock file behind and every later git command of that kind fails ("Another git
    # process seems to be running"). Holding the queue lock, no other queue command can be using it; without the
    # lock, only a lock older than GIT_LOCK_STALE_SECONDS (4 min by default, longer than a fetch may run) is taken
    # as stale. shallow.lock (a killed `fetch --depth`) stopped a volunteer's overnight run twice on 2026-12-10/11;
    # the others are what a killed fetch, commit or rebase leaves.
    if _clear_stale_git_locks(g):
        found = True
    # a command killed while writing the index (or a moment of full disk) can leave it empty or cut short: every git
    # command then fails with "index file smaller than expected" (a run stalled an hour on this, 2026-12-08). The
    # index holds nothing the next reset --hard does not rebuild, so drop it.
    ix = g / "index"
    try:
        if ix.exists() and ix.stat().st_size < 32 and not il.exists():
            ix.unlink()
            found = True
    except OSError:
        pass
    if (g / "rebase-merge").exists() or (g / "rebase-apply").exists():
        sh("git", "rebase", "--abort", check=False)
        found = True
    if (g / "MERGE_HEAD").exists():
        sh("git", "merge", "--abort", check=False)
        found = True
    return found


CLEAN_MARK_SECONDS = 600     # a clean-marker older than this is not trusted: full reset (insurance against other writers)


def _clean_mark():
    return WT / ".git" / "queue-clean"


def _mark_clean():
    """Record that the worktree is exactly HEAD (called after a successful push of every file the command wrote), so
    the next sync() can skip `reset --hard` + `clean`, which stat and walk all ~90,000 files of the queue folder."""
    try:
        settle_sparse()           # a sparse folder: what was just pushed leaves the folder again
    except Exception as e:        # never fails a push that went through; the next sync's reset settles it too
        print(f"note: could not tidy the sparse queue folder ({e})", file=sys.stderr)
    try:
        h = sh("git", "rev-parse", "HEAD", check=False).stdout.strip()
        if h:
            _clean_mark().write_text(h)
    except OSError:
        pass


def _take_clean_mark():
    """The HEAD the worktree was marked clean at, or None; the mark is used up (the command is about to write)."""
    f = _clean_mark()
    try:
        h = f.read_text().strip() if time.time() - f.stat().st_mtime < CLEAN_MARK_SECONDS else None
        f.unlink()
        return h
    except OSError:
        return None


def sync():
    _DONE_STEMS.clear()   # done/ changes with the branch
    mark = _take_clean_mark()
    interrupted = _clear_interrupted_git()
    sh("git", "fetch", "--quiet", "--depth", "50", "origin", BRANCH, timeout=GIT_NET_TIMEOUT)
    if mark and not interrupted:
        # the last command pushed everything it wrote: only follow the branch (no full reset and clean of the folder)
        head = sh("git", "rev-parse", "HEAD", check=False).stdout.strip()
        if head == mark:
            if head == sh("git", "rev-parse", f"origin/{BRANCH}", check=False).stdout.strip():
                return
            if sh("git", "merge", "--ff-only", "--quiet", f"origin/{BRANCH}", check=False).returncode == 0:
                return
    sh("git", "reset", "--quiet", "--hard", f"origin/{BRANCH}")
    sh("git", "clean", "-fdq")
    settle_sparse()


SUMMARY_FILES = ("STATUS.md", "status.json", "progress.json")   # rewritten by every action, so every push conflicts


def _rebase_taking_upstream_summaries():
    """Rebase onto origin/BRANCH. Conflicts only in the summary files are settled by taking upstream's copy (during a
    rebase, --ours is the branch being rebased onto): they are rebuilt by the next queue action anyway, and rebuilding
    them here (write_status, ~5 s on a busy queue) made every retry lose the race to the next push. Returns False on a
    real conflict, with the rebase still in progress."""
    env = dict(os.environ, GIT_EDITOR="true")
    r = subprocess.run(["git", "rebase", "--quiet", f"origin/{BRANCH}"], cwd=WT, text=True, capture_output=True, env=env)
    for _ in range(20):                 # one stop per local commit; normally there is one
        if r.returncode == 0:
            return True
        conflicted = set(sh("git", "diff", "--name-only", "--diff-filter=U", check=False).stdout.split())
        if not conflicted or not conflicted <= set(SUMMARY_FILES):
            return False
        sh("git", "checkout", "--ours", "--", *sorted(conflicted))
        sh("git", "add", "--", *sorted(conflicted))
        r = subprocess.run(["git", "rebase", "--continue"], cwd=WT, text=True, capture_output=True, env=env)
        if r.returncode != 0 and "nothing to commit" in (r.stdout + r.stderr):
            # our commit touched only the summary files: after taking upstream's copy it is empty
            r = subprocess.run(["git", "rebase", "--skip"], cwd=WT, text=True, capture_output=True, env=env)
    return False


def push_change(paths, message, retries=12, patience=None):
    """Commit `paths` and push; on rejection rebase and retry. Returns False if our change conflicts, the push is
    refused for lack of access (LAST_PUSH_KIND says which), or it kept losing races for `retries` tries and
    `patience` seconds (default PUSH_PATIENCE).
    On a busy queue someone pushes every few seconds, so a retry must be quick: fetch, rebase (taking upstream's
    summary files), push. After a few lost races a random, growing pause lets machines in step fall out of step."""
    global LAST_PUSH_KIND
    LAST_PUSH_KIND = ""
    t0 = time.time()
    patience = PUSH_PATIENCE if patience is None else patience
    # a folder emptied by this change (e.g. the last wip/ claim) no longer exists and is not in the
    # index, so git would reject the whole pathspec; pass only paths git can still match
    tracked = set(subprocess.run(["git", "ls-files", "--", *paths], cwd=WT, capture_output=True,
                                 text=True).stdout.split())
    paths = [x for x in paths if (WT / x).exists() or any(t == x or t.startswith(x.rstrip("/") + "/") for t in tracked)]
    if is_sparse():
        # outside the checked-out folders only real files are news (deletes there are in the index already), and a
        # pathspec with no real file under it makes `git add --sparse` fail
        v = QV.view(WT)
        paths = [x for x in paths if os.path.lexists(os.path.join(os.fspath(WT), x)) or v.in_cone(x.rstrip("/"))]
    # a sparse folder: --sparse lets git stage the files written outside the checked-out folders (files that are not
    # checked out are never seen as deleted; deletions there were made in the index already: QPath.unlink / rmtree)
    sh("git", "add", "-A", *(["--sparse"] if is_sparse() else []), "--", *paths)
    # commit with plumbing: `git commit` re-stats all ~90,000 files of the queue folder (0.6 s); the index already
    # holds exactly what was added, so write its tree and commit that (0.15 s)
    tree = sh("git", "write-tree").stdout.strip()
    if tree != sh("git", "rev-parse", "HEAD^{tree}").stdout.strip():
        c = sh("git", "commit-tree", tree, "-p", "HEAD", "-m", message + TRAILER).stdout.strip()
        sh("git", "update-ref", "HEAD", c)
    elif sh("git", "rev-list", "--count", f"origin/{BRANCH}..HEAD", check=False).stdout.strip() == "0":
        _mark_clean()
        return True       # nothing changed and nothing of ours unpushed
    n = 0
    while n < retries or time.time() - t0 < patience:
        if claim_late():
            break       # a claim past its time limit: give up cleanly (sync below) rather than be killed mid-git
        pr = sh("git", "push", "--quiet", "origin", f"HEAD:{BRANCH}", check=False, timeout=GIT_NET_TIMEOUT)
        if pr.returncode == 0:
            _mark_clean()
            return True
        err = (pr.stderr or pr.stdout).strip()
        if push_error_kind(err) == "auth":
            global LAST_PUSH_ERROR
            LAST_PUSH_ERROR, LAST_PUSH_KIND = err, "auth"
            sys.stderr.write(f"git push to {BRANCH} was refused:\n{err[-600:]}\n")
            sync()
            return False      # access problem, not a race: retrying will not help
        n += 1
        if n >= 3:            # lost several races (or a network hiccup): a random, growing pause, at most 10 s
            time.sleep(random.uniform(0, min(10.0, 0.4 * 2 ** (n - 3))))
        if sh("git", "fetch", "--quiet", "--depth", "50", "origin", BRANCH, check=False,
              timeout=GIT_NET_TIMEOUT).returncode != 0:
            continue
        if not _rebase_taking_upstream_summaries():
            sh("git", "rebase", "--abort", check=False)
            sync()
            LAST_PUSH_KIND = "conflict"
            return False
        if sh("git", "rev-list", "--count", f"origin/{BRANCH}..HEAD").stdout.strip() == "0":
            _mark_clean()
            return True       # nothing of ours left to push (the change was only summary files)
    sync()
    LAST_PUSH_KIND = "contention"
    return False


def load_tasks():
    f = WT / "tasks" / "tasks.csv"
    rows = []
    if f.exists():
        with open(f, newline="") as fh:
            rows = list(csv.DictReader(fh))
    for r in read_jsons(sorted((WT / "tasks" / "virtual").glob("*.json"))):
        if r:
            rows.append(r)
    return rows


def read_jsons(paths):
    """[parsed JSON or None] for many files (a sparse queue folder reads them from git in one batch)."""
    out = []
    for t in QV.read_texts(list(paths)):
        try:
            out.append(json.loads(t) if t is not None else None)
        except ValueError:
            out.append(None)
    return out


# ---- task sources: every issue of every paper, made into tasks only when claimed ----
_TITLES = {}     # titles file (a source's "titles") -> {lccn: {"title", "city", "state", ...}}


def titles_of(src):
    """The source's titles ({lccn: record}), read once per file: sources may have different files (the portal
    source, markets_portal.json, has its own: its title ids are not LoC LCCNs)."""
    f = (src or {}).get("titles")
    if not f:
        return {}
    if f not in _TITLES:
        _TITLES[f] = read_json(WT / f) or {}
    return _TITLES[f]


def load_sources():
    d = WT / "tasks" / "sources"
    return [(p.stem, read_json(p)) for p in sorted(d.glob("*.json"))] if d.is_dir() else []


def _source_rows(src):
    import gzip
    with gzip.open(WT / src["index"], "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            yield dict(zip(hdr, line.rstrip("\n").split("\t")))


def _source_tid(r, first, src=None):
    """Task ids: ads pages AP_<lccn>_<date>e<ed>_p<NN>; whole-issue sources (pages_per_task 0) <PREFIX>_<lccn>_<date>e<ed>."""
    prefix = (src or {}).get("id_prefix", "AP")
    base = f"{prefix}_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
    return base if int((src or {}).get("pages_per_task", 2)) == 0 else f"{base}_p{first:02d}"


_FACTS = {}    # (type, task id) -> _facts_of(issue.json), for ARCHIVED issues (immutable)
_HAIKU = {}    # (type, task id) -> haiku_all_pages without rescreen_data, for archived issues


# Place check (owner 2026-12-13; notes/dead_decades.md): a report opens its paper-decade (and covers a month's
# fall-backs) only if its market place is the paper's own town or a non-terminal place within 50 miles
# (scripts/markets/market_place_lookup.py classes own / local / nearby, the definition the dead-decades analysis used).
# The reader marks only wire reports of the big exchanges distant (market_local/v2), so a syndicated Indianapolis or
# Pittsburgh price list, St. Paul / Sioux City stock yards or a USDA report was "local" and opened dead decades: a third
# of the reader's finds in dead decades were such lists. The class is the reading's own place.cls (feeder.py finish
# stores it since 2026-12-09), else resolved here (market_place_lookup.resolve) and remembered in PLACE_CACHE. A paper
# the lookup cannot place (no coordinates: every named place is "unknown") keeps the reader's definition.
# Set PLACE_CHECK = False to go back to the reader's definition (any report not marked distant).
PLACE_CHECK = True
OPEN_PLACE_CLS = ("own", "local", "nearby")
PLACE_CACHE = Path(os.environ.get("QUEUE_PLACE_CACHE") or ROOT / "work" / "bulk" / "queue_places.json")
_PLACES = {}       # "lccn|market_place|heading" -> cls, of readings made before place.cls was stored (PLACE_CACHE)
_PLACES_NEW = [0]  # entries added this process (saved at exit)


def _place_cache():
    if not _PLACES and PLACE_CACHE.exists():
        try:
            _PLACES.update(json.loads(PLACE_CACHE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        _PLACES.setdefault("", "")      # loaded (even if empty)
    return _PLACES


def _save_places():
    if not _PLACES_NEW[0]:
        return
    try:
        PLACE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PLACE_CACHE.with_name(PLACE_CACHE.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(_PLACES, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, PLACE_CACHE)
        _PLACES_NEW[0] = 0
    except OSError:
        pass


def _place_cls(rep, lccn):
    """market_place_lookup class of a report's market place: its stored place.cls, else resolved (and cached);
    None if it cannot be resolved here (the report then counts as the reader says)."""
    pl = rep.get("place")
    if isinstance(pl, dict) and pl.get("cls"):
        return pl["cls"]
    if not (rep.get("market_place") or "").strip() and not (rep.get("heading") or "").strip():
        return "own"                  # no place printed: the paper's own town (market_place_lookup OWN_WORDS)
    k = f"{lccn}|{rep.get('market_place') or ''}|{rep.get('heading') or ''}"
    c = _place_cache().get(k)
    if c is None:
        try:
            if str(ROOT / "scripts" / "markets") not in sys.path:
                sys.path.insert(0, str(ROOT / "scripts" / "markets"))
            import market_place_lookup
            c = market_place_lookup.resolve(rep.get("market_place"), lccn, rep.get("heading")).get("cls") or "unknown"
        except Exception:
            return None
        if not _PLACES_NEW[0]:
            __import__("atexit").register(_save_places)
        _PLACES[k] = c
        _PLACES_NEW[0] += 1
    return c


def _opens(rep, lccn):
    """Does this (not distant) report with rows open its decade? (PLACE_CHECK)"""
    if not PLACE_CHECK or not lccn:
        return True
    c = _place_cls(rep, lccn)
    if c is None or c in OPEN_PLACE_CLS:
        return True
    return c == "unknown" and not _paper_placed(lccn)    # a paper the lookup cannot place: as the reader says


_PAPER_PLACED = {}


def _paper_placed(lccn):
    """Does market_place_lookup know where this paper is? (Without its coordinates every named place is "unknown".)"""
    if lccn not in _PAPER_PLACED:
        try:
            if str(ROOT / "scripts" / "markets") not in sys.path:
                sys.path.insert(0, str(ROOT / "scripts" / "markets"))
            import market_place_lookup
            _PAPER_PLACED[lccn] = market_place_lookup.paper_ll(lccn) is not None
        except Exception:
            _PAPER_PLACED[lccn] = False
    return _PAPER_PLACED[lccn]


def _facts_of(d, tid=None):
    """(has a local report with rows that passes the place check (PLACE_CHECK; tid gives the paper), has a distant
    report, has any local report, local price rows) of issue.json. The last two count every report the reader did not
    mark distant. Securities stubs ("report_type": "securities", no rows; 2026-12-14) count as neither."""
    reps = [r for r in ((d if isinstance(d, dict) else {}).get("reports") or [])
            if not (isinstance(r, dict) and r.get("report_type") == "securities")]
    loc = [r for r in reps if not r.get("distant")]
    parts = (tid or "").split("_")
    lccn = parts[1] if len(parts) >= 3 else ""
    return (any(r.get("rows") and _opens(r, lccn) for r in loc), any(r.get("distant") for r in reps), bool(loc),
            sum(len(r.get("rows") or []) for r in loc))


def _has_local(type_, tid):
    f = _FACTS.get((type_, tid))
    if f is not None:
        return f[0]
    return _facts_of(read_json(WT / "results" / type_ / tid / "issue.json"), tid)[0]


def issue_facts(type_, tids):
    """{task id: _facts_of(its issue.json)} for many finished issues at once: read in one pass (git's
    index in batches, the archive one file at a time), not one file per call. Archived issues are remembered."""
    out, todo = {}, []
    for t in tids:
        f = _FACTS.get((type_, t))
        if f is None:
            todo.append(t)
        else:
            out[t] = f
    paths = [WT / "results" / type_ / t / "issue.json" for t in todo]
    for i, txt in QV.iter_texts(paths):
        try:
            d = json.loads(txt) if txt else None
        except ValueError:
            d = None
        out[todo[i]] = f = _facts_of(d, todo[i])
        if isinstance(paths[i], QPath) and paths[i]._archived() is not None:
            _FACTS[(type_, todo[i])] = f
    return out


def _haiku_of(reg):
    reg = reg if isinstance(reg, dict) else {}
    h = reg.get("haiku_screen") or {}
    if not h:
        return False
    if "all_pages" in h:
        return bool(h["all_pages"])
    n = len(reg.get("pages") or [])
    return bool(n) and not h.get("failed") and len(h.get("screened") or []) >= n


def haiku_many(type_, tids):
    """{task id: haiku_all_pages} for many issues at once (one pass, as issue_facts)."""
    full = rescreen_data()["full"]
    out, todo = {}, []
    for t in tids:
        if t in full:
            out[t] = True
        elif (type_, t) in _HAIKU:
            out[t] = _HAIKU[(type_, t)]
        else:
            todo.append(t)
    paths = [WT / "results" / type_ / t / "regions.json" for t in todo]
    for i, txt in QV.iter_texts(paths):
        try:
            reg = json.loads(txt) if txt else None
        except ValueError:
            reg = None
        out[todo[i]] = h = _haiku_of(reg)
        if isinstance(paths[i], QPath) and paths[i]._archived() is not None:
            _HAIKU[(type_, todo[i])] = h
    return out


def _screen_rows(src):
    """The sample issues of a screened source: its small screen index if it has one, else the screen=1 rows."""
    if src.get("screen_index"):
        return list(_source_rows({**src, "index": src["screen_index"]}))
    return [r for r in _source_rows(src) if r.get("screen") == "1"]


_ERA_CACHE = {}


EXTRA_RUNS = 1            # a paper-decade is skipped only after its sample run AND this many more runs are empty
EXTRA_RUNS_DISTANT = 2    # ... or this many if any read issue printed distant markets (it publishes markets at all)
# Why (2026-12-08): of 200 opened paper-decades with 4 samples read, 80 showed a local report in only 1 of the 4;
# a two-group fit put ~70% of reporting decades at ~25% of issues, so 4 empty samples closed ~1 in 5 real reporters.
# A run (owner, 2026-12-08; scripts/markets/screen_runs.py): 4 consecutive issues of a weekly, every issue of 8
# consecutive days of a daily; each extra run in another season (and year) than the runs before it.


# ---- Haiku-screen rule for closing a paper-decade, re-screened decades, non-commercial papers (2026-12-08) ----
# The sampling check (notes/sampling_check.md) re-read 100 issues the pipeline called empty: 27% had a local market,
# and none of those misses had been through the Haiku page screen. So a paper-decade may close as empty only once at
# least HAIKU_CLOSE_MIN of its empty issues were Haiku-screened on EVERY page (regions.json "haiku_screen" with no page
# missing or failed, or an all-page re-screen in data/markets/rescreen/rescreen_issues.jsonl). Until then it stays
# "extend" and reads one more run (the feeder now Haiku-screens every page of an issue before calling it empty).
HAIKU_CLOSE_MIN = 2
HAIKU_EXTRA_RUNS = 2      # at most this many runs beyond EXTRA_RUNS(_DISTANT) to reach HAIKU_CLOSE_MIN; after that the
# decade stays "extend" (not closed) with nothing more let through, until a re-screen (rescreen_closed.py) covers it
RESCREEN = ROOT / "data" / "markets" / "rescreen"      # scripts/markets/rescreen_closed.py
NONCOMMERCIAL = ROOT / "data" / "markets" / "noncommercial_papers.csv"
_RS = {}


def rescreen_data():
    """{"full": issues re-screened by Haiku on every page, "reopen": {era: {"issues": [...]}}} from the repo."""
    if not _RS:
        full = set()
        f = RESCREEN / "rescreen_issues.jsonl"
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                if not j.get("failed") and len(j.get("screened") or []) >= int(j.get("n_pages") or 1):
                    full.add(j["issue"])
        _RS.update(full=full, reopen=read_json(RESCREEN / "reopen.json") or {})
    return _RS


def haiku_all_pages(type_, tid):
    """True if the issue was Haiku-screened on every page (by the feeder, or by the closed-decade re-screen)."""
    if tid in rescreen_data()["full"]:
        return True
    if (type_, tid) in _HAIKU:
        return _HAIKU[(type_, tid)]
    return _haiku_of(read_json(WT / "results" / type_ / tid / "regions.json"))


REQUEUE_FAILED_SCREEN = RESCREEN / "requeue_failed_screen.txt"   # scripts/markets/failed_screen_requeue.py
# single-shot readings made with the old, too-small crops (notes/crop_headnote_fix.md; scripts/markets/crop_requeue.py)
REQUEUE_CROP = ("requeue_crop.txt", "requeue_crop_edge.txt")      # in RESCREEN
# empty first readings of an every-issue state whose Haiku screen did not cover every page (owner 2026-12-11, Kansas;
# scripts/markets/unscreened_requeue.py): read again, every page screened
REQUEUE_UNSCREENED = ("requeue_kansas_unscreened.txt",)            # in RESCREEN


def list_ids(path):
    """The task ids of a requeue list: the first field of each line that is not blank or a # comment."""
    try:
        return {l.split()[0] for l in Path(path).read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.lstrip().startswith("#")}
    except OSError:
        return set()


def issue_root(tid):
    """The first reading's task id of any reading of an issue: <id> for <id>, <id>_R (a second reading) and <id>_R_R
    (a third reading: a rescue re-read of an issue whose second reading was itself never read, made by
    scripts/markets/autofinish_requeue.py and limit_screen_requeue.py)."""
    while tid.endswith("_R"):
        tid = tid[:-2]
    return tid


def reopened_hits():
    """Issues the re-screen found a local page in: offered for a second reading (<id>_R), like checks/. Also the
    issues finished empty on the OCR alone while the Haiku screen was failing on the reader's machine
    (requeue_failed_screen.txt, 2026-12-09: OCR-only empties held a local report in 21% of cases where the screen
    worked): their second reading is screened again, on a machine where the screen works. Also the single-shot
    readings made with the old, too-small crops (REQUEUE_CROP, owner 2026-12-09): read again on the current code."""
    rs = rescreen_data()          # fills _RS first (it loads only while _RS is empty)
    if "requeue" not in _RS:
        ids = list_ids(REQUEUE_FAILED_SCREEN)
        for f in REQUEUE_CROP + REQUEUE_UNSCREENED:
            ids |= list_ids(RESCREEN / f)
        _RS["requeue"] = ids
    return {t for v in rs["reopen"].values() for t in v.get("issues") or []} | _RS["requeue"]


_NC = {}


def noncommercial_lccns():
    """Papers that are not ordinary commercial town papers (African-American press, Populist/labour/reform,
    society/institutional; hand-classified in the sampling check): none had a local market in a full re-read.
    They are not dropped, only read after every other paper (source_candidates)."""
    if "l" not in _NC:
        _NC["l"] = ({r["lccn"] for r in csv.DictReader(open(NONCOMMERCIAL, encoding="utf-8"))}
                    if NONCOMMERCIAL.exists() else set())
    return _NC["l"]


def defer_noncommercial(rows, eras=None, src=None):
    """The rows in their order, except those of non-commercial papers, which come after all the others. With the
    source's era states (eras, src; source_candidates), only the rows of a non-commercial paper's decade that is not
    open and that are not its next extension run (extension_ids) are deferred: an open decade reads in place, and an
    "extend" decade can read its next run and resolve (2026-12-11: deferring those runs behind ~2M rows kept such
    decades at "extend" for good). The read-all focus states (focus.read_all) defer nothing."""
    nc, later = noncommercial_lccns(), []
    ra = read_all_states(src) if src is not None else frozenset()
    for r in rows:
        if r.get("lccn") in nc and not (ra and state_of_lccn(src, r.get("lccn", "")) in ra):
            e = (r.get("era") or "").removeprefix("m:")
            if eras is not None and (eras.get(e) == "open" or (
                    eras.get(e) == "extend" and _source_tid(r, 1, src) in extension_ids(src, e))):
                yield r
            else:
                later.append(r)
        else:
            yield r
    yield from later


# ---- Prepared issues skip the screen; nothing is ever skipped on sample evidence (owner, 2026-12-08) ----
# 1. An issue pre-located from bulk OCR (data/markets/bulk_regions/, bulk_prelocate.py) whose non-distant market
#    region scores at least SKIP_SCREEN_MIN (scripts/markets/bulk_score.py: chance the region holds local prices) is
#    claimable whatever its paper-decade's screen state. Fitted on 13,700 read pre-located issues: at 0.55, 21% of
#    them had no local prices (25% among screen-sample issues, which carry no screen bias). Prepared issues with no
#    region found (or a lower score) stay behind the screen. MARKET_SKIP_SCREEN_MIN=2 turns this off.
# 2. "I'm not convinced that any newspaper worth a lick would fail to print market reports": a paper-decade whose
#    sample and extra runs came back empty ("closed", or "extend" with every allowed run read) is no longer skipped.
#    Its issues are DEPRIORITISED: claimable, ordered after all open work (screen_state "later"). The screen still
#    sets the order; only decades with no evidence yet (pending, or reading their next run) hold their rest back.
# 3. The share of skip-screen reads with no local prices is in status.json (local_markets.skip_screen); queue
#    commands that rebuild the status warn on stderr above SKIP_SCREEN_FA_WARN.
SKIP_SCREEN_MIN = float(os.environ.get("MARKET_SKIP_SCREEN_MIN", "0.55"))
SKIP_SCREEN_FA_WARN = float(os.environ.get("MARKET_SKIP_SCREEN_FA_WARN", "0.35"))
SKIP_SCREEN_FA_MIN_READS = 30      # no warning before this many skip-screen reads
BULK_REGIONS = ROOT / "data" / "markets" / "bulk_regions"
BULK_SCORE_CACHE = Path(os.environ.get("QUEUE_BULK_SCORE_CACHE") or ROOT / "work" / "bulk" / "queue_scores.json")
_BULK_SCORES = {}
_SKIP_SCREEN = {}     # task id -> bulk score, for candidates let past the screen only by their score (materialize)
_LATER = set()        # task ids of deprioritised candidates (source_candidates), sorted after all open work


def bulk_scores():
    """{issue id: score} for the bulk pre-located issues with a non-distant region (bulk_score.py), from every
    data/markets/bulk_regions/*.jsonl.gz. Scored once per file version (cached in BULK_SCORE_CACHE: scoring all
    files takes ~4 s, the cache well under 1 s), once per process."""
    if "s" in _BULK_SCORES:
        return _BULK_SCORES["s"]
    files = sorted(BULK_REGIONS.glob("*.jsonl.gz")) if BULK_REGIONS.is_dir() else []
    cache = read_json(BULK_SCORE_CACHE) or {}
    out, fresh, changed = {}, {}, False
    for p in files:
        st = p.stat()
        key = f"{st.st_size}:{st.st_mtime_ns}"
        c = cache.get(p.name)
        if not c or c.get("key") != key:
            if str(ROOT / "scripts" / "markets") not in sys.path:
                sys.path.insert(0, str(ROOT / "scripts" / "markets"))
            import bulk_score
            try:
                c = {"key": key, "scores": bulk_score.file_scores(p)}
            except Exception:       # a file being written: skip it this time
                continue
            changed = True
        fresh[p.name] = c
        out.update(c["scores"])
    if changed or set(fresh) != set(cache):
        try:
            BULK_SCORE_CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = BULK_SCORE_CACHE.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(fresh))
            tmp.replace(BULK_SCORE_CACHE)
        except OSError:
            pass
    _BULK_SCORES["s"] = out
    return out


def prepared_ok(src, tid):
    """True if this market_local issue was pre-located with a local region scoring at least SKIP_SCREEN_MIN."""
    if (src or {}).get("type") != "market_local":
        return False
    return bulk_scores().get(issue_root(tid), -1.0) >= SKIP_SCREEN_MIN


def _has_distant(type_, tid):
    f = _FACTS.get((type_, tid))
    if f is not None:
        return f[1]
    return _facts_of(read_json(WT / "results" / type_ / tid / "issue.json"), tid)[1]


def era_status(src):
    """For a source with "screen": true (market_local): each paper-era's sample issues are read first.
    Returns {era: "open" | "closed" | "extend" | "pending"}: open as soon as one read issue (a first reading or a second
    reading <id>_R) has a local market report;
    pending while sample issues are unread; once the sample is read without one, "extend" until its next EXTRA_RUNS runs
    (EXTRA_RUNS_DISTANT if any read issue printed distant markets) are read without one, then closed. An extended era
    lets those runs' issues through (extension_ids). "closed" no longer skips anything: a closed era's issues are
    deprioritised, read after all open work (screen_state); so is an "extend" era with every allowed run read (_STUCK)."""
    st, left = {}, collections.Counter()
    _ERA_SAMPLE.clear()
    pfx = src.get("id_prefix", "AP") + "_"
    stems = [f.stem for f in (WT / "done").glob(pfx + "*.json") if not f.stem.endswith("_R")]
    # the issue files of every finished issue, read in one pass (archived ones one archive file at a time)
    facts = issue_facts(src["type"], stems)
    for r in _screen_rows(src):
        e = r["era"]
        tid = _source_tid(r, 1, src)
        _ERA_SAMPLE.setdefault(e, []).append(r["date"])
        if st.get(e) == "open":
            continue
        if (WT / "done" / f"{tid}.json").exists():
            loc = facts[tid][0] if tid in facts else _has_local(src["type"], tid)
            st[e] = "open" if loc else st.get(e, "closed")
        else:
            left[e] += 1
            st[e] = "pending"
    # every finished issue of the source (sample or not): a local market report opens its era; the rest are counted
    distant, done, haiku = set(), set(), collections.Counter()
    rest = []
    for stem in stems:
        done.add(stem)
        parts = stem.split("_")
        if len(parts) >= 3 and parts[2][:4].isdigit():
            e = f"{parts[1]}:{int(parts[2][:4]) // 10 * 10}"
            if st.get(e) == "open":
                continue
            if facts[stem][0]:
                st[e] = "open"
            else:
                rest.append((e, stem))
    # second readings (<id>_R: re-screen rescues, checks, replicates) with a local market report open their era too
    # (audit 2026-12-11: 178 _R reads in closed focus decades had found local rows in 4 decades that stayed closed)
    r_stems = [f.stem for f in (WT / "done").glob(pfx + "*_R.json")]
    r_era = {}
    for stem in r_stems:
        parts = stem.split("_")
        if len(parts) >= 4 and parts[2][:4].isdigit():
            e = f"{parts[1]}:{int(parts[2][:4]) // 10 * 10}"
            if st.get(e) != "open":
                r_era[stem] = e
    if r_era:
        r_facts = issue_facts(src["type"], list(r_era))
        for stem, e in r_era.items():
            if r_facts.get(stem, (False,))[0]:
                st[e] = "open"
    # the issues of eras still not open: Haiku-screened on every page? printed distant markets? (one pass too)
    rest = [(e, t) for e, t in rest if st.get(e) != "open"]
    hk = haiku_many(src["type"], [t for _, t in rest])
    for e, t in rest:
        haiku[e] += hk[t]
        if facts[t][1]:
            distant.add(e)
    out = {}
    _EXT_NEED.clear()
    _STUCK.clear()
    reopen = rescreen_data()["reopen"] if src.get("type") == "market_local" else {}
    for e, v in st.items():
        if v == "open" or e in reopen:      # reopen: the all-page re-screen found a local market in the decade
            out[e] = "open"
        elif left[e]:
            out[e] = "pending"
        else:
            out[e] = "extend"
            base = EXTRA_RUNS_DISTANT if e in distant else EXTRA_RUNS
            # HAIKU_CLOSE_MIN: with every run read but too few issues Haiku-screened on every page, one more run
            # (its issues are screened on every page by the feeder), up to HAIKU_EXTRA_RUNS more
            for k in range(HAIKU_EXTRA_RUNS + 1):
                _EXT_NEED[e] = base + k
                if not extension_ids(src, e) <= done:
                    break               # this run is still being read
                if close_ok(haiku[e]):
                    out[e] = "closed"
                    break
            else:
                _STUCK.add(e)           # every allowed run read, still too few Haiku-screened: deprioritised too
    for e in [e for e, v in out.items() if v != "extend"]:
        _EXT_NEED.pop(e, None)
    return out


def close_ok(n_haiku):
    """May a paper-decade whose sample and extra runs are all read without a local market close? Only if at least
    HAIKU_CLOSE_MIN of its empty issues were Haiku-screened on every page (haiku_all_pages)."""
    return n_haiku >= HAIKU_CLOSE_MIN


_STUCK = set()     # "extend" eras with every allowed run read and no close (set by era_status): deprioritised
_EXT_NEED = {}     # era -> extra runs to read before closing it (set by era_status)
_ERA_SAMPLE = {}   # era -> sample issue dates (set by era_status)
_EXT_IDS = {}      # (era, runs) -> extension_ids


def extension_ids(src, era):
    """The issues an era whose sample showed no local market reads next: its next EXTRA_RUNS runs (scripts/markets/
    screen_runs.py: 4 consecutive issues of a weekly, every issue of 8 consecutive days of a daily), each in a season
    and year the sample and earlier runs did not use. Any issue of the era, in the monthly sample or not."""
    key = (era, _EXT_NEED.get(era, EXTRA_RUNS))
    if key not in _EXT_IDS:
        if str(ROOT / "scripts" / "markets") not in sys.path:
            sys.path.insert(0, str(ROOT / "scripts" / "markets"))
        import screen_runs
        lccn, pfx = era.split(":")[0], src.get("id_prefix", "AP")
        first = {}                                    # date -> dateed of its lowest edition
        for de in _month_plan(src)["era_days"].get(era, ()):
            first.setdefault(str(de)[:8], str(de))
        days = [screen_runs.as_date(d) for d in sorted(first)]
        used = [screen_runs.as_date(d) for d in _ERA_SAMPLE.get(era, ())]
        ids = set()
        for run in screen_runs.runs(days, used, key[1]):
            for d in run:
                de = first[d.strftime("%Y%m%d")]
                ids.add(f"{pfx}_{lccn}_{de[:8]}e{int(de[8:])}")
        _EXT_IDS[key] = ids
    return _EXT_IDS[key]


AUDIT_EVERY = 50   # 1 in 50 issues of deprioritised (closed) paper-decades keeps its place in the order, to measure what
# the screen misses before the rest of those decades comes up


def screen_audit(tid):
    return int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % AUDIT_EVERY == 0


_PLAN = {}


def _month_plan(src):
    """Monthly sample (scripts/markets/month_sample.py): {"tid": {tid: (month key, rank)}, "month": {key: [tid by rank]}}
    for the issues with month_rank 0-2. Empty if the index has no month_rank column (every issue is in scope)."""
    k = src.get("index")
    if k not in _PLAN:
        tid, month = {}, collections.defaultdict(dict)
        era_rest, era_sample = collections.defaultdict(list), collections.Counter()
        import array
        era_days = collections.defaultdict(lambda: array.array("q"))   # era -> dateed of every issue
        fill = set()                                                   # weekly-fill issues (WEEK_FILL_LAYERS)
        layer7 = set()                                                 # daily decades' other days (every_issue)
        week_layer = {}                                                # tid -> its layer, layers 4-7 (DEAD_WEEKLY_LAYERS)
        rail = set()                                                   # rail-window rows (RAIL_WINDOW_LAYERS)
        for r in _source_rows(src):
            if r.get("rail") in RAIL_WINDOW_LAYERS:
                rail.add(_source_tid(r, 1, src))
            era = r["era"].removeprefix("m:")
            era_days[era].append(int(r["dateed"]))
            if r.get("layer") in WEEK_FILL_LAYERS:
                fill.add(_source_tid(r, 1, src))
            elif r.get("layer") == "7":
                layer7.add(_source_tid(r, 1, src))
            if r.get("layer") in DEAD_WEEKLY_LAYERS:
                week_layer[_source_tid(r, 1, src)] = r["layer"]
            rk = r.get("month_rank")
            if rk is None:
                continue
            if r.get("screen") == "1":
                era_sample[era] += 1
            if rk:
                t = _source_tid(r, 1, src)
                key = (r["lccn"], r["dateed"][:6])
                tid[t] = (key, int(rk), era)
                month[key][int(rk)] = t
                if rk == "0" and r.get("screen") != "1":
                    era_rest[era].append(t)
        _PLAN[k] = {"tid": tid, "month": {key: [v[i] for i in sorted(v)] for key, v in month.items()},
                    "era_rest": era_rest, "era_sample": era_sample, "fill": fill, "layer7": layer7,
                    "week_layer": week_layer, "rail": rail,
                    "era_days": {e: array.array("q", sorted(v)) for e, v in era_days.items()}}
    return _PLAN[k]


def _fallback_due(src, tid):
    """A fall-back issue of its month (rank 1 or 2) is read only once every earlier issue of the month is done
    without a local market report."""
    plan = _month_plan(src)
    key, rank, _ = plan["tid"].get(tid, (None, 0, None))
    if key is None:
        return False
    for t in plan["month"][key][:rank]:
        if not (WT / "done" / f"{t}.json").exists() or _has_local(src["type"], t):
            return False
    # any other finished issue of that paper-month (read before the monthly sample) with a local report covers it
    pfx = f"{src.get('id_prefix', 'AP')}_{key[0]}_{key[1]}"
    return not any(_has_local(src["type"], t) for t in _done_with_prefix(pfx) if not t.endswith("_R"))


_DONE_STEMS = {}   # done folder -> sorted task ids, read once per process: a glob of done/ per candidate made claims take 10+ min


def _done_with_prefix(pfx):
    """Finished task ids starting with pfx (bisect in a sorted list of done/*.json, read once per process)."""
    import bisect
    d = WT / "done"
    stems = _DONE_STEMS.get(str(d))
    if stems is None:
        stems = _DONE_STEMS[str(d)] = sorted(p.name[:-5] for p in d.iterdir() if p.name.endswith(".json")) \
            if d.exists() else []
    i, out = bisect.bisect_left(stems, pfx), []
    while i < len(stems) and stems[i].startswith(pfx):
        out.append(stems[i]); i += 1
    return out


# Weekly fill (owner, 2026-12-09: thick data from the five focus states before anything national;
# notes/weekly_thickening.md): scripts/markets/scope_order.py --weekly puts one issue per paper-week of the focus states
# that the monthly sample leaves unread in index layers 4 (twice a month) and 5 (every other week), after the focus
# states' monthly layers and before every other state. Such an issue is read only once its paper-decade is open.
WEEK_FILL_LAYERS = ("4", "5")
# Read all (owner, 2026-12-11: "okay, so we're just going to read all of them"; scope_order.py --read-all sets
# focus.read_all): in the focus states every in-scope paper-week (index layers 1-5; layer 0 samples are read anyway) is
# read whatever its paper-decade's screen says. A row of a decade that is not open gets screen_state "focus": held
# back until the focus states' open work (rows of open decades) is used up, then offered before every other state
# (source_candidates). Fall-backs (month_rank 1/2 in layers 1-3) are still read only when due (_fallback_due).
READ_ALL_LAYERS = ("1", "2", "3", "4", "5")


def read_all_states(src):
    """The focus states whose every in-scope paper-week is read, whatever the decade screen says (focus.read_all)."""
    f = (src or {}).get("focus") or {}
    return frozenset(f.get("states") or ()) if f.get("read_all") else frozenset()


def every_issue_states(src):
    """Focus states whose EVERY issue is read, in index order, whatever the screen (focus.every_issue; scope_order.py
    --every-issue; owner 2026-12-11: Kansas)."""
    f = (src or {}).get("focus") or {}
    return frozenset(f.get("every_issue") or ()) if f.get("read_all") else frozenset()


# Dead decades: monthly only (owner, 2026-12-13: "One a month, then, will do"; notes/dead_decades.md). In a read-all or
# every-issue focus state, a paper-decade the screen did not open (closed, or "extend": its extra runs read or being
# read without a local market, _STUCK included) reads only its monthly layers (index layers 1-3, plus layer 0 samples
# and its extension runs); the weekly fill (layers 4-5) and the every-issue extra layers (6-7) are offered only once
# the decade is open (a place-checked local report: PLACE_CHECK). Measured on the dead decades read so far: saves a
# quarter of their reads and loses 2-3% of their local lines. Kept: the AUDIT_EVERY audit issues and prepared issues
# (prepared_ok: pre-located with a good local region). Undecided ("pending") decades are unchanged. Set
# DEAD_DECADE_MONTHLY_ONLY = False to read every in-scope paper-week of dead decades again (read all, 2026-12-11).
DEAD_DECADE_MONTHLY_ONLY = True
DEAD_WEEKLY_LAYERS = ("4", "5", "6", "7")


# Rail window (owner, 2026-12-13: read the years around each town's railroad arrival first, "We need a before period";
# scripts/markets/rail_window.py, notes/rail_window.md): the monthly-sample rows (screen samples and month_rank 0) of a
# paper's window [rail_lo - 15, rail_hi + 10] carry an index column `rail` (R1 one issue per paper-year, R2 quarterly,
# R3 monthly) and sit at the front of the index. Such a row is read in index order whatever its paper-decade's screen
# says (pending, extend, closed): the before period is mostly decades the screen would close, and their absence of a
# market is itself a result. Fall-backs are not marked (they keep the screen's rules), and the window holds monthly
# rows only, which DEAD_DECADE_MONTHLY_ONLY never held. Set RAIL_WINDOW = False to treat them as ordinary rows again.
RAIL_WINDOW = True
RAIL_WINDOW_LAYERS = ("R1", "R2", "R3")


def rail_window_row(r):
    """True for a rail-window row (index column rail) while RAIL_WINDOW is on."""
    return RAIL_WINDOW and r.get("rail") in RAIL_WINDOW_LAYERS


def dead_week_held(src, eras, era, tid, layer):
    """True if DEAD_DECADE_MONTHLY_ONLY holds back this row (index layer `layer`) of a read-all / every-issue focus
    state: a weekly or every-issue row of a decade that is closed or extending, not one of its extension runs, not an
    audit issue (screen_audit), not prepared (prepared_ok)."""
    if not DEAD_DECADE_MONTHLY_ONLY or layer not in DEAD_WEEKLY_LAYERS or src is None:
        return False
    st = eras.get(era)
    if st not in ("closed", "extend"):
        return False                  # open, pending (sample still being read) or no screen: as before
    if st == "extend" and tid in extension_ids(src, era):
        return False                  # a closing era's next run
    if screen_audit(tid):
        return False
    if prepared_ok(src, tid):
        _SKIP_SCREEN[tid] = bulk_scores().get(issue_root(tid))
        return False
    return True


# ---- update cadence of a daily paper-decade (every-issue states; owner 2026-12-11) ----
SCHEDULE_RE = re.compile(r"\b(corrected|revised|reported|changed)\s+(daily|weekly|semi-weekly|every\s+\w+|each\s+\w+)"
                         r"|\b(daily|weekly)\s+(market|price|quotation)s?\b", re.I)


def _price_sig(rep):
    """{(commodity, grade, side): price text} of one local report's legible rows, normalised."""
    norm = lambda x: re.sub(r"\s+", " ", str(x or "")).strip().lower()
    return {(norm(r.get("commodity_text")), norm(r.get("grade_text")), norm(r.get("side"))): norm(r.get("price_text"))
            for r in rep.get("rows") or [] if r.get("legible", True) and r.get("price_text")}


def decide_cadence(readings):
    """The update cadence of a daily paper-decade from its probe (consecutive issues, in date order). readings: one
    entry per probe issue: None if not read yet, else its issue.json dict. Returns (cadence, printed schedule):
      "pending"  a probe issue is not read yet;
      "daily"    some local price differs between two consecutive issues that both print it, or a heading says daily;
      "weekly"   at least two consecutive issues print local prices and every price they share is the same (the
                 report is reprinted between updates), or a heading says weekly / every <day> and none changed;
      "unknown"  too few probe issues print local prices to tell.
    printed schedule: the first heading/note phrase like "corrected weekly", "corrected every Friday", or ""."""
    if any(r is None for r in readings):
        return "pending", ""
    sigs, sched = [], ""
    for d in readings:
        reps = [r for r in ((d or {}).get("reports") or [])
                if not r.get("distant") and r.get("report_type") != "securities"]
        sig = {}
        for r in reps:
            sig.update(_price_sig(r))
            if not sched:
                for t in (r.get("heading"), r.get("note"), r.get("date_text"), r.get("source_text")):
                    m = SCHEDULE_RE.search(str(t or ""))
                    if m:
                        sched = m.group(0).lower()
                        break
        sigs.append(sig)
    compared = changed = 0
    for a, b in zip(sigs, sigs[1:]):
        common = set(a) & set(b)
        if common:
            compared += 1
            changed += any(a[k] != b[k] for k in common)
    if changed or "daily" in sched:
        return "daily", sched
    if compared or "weekly" in sched or "every" in sched or "each" in sched:
        return ("weekly", sched) if compared or sched else ("unknown", sched)
    return "unknown", sched


_CADENCE = {}


def cadence_status(src):
    """{era: (cadence, printed schedule)} for the daily paper-decades of the every-issue states, from their probe
    readings (focus.probes; decide_cadence). Once per process."""
    if "c" in _CADENCE:
        return _CADENCE["c"]
    probes = ((src or {}).get("focus") or {}).get("probes") or {}
    pfx = (src or {}).get("id_prefix", "ML")
    ids = {e: [f"{pfx}_{e.split(':')[0]}_{de[:8]}e{int(de[8:])}" for de in ds] for e, ds in probes.items()}
    done = [t for ts in ids.values() for t in ts if (WT / "done" / f"{t}.json").exists()]
    texts = {}
    paths = [WT / "results" / src["type"] / t / "issue.json" for t in done] if done else []
    for i, txt in QV.iter_texts(paths):
        try:
            texts[done[i]] = json.loads(txt) if txt else {}
        except ValueError:
            texts[done[i]] = {}
    out = {e: decide_cadence([texts.get(t) for t in ts]) for e, ts in ids.items()}
    _CADENCE["c"] = out
    return out


def every_issue_state(src, r, tid):
    """screen_state for a row of an every-issue state: None (read in index order) or "gate". Layer 7 (a daily
    paper-decade's other days) waits for a "daily" cadence; a daily decade's month fall-back (layers 1-3, month_rank
    1/2) keeps the fall-back rule."""
    e0 = (r.get("era") or "").removeprefix("m:")
    lay = r.get("layer")
    if lay == "7":
        return None if cadence_status(src).get(e0, ("",))[0] == "daily" else "gate"
    if lay in ("1", "2", "3") and r.get("month_rank") in ("1", "2") and \
            e0 in (((src or {}).get("focus") or {}).get("probes") or {}):
        return None if cadence_status(src).get(e0, ("",))[0] == "daily" or _fallback_due(src, tid) else "gate"
    return None


def state_of_lccn(src, lccn):
    return (titles_of(src).get(lccn) or {}).get("state", "")


def read_all_row(src, r):
    """True for an in-scope row (layers 1-5) of a read-all focus state."""
    ra = read_all_states(src)
    return bool(ra) and r.get("layer") in READ_ALL_LAYERS and state_of_lccn(src, r.get("lccn", "")) in ra


def screen_state(r, eras, tid, src=None):
    """What the paper-decade screen does with this row now: None (read in the source's order), "later"
    (deprioritised: the decade's sample and extra runs showed no local market; read after all open work), "focus"
    (an in-scope row of a read-all focus state in a decade that is not open: read after the focus states' open work,
    before every other state; READ_ALL_LAYERS) or "gate"
    (held back: a non-sample issue of a decade still being sampled, or outside the monthly sample, other than a due
    fall-back). A prepared issue (prepared_ok) is never held or deprioritised by its decade's state."""
    if r.get("screen") != "0":
        return None
    if rail_window_row(r):
        return None                   # the years around the town's railroad: read whatever the screen (RAIL_WINDOW)
    if src is not None and every_issue_states(src) and \
            state_of_lccn(src, r.get("lccn", "")) in every_issue_states(src):
        if dead_week_held(src, eras, (r.get("era") or "").removeprefix("m:"), tid, r.get("layer")):
            return "gate"             # a dead decade's weekly / extra layers wait for a find (DEAD_DECADE_MONTHLY_ONLY)
        return every_issue_state(src, r, tid)    # every issue of this state (focus.every_issue; dailies: cadence)
    era = r.get("era") or ""
    if src is not None and eras.get(era.removeprefix("m:")) == "extend" and tid in extension_ids(src, era.removeprefix("m:")):
        return None                   # a closing era's next run (in the monthly sample or not): read before skipping it
    if r.get("layer") in WEEK_FILL_LAYERS and eras.get(era.removeprefix("m:")) == "open":
        return None                   # weekly fill of a focus state (scope_order.py --weekly) in an open decade
    ra = src is not None and read_all_row(src, r)
    if ra and r.get("layer") in WEEK_FILL_LAYERS:
        if dead_week_held(src, eras, era.removeprefix("m:"), tid, r.get("layer")):
            return "gate"             # a dead decade: monthly layers only until a find (DEAD_DECADE_MONTHLY_ONLY)
        return "focus"                # read all: weekly fill of a focus state in a decade not (yet) open
    if era.startswith("m:"):          # not the month's issue (monthly sample: scope, not the screen)
        if r.get("month_rank") not in ("1", "2") or not (src and _fallback_due(src, tid)):
            return "gate"
        era = era[2:]
    st = eras.get(era)
    if st == "open":
        return None
    if src is not None and prepared_ok(src, tid):
        _SKIP_SCREEN[tid] = bulk_scores().get(issue_root(tid))
        return None                   # pre-located with a good local region: past the screen
    if ra:
        return "focus"                # read all: a focus state's monthly issue in an undecided or closed decade
    if st == "closed" or era in _STUCK:
        return None if screen_audit(tid) else "later"
    return "gate"


def _gated(r, eras, tid, src=None):
    """True if the screen holds this row back now (screen_state "gate"; deprioritised rows are not held)."""
    return screen_state(r, eras, tid, src) == "gate"


def screen_split(tids):
    """Of the given task ids: (those the paper-decade screen holds back now, those it deprioritises). Works from the
    ids alone: <PREFIX>_<lccn>_<YYYYMMDD>e<ed>."""
    out, later = set(), set()
    for _, src in load_sources():
        if not src.get("screen"):
            continue
        pfx = src.get("id_prefix", "AP") + "_"
        mine = [t for t in tids if t.startswith(pfx)]
        if not mine:
            continue
        eras = era_status(src)
        sample = {_source_tid(r, 1, src) for r in _screen_rows(src)}
        chk = check_ids()
        for t in mine:
            base = issue_root(t)
            if t.endswith("_R") and base in chk:
                continue    # a Claude re-read of a non-Claude reading is always read
            parts = base.split("_")
            if base in sample or len(parts) < 3:
                continue
            if parts[1] in portal_ids():
                continue    # a portal issue (markets_portal.json): pre-screened by its own OCR, read in its order
            era = f"{parts[1]}:{int(parts[2][:4]) // 10 * 10}"
            row = {"screen": "0", "era": era}
            plan = _month_plan(src)
            if RAIL_WINDOW and base in plan.get("rail", ()):
                continue                # a rail-window row: read whatever the screen (RAIL_WINDOW)
            if base in plan.get("fill", ()) and eras.get(era) == "open":
                continue                # weekly fill in an open decade (WEEK_FILL_LAYERS)
            lay = plan.get("week_layer", {}).get(base)
            if lay and (state_of_lccn(src, parts[1]) in every_issue_states(src) or (
                    read_all_states(src) and state_of_lccn(src, parts[1]) in read_all_states(src))) and \
                    dead_week_held(src, eras, era, base, lay):
                out.add(t)              # a dead decade's weekly / extra layers (DEAD_DECADE_MONTHLY_ONLY)
                continue
            if state_of_lccn(src, parts[1]) in every_issue_states(src):
                lay7 = plan.get("layer7", ())
                if base in lay7 or (base in plan["tid"] and plan["tid"][base][1]):
                    ev = {"era": era, "lccn": parts[1], "layer": "7" if base in lay7 else "1",
                          "month_rank": "" if base in lay7 else str(plan["tid"][base][1])}
                    if every_issue_state(src, ev, base) == "gate":
                        out.add(t)
                continue                # every issue of this state (focus.every_issue)
            ra = read_all_states(src) and state_of_lccn(src, parts[1]) in read_all_states(src)
            if ra and base in plan.get("fill", ()):
                continue                # read all: weekly fill of a focus state, whatever its decade (READ_ALL_LAYERS)
            if plan["tid"]:
                if base not in plan["tid"]:
                    if not (eras.get(era) == "extend" and base in extension_ids(src, era)):
                        out.add(t)      # outside the monthly sample: never read (unless a closing era's next run)
                    continue
                rk = plan["tid"][base][1]
                row = {"screen": "0", "era": era if rk == 0 else "m:" + era, "month_rank": str(rk)}
                if ra:
                    row.update(lccn=parts[1], layer="1")   # a monthly-layer row of a read-all focus state
            st = screen_state(row, eras, base, src)
            if st == "gate":
                out.add(t)
            elif st == "later":     # ("focus": read now, like any open task)
                later.add(t)
    return out, later


def screen_blocked(tids):
    """Of the given task ids, those the paper-decade screen holds back now (screen_split)."""
    return screen_split(tids)[0]


def _own_first_reading(tid, who):
    """True for a second reading (<id>_R) of an issue this person read first: it must go to someone else."""
    return tid.endswith("_R") and slug((read_json(WT / "done" / f"{tid[:-2]}.json") or {}).get("who", "")) == slug(who)


def reread_kind(tid):
    """What a second reading (<id>_R) is for, or None for a first reading:
      "check"  a Claude re-read that clears or measures a reading: the issue is in checks/ (a non-Claude model's
               reading picked by trial_check), or a source's replicate_every accuracy replicate. Read by the Opus
               lean reader (single_reader.py), so clearance stays measured against Opus.
      "rescue" a re-read of a first reading that failed or came back empty: requeue_failed_screen.txt (empty on the
               OCR alone while the Haiku screen failed, or submitted as read but never read) and reopen.json (empty
               issues of closed decades where the all-page re-screen found a local page); or of a single-shot
               reading made with the old crops (REQUEUE_CROP). Read like a first reading (the single-shot reader:
               Sonnet, or Codex's single shot), and it replaces the first reading in the panel
               (commodities.superseding_rereads). checks/ wins when both apply."""
    if not tid.endswith("_R"):
        return None
    base = tid[:-2]
    if (WT / "checks" / base).exists():
        return "check"
    return "rescue" if base in reopened_hits() else "check"


def check_ids():
    """Issues read by a non-Claude model that a Claude session must read again (<id>_R) to check the model."""
    d = WT / "checks"
    # also the issues where the closed-decade re-screen found a local page (reopened_hits): read again (<id>_R)
    return ({p.name for p in d.iterdir()} if d.exists() else set()) | reopened_hits()


def source_candidates(src, taken, done_ids, k, checks=frozenset(), allow_r=True, who=None, rows=None):
    """The first k tasks in the source's order that nobody has claimed or finished. A replicate (<id>_R, a second
    reading for accuracy checks) is offered for every Nth finished task, and for every issue in checks/ (read by a
    non-Claude model and picked for checking) to Claude sessions only (allow_r). rows: only these index rows
    (default: the whole index). Rows the screen deprioritises (screen_state "later") come after every other row;
    their task ids are added to _LATER. Rows of a read-all focus state in a decade that is not open (screen_state
    "focus") wait until the walk leaves the focus states' rows (the first row of another state), then come first."""
    if src.get("kind") == "pages":
        return page_candidates(src, taken, done_ids, k, allow_r, who, rows)
    out, n, every = [], int(src.get("pages_per_task", 2)), int(src.get("replicate_every", 0))
    ra = read_all_states(src)
    focus_wait = []           # screen_state "focus" rows, offered once the focus states' rows are passed
    eras = era_status(src) if src.get("screen") else None
    rows = _source_rows(src) if rows is None else rows
    if src.get("type") == "market_local":
        rows = defer_noncommercial(rows, eras, src)     # non-commercial papers' undecided/closed decades last
    later = []
    for r in rows:
        if focus_wait and state_of_lccn(src, r.get("lccn", "")) not in ra:
            for fr in focus_wait:   # past the focus states: their undecided and closed decades' rows first
                if _row_cands(src, fr, taken, done_ids, checks, allow_r, who, n, every, out, k):
                    return out
            focus_wait = None       # (flushed: later "focus" rows, e.g. non-commercial papers, are read in place)
        if eras is not None:
            st = screen_state(r, eras, _source_tid(r, 1, src), src)
            if st == "gate":
                continue   # this paper-era's sample has not shown a local market yet: don't read the rest yet
            if st == "later":
                later.append(r)     # the decade's sample and runs were empty: read after all open work
                continue
            if st == "focus" and focus_wait is not None:
                focus_wait.append(r)
                continue
        if _row_cands(src, r, taken, done_ids, checks, allow_r, who, n, every, out, k):
            return out
    for fr in focus_wait or ():
        if _row_cands(src, fr, taken, done_ids, checks, allow_r, who, n, every, out, k):
            return out
    for r in later:
        m = len(out)
        done_ = _row_cands(src, r, taken, done_ids, checks, allow_r, who, n, every, out, k)
        _LATER.update(c[0] for c in out[m:])
        if done_:
            break
    return out


def _row_cands(src, r, taken, done_ids, checks, allow_r, who, n, every, out, k):
    """Append the open tasks of one index row to out (source_candidates); True once out holds k."""
    npg = int(r["n_pages"])
    step = n if n > 0 else max(npg, 1)   # pages_per_task 0 = the whole issue in one task
    only = portal_pages(r)
    for first in range(1, npg + 1, step):
        tid = _source_tid(r, first, src)
        cand = None
        if tid not in taken:
            cand = tid
        elif allow_r and tid in done_ids and tid + "_R" not in taken and (tid in checks or (
                every and int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % every == 0)):
            cand = tid + "_R"
            if who and slug((read_json(WT / "done" / f"{tid}.json") or {}).get("who", "")) == slug(who):
                cand = None     # a second reading must be by someone else, not by whoever read it first
        if cand:
            out.append((cand, r, only or list(range(first, min(first + step, npg + 1)))))
            if len(out) >= k:
                return True
    return False


# ---- "pages" sources (printed tables and trade-journal pages: stat_table, news_items; notes/table_queue.md) ----
# A source with "kind": "pages" lists its tasks one per index row (scripts/stat_tables/build_tasks.py TASK_COLUMNS:
# task_id, tier, archive_id, leaf, image URLs, hint ...), not one per newspaper issue. Tiers are strict: candidates
# come from the first tier that still has an open task (and the next ones only to fill k), so a batch claim's wide
# random window never reaches a later tier while an earlier one has open work (owner's priority order).
def page_candidates(src, taken, done_ids, k, allow_r=True, who=None, rows=None):
    """The first k open tasks of a "pages" source, in index order, tier by tier: the candidate list stops at the end
    of a tier once it holds any task. Replicates (<id>_R) of every replicate_every-th finished task are offered in
    place, to someone other than the first reader."""
    out, every, tier = [], int(src.get("replicate_every", 0)), None
    for r in (_source_rows(src) if rows is None else rows):
        t = str(r.get("tier", ""))
        if out and t != tier:
            break
        tier = t
        tid = r["task_id"]
        cand = None
        if tid not in taken:
            cand = tid
        elif allow_r and every and tid in done_ids and tid + "_R" not in taken and \
                int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % every == 0:
            cand = tid + "_R"
            if who and slug((read_json(WT / "done" / f"{tid}.json") or {}).get("who", "")) == slug(who):
                cand = None
        if cand:
            out.append((cand, r, None))
            if len(out) >= k:
                break
    return out


PAGE_PARAM_KEYS = ("source_id", "family", "state", "years", "title", "archive_id", "image_url", "image_alt", "ocr_url",
                   "hint")


def materialize_page(name, src, cand):
    """materialize() for a "pages" source: the params come from the index row itself."""
    tid, r, _ = cand
    P = {"task_id": tid, "type": src["type"], "instructions_version": src.get("instructions_version", "v1"),
         "replicate_of": tid[:-2] if tid.endswith("_R") else None, "source": name,
         **{k: r.get(k, "") for k in PAGE_PARAM_KEYS}, "leaf": int(r["leaf"]), "tier": int(r.get("tier") or 0)}
    if r.get("states"):
        P["states"] = [x for x in r["states"].split(";") if x]
    if r.get("params_json"):        # further params of the type (bluebook_routes: leaves, extra_leaves, year ...)
        P.update({k: v for k, v in json.loads(r["params_json"]).items() if k not in ("task_id", "type", "replicate_of")})
    (WT / "tasks" / "params").mkdir(parents=True, exist_ok=True)
    (WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
    pf = f"tasks/params/{tid}.json"
    (WT / pf).write_text(json.dumps(P, indent=1))
    row = {"task_id": tid, "type": src["type"], "status": "ready", "priority": str(src.get("priority", 7)),
           "est_minutes": str(r.get("est_minutes") or src.get("est_minutes_per_page", 30)),
           "params": json.dumps({"file": pf}), "source": name}
    (WT / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(row, indent=1))
    return row


_TABLE_VALIDATOR = []


def table_validator():
    """scripts/stat_tables/validate.py (the stat_table / news_items checks), loaded by path once."""
    if not _TABLE_VALIDATOR:
        import importlib.util
        spec = importlib.util.spec_from_file_location("stat_tables_validate",
                                                      ROOT / "scripts" / "stat_tables" / "validate.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _TABLE_VALIDATOR.append(m)
    return _TABLE_VALIDATOR[0]


TABLE_TYPES = ("stat_table", "news_items")
# page task types read from images with their own module (validate on <results>/<module OUT_NAME>):
# bluebook_routes (routes.json), coop_cards (cards.json: NARA T947 co-op record cards, work/types/coop_cards.md)
PAGE_TASK_MODULES = {"bluebook_routes": ("maps", "bluebook_tasks.py"), "coop_cards": ("coops", "coop_tasks.py")}
PAGE_TASK_TYPES = tuple(PAGE_TASK_MODULES)
_PAGE_MOD = {}


def page_task_module(ttype="bluebook_routes"):
    if ttype not in _PAGE_MOD:
        import importlib.util
        sub, fn = PAGE_TASK_MODULES[ttype]
        spec = importlib.util.spec_from_file_location(f"{fn[:-3]}_q", ROOT / "scripts" / sub / fn)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _PAGE_MOD[ttype] = m
    return _PAGE_MOD[ttype]


def table_check(ttype, tid, results):
    """[] if the results of a stat_table / news_items / bluebook_routes / coop_cards task pass the validator (or the type has
    none), else the problems to print. The task's own params (tasks/params/<id>.json) give the leaf and states to
    check."""
    if ttype in PAGE_TASK_TYPES:
        m = page_task_module(ttype)
        P = read_json(WT / "tasks" / "params" / f"{tid}.json")
        if not P:
            return []
        f = Path(results) / m.OUT_NAME
        if not f.exists():
            return [f"{f} was not written"]
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            return [f"{f} is not valid JSON: {e}"]
        return m.validate(P, d)
    if ttype not in TABLE_TYPES:
        return []
    params = read_json(WT / "tasks" / "params" / f"{tid}.json") or {"task_id": tid}
    errs, _, _ = table_validator().validate(ttype, results, params)
    return errs


# ---- portal issues (newspaper sites outside Chronicling America; tasks/sources/markets_portal.json) ----
# The portal source's index rows name the pages whose images are staged on Hugging Face (column "pages", e.g. "2,3":
# the pages where the portal's own OCR showed a market region; scripts/portal/reading_stage.py). A task holds only
# those pages, each marked "portal" (site) with its source address; no loc.gov request is ever made for them
# (feeder.py pre_one, fetch_page_tiles.py --zoom). Same type (market_local), prompts and output as CA issues.


def portal_pages(r):
    """The staged page_seqs of a portal index row ([] for a Chronicling America row)."""
    return [int(x) for x in (r.get("pages") or "").split(",") if x.strip()]


def portal_ids():
    """The title ids of the portal sources (their task ids look like CA's, ML_<id>_<date>e<ed>, but the CA source's
    paper-decade screen does not apply to them)."""
    if "ids" not in _PORTAL:
        _PORTAL["ids"] = frozenset(k for _, s in load_sources() if s.get("portal") for k in titles_of(s))
    return _PORTAL["ids"]


_PORTAL = {}


def merge_after(parts):
    """Candidates of several sources, in claim order. parts: [(name, src, [item])], an item's third field the candidate
    (tid, row, pages) and its fourth, if any, True for a candidate of a preferred batch (claim --prefer). A source with
    "after": {"source": <name>, "states": [...]} (the portal source: right after Chronicling America's Nebraska rows;
    owner 2026-12-12) is ordered by state, whatever the preference: in the target source's preferred candidates and
    again in its other ones, the target's candidates whose paper is in those states come first, then this source's
    candidates of that kind (preferred or not), then the target's others (each part keeps its own order). Every other
    source keeps its place, and without such a source every list is unchanged.
    Before (main 0fa80d8ab93), the portal candidates went before the target's first non-preferred candidate outside
    those states: once the feeders' --prefer list held the portal batches, they sorted after all 2,000 preferred CA
    candidates of the claim window (live queue, 2026-12-12: first portal candidate 2,000th of the preferred ones, out
    of every claim's view), and claims moved on to other states when the Nebraska CA issues ran out.
    Several sources may follow the same target (markets_portal after Nebraska, markets_portal_unt after the five focus
    states): each is placed in turn, and a candidate already placed is judged by its own source's paper state (a
    Nebraska portal issue stays among the target's Nebraska candidates when the next source is placed)."""
    names = {n for n, _, _ in parts}
    out = {n: list(items) for n, _, items in parts}
    order = [n for n, s, _ in parts if not ((s.get("after") or {}).get("source") in names)]
    pref = lambda it: bool(len(it) > 3 and it[3])
    for n, s, items in parts:
        aft = s.get("after") or {}
        tgt = aft.get("source")
        if tgt not in names:
            continue
        sts = set(aft.get("states") or ())
        lst, res = out[tgt], []
        ins = lambda it: state_of_lccn(it[1], it[2][1].get("lccn", "")) in sts     # it[1]: the candidate's own source
        for p in (True, False):         # the preferred window, then the others (claim_one: every candidate)
            tl = [it for it in lst if pref(it) == p]
            res += [it for it in tl if ins(it)] + [it for it in items if pref(it) == p] + [it for it in tl if not ins(it)]
        out[tgt] = res
    return [it for n in order for it in out[n]]


def prefer_batches(a):
    """claim --prefer: LoC batch names (comma/space separated, or a file of them) whose issues are claimed first.
    market_local feeders pass the batches already pre-located from bulk OCR (data/markets/bulk_regions/), which
    pre-locate without the LoC lookups and per-page ALTO fetches."""
    v = (getattr(a, "prefer", None) or "").strip()
    if v and os.path.isfile(v):
        v = Path(v).read_text(encoding="utf-8")
    return frozenset(x.lstrip("!") for x in re.split(r"[\s,]+", v) if x.lstrip("!"))


def prefer_first(a):
    """The --prefer batches marked "!" (the feeder marks those whose page images are staged on Hugging Face): their
    issues sort before the other preferred ones."""
    v = (getattr(a, "prefer", None) or "").strip()
    if v and os.path.isfile(v):
        v = Path(v).read_text(encoding="utf-8")
    return frozenset(x[1:] for x in re.split(r"[\s,]+", v) if x.startswith("!") and len(x) > 1)


_PREFER_ROWS = {}


def _prefer_rows(src, batches, first=frozenset()):
    """The index rows of the given batches, in index order (one scan of the index per process, about 6 s); rows of
    the `first` batches (prefer_first) before the others, each in index order."""
    key = (src.get("index"), batches, first)
    if key not in _PREFER_ROWS:
        rows = [r for r in _source_rows(src) if r.get("batch") in batches]
        _PREFER_ROWS[key] = sorted(rows, key=lambda r: r.get("batch") not in first) if first else rows
    return _PREFER_ROWS[key]


def materialize(name, src, cand):
    """Write the task's params and its row (tasks/virtual/<id>.json) so the rest of the queue treats it like any task."""
    if src.get("kind") == "pages":
        return materialize_page(name, src, cand)
    tid, r, pages = cand
    ti = titles_of(src).get(r["lccn"], {})
    date = r["date"]
    P = {"task_id": tid, "type": src["type"], "instructions_version": src.get("instructions_version", "v2"),
         "replicate_of": tid[:-2] if tid.endswith("_R") else None, "source": name,
         "pages": [{"page_id": f"{r['lccn']}_{r['dateed'][:8]}_e{int(r['edition'])}_s{k:02d}", "lccn": r["lccn"],
                    "paper": ti.get("title", ""), "place": ti.get("city", ""), "state": ti.get("state", ""),
                    "pub_date": date, "edition": int(r["edition"]), "page_seq": k, "issue_n_pages": int(r["n_pages"]),
                    "batch": r.get("batch", ""), "reel": r.get("reel", ""), "resolve": True} for k in pages]}
    if portal_pages(r):     # a portal issue: images only from Hugging Face; where it comes from, for the results
        urls = dict(zip(portal_pages(r), (r.get("page_src") or "").split("|")))
        for pg in P["pages"]:
            pg.update(resolve=False, portal=r.get("site", ""), source_url=urls.get(pg["page_seq"], ""))
        P["portal"] = {"site": r.get("site", ""), "title_id": r["lccn"], "source_title": ti.get("source_title", ""),
                       "source_title_id": ti.get("source_title_id", ""), "host": ti.get("host", ""),
                       "pub_date": date, "pages": [pg["page_seq"] for pg in P["pages"]]}
    if tid.endswith("_R"):
        P["reread"] = reread_kind(tid)      # "check" (Opus lean reader) or "rescue" (single-shot reader)
    (WT / "tasks" / "params").mkdir(parents=True, exist_ok=True)
    (WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
    pf = f"tasks/params/{tid}.json"
    (WT / pf).write_text(json.dumps(P, indent=1))
    row = {"task_id": tid, "type": src["type"], "status": "ready", "priority": str(src.get("priority", 5)),
           "est_minutes": str(int(src.get("est_minutes_per_page", 45)) * len(pages)), "params": json.dumps({"file": pf}),
           "source": name}
    if tid in _SKIP_SCREEN and not tid.endswith("_R"):
        row["skip_screen"] = _SKIP_SCREEN[tid]   # claimable only by its bulk score: counted in status (skip_screen)
    (WT / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(row, indent=1))
    return row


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
        return claim_state(c)
    return t["status"]  # ready | held


def claim_state(c):
    """"claimed" or "stale" for a claim record: stale STALE_HOURS after its last heartbeat, or, if it was never
    heartbeated, STALE_UNWORKED_HOURS after it was claimed; an adv_fetch claim ADV_FETCH_STALE_MIN minutes after
    either."""
    hb = c.get("heartbeat")
    age = (now() - dt.datetime.fromisoformat(hb or c["claimed_at"])).total_seconds() / 3600
    if c.get("type") == "adv_fetch":    # a fetch holds one of the few server slots: it expires in minutes, not hours
        return "claimed" if age * 60 < ADV_FETCH_STALE_MIN else "stale"
    return "claimed" if age < (STALE_HOURS if hb else STALE_UNWORKED_HOURS) else "stale"


def claim_cap(a):
    """The most open market_local claims one MACHINE may hold (claim --lanes N: max(CLAIM_CAP_MIN, 4 N), else
    CLAIM_CAP_DEFAULT; QUEUE_CLAIM_CAP overrides). Owner, 2026-12-11: one person held 7,000+ open claims.
    The person's own limit (person_cap) is the sum of this over their active machines."""
    if os.environ.get("QUEUE_CLAIM_CAP"):
        return int(os.environ["QUEUE_CLAIM_CAP"])
    lanes = getattr(a, "lanes", None)
    return max(CLAIM_CAP_MIN, 4 * int(lanes)) if lanes else CLAIM_CAP_DEFAULT


def claim_machine(c):
    """The machine a claim record belongs to: its "machine" (machine_id(), recorded by claim and heartbeat since
    2026-12-13), else, for older records, "s:<session>" (one pseudo-machine per session id)."""
    return c.get("machine") or "s:" + str(c.get("session") or "unknown")


def open_claims_by_machine(who, type_="market_local"):
    """{machine: {"n": open claims, "last": latest claim or heartbeat (datetime), "cap": the cap it claimed with}}
    of this person's open (not finished, not stale) claims of this type."""
    ps = [p for p in (WT / "claims").glob("*.json") if not (WT / "done" / p.name).exists()] \
        if (WT / "claims").is_dir() else []
    out = {}
    for c in read_jsons(ps):
        if not (isinstance(c, dict) and c.get("type") == type_ and slug(c.get("who", "")) == slug(who)):
            continue
        try:
            if claim_state(c) != "claimed":
                continue
            t = max(dt.datetime.fromisoformat(x) for x in (c.get("claimed_at"), c.get("heartbeat")) if x)
        except (KeyError, ValueError, TypeError):
            continue
        m = out.setdefault(claim_machine(c), {"n": 0, "last": t, "cap": 0})
        m["n"] += 1
        m["last"] = max(m["last"], t)
        try:
            m["cap"] = max(m["cap"], int(c.get("cap") or 0))
        except (TypeError, ValueError):
            pass
    return out


def person_cap(own_cap, by_machine, me):
    """The person's cap: this machine's own cap plus that of each other machine of theirs that claimed or heartbeated
    in the last CLAIM_ACTIVE_MIN minutes (its recorded cap, else CLAIM_CAP_MIN), at most CLAIM_CAP_PERSON_MAX.
    Claims of machines gone quiet (a lost state, a stopped feeder) still count against it: that is the hoarding the
    cap is for (2026-12-11). A person with one machine gets exactly the machine's cap, as before 2026-12-13."""
    cut = now() - dt.timedelta(minutes=CLAIM_ACTIVE_MIN)
    others = sum(x["cap"] or CLAIM_CAP_MIN for m, x in by_machine.items() if m != me and x["last"] >= cut)
    return min(CLAIM_CAP_PERSON_MAX, own_cap + others)


def capped_batch(a, n):
    """claim: n cut to what the open-claim caps leave, for market_local: this machine's (claim_cap; its own open
    claims) and the person's (person_cap; all their open claims). 0 (with a CLAIM CAP line and an empty task list
    printed, and the hit counted for the next done record: note_cap_hit) when either is reached.
    Before 2026-12-13 one machine's cap was the PERSON's: a volunteer's four x6/x10 machines shared ~60 open claims
    (~15 each) while each feeder's read-ahead wants 30-34, starving the small-lane machines."""
    if a.type != "market_local" or getattr(a, "pilot", False):
        return n
    me, cap = machine_id(), claim_cap(a)
    by = open_claims_by_machine(a.who)
    mine, held = by.get(me, {}).get("n", 0), sum(x["n"] for x in by.values())
    pcap = person_cap(cap, by, me)
    a.claim_cap_m = cap                 # recorded in the claim records ("cap"): other machines' person_cap reads it
    if mine >= cap or held >= pcap:
        what = (f"this machine holds {mine} open market_local claims (machine cap {cap})" if mine >= cap else
                f"{a.who} holds {held} open market_local claims on {len(by)} machine(s) (person cap {pcap})")
        print(f"CLAIM CAP: {what}; finish or release some first (claims never worked on expire after "
              f"{STALE_UNWORKED_HOURS} hours)")
        print(json.dumps({"tasks": [], "n": 0, "cap": cap, "held": mine, "person_cap": pcap, "person_held": held}))
        note_cap_hit("machine" if mine >= cap else "person", cap, mine, pcap, held)
        return 0
    return min(n, cap - mine, pcap - held)


# CLAIM CAP hits are counted on the machine (CAP_HITS_FILE, no commit of their own) and recorded with its next
# finished task: done record field "claim_cap" {"hits", "since", "last", "scope", "cap", "held", "person_cap",
# "person_held"}; status.json activity people[].claim_cap_hits_24h sums them (2026-12-13: hits were only in each
# machine's feeder log).
CAP_HITS_FILE = Path(os.environ.get("QUEUE_CAP_HITS_FILE") or ROOT / "work" / "claim_cap_hits.json")


def note_cap_hit(scope, cap, held, pcap, pheld):
    try:
        h = json.loads(CAP_HITS_FILE.read_text(encoding="utf-8")) if CAP_HITS_FILE.exists() else {}
    except (OSError, ValueError):
        h = {}
    t = now().isoformat()
    h = {"hits": int(h.get("hits") or 0) + 1, "since": h.get("since") or t, "last": t, "scope": scope, "cap": cap,
         "held": held, "person_cap": pcap, "person_held": pheld}
    try:
        CAP_HITS_FILE.parent.mkdir(parents=True, exist_ok=True)
        CAP_HITS_FILE.write_text(json.dumps(h), encoding="utf-8")
    except OSError:
        pass


def pending_cap_hits():
    """The CLAIM CAP hits not yet recorded in a done record (note_cap_hit), or None."""
    try:
        h = json.loads(CAP_HITS_FILE.read_text(encoding="utf-8"))
        return h if isinstance(h, dict) and int(h.get("hits") or 0) > 0 else None
    except (OSError, ValueError, TypeError):
        return None


def clear_cap_hits(h):
    """After the done record holding h was pushed: keep only hits counted since (a claim in another lane)."""
    if not h:
        return
    cur = pending_cap_hits()
    try:
        if not cur or int(cur["hits"]) <= int(h["hits"]):
            CAP_HITS_FILE.unlink()
        else:
            CAP_HITS_FILE.write_text(json.dumps({**cur, "hits": int(cur["hits"]) - int(h["hits"]),
                                                 "since": h.get("last") or cur.get("since")}), encoding="utf-8")
    except (OSError, ValueError, KeyError):
        pass


# ------------------------------------------------------------------ adv_fetch: the Advantage Archives fetch, shared out
# Owner, 2026-12-13: Iowa alone was 16 days of fetching for one client, so the fetch of the older Advantage platform
# (*.advantage-preservation.com, every host one server) is split among volunteers' machines. A task is one host and a
# block of title-months (scripts/portal/adv_fetch.py builds the blocks; `adv-publish` puts them on queue-state as
# adv_fetch/blocks.jsonl.gz, read only by `claim --type adv_fetch`, never by other claims). Rules, all here, so every
# client (volunteers' workers and the GitHub Actions job) obeys them alike:
#   * at most ADV_FETCH_CAP open adv_fetch claims at once, across everyone: a claim takes one of ADV_FETCH_CAP slots
#     (adv_fetch/slots/<k>.json); two machines writing the same slot conflict on push, so the cap holds under races;
#   * one open claim per host (adv_fetch/hosts/<host>.json, the same way);
#   * a claim not heartbeated for ADV_FETCH_STALE_MIN minutes expires (claim_state), freeing its slot and host;
#   * a 429, 503, slow answer or refusal (`adv-signal`) releases the claim and pauses every claim (adv_fetch/pause.json)
#     for ADV_PAUSE_BASE_MIN minutes, doubling per further signal within ADV_PAUSE_RESET_H hours, at most
#     ADV_PAUSE_MAX_MIN; each signal is a line of adv_fetch/signals.csv. Refused claims (cap full, paused) are counted
#     like CLAIM CAP hits (note_cap_hit) and recorded with the machine's next done record ("claim_cap").
ADV_FETCH_CAP = int(os.environ.get("QUEUE_ADV_FETCH_CAP", "5"))   # global open adv_fetch claims: 5 clients at a fixed
# 3 s each = ~1.7 requests/s at the server (owner, 2026-12-13; was 3 = 1 req/s, the owner's 2026-12-12 limit)
ADV_FETCH_STALE_MIN = 45
ADV_PAUSE_BASE_MIN = 15
ADV_PAUSE_MAX_MIN = 360
ADV_PAUSE_RESET_H = 6
ADV_DIR = "adv_fetch"
ADV_HF_REPO = "captgouda24/newspaper-ads-data"    # where adv shards end up (portal/adv/); volunteers upload to their own
                                                  # dataset and adv_mirror.py copies (adv_fetch/pending -> mirrored)


def adv_pending_paths(tid, rec):
    """A finished adv_fetch task whose shards are on a volunteer's own HF dataset: adv_fetch/pending/<tid>.json (repo,
    path, sha256 of each file) for scripts/portal/adv_mirror.py. Returns the paths written ([] if nothing to mirror)."""
    repo = rec.get("shard_repo") or ""
    if rec.get("type") != "adv_fetch" or not rec.get("uploads") or not repo or repo == ADV_HF_REPO \
            or repo.startswith("local:"):
        return []
    (WT / ADV_DIR / "pending").mkdir(parents=True, exist_ok=True)
    (WT / ADV_DIR / "pending" / f"{tid}.json").write_text(json.dumps(
        {k: rec.get(k) for k in ("task_id", "who", "host", "done_at", "shard_repo", "shards", "uploads")}, indent=1))
    return [f"{ADV_DIR}/pending/{tid}.json"]


def adv_blocks():
    """The published blocks, in claim order: [{"task_id", "host", "group", "tier", "units": [...]}]."""
    import gzip
    f = WT / ADV_DIR / "blocks.jsonl.gz"
    if not f.exists():
        return []
    rows = [json.loads(l) for l in gzip.decompress(f.read_bytes()).decode().splitlines() if l.strip()]
    return [r for r in rows if r.get("task_id")]      # the first line is {"meta": ...}


def adv_live(tid):
    """The open claim record of adv_fetch task tid, or None (no claim, finished, or expired)."""
    if not tid or (WT / "done" / f"{tid}.json").exists():
        return None
    c = read_json(WT / "claims" / f"{tid}.json")
    try:
        return c if c and claim_state(c) == "claimed" else None
    except (KeyError, ValueError, TypeError):
        return None


def adv_pause():
    """The pause record if adv_fetch claims are paused now, else None."""
    p = read_json(WT / ADV_DIR / "pause.json")
    try:
        return p if p and dt.datetime.fromisoformat(p["until"]) > now() else None
    except (KeyError, ValueError, TypeError):
        return None


def adv_host_key(host):
    return slug(host.split(".")[0])


def claim_adv_fetch(a):
    """claim --type adv_fetch: one block, under the global cap, one claim per host, none while paused. Prints the
    claim ({"claimed", "params": {"host", "units", ...}}) or {"tasks": [], ...} with a CLAIM CAP / ADV PAUSE line."""
    for attempt in range(8):
        if attempt:
            time.sleep(random.uniform(0.5, 3.0))
            ensure_worktree()
        p = adv_pause()
        if p:
            print(f"ADV PAUSE: Advantage fetching is paused for everyone until {p['until']} ({p.get('reason', '')}); "
                  "try again then")
            print(json.dumps({"tasks": [], "n": 0, "paused_until": p["until"]}))
            note_cap_hit("adv_pause", ADV_FETCH_CAP, 0, ADV_FETCH_CAP, 0)
            return None
        slots = {k: read_json(WT / ADV_DIR / "slots" / f"{k}.json") or {} for k in range(ADV_FETCH_CAP)}
        live = {k: s for k, s in slots.items() if adv_live(s.get("task_id"))}
        if len(live) >= ADV_FETCH_CAP:
            print(f"CLAIM CAP: {len(live)} adv_fetch claims are open (global cap {ADV_FETCH_CAP}, all clients); "
                  f"try again later (claims expire {ADV_FETCH_STALE_MIN} minutes after their last heartbeat)")
            print(json.dumps({"tasks": [], "n": 0, "cap": ADV_FETCH_CAP, "held": len(live)}))
            note_cap_hit("adv_fetch", ADV_FETCH_CAP, len(live), ADV_FETCH_CAP, len(live))
            return None
        busy = {adv_host_key(s.get("host", "")) for s in live.values()}
        pick = None
        for b in adv_blocks():
            hk = adv_host_key(b["host"])
            if hk in busy or (WT / "done" / f"{b['task_id']}.json").exists() or adv_live(b["task_id"]):
                continue
            if adv_live((read_json(WT / ADV_DIR / "hosts" / f"{hk}.json") or {}).get("task_id")):
                continue
            pick = b
            break
        if pick is None:
            print("NO WORK OPEN (adv_fetch: every published block is finished, claimed, or on a host being fetched)")
            print(json.dumps({"tasks": [], "n": 0}))
            return None
        k = min(set(range(ADV_FETCH_CAP)) - set(live))
        tid, hk, t = pick["task_id"], adv_host_key(pick["host"]), now().isoformat()
        params = {k2: v for k2, v in pick.items() if k2 != "task_id"}
        rec = {"task_id": tid, "type": "adv_fetch", "who": a.who, "claimed_at": t, "session": session_id(),
               "main_commit": main_commit(), "machine": machine_id(), "cap": ADV_FETCH_CAP, "slot": k,
               "host": pick["host"], "params": params}
        old = WT / "claims" / f"{tid}.json"
        if old.exists():
            old.unlink()        # an expired claim of this block
        for d in ("claims", f"{ADV_DIR}/slots", f"{ADV_DIR}/hosts"):
            (WT / d).mkdir(parents=True, exist_ok=True)
        (WT / "claims" / f"{tid}.json").write_text(json.dumps(rec, indent=1))
        lock = {"task_id": tid, "host": pick["host"], "who": a.who, "at": t}
        (WT / ADV_DIR / "slots" / f"{k}.json").write_text(json.dumps(lock, indent=1))
        (WT / ADV_DIR / "hosts" / f"{hk}.json").write_text(json.dumps(lock, indent=1))
        if push_change([f"claims/{tid}.json", f"{ADV_DIR}/slots/{k}.json", f"{ADV_DIR}/hosts/{hk}.json"],
                       f"queue: {a.who} claims {tid} (adv_fetch slot {k})"):
            out = {"claimed": tid, "type": "adv_fetch", "params": params, "slot": k, "cap": ADV_FETCH_CAP,
                   "results_dir": f"results/adv_fetch/{tid}"}
            print(json.dumps(out, indent=1))
            return out
        print(f"(adv_fetch slot {k} or host {hk} was taken at the same moment; trying again)", file=sys.stderr)
    print("Could not claim after several attempts; wait a minute and retry.")
    sys.exit(4)


def adv_pause_after(prev, code, retry_after=0.0):
    """(level, minutes) of the pause a new signal starts, given the previous pause record (or None)."""
    level = 0
    try:
        if prev and (now() - dt.datetime.fromisoformat(prev["at"])).total_seconds() < ADV_PAUSE_RESET_H * 3600:
            level = int(prev.get("level", 0)) + 1
    except (KeyError, ValueError, TypeError):
        pass
    mins = ADV_PAUSE_MAX_MIN if code in ("403", "challenge", "moved") else min(ADV_PAUSE_MAX_MIN,
                                                                                ADV_PAUSE_BASE_MIN * 2 ** level)
    return level, max(mins, min(ADV_PAUSE_MAX_MIN, (retry_after or 0) / 60))


def cmd_adv_signal(a):
    """The server answered 429/503, slowly, or refused (code: 429, 503, slow, timeout, 403, challenge, moved): in ONE
    commit release this claim, pause adv_fetch claims for everyone (adv_pause_after) and log the signal."""
    ensure_worktree()
    for attempt in range(4):
        prev = read_json(WT / ADV_DIR / "pause.json")
        level, mins = adv_pause_after(prev, a.code, a.retry_after)
        t = now()
        until = t + dt.timedelta(minutes=mins)
        cur = adv_pause()
        if cur and dt.datetime.fromisoformat(cur["until"]) > until:
            until = dt.datetime.fromisoformat(cur["until"])
        (WT / ADV_DIR).mkdir(parents=True, exist_ok=True)
        (WT / ADV_DIR / "pause.json").write_text(json.dumps(
            {"until": until.isoformat(), "at": t.isoformat(), "level": level, "code": a.code, "who": a.who,
             "task_id": a.id, "reason": f"{a.code} from the server ({a.seconds:.1f} s) at {a.url}"[:300]}, indent=1))
        with open(WT / ADV_DIR / "signals.csv", "a", newline="") as fh:
            csv.writer(fh).writerow([t.isoformat(), a.who, a.id, a.code, f"{a.seconds:.1f}", a.url[:200],
                                     until.isoformat(), level, machine_id()])
        paths = [f"{ADV_DIR}/pause.json", f"{ADV_DIR}/signals.csv"]
        c = read_json(WT / "claims" / f"{a.id}.json")
        if c and slug(c.get("who", "")) == slug(a.who):
            (WT / "claims" / f"{a.id}.json").unlink()
            (WT / "released").mkdir(exist_ok=True)
            with open(WT / "released" / "log.csv", "a", newline="") as fh:
                csv.writer(fh).writerow([t.isoformat(), a.id, a.who, f"adv_fetch signal {a.code}"])
            paths += [f"claims/{a.id}.json", "released/log.csv"]
        if push_change(paths, f"queue: {a.who} adv_fetch signal {a.code}; paused until {until.isoformat()[:16]}"):
            note_cap_hit("adv_signal_" + a.code, ADV_FETCH_CAP, 0, ADV_FETCH_CAP, 0)
            print(f"ADV SIGNAL {a.code}: {a.id} released; adv_fetch paused for everyone until {until.isoformat()} "
                  f"(level {level})")
            return
        ensure_worktree()
    sys.exit("Signal push failed; retry in a minute.")


def cmd_adv_publish(a):
    """Put a new block list (scripts/portal/adv_fetch.py blocks) on queue-state as adv_fetch/blocks.jsonl.gz."""
    ensure_worktree()
    data = Path(a.file).read_bytes()
    import gzip
    n = sum(1 for l in gzip.decompress(data).decode().splitlines() if l.strip())
    (WT / ADV_DIR).mkdir(parents=True, exist_ok=True)
    (WT / ADV_DIR / "blocks.jsonl.gz").write_bytes(data)
    if push_change([f"{ADV_DIR}/blocks.jsonl.gz"], f"queue: {a.who} publishes {n} adv_fetch blocks"):
        print(f"PUBLISHED {n} adv_fetch blocks")
    else:
        sys.exit("Publish push failed (someone published at the same moment?); retry later.")


def open_claims_of(who, type_="market_local"):
    """How many open (not finished, not stale) claims of this type this person holds."""
    return sum(x["n"] for x in open_claims_by_machine(who, type_).values())


def _age_h(ts):
    try:
        return (now() - dt.datetime.fromisoformat(ts)).total_seconds() / 3600
    except Exception:
        return 1e9


def _age(ts):
    try:
        m = (now() - dt.datetime.fromisoformat(ts)).total_seconds() / 60
    except Exception:
        return "?"
    return f"{m:.0f} min" if m < 120 else (f"{m/60:.1f} h" if m < 2880 else f"{m/1440:.1f} d")


def _usage(notes):
    m = re.search(r"usage[^0-9]{0,12}(\d+(?:\.\d+)?)\s*%?\s*(?:->|to|-|\u2192)\s*(\d+(?:\.\d+)?)\s*%", notes or "", re.I)
    return f"{m.group(1)}% \u2192 {m.group(2)}%" if m else ""


def _find(o, key):
    if isinstance(o, dict):
        if key in o:
            return o[key]
        for v in o.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def _codex_windows(rl, at):
    """{"five_hour": {...}, "seven_day": {...}} from one Codex `rate_limits` object. A window is the 5-hour one when
    its window_minutes is at most 600, the weekly one when longer; with no window_minutes (some plans and CLI
    versions leave it out) the CLI's own names decide: "primary" is the short window, "secondary" the weekly one.
    (Before, a window without window_minutes was always taken as weekly, so a full 5-hour window read as a full
    week and lanes.py stopped for good.) resets_in_seconds counts from the event's own time `at`, not from now."""
    out = {}
    for name, w in rl.items():
        if not isinstance(w, dict) or w.get("used_percent") is None:
            continue
        mins = w.get("window_minutes") or 0
        if mins:
            k = "five_hour" if mins <= 600 else "seven_day"
        elif name in ("primary", "five_hour", "short"):
            k = "five_hour"
        elif name in ("secondary", "seven_day", "weekly", "long"):
            k = "seven_day"
        else:
            continue
        if k in out:
            continue
        rs = w.get("resets_at") or (at + float(w["resets_in_seconds"]) if w.get("resets_in_seconds") is not None else None)
        try:
            rs = dt.datetime.fromtimestamp(float(rs), dt.timezone.utc).isoformat() if rs else None
        except (TypeError, ValueError):
            rs = str(rs)                  # already an ISO time
        out[k] = {"used_pct": round(float(w["used_percent"]), 1), "resets_at": rs}
    return out


CODEX_LOGS = 12       # newest Codex session logs searched for a plan-meter reading


def codex_probe():
    """Codex (OpenAI) usage, read from the Codex session logs (~/.codex/sessions/**/rollout-*.jsonl): their
    `token_count` events carry the session's total tokens and the plan's rate limits (percent used of the short and
    weekly windows). Returns the same shape as limits_probe plus tokens_total (of the newest session) and source
    "codex", or None. The meters are account-wide, so they come from the newest reading in the CODEX_LOGS newest logs:
    with many lanes the newest log is often a lane that has just started and has no reading yet."""
    home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "sessions"
    try:
        files = sorted(((p.stat().st_mtime, p) for p in home.rglob("rollout-*.jsonl")), key=lambda x: x[0])
    except Exception:
        return None
    files = [p for m, p in files[-CODEX_LOGS:] if now().timestamp() - m <= 6 * 3600]
    if not files:
        return None
    out, best = {}, None
    for i, f in enumerate(reversed(files)):          # newest log first
        try:
            lines, mtime = f.read_text(errors="replace").splitlines(), f.stat().st_mtime
        except Exception:
            continue
        for line in reversed(lines):
            if "token_count" not in line and "rate_limits" not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            tu = _find(e, "total_token_usage")
            if i == 0 and tu and "tokens_total" not in out:
                out["tokens_total"] = int(tu.get("total_tokens") or (tu.get("input_tokens", 0) + tu.get("output_tokens", 0)))
            rl = _find(e, "rate_limits")
            w = None
            if isinstance(rl, dict):
                try:
                    at = dt.datetime.fromisoformat(str(e.get("timestamp")).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    at = mtime
                w = _codex_windows(rl, at)
            if w and best is None:
                best = w                   # this log's newest reading
            if best and (i > 0 or "tokens_total" in out):
                break
        if best:
            break
    if best:
        out.update(best)
    return {"at": now().isoformat(), "source": "codex", **out} if out else None


def antigravity_probe():
    """Gemini usage in Antigravity, read from its local transcripts (~/.gemini/antigravity/brain/<id>/.system_generated/
    logs/transcript.jsonl; format from a collaborator's report script, scripts/models/report_antigravity.py): total tokens
    over every conversation changed in the last 6 hours. Antigravity keeps no plan meter in these logs."""
    brain = Path(os.environ.get("ANTIGRAVITY_BRAIN", str(Path.home() / ".gemini" / "antigravity" / "brain")))
    try:
        fs = [f for f in brain.glob("*/.system_generated/logs/transcript.jsonl")
              if now().timestamp() - f.stat().st_mtime < 6 * 3600]
    except Exception:
        return None
    if not fs:
        return None
    tot = 0
    for f in fs:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if '_tokens"' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            tot += sum(int(e.get(k) or 0) for k in ("input_tokens", "cache_read_tokens", "output_tokens"))
    return {"at": now().isoformat(), "source": "antigravity", "tokens_total": tot}


def other_probe(who):
    """Usage for a non-Claude session: Codex's session log, or Antigravity's (Gemini) transcripts."""
    if re.search(r"gemini", model_in_who(who).lower()):
        return antigravity_probe()
    return codex_probe()


# Markers of an OpenAI Codex Cloud task container (chatgpt.com/codex, not the codex CLI on one's own computer). Its
# base image (github.com/openai/codex-universal) installs /opt/codex/setup_universal.sh and its environments set
# CODEX_ENV_<LANGUAGE>_VERSION. The cloud agent runs outside the container: there is no `codex` CLI session log there,
# so the plan's usage meter cannot be read (notes/codex_cloud.md). NEWSPAPER_HOST=codex-cloud (or =local) overrides.
# The current Codex Cloud image (a collaborator's report, 2026-12-10) has neither marker: there the repository is checked
# out at /workspace/<repo> and the home folder is /home/agent. Both together count (either alone does not: Gitpod also
# uses /workspace/<repo>, with /home/gitpod; Codespaces use /workspaces/<repo>).
CODEX_CLOUD_FILES = ("/opt/codex/setup_universal.sh",)
CODEX_CLOUD_HOME = "/home/agent"
CODEX_CLOUD_WORKSPACE = "/workspace"


def _codex_cloud_layout(root=None, home=None):
    """True for the current Codex Cloud layout: this checkout directly in /workspace and the home folder /home/agent."""
    if os.name == "nt":
        return False
    try:
        root = Path(os.path.realpath(root or ROOT))
        home = os.path.realpath(home or os.path.expanduser("~"))
    except Exception:
        return False
    return home == CODEX_CLOUD_HOME and str(root.parent) == CODEX_CLOUD_WORKSPACE


def codex_cloud():
    """True when this process runs in a Codex Cloud task container. Conservative: needs a Codex Cloud marker and no
    Claude Code session (a Claude Code session never counts, whatever image it runs in)."""
    host = (os.environ.get("NEWSPAPER_HOST") or "").strip().lower().replace("_", "-")
    if host:
        return host == "codex-cloud"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return False
    if any(k.startswith("CODEX_ENV_") for k in os.environ):
        return True
    return any(os.path.exists(f) for f in CODEX_CLOUD_FILES) or _codex_cloud_layout()


# Codex runs are unmetered by default (owner, 2026-12-09: "turn off the usage filter on codex models, it's constantly
# bugging out"). The Codex plan meter only exists in the codex CLI's session logs: it is missing until a reader has
# answered, missing in Codex Cloud, and goes stale or vanishes when the logs age out, and the scripts stopped (exit 8,
# METER UNAVAILABLE after the grace period) or paused on it. Now Codex work runs until Codex's own usage limit, where
# readers release their issue and lanes.py waits and retries. QUEUE_CODEX_METER=1 (or --meter) restores the old meter.
def codex_metered():
    """True when Codex runs should read and stop at the Codex plan meter (opt-in: QUEUE_CODEX_METER=1)."""
    return (os.environ.get("QUEUE_CODEX_METER") or "").strip().lower() in ("1", "true", "yes", "on")


def meter_off(engine):
    """True when this engine's runs are unmetered by design (Codex unless QUEUE_CODEX_METER=1): no meter reads, no
    percentage stops, no budget required, no stop when the meter is missing."""
    return engine == "codex" and not codex_metered()


CODEX_UNMETERED = ("Codex runs unmetered: no usage meter is read and nothing stops at a usage percentage; a run "
                   "stops when Codex's own usage limit is hit (readers release their issue; lanes.py waits and "
                   "retries). --max-issues N / --hours H still cap a run if given; QUEUE_CODEX_METER=1 (or --meter) "
                   "turns the old meter back on.")


def meter_reading(engine, who=""):
    """The plan meters for this engine as limits_probe returns them ({"five_hour": ..., "seven_day": ...} or
    None), with no tokens-only readings: a reading counts only when it has a percentage."""
    if engine == "gemini":
        return None                       # Gemini (Antigravity, Gemini CLI) keeps no plan meter anywhere we can read
    lim = codex_probe() if engine == "codex" else limits_probe()
    if not lim or not any(isinstance(lim.get(k), dict) and lim[k].get("used_pct") is not None
                          for k in ("five_hour", "seven_day")):
        return None
    return lim


def meter_unavailable_reason(engine):
    """Why the plan meter cannot be read here, in one plain sentence (for a null meter_reading)."""
    if engine == "gemini":
        return ("Gemini keeps no plan usage meter that a script can read (Antigravity's logs have tokens only), so "
                "nothing here can see how much of your allowance is used.")
    if engine == "codex" and codex_cloud():
        return ("this is Codex Cloud: the agent runs outside this container, so there is no Codex CLI session log "
                "(~/.codex/sessions) and no rate-limit reading anywhere a script can see. Nothing here can tell how "
                "much of your weekly or 5-hour allowance is used; check it yourself in ChatGPT's Codex usage page.")
    if engine == "codex":
        home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "sessions"
        if not shutil.which("codex"):
            return (f"the `codex` command is not installed here and {home} holds no recent session log with a "
                    "rate-limit reading.")
        return (f"{home} holds no Codex session log from the last 6 hours with a rate-limit reading yet. It appears "
                "once Codex has answered (lanes.py reads it after its first issues); a run that still can't read it "
                "stops instead of running blind.")
    if os.environ.get("QUEUE_NO_LIMITS"):
        return "QUEUE_NO_LIMITS is set, so the Claude meter is not read."
    if not shutil.which("claude"):
        return "the `claude` command is not installed here, so the Claude plan meter can't be read."
    return ("`claude -p` printed no rate-limit reading (an old Claude Code, an account without plan limits, or a "
            "failed call).")


def limits_probe():
    """The account's plan usage limits (5-hour and weekly: percent used, reset time), read from the rate_limit_event that
    `claude -p --output-format stream-json` prints. One tiny call to the smallest model, run from a neutral folder so no
    project hooks run. Returns None if the claude CLI is missing, the account has no plan limits, or anything fails.
    Set QUEUE_NO_LIMITS=1 to skip it."""
    if os.environ.get("QUEUE_NO_LIMITS"):
        return None
    if os.environ.get("QUEUE_METER") == "codex" or any(k.startswith("CODEX") for k in os.environ) or not shutil.which("claude"):
        return codex_probe()
    try:
        r = subprocess.run(["claude", "-p", "Reply with: ok", "--output-format", "stream-json", "--verbose", "--max-turns", "1",
                            "--model", "haiku"], cwd="/tmp" if os.path.isdir("/tmp") else None, capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    win = {}
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") != "rate_limit_event":
            continue
        info = e.get("rate_limit_info") or {}
        ws = dict(info.get("unifiedWindows") or {})
        if info.get("rateLimitType") and info.get("utilization") is not None:
            ws.setdefault(info["rateLimitType"], {"utilization": info["utilization"], "resetsAt": info.get("resetsAt")})
        for k, w in ws.items():
            if w.get("utilization") is None:
                continue
            u = float(w["utilization"]); u = u * 100 if u <= 1.0 else u
            win[k] = {"used_pct": round(u, 1),
                      "resets_at": dt.datetime.fromtimestamp(w["resetsAt"], dt.timezone.utc).isoformat() if w.get("resetsAt") else None}
    return {"at": now().isoformat(), **win} if win else None


def _limit(lim, k):
    w = (lim or {}).get(k) or {}
    return f"{w['used_pct']:.0f}%" if w.get("used_pct") is not None else ""


def _cell(x):
    return str(x).replace("|", "/").replace("\n", " ")


def person_units(done, tasks):
    """Per-person output in several units, read from the results files: newspaper issues, pages, ads, items; Dun pages and lines."""
    params = {t["task_id"]: t.get("params") or "{}" for t in tasks}
    out = {}
    issue_pages, pages_done = {}, {}   # issue -> pages in the issue (when params give it); issue -> pages finished
    for d in done:
        who, tid = d.get("who") or "?", d.get("task_id") or ""
        typ = d.get("type") or ""
        u = out.setdefault(who, {"issues_touched": set(), "pages": set(), "ads": 0, "items": 0, "priced_items": 0,
                                 "dun_pages": 0, "dun_lines": 0, "issues_complete": 0,
                                 "market_reports": 0, "quotes": 0})
        rdir = WT / "results" / typ / tid
        if typ.startswith("ads_"):
            for f in list(rdir.glob("*.json")) + list(rdir.glob("*/a[0-9]*.json")):
                r = read_json(f) or {}
                recs = r.get("records") if isinstance(r.get("records"), list) else [r]
                for x in recs:
                    lccn = x.get("lccn") or r.get("lccn"); date = x.get("pub_date") or r.get("pub_date")
                    seq = x.get("page_seq") or r.get("page_seq"); ed = str(x.get("edition") or r.get("edition") or 1)
                    if lccn and date:
                        u["issues_touched"].add((lccn, date, ed)); u["pages"].add((lccn, date, ed, str(seq)))
                        pages_done.setdefault((lccn, date, ed), set()).add((who, str(seq)))
                    if x.get("ad_id") or x.get("full_text") is not None:
                        u["ads"] += 1
                    its = x.get("items") or []
                    u["items"] += len(its); u["priced_items"] += sum(1 for i in its if isinstance(i, dict) and i.get("priced"))
            prm = read_json(WT / "tasks" / "params" / f"{tid}.json") or {}
            for x in prm.get("pages") or []:          # whole-page tasks: every page in params counts once finished
                if x.get("issue_n_pages"):
                    iss = (x["lccn"], x["pub_date"], str(x.get("edition") or 1))
                    issue_pages[iss] = int(x["issue_n_pages"])
                    pages_done.setdefault(iss, set()).add((who, str(x["page_seq"])))
        elif typ == "market_tables":
            # One task is one whole issue: every page checked, so the issue is complete.
            prm = read_json(WT / "tasks" / "params" / f"{tid}.json") or {}
            pgs = prm.get("pages") or []
            if pgs:
                p0 = pgs[0]
                iss = (p0.get("lccn"), p0.get("pub_date"), str(p0.get("edition") or 1))
                u["issues_touched"].add(iss); u["issues_complete"] += 1
                for x in pgs:
                    u["pages"].add(iss + (str(x.get("page_seq")),))
            for f in rdir.glob("*/m*.json"):
                r = read_json(f) or {}
                u["quotes"] = u.get("quotes", 0) + len(r.get("rows") or [])
                u["market_reports"] = u.get("market_reports", 0) + 1
        elif typ == "dun_refbook_pages":
            try:
                u["dun_pages"] += len(json.loads(params.get(tid, "{}")).get("images") or [])
            except Exception:
                pass
            rows = rdir / "rows.csv"
            if rows.exists():
                u["dun_lines"] += max(len(rows.read_text(errors="ignore").splitlines()) - 1, 0)
    # An issue is complete when every one of its pages is finished; credit goes to whoever did most of its pages.
    for iss, n in issue_pages.items():
        got = pages_done.get(iss, set())
        if len({s for _, s in got}) >= n:
            top = max({w for w, _ in got}, key=lambda w: sum(1 for x, _ in got if x == w))
            out[top]["issues_complete"] += 1
    return {w: {**u, "issues_touched": len(u["issues_touched"]), "pages": len(u["pages"])} for w, u in out.items()}


def dun_progress(tasks, states):
    """Dun Reference Book scan images (each a two-page spread, 1900-1924) in the queue and finished."""
    allimg, doneimg, eds = set(), set(), set()
    for t in tasks:
        if t["type"] != "dun_refbook_pages":
            continue
        try:
            p = json.loads(t.get("params") or "{}")
        except Exception:
            continue
        eds.add((p.get("edition_date") or "")[:4])   # one edition a year; an edition is bound in 2-3 LoC volumes
        for i in p.get("images") or []:
            allimg.add((p.get("loc_id"), i))
            if states.get(t["task_id"]) == "done":
                doneimg.add((p.get("loc_id"), i))
    return {"images_total": len(allimg), "images_done": len(doneimg), "editions": len(eds), "volumes": len({v for v, _ in allimg}), "printed_pages_per_image": 2}


FOCUS_PARTS = ("monthly", "twice_monthly", "weekly")     # status.json local_markets.focus (the dashboard's focus panel)
EXTRA_PARTS = ("other_issues", "daily_rest")             # every-issue states only: index layers 6 and 7


def focus_progress(src, done_ids, eras):
    """The focus states' panel for status.json (local_markets.focus): per state, issues done and left in the monthly
    sample (screen samples + month_rank 0: the issues that make up n_tasks), the twice-a-month fill (index layer 4) and
    the weekly fill (layer 5), with what is left split by the state of the issue's paper-decade: open (read in the
    focus phase), pending (undecided: era_status pending or extend) and empty (sample and extra runs without a local market: monthly
    issues are read last, after every other state; fill issues are never read). Also the monthly sample of every other
    state. One lean pass over the index (~2 s for 2 million rows): only the columns needed, no dicts per row."""
    import gzip
    foc = (src.get("focus") or {}).get("states") or []
    if not foc or not src.get("index"):
        return None
    state_of = {k: (v or {}).get("state", "") for k, v in titles_of(src).items()}
    pfx = src.get("id_prefix", "AP") + "_"
    blank = lambda: {"total": 0, "done": 0, "left_open": 0, "left_pending": 0, "left_empty": 0}
    by_state = {s: {"papers": set(), **{p: blank() for p in FOCUS_PARTS + EXTRA_PARTS}} for s in foc}
    others = blank()
    era_kind = {}

    def kind(e):
        k = era_kind.get(e)
        if k is None:
            s = eras.get(e)
            k = era_kind[e] = "open" if s == "open" else "empty" if (s == "closed" or e in _STUCK) else "pending"
        return k

    with gzip.open(WT / src["index"], "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        ix = {h: i for i, h in enumerate(hdr)}
        if "layer" not in ix or "month_rank" not in ix:
            return None
        LC, DE, ED, ER, SC, MR, LY = (ix[c] for c in ("lccn", "dateed", "edition", "era", "screen", "month_rank", "layer"))
        for line in fh:
            f = line.rstrip("\n").split("\t")
            lay, scope = f[LY], f[SC] == "1" or f[MR] == "0"
            if lay == "4":
                part = "twice_monthly"
            elif lay == "5":
                part = "weekly"
            elif lay == "6":
                part = "other_issues"     # every issue of a focus.every_issue state (Kansas): the rest
            elif lay == "7":
                part = "daily_rest"       # a daily paper-decade's other days: read only if its cadence is daily
            elif scope:
                part = "monthly"
            else:
                continue                # fall-backs (read only if the month's issue had no local report), layer 9
            st = state_of.get(f[LC], "") if lay else ""
            b = by_state[st][part] if st in by_state else others if part == "monthly" else None
            if b is None:
                continue
            if st in by_state:
                by_state[st]["papers"].add(f[LC])
            b["total"] += 1
            if f"{pfx}{f[LC]}_{f[DE][:8]}e{int(f[ED])}" in done_ids:
                b["done"] += 1
            else:
                b["left_" + kind(f[ER].removeprefix("m:"))] += 1
    tot = {"papers": 0, **{p: blank() for p in FOCUS_PARTS + EXTRA_PARTS}}
    for s in foc:
        by_state[s]["papers"] = len(by_state[s]["papers"])
        tot["papers"] += by_state[s]["papers"]
        for p in FOCUS_PARTS + EXTRA_PARTS:
            for k, v in by_state[s][p].items():
                tot[p][k] += v
    for b in list(by_state.values()) + [tot]:      # all in-scope paper-weeks: monthly + twice-monthly + weekly
        b["all_weeks"] = {k: sum(b[p][k] for p in FOCUS_PARTS) for k in blank()}
    read_all = bool(read_all_states(src))
    return {"states": foc, "by_state": by_state, "total": tot, "others": others, "read_all": read_all,
            "every_issue": sorted(every_issue_states(src)),
            "cadence": ({e: {"cadence": c, "printed": p} for e, (c, p) in sorted(cadence_status(src).items())}
                        if every_issue_states(src) else {}),
            "parts": {"monthly": "one issue per paper per month (screen samples and month_rank 0; index layers 0-3)",
                      "twice_monthly": "weekly fill, the issue nearest the 1st of each paper-month (index layer 4)",
                      "weekly": "weekly fill, every other week (index layer 5)",
                      "all_weeks": "every in-scope paper-week: the three above together (one issue per paper per ISO "
                                   "week, in the study's years: scripts/markets/years.py)",
                      "other_issues": "every issue outside the three above (index layer 6), read only in the "
                                      "every_issue states (Kansas): every issue of a weekly paper-decade, and "
                                      "a daily one's 6-issue cadence probe",
                      "daily_rest": "the other days of the every_issue states' daily paper-decades (index layer 7): "
                                    "read only once the probe shows local prices changing from day to day (cadence: "
                                    "daily); counted here, not in the plan otherwise"},
            "note": ("read_all (owner 2026-12-11, scope_order.py --read-all): every in-scope paper-week of the focus "
                     "states is read whatever its decade's screen says: open decades first (left_open), then undecided "
                     "(left_pending) and closed (left_empty) ones, all before every other state. " if read_all else "") +
                    "the queue reads the focus states' monthly sample, then twice-monthly, then weekly fill, all before "
                    "the other states' monthly sample. left_open: in paper-decades that print local markets (read "
                    "now); left_pending: decades not yet decided, their sample or the extra runs after an "
                    "empty sample still being read (fill read only if they open); left_empty: decades whose sample found no local market (monthly read last, after every other "
                    "state; fill never read). done counts first readings (not _R re-reads) of these exact issues"}


def local_market_progress(done):
    """market_local: issues read, issues and papers with a local market report, local price rows (for the progress page)."""
    src = next((s for _, s in load_sources() if s.get("type") == "market_local"), {}) or {}
    n_done = with_local = rows = 0
    papers, papers_local = set(), set()
    good = {}
    try:
        good = {t for t, v in bulk_scores().items() if v >= SKIP_SCREEN_MIN} if src.get("screen") else set()
    except Exception:
        good = set()
    pre_reads = pre_empty = skip_reads = skip_empty = 0
    tids = [d.get("task_id") or "" for d in done
            if d.get("type") == "market_local" and not (d.get("task_id") or "").endswith("_R")]
    # one pass over the issue files (archived ones one archive file at a time), and over the task rows of the good ones
    skip = {t for t, v in zip((t for t in tids if t in good), read_jsons(
        [WT / "tasks" / "virtual" / f"{t}.json" for t in tids if t in good])) if "skip_screen" in (v or {})}
    facts = issue_facts("market_local", tids)        # shared with era_status (archived issues: remembered)
    for tid in tids:
        n_done += 1
        papers.add(tid.split("_")[1] if tid.count("_") >= 2 else tid)
        _, _, loc, k = facts[tid]
        if loc:
            with_local += 1; papers_local.add(tid.split("_")[1] if tid.count("_") >= 2 else tid)
        rows += k
        if tid in good:     # read issues the bulk score would let past the screen (any decade); and those it did
            pre_reads += 1; pre_empty += not k
            if tid in skip:
                skip_reads += 1; skip_empty += not k
    scr = {}
    if src.get("screen"):
        try:
            eras = era_status(src)
            st = collections.Counter(eras.values())
            n_scr = n_scr_done = skipped = 0
            rest, scr = {}, {}
            for r in _screen_rows(src):
                n_scr += 1
                n_scr_done += (WT / "done" / f"{_source_tid(r, 1, src)}.json").exists()
                rest[r["era"]] = int(r.get("era_rest") or 0)
            # nothing is skipped any more (2026-12-08): decades whose sample and runs were empty are deprioritised,
            # read after all open work
            depri = round(sum(n for e, n in rest.items() if eras.get(e) == "closed" or e in _STUCK)
                          * (1 - 1 / AUDIT_EVERY))
            # estimate the share of paper-decades that print local markets only from decades whose WHOLE sample is
            # read: an open verdict can come after one issue, a closed one only after all of them, so counting
            # verdicts as they arrive overstates the share early on
            todo = collections.Counter()
            for r in _screen_rows(src):
                if not (WT / "done" / f"{_source_tid(r, 1, src)}.json").exists():
                    todo[r["era"]] += 1
            full = [e for e in rest if not todo[e]]
            n_open = sum(1 for e in full if eras.get(e) == "open")
            n_closed = sum(1 for e in full if eras.get(e) == "closed")
            if n_open + n_closed >= 20:
                frac, how = n_open / (n_open + n_closed), f"{n_open} of {n_open + n_closed} fully sampled paper-decades print local markets"
            else:
                frac, how = 0.35, "assumes 35% of paper-decades print local markets until 20 are fully sampled"
            exp_rest = sum(rest.values())       # every decade's rest is read: open ones first, deprioritised last
            n_done_all = sum(1 for d in done if d.get("type") == "market_local" and not (d.get("task_id") or "").endswith("_R"))
            scr["expected_left"] = max(0, round((n_scr - n_scr_done) + exp_rest - max(0, n_done_all - n_scr_done)))
            scr["expected_note"] = ("sample left plus every decade's rest: nothing is skipped, decades with an empty "
                                    f"sample are read last; {how}")
            scr["est_share_printing_local"] = round(frac, 3)
            scr.update({"screen_total": n_scr, "screen_done": n_scr_done, "eras_total": len(eras), "eras_open": st["open"],
                        "eras_closed": st["closed"], "eras_deprioritised": st["closed"] + len(_STUCK),
                        "issues_skipped": 0, "issues_deprioritised": depri})
            try:            # the focus states' monthly / twice-monthly / weekly panel (the dashboard's top panel)
                fp = focus_progress(src, set(tids), eras)
                if fp:
                    scr["focus"] = fp
                    scr["issues_done_in_scope"] = (fp["others"]["done"] + fp["total"]["monthly"]["done"])
            except Exception as e:
                scr["focus_error"] = str(e)[:200]
        except Exception as e:  # progress must never break claim/done
            scr = {"screen_error": str(e)[:200]}
        fa = round(skip_empty / skip_reads, 3) if skip_reads else None
        scr["skip_screen"] = {
            "min_score": SKIP_SCREEN_MIN, "issues_prepared_good": len(good),
            "reads": skip_reads, "reads_without_local": skip_empty, "false_alarm_rate": fa,
            "reads_any_decade": pre_reads, "reads_any_decade_without_local": pre_empty,
            "false_alarm_rate_any_decade": round(pre_empty / pre_reads, 3) if pre_reads else None,
            "warn_above": SKIP_SCREEN_FA_WARN,
            "warning": (f"skip-screen false alarms {fa:.0%} of {skip_reads} reads > {SKIP_SCREEN_FA_WARN:.0%}: raise "
                        "MARKET_SKIP_SCREEN_MIN" if fa is not None and skip_reads >= SKIP_SCREEN_FA_MIN_READS
                        and fa > SKIP_SCREEN_FA_WARN else None),
            "note": "reads: issues claimable only through their bulk score (task row skip_screen); without local = no "
                    "local price rows. any_decade: every read issue scoring >= min_score, whatever its decade"}
    return {**scr, "issues_total": int(src.get("n_tasks", 0)), "issues_quarterly": int(src.get("n_quarterly", 0)),
            "issues_done": n_done, "issues_with_local": with_local, "price_rows": rows,
            "papers_total": int(src.get("n_papers", 0)), "papers_seen": len(papers), "papers_with_local": len(papers_local)}


# Task types that cover whole newspaper pages; only these count toward issues done.
WHOLE_PAGE_TYPES = {"ads_page", "market_tables"}


def issues_done(done):
    """Distinct newspaper issues (lccn, date, edition) and pages covered by finished whole-page tasks."""
    issues, pages = set(), set()
    # the done record's type decides when it has one: params (one file per task, ~100,000) only where it can count
    want = [d for d in done if not d.get("type") or d.get("type") in WHOLE_PAGE_TYPES]
    prms = read_jsons([WT / "tasks" / "params" / f"{d.get('task_id') or ''}.json" for d in want])
    for d, prm in zip(want, prms):
        prm = prm if isinstance(prm, dict) else {}
        if (d.get("type") or prm.get("type")) not in WHOLE_PAGE_TYPES:
            continue
        for x in prm.get("pages") or [prm]:
            lccn, date = x.get("lccn"), x.get("pub_date") or x.get("date")
            if lccn and date:
                issues.add((lccn, date, str(x.get("edition") or 1)))
                pages.add((lccn, date, str(x.get("edition") or 1), str(x.get("page_seq") or "")))
    return {"issues": len(issues), "pages": len(pages), "counted_types": sorted(WHOLE_PAGE_TYPES)}


ACTIVE_MIN = 30      # a person counts as working now if they claimed or finished something in the last 30 minutes
MERGE_GAP_MIN = 15   # finished tasks less than 15 minutes apart belong to one stretch of session time


def _ts(x):
    try:
        return dt.datetime.fromisoformat(x)
    except Exception:
        return None


def _union_hours(iv, gap_min=MERGE_GAP_MIN):
    """Total hours covered by (start, end) intervals, joining those less than gap_min apart."""
    iv = sorted((a, b) for a, b in iv if a and b and b >= a)
    tot, cur = 0.0, None
    for a, b in iv:
        if cur and (a - cur[1]).total_seconds() <= gap_min * 60:
            cur[1] = max(cur[1], b)
        else:
            if cur:
                tot += (cur[1] - cur[0]).total_seconds()
            cur = [a, b]
    if cur:
        tot += (cur[1] - cur[0]).total_seconds()
    return tot / 3600


LANE_SESSION_MAX = 20     # a session id with fewer tasks than this in the window is one lane's, not a machine's


def _machine_of(d, lane_sessions=()):
    """Which machine finished a task: the anonymous machine id (machine_id(), recorded since 2026-12-12), else its
    session id, else only the name is known ("who:<name>"). Before the feeder submitted readings in batches
    (2026-12-09), each lanes.py lane (its own `claude -p`, with its own session id) submitted its issues itself: a
    person's one machine shows hundreds of session ids of a few tasks each (lane_sessions: session ids with fewer than
    LANE_SESSION_MAX tasks in the window); those count under the name."""
    s = d.get("session")
    if d.get("machine") in COLLIDED_MACHINE_IDS and s and s != "unknown":
        return d["machine"] + "|s:" + s     # one old id for every cloud session: tell them apart by session id
    if d.get("machine"):
        return d["machine"]
    if s and s != "unknown" and s not in lane_sessions:
        return "s:" + s
    return "who:" + (d.get("who") or "?")


def _machine_hours(recs, since):
    """Session hours of (claimed_at, done_at, machine) records: the union of each machine's intervals (from `since`),
    summed over machines. Per machine, not per name (2026-12-12): one person's three machines working the same hour
    are three session hours, as their three machines' tasks are counted; per name they were one, which made
    "tasks per session hour" look three times as fast."""
    by = {}
    for a, b, m in recs:
        by.setdefault(m, []).append((max(a, since) if a else b, b))
    return sum(_union_hours(iv) for iv in by.values())


def activity(done, claims, states, by_type, local):
    """Who is working now and how fast; per task type: tasks per session hour (7 days, and the last 24 hours), usage
    per task, and the person-hours and weekly allowances left. Session time = the stretches in which a machine's
    tasks were being worked (claim to finish, joined across gaps under MERGE_GAP_MIN), summed over machines
    (_machine_of: one computer or Claude Code session)."""
    t = now()
    wk = t - dt.timedelta(days=7)
    day = t - dt.timedelta(days=1)
    ttype = {}
    per = {}
    n_sess = collections.Counter(d.get("session") for d in done if (_ts(d.get("done_at", "")) or wk) > wk)
    lane_sessions = {k for k, n in n_sess.items() if n < LANE_SESSION_MAX}

    def machine_of(d):
        return _machine_of(d, lane_sessions)
    for d in done:
        w = d.get("who") or "?"
        a, b = _ts(d.get("claimed_at", "")), _ts(d.get("done_at", ""))
        per.setdefault(w, {"done": [], "open": []})["done"].append((a, b, d.get("type") or "?", d))
    for c in claims:
        if states.get(c.get("task_id")) in ("claimed", "stale"):
            per.setdefault(c.get("who") or "?", {"done": [], "open": []})["open"].append(c)
    people, types = [], {}
    for w, x in per.items():
        recent = [(a, b, ty, d) for a, b, ty, d in x["done"] if b and b >= wk]
        hrs = _machine_hours([(a, b, machine_of(d)) for a, b, _, d in recent], wk)
        last_done = max((b for _, b, _, _ in x["done"] if b), default=None)
        last_claim = max((_ts(c.get("claimed_at", "")) for c in x["open"] if _ts(c.get("claimed_at", ""))), default=None)
        last = max([v for v in (last_done, last_claim) if v], default=None)
        mins = (t - last).total_seconds() / 60 if last else None
        open_by = collections.Counter(c.get("task_type") or c.get("type") or "?" for c in x["open"])
        d1 = sum(1 for _, b, _, _ in x["done"] if b and (t - b).total_seconds() <= 3600)
        d24 = sum(1 for _, b, _, _ in x["done"] if b and (t - b).total_seconds() <= 86400)
        people.append({"who": w, "status": "working" if mins is not None and mins <= ACTIVE_MIN else ("idle" if x["open"] else "off"),
                       "open": len(x["open"]), "open_by_type": dict(open_by), "oldest_claim": min((c.get("claimed_at", "") for c in x["open"]), default=""),
                       "last": last.isoformat() if last else "", "done_1h": d1, "done_24h": d24, "done_7d": len(recent),
                       "hours_7d": round(hrs, 2), "per_hour_7d": round(len(recent) / hrs, 1) if hrs > 0.05 else None,
                       "machines_7d": len({machine_of(d) for _, _, _, d in recent}),
                       # CLAIM CAP hits recorded with the finished tasks of the last 24 h (capped_batch, note_cap_hit)
                       "claim_cap_hits_24h": sum(int((d.get("claim_cap") or {}).get("hits") or 0)
                                                 for _, b, _, d in x["done"] if b and b >= day),
                       "open_machines": len({claim_machine(c) for c in x["open"]})})
        # per type: session time per machine (a machine rarely works two types at once)
        for ty in {ty for _, _, ty, _ in recent}:
            r = [(a, b, machine_of(d)) for a, b, tt, d in recent if tt == ty]
            T = types.setdefault(ty, {"done_1h": 0, "done_24h": 0, "done_7d": 0, "hours_7d": 0.0, "hours_24h": 0.0,
                                      "people_7d": 0, "machines_7d": set(), "machines_24h": set(), "items_7d": 0,
                                      "tokens_7d": 0, "week_pct": 0.0, "week_pct_tasks": 0})
            T["done_7d"] += len(r); T["people_7d"] += 1
            T["hours_7d"] += _machine_hours(r, wk)
            r24 = [x for x in r if x[1] >= day]
            T["hours_24h"] += _machine_hours(r24, day)
            T["machines_7d"] |= {m for _, _, m in r}
            T["machines_24h"] |= {m for _, _, m in r24}
            T["done_1h"] += sum(1 for _, b, _ in r if (t - b).total_seconds() <= 3600)
            T["done_24h"] += len(r24)
            for _, _, tt, d in recent:
                if tt == ty:
                    T["items_7d"] += int(d.get("items") or 0); T["tokens_7d"] += int(d.get("tokens") or 0)
        # weekly-meter points per task: rises of the weekly meter between this person's consecutive finished tasks
        seq = sorted((b, ty, (d.get("limits") or {}).get("seven_day") or {}) for a, b, ty, d in x["done"] if b and b >= wk)
        prev = None
        for b, ty, wkl in seq:
            if wkl.get("used_pct") is None:
                continue
            if prev and prev.get("resets_at") == wkl.get("resets_at") and ty in types:
                types[ty]["week_pct"] += max(0.0, wkl["used_pct"] - prev["used_pct"]); types[ty]["week_pct_tasks"] += 1
            prev = wkl
    for ty, T in types.items():
        bt = by_type.get(ty, {})
        left = (bt.get("ready", 0) or 0) + (bt.get("claimed", 0) or 0) + (bt.get("stale", 0) or 0)
        note = ""
        if ty == "market_local" and local.get("expected_left") is not None:
            left, note = local["expected_left"], local.get("expected_note", "")
        T["hours_7d"] = round(T["hours_7d"], 2)
        T["hours_24h"] = round(T["hours_24h"], 2)
        T["machines_7d"], T["machines_24h"] = len(T["machines_7d"]), len(T["machines_24h"])
        rate = T["done_7d"] / T["hours_7d"] if T["hours_7d"] > 0.05 else None
        rate24 = T["done_24h"] / T["hours_24h"] if T["hours_24h"] > 0.05 else None
        ppt = T["week_pct"] / T["week_pct_tasks"] if T["week_pct_tasks"] >= 5 else None
        T.update({"per_person_hour": round(rate, 1) if rate else None,     # per session hour, 7 days (name kept)
                  "per_session_hour_24h": round(rate24, 1) if rate24 else None,
                  "left": int(left), "left_note": note,
                  "person_hours_left": round(left / rate) if rate else None,
                  "week_pct_per_task": round(ppt, 3) if ppt is not None else None,
                  "weekly_allowances_left": round(left * ppt / 100, 1) if ppt else None,
                  "tokens_per_task": round(T["tokens_7d"] / T["done_7d"]) if T["done_7d"] else None})
    working = [p for p in people if p["status"] == "working"]
    return {"generated": t.isoformat(), "active_min": ACTIVE_MIN, "people": sorted(people, key=lambda p: p["last"], reverse=True),
            "types": types, "working_now": len(working), "done_1h": sum(p["done_1h"] for p in people),
            "done_24h": sum(p["done_24h"] for p in people),
            "hours_24h": round(sum(_machine_hours([(a, b, machine_of(d)) for a, b, _, d in x["done"] if b and b >= day], day)
                                   for x in per.values()), 1)}


STATUS_EVERY = float(os.environ.get("QUEUE_STATUS_EVERY", "300"))   # seconds; 0 rebuilds on every action


# done/done-many never rebuild the summaries: a rebuild reads every task, claim and done file (~95,000), took 5-20 s
# of the machine-wide queue lock in the middle of a reader's `finish`, and summary files in every commit caused most
# push conflicts. Instead `status` rebuilds and publishes when the copy is older than STATUS_EVERY (`status --refresh`:
# always), and feeder.py runs `status` every minute (no lock while fresh), so the public dashboard (docs/index.html
# reads status.json) stays within STATUS_EVERY. Claims, releases etc. still rebuild as a backstop when the copy is
# older than ACTION_STATUS_EVERY (sessions without a feeder).
ACTION_STATUS_EVERY = float(os.environ.get("QUEUE_ACTION_STATUS_EVERY", "360"))


def status_age():
    """Seconds since the summaries in the queue folder were generated (inf if unknown)."""
    try:
        g = json.loads((WT / "status.json").read_text()).get("generated")
        return (now() - dt.datetime.fromisoformat(g)).total_seconds()
    except Exception:
        return float("inf")


def status_head():
    return "\n".join((WT / "STATUS.md").read_text().splitlines()[:12])


def write_status(force=False, max_age=None):
    """STATUS.md, status.json and progress.json on queue-state: counts, people, work in progress, recent finishes.
    Rebuilt by a queue action only when the copy on the branch is more than STATUS_EVERY seconds old (or with force,
    by `status` and `check`): a rebuild reads every task, claim and done file (about 20,000 files, ~20 s on Windows),
    and rebuilding on every action made every push conflict and every busy-queue command slow."""
    every = STATUS_EVERY if max_age is None else max_age
    if not force and every > 0:
        try:
            if status_age() < every:
                return status_head()
        except Exception:
            pass
    _take_clean_mark()     # the worktree is about to differ from HEAD until these files are pushed
    tasks = load_tasks()
    by_type, states = {}, {}
    for t in tasks:
        s = task_state(t)
        states[t["task_id"]] = s
        d = by_type.setdefault(t["type"], {"ready": 0, "held": 0, "pilot": 0, "claimed": 0, "stale": 0, "done": 0})
        d[s] = d.get(s, 0) + 1
    for name, src in load_sources():
        pre = src.get("id_prefix", "AP") + "_"
        made = sum(1 for t in tasks if t["type"] == src["type"] and t["task_id"].startswith(pre)
                   and not t["task_id"].endswith("_R")   # every task with the source's prefix is one of its tasks,
                   and t.get("source", name) in (name, ""))  # unless it names another source (portal vs CA: both ML)
        d = by_type.setdefault(src["type"], {"ready": 0, "held": 0, "pilot": 0, "claimed": 0, "stale": 0, "done": 0})
        d[src.get("status", "ready")] = d.get(src.get("status", "ready"), 0) + max(0, int(src.get("n_tasks", 0)) - made)
    ttype = {t["task_id"]: t["type"] for t in tasks}
    done = [d or {} for d in read_jsons((WT / "done").glob("*.json"))]
    claims = [c or {} for c in read_jsons((WT / "claims").glob("*.json"))]
    people = {}
    def P(w):
        return people.setdefault(w or "?", {"checked": "", "calib": [], "done": 0, "items": 0, "last": "", "open": 0, "by_type": {},
                                          "done_24h": 0, "done_7d": 0, "first": "", "limits": None})
    for p in (WT / "collaborators").glob("*.json"):
        d = read_json(p) or {}
        P(d.get("who"))["checked"] = d.get("checked_at", "")
    for p in (WT / "calibration").glob("*.json"):
        d = read_json(p) or {}
        P(d.get("who"))["calib"].append(f"{d.get('type')}: {'pass' if d.get('pass') else 'FAIL'}")
    for d in done:
        q = P(d.get("who")); q["done"] += 1; q["items"] += int(d.get("items") or 0)
        try:
            age_h = (now() - dt.datetime.fromisoformat(d.get("done_at", ""))).total_seconds() / 3600
            q["done_24h"] += age_h <= 24; q["done_7d"] += age_h <= 168
        except Exception:
            pass
        q["first"] = min(x for x in (q["first"], d.get("claimed_at", "")) if x) if (q["first"] or d.get("claimed_at")) else ""
        bt = q["by_type"].setdefault(d.get("type") or ttype.get(d.get("task_id"), "?"), {"tasks": 0, "items": 0})
        bt["tasks"] += 1; bt["items"] += int(d.get("items") or 0)
        q["last"] = max(q["last"], d.get("done_at", ""))
        if d.get("limits") and (not q["limits"] or d["limits"].get("at", "") > q["limits"].get("at", "")):
            q["limits"] = d["limits"]
    for c in claims:
        if states.get(c.get("task_id")) in ("claimed", "stale"):
            q = P(c.get("who")); q["open"] += 1; q["last"] = max(q["last"], c.get("claimed_at", ""))
    L = [f"# Queue status", "", f"Generated {now():%Y-%m-%d %H:%M} UTC (rebuilt at most every {STATUS_EVERY / 60:.0f} minutes by queue actions). "
         "It updates whenever anyone checks setup, claims, finishes or releases a task.", "",
         "## Tasks", "", "| Task type | Open | Held | Pilot (owner only) | In progress | Stale claims | Done |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for k, d in sorted(by_type.items()):
        L.append(f"| {k} | {d['ready']} | {d['held']} | {d['pilot']} | {d['claimed']} | {d['stale']} | {d['done']} |")
    L += ["", "## People", "", "Usage limits are each account's plan limits (5-hour and weekly, percent used), read automatically when "
          "a task finishes. A blank 5-h or weekly cell means Claude did not report that window at that moment; all blank means no "
          "task finished since this column was added (2026-12-06).", "",
          "| Who | Setup checked | Calibration | In progress | Tasks done | Items | Last active | 5-h limit used | Weekly used | Weekly resets | Limits read |",
          "|---|---|---|---:|---:|---:|---|---:|---:|---|---|"]
    for w, q in sorted(people.items(), key=lambda kv: kv[1]["last"] or kv[1]["checked"], reverse=True):
        last = q["last"] or q["checked"]; lim = q.get("limits") or {}
        wk = (lim.get("seven_day") or {}).get("resets_at") or ""
        L.append(f"| {_cell(w)} | {q['checked'][:16].replace('T', ' ')} | {_cell('; '.join(q['calib']))} | {q['open']} | "
                 f"{q['done']} | {q['items']} | {(_age(last) + ' ago') if last else ''} | {_limit(lim, 'five_hour')} | "
                 f"{_limit(lim, 'seven_day')} | {wk[:16].replace('T', ' ')} | {(_age(lim['at']) + ' ago') if lim.get('at') else ''} |")
    L += ["", "## In progress", "", "| Task | Type | Who | Claimed | For |", "|---|---|---|---|---|"]
    openc = [c for c in claims if states.get(c.get("task_id")) in ("claimed", "stale")]
    for c in sorted(openc, key=lambda c: c.get("claimed_at", ""), reverse=True):
        stale = " (stale)" if states.get(c.get("task_id")) == "stale" else ""
        L.append(f"| {c.get('task_id')} | {ttype.get(c.get('task_id'), '')} | {_cell(c.get('who'))} | "
                 f"{c.get('claimed_at', '')[:16].replace('T', ' ')} | {_age(c.get('claimed_at', ''))}{stale} |")
    if not openc:
        L.append("| none | | | | |")
    L += ["", "## Recently finished (latest 25)", "", "| Task | Type | Who | Finished | Took | Usage | Notes |",
          "|---|---|---|---|---|---|---|"]
    for d in sorted(done, key=lambda d: d.get("done_at", ""), reverse=True)[:25]:
        try:
            took = (dt.datetime.fromisoformat(d["done_at"]) - dt.datetime.fromisoformat(d["claimed_at"])).total_seconds() / 60
            took = f"{took:.0f} min"
        except Exception:
            took = ""
        n = (d.get("notes") or "")
        n = n if len(n) <= 140 else n[:137] + "..."
        L.append(f"| {d.get('task_id')} | {d.get('type', ttype.get(d.get('task_id'), ''))} | {_cell(d.get('who'))} | "
                 f"{d.get('done_at', '')[:16].replace('T', ' ')} | {took} | {_usage(d.get('notes'))} | {_cell(n)} |")
    rel = WT / "released" / "log.csv"
    rel_rows = [r for r in csv.reader(open(rel)) if len(r) >= 3][-10:] if rel.exists() else []
    units = person_units(done, tasks)
    J = {"generated": now().isoformat(), "by_type": by_type, "issues": issues_done(done), "dun": dun_progress(tasks, states),
         "local_markets": (lm := local_market_progress(done)),
         "activity": activity(done, claims, states, by_type, lm),
         "people": [dict(who=w, units=units.get(w, {}), **{k: v for k, v in q.items()}) for w, q in people.items()],
         "in_progress": [dict(task_id=c.get("task_id"), type=ttype.get(c.get("task_id"), ""), who=c.get("who"),
                              claimed_at=c.get("claimed_at"), stale=states.get(c.get("task_id")) == "stale") for c in openc],
         "recent_done": [dict(task_id=d.get("task_id"), type=d.get("type", ttype.get(d.get("task_id"), "")), who=d.get("who"),
                              claimed_at=d.get("claimed_at"), done_at=d.get("done_at"), items=d.get("items"), tokens=d.get("tokens"),
                              usage=_usage(d.get("notes")), notes=(d.get("notes") or "")[:400])
                         for d in sorted(done, key=lambda d: d.get("done_at", ""), reverse=True)[:50]],
         "released": [dict(at=r[0], task_id=r[1], who=r[2], why=(r[3] if len(r) > 3 else "")[:400]) for r in reversed(rel_rows)],
         # Nebraska portal backlog (scripts/portal/nebraska_guard.py, written by portal_queue): alarm when low
         "portal_guard": read_json(WT / "portal_guard.json")}
    w = ((J["local_markets"] or {}).get("skip_screen") or {}).get("warning")
    if w:
        print(f"SKIP-SCREEN WARNING: {w}", file=sys.stderr)
        L[4:4] = [f"**Warning:** {w}.", ""]
    (WT / "status.json").write_text(json.dumps(J, indent=1))
    # names-free summary for public pages (volunteers' names stay out of it)
    P = {"generated": J["generated"], "issues": J["issues"], "dun": J["dun"], "local_markets": J["local_markets"],
         "by_type": {k: {"open": v.get("ready", 0), "in_progress": v.get("claimed", 0), "done": v.get("done", 0)}
                     for k, v in by_type.items()},
         "tasks_done_24h": sum(1 for d in done if d.get("done_at") and _age_h(d["done_at"]) <= 24),
         "people_active_24h": len({slug(d.get("who", "")) for d in done if d.get("done_at") and _age_h(d["done_at"]) <= 24})}
    (WT / "progress.json").write_text(json.dumps(P, indent=1))
    if rel.exists():
        rows = rel_rows
        L += ["", "## Recently released (latest 10)", "", "| When | Task | Who | Why |", "|---|---|---|---|"]
        for r in reversed(rows):
            why = r[3] if len(r) > 3 else ""
            why = why if len(why) <= 160 else why[:157] + "..."
            L.append(f"| {r[0][:16].replace('T', ' ')} | {r[1]} | {_cell(r[2])} | {_cell(why)} |")
    (WT / "STATUS.md").write_text("\n".join(L) + "\n")
    return "\n".join(L[:12])


def cmd_check(a):
    ensure_worktree()
    ok = True
    # Probe real resources. Any HTTP response from the server means the host is reachable (tile.loc.gov's bare
    # root answers 403 although images work); only connection-level errors, including a proxy refusing the tunnel, fail.
    probes = ["https://www.loc.gov/",
              "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:jan1910v167p1:0300/info.json",
              "https://huggingface.co/"]
    if os.environ.get("QUEUE_NO_NET_PROBE"):    # automated tests (scripts/tests/onboarding_smoke.py): no outside requests
        probes = []
        print("skip    network probes (QUEUE_NO_NET_PROBE is set)")
    for url in probes:
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "newspaper-scans-queue"}), timeout=60)
            print(f"ok      network {url}")
        except urllib.error.HTTPError as e:
            if blocked_page(e):
                ok = False
                print(f"FAILED  network {url}: HTTP {e.code}, a bot-check (Cloudflare/CAPTCHA) page. The Library of "
                      "Congress is blocking this network. Use another network (home internet rather than a VPN, "
                      "cloud server or office proxy), or your own computer instead of a cloud sandbox.")
                continue
            print(f"ok      network {url} (server answered HTTP {e.code}; host reachable)")
        except Exception as e:
            ok = False
            print(f"FAILED  network {url}: {e}")
    rec = {"who": a.who, "checked_at": now().isoformat(), "session": session_id(), "main_commit": main_commit()}
    d = WT / "collaborators"
    d.mkdir(exist_ok=True)
    (d / f"{slug(a.who)}.json").write_text(json.dumps(rec, indent=1))
    write_status()
    if push_change(["collaborators", "STATUS.md", "status.json", "progress.json"], f"queue: setup check by {a.who}"):
        print("ok      can push to the queue branch")
    elif LAST_PUSH_KIND != "auth" and push_permission()[0]:
        # others kept pushing first (or the network hiccuped): that is contention, not a setup problem
        print("WARN    the queue branch was busy (other people pushing at the same moment), so the setup check's "
              "record did not land this time. Your login and write access are fine: start working; the queue "
              "commands retry by themselves.")
    else:
        ok = False
        print("FAILED  could not push to the queue branch.\n  " + push_refusal_advice(LAST_PUSH_ERROR, a.who))
    print(write_status(force=True))
    print("\nSETUP OK" if ok else "\nSETUP INCOMPLETE: fix the FAILED lines above before claiming work.")
    g = model_gate(a.who, "market_local")
    if g:
        print("\n" + g)
    sys.exit(0 if ok else 1)


def update_main():
    """Bring the collaborator's checkout of main up to date before each claim, so revised instructions apply."""
    before = main_commit()
    if sh("git", "pull", "--ff-only", "--quiet", "origin", "main", cwd=ROOT, check=False).returncode != 0:
        print("NOTE: could not update your checkout of main (local changes?). Run `git pull` in the repository and re-read the instruction file.")
        return
    if main_commit() != before:
        print("INSTRUCTIONS UPDATED: main changed since your last claim. Re-read work/types/<type>.md (and COLLABORATE.md) before doing this task.")


def owner_notice():
    """Print the owner's current notice for running sessions (queue-state notice_for_claude.md), if any.
    Shown on every claim, checkpoint and done, so a change reaches sessions that are already working."""
    f = WT / "notice_for_claude.md"
    if f.exists() and f.read_text().strip():
        print("NOTICE FROM THE PROJECT OWNER (applies now, to this session):\n" + f.read_text().strip() + "\n", file=sys.stderr)


BUSY_MINUTES = 25   # an unattended run defers to another session of the same person that checkpointed this recently


def _hb_minutes(c):
    return (now() - dt.datetime.fromisoformat(c.get("heartbeat") or c["claimed_at"])).total_seconds() / 60


def _task_params_out(t, tid):
    params = json.loads(t.get("params") or "{}")
    if "file" in params:  # large params live on the queue branch; copy them to a local working folder
        local = Path(os.environ.get("QUEUE_TASKS_DIR", str(ROOT / "work" / "queue-tasks"))) / tid
        local.mkdir(parents=True, exist_ok=True)
        (local / "params.json").write_bytes((WT / params["file"]).read_bytes())   # WT: maybe not checked out
        if tid.endswith("_R"):      # stamp what the re-read is for (reread_kind), also on _R tasks made before it
            try:
                P = json.loads((local / "params.json").read_text())
                if P.get("reread") not in ("check", "rescue"):
                    P["reread"] = reread_kind(tid)
                    (local / "params.json").write_text(json.dumps(P, indent=1))
            except (OSError, ValueError):
                pass
        params = {"params_file": str(local / "params.json"), "workdir": str(local)}
    return params


def own_open_claims(who):
    tasks = {t["task_id"]: t for t in load_tasks()}
    out = []
    ps = [p for p in (WT / "claims").glob("*.json") if not (WT / "done" / p.name).exists()]
    for c in read_jsons(ps):
        c = c or {}
        t = tasks.get(c.get("task_id"))
        if t and slug(c.get("who", "")) == slug(who) and task_state(t) == "claimed":
            out.append((c, t))
    return out


def resume_one(a, c, t):
    tid = t["task_id"]
    params = _task_params_out(t, tid)
    restored = 0
    wip = WT / "wip" / tid
    if wip.is_dir() and "workdir" in params:
        out = Path(params["workdir"]) / "out"
        shutil.copytree(wip, out, dirs_exist_ok=True)
        restored = sum(1 for f in out.rglob("*") if f.is_file())
    c["heartbeat"] = now().isoformat(); c["resumed"] = int(c.get("resumed", 0)) + 1
    (WT / "claims" / f"{tid}.json").write_text(json.dumps(c, indent=1))
    write_status(max_age=ACTION_STATUS_EVERY)
    push_change(["claims", "STATUS.md", "status.json", "progress.json"], f"queue: {a.who} resumes {tid}")
    return {"resumed": tid, "type": t["type"], "params": params, "restored_files": restored,
            "note": ("RESUMING your unfinished task. Files you checkpointed earlier are restored in workdir/out; "
                     "check which pages are already complete (their page.json exists and validates) and do only the rest."),
            "est_minutes": t.get("est_minutes"), "instructions": str(ROOT / "work" / "types" / f"{t['type']}.md"),
            "results_dir": f"results/{t['type']}/{tid}"}


def resume_own(a, n):
    """Unattended runs: continue this person's unfinished claims (up to n) before claiming new ones.
    Exits BUSY if another session of theirs checkpointed within BUSY_MINUTES (it is probably still working)."""
    # market_local claims belong to a feeder (scripts/markets/feeder.py: its own state on the machine that claimed
    # them, read by that machine's lanes): one person may run feeders on several machines or cloud sessions under the
    # same --who, so an unattended Dun/ads run must neither resume them (a second reading of an issue another of their
    # machines is reading) nor wait BUSY for them
    mine = [(c, t) for c, t in own_open_claims(a.who) if t.get("type") != "market_local"]
    for c, t in mine:
        m = _hb_minutes(c)
        if m < BUSY_MINUTES:
            print(f"BUSY: another session of yours checkpointed {c['task_id']} {m:.0f} minutes ago and is probably still "
                  "working. Stop now without doing anything else; the next scheduled run will check again.")
            sys.exit(6)
    mine.sort(key=lambda ct: ct[0].get("heartbeat") or ct[0]["claimed_at"])
    return [resume_one(a, c, t) for c, t in mine[:n]]


def cmd_checkpoint(a):
    """Save partial results of a claimed task to the queue branch and refresh the claim's heartbeat."""
    ensure_worktree()
    c = own_claim(a.id, a.who)
    src = Path(a.results).resolve()
    if not src.is_dir():
        sys.exit(f"results directory not found: {src}")
    if any(p.is_file() and p.stat().st_size > 20 * 1024 * 1024 for p in src.rglob("*")):
        sys.exit("Refusing files over 20 MB (keep images out of results).")
    dst = WT / "wip" / a.id
    if dst.exists():
        QV.rmtree(dst)
    shutil.copytree(src, dst)
    c["heartbeat"] = now().isoformat()
    (WT / "claims" / f"{a.id}.json").write_text(json.dumps(c, indent=1))
    if push_change(["wip", "claims"], f"queue: {a.who} checkpoints {a.id}"):
        print(f"CHECKPOINT {a.id}: {sum(1 for f in src.rglob('*') if f.is_file())} files saved")
        update_main(); owner_notice()
    else:
        print("Checkpoint push failed; carry on and try again after the next page.")


def done_last_24h(who):
    n = 0
    for p in (WT / "done").glob("*.json"):
        d = read_json(p) or {}
        if slug(d.get("who", "")) == slug(who):
            try:
                n += (now() - dt.datetime.fromisoformat(d["done_at"])).total_seconds() <= 86400
            except Exception:
                pass
    return n


# ---------------------------------------------------------------- non-Claude models must pass the accuracy test first
ON_TRIAL = {"market_local"}   # types a non-Claude model may work on before clearance (checked by Claude re-reads)
# Page types read from page images (archive.org / Hugging Face, never LoC) that a non-Claude --who may claim once it
# passed the type's calibration (work/gold/<type>/, calibrate-score: recorded per --who, i.e. per model and setting
# for a Codex lane). scripts/markets/feeder.py claims them as fallback work while LoC fails (FALLBACK_TYPES).
CALIBRATED_TYPES = ("bluebook_routes", "coop_cards", "news_items", "stat_table")
CHECK_ALL_FIRST = 40          # every one of a model's first 40 read issues is re-read by Claude, then 1 in CHECK_EVERY
CHECK_EVERY = 8               # was 4 until 2026-12-09 (owner: check readings half as often; they were 30% of dollars)
CLAUDE_WORDS = ("claude", "opus", "sonnet", "fable", "haiku")
OTHER_ENV = ("CODEX_SANDBOX", "CODEX_SANDBOX_NETWORK_DISABLED", "CODEX_HOME", "CODEX_THREAD_ID", "GEMINI_CLI",
             "GEMINI_API_KEY", "OPENAI_API_KEY")
TEST_CMD = {"market_local": "python3 scripts/models/market_local_test.py prepare   (then read the 13 issues, then `score`)",
            "ads_page": "the ads_page test in COLLABORATE.md, \"If you are not Claude\""}


def _nk(x):
    return re.sub(r"[^a-z0-9]", "", x.lower())


def model_in_who(who):
    m = re.search(r"\(([^)]*)\)", who or "")
    return m.group(1).strip() if m else ""


def non_claude(who):
    """True when the session is not Claude Code: the --who names another model, or a Codex/Gemini environment."""
    mod = model_in_who(who).lower()
    if any(w in (who or "").lower() for w in CLAUDE_WORDS):
        return False
    if mod and (re.search(r"gpt|openai|codex|gemini|grok|llama|mistral|deepseek|qwen|\bo\d", mod) or re.search(r"\d", mod)):
        return True
    if os.environ.get("CLAUDECODE"):
        return False
    return (os.environ.get("QUEUE_METER") == "codex" or any(os.environ.get(k) for k in OTHER_ENV if k.startswith(("CODEX", "GEMINI_CLI")))
            or codex_cloud())


def model_clearance(who):
    """The models_tested.md row for the model named in --who: (status, row model) or (None, None)."""
    mod = _nk(model_in_who(who))
    f = WT / "models_tested.md"
    if not mod or not f.exists():
        return None, None
    for line in f.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[0].startswith(("Model", "---")) or not cells[0]:
            continue
        rk = _nk(cells[0].split(",")[0])
        if rk and (rk in mod or mod.startswith(rk)):
            return cells[1], cells[0]
    return None, None


GPT_OK = "GPT-6.1 Terra, xhigh"      # the OpenAI model and setting for market_local (Codex single-shot reader,
# scripts/reader_settings.json; notes/codex_single.md). GPT-6.1 Sol at medium (the earlier one) is still allowed.
GPT_ALLOWED = (("6.1", "terra", "xhigh"), ("6.1", "sol", "medium"))


def gpt_allowed(ml):
    """True if the --who's model text (lower case) names an allowed OpenAI model and setting for market_local"""
    return any(re.search(re.escape(v), ml) and m in ml and re.search(r"\b" + e + r"\b", ml) for v, m, e in GPT_ALLOWED)


def person_in_who(who):
    """The person's name from --who, without the bracketed model: "Jane Doe (GPT-6.1 Sol, medium)" -> "Jane Doe"."""
    return re.sub(r"\s*\(.*$", "", who or "").strip() or "Your Name"


def model_gate(who, ttype=None):
    """None if this session may claim `ttype`; else the message to print (the session must stop and test)."""
    if not non_claude(who):
        return None
    mod, name = model_in_who(who), person_in_who(who)
    def cmds(w, gemini=False):
        solo = f"  inside one chat:      {PY} scripts/markets/feeder.py solo --who {w}"
        if gemini:
            return solo
        return f"  from a terminal:      {PY} scripts/lanes.py --who {w} --engine codex --lanes 40\n" + solo
    if not mod or not any(c.isdigit() for c in mod):
        gem = agent_kind() == "gemini" or bool(re.search(r"gemini", mod, re.I))
        w = f'"{name} (Gemini 3 Pro, high)"' if gem else f'"{name} ({GPT_OK})"'
        return ("MODEL NAME NEEDED: this is not a Claude session, so --who must name the model and setting in brackets "
                f"(this name has {'no model' if not mod else 'no model version: ' + mod}). Use the same name every time"
                + (" (put your exact Gemini model and setting in the brackets)" if gem else "") + ":\n" + cmds(w, gem))
    ml = mod.lower()
    if ttype in ON_TRIAL and re.search(r"gpt|openai|codex", ml) and not gpt_allowed(ml):
        return (f"WRONG MODEL: {mod}. For market_local the project uses {GPT_OK.replace(',', ' at')} reasoning (or "
                f"GPT-6.1 Sol at medium) only: other models and settings were less accurate or cost much more usage "
                f"for this work.\n"
                f"1. Switch the model: in Codex type /model, pick GPT-6.1 Terra, reasoning xhigh (lanes.py sets it "
                f"itself).\n"
                f"2. Then run one of:\n" + cmds(f'"{name} ({GPT_OK})"'))
    if ttype in CALIBRATED_TYPES and gold_dir(ttype) and calibrated(who, ttype):
        return None     # this --who (model and setting) passed the type's calibration on its gold pages
    status, row = model_clearance(who)
    st = (status or "").lower()
    cleared = [t.strip() for t in st.split(":", 1)[1].split(",")] if st.startswith("cleared") and ":" in st else []
    if ttype and any(ttype == c or ttype in c for c in cleared):
        return None
    if ttype in ON_TRIAL and not st.startswith("not cleared"):
        return None     # works on real tasks; Claude re-reads a share of them (checks/) and the owner compares
    if not ttype and cleared:
        return None
    t = ttype or "market_local"
    test_cmd = TEST_CMD.get(t, PY + ' scripts/queue.py calibrate --who "' + who + '" --type ' + t)
    return (f"MODEL TEST NEEDED: {mod} is not cleared for {t} (models_tested.md: "
            f"{(row + ' = ' + status) if status else 'no row yet'}). Do not claim tasks. Run the accuracy test first:\n"
            f"  {test_cmd}\n"
            f"Then put the scores in your row of models_tested.md on queue-state (status `tested, awaiting owner`) and "
            f"stop. Full steps: AGENTS.md.")


def archive_format():
    """The archive format on the queue branch (archive/FORMAT; 0 = no archive yet). Unreadable counts as newer."""
    try:
        return int((WT / "archive" / "FORMAT").read_text().strip() or 0)
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        return 10 ** 6


def archive_gate():
    """Refuse to hand out work when the queue branch's archive is newer than this code reads: such code would not see
    every finished task's files (notes/queue_footprint.md)."""
    f = archive_format()
    if f > QV.ARCHIVE_FORMAT:
        print(f"QUEUE ARCHIVE FORMAT {f} is newer than this code reads ({QV.ARCHIVE_FORMAT}). No work is handed out "
              "until this checkout runs main's latest code: `git pull --ff-only origin main`, then start again.")
        sys.exit(12)


def cmd_claim(a):
    ensure_worktree()
    update_main()
    archive_gate()
    owner_notice()
    ch = code_changes()
    if ch and not os.environ.get("QUEUE_ALLOW_LOCAL_CHANGES"):
        print(f"LOCAL CODE CHANGES: {len(ch)} file(s) of the project's scripts or instructions differ from main in this "
              f"checkout ({', '.join(ch[:5])}{' ...' if len(ch) > 5 else ''}). Everyone must run main's code exactly, so "
              "no work is handed out until they match. Do NOT edit the scripts to make something work: report the problem "
              "to the owner instead. To go back to main's code (this discards the local edits to these files), run:\n"
              "  git checkout -- " + " ".join(ch[:20]) + "\n  git pull --ff-only origin main\n"
              "then run `python3 scripts/doctor.py --who \"<your name>\"` and start again.")
        sys.exit(10)
    if getattr(a, "type", None) == "adv_fetch":     # a fetch, not a reading: no model gate, its own cap and order
        claim_adv_fetch(a)
        return
    g = model_gate(a.who, getattr(a, "type", None) or "market_local")
    if g:
        print(g)
        sys.exit(9)
    n = max(1, int(getattr(a, "batch", 1) or 1))
    n = capped_batch(a, n)
    if not n:
        return
    CLAIM_DEADLINE[0] = time.time() + CLAIM_SECONDS
    got = []
    if getattr(a, "unattended", False) and not a.pilot:
        got = resume_own(a, n)
    if getattr(a, "daily_limit", None) is not None and not a.pilot:
        left = a.daily_limit - done_last_24h(a.who) - len(got)
        if left <= 0 and not got:
            print(f"DAILY LIMIT REACHED: {a.who} finished {a.daily_limit - left} tasks in the last 24 hours (limit "
                  f"{a.daily_limit}). Stop now; the next scheduled run will check again.")
            sys.exit(7)
        n = min(n, len(got) + max(left, 0))
    if n - len(got) > 1 and not a.pilot:
        got += claim_many(a, n - len(got))
    while len(got) < n and not claim_late():
        r = claim_one(a, quiet_empty=bool(got))
        if r is None:
            break
        got.append(r)
    if n == 1 and len(got) == 1 and not getattr(a, "batch", None):
        print(json.dumps(got[0], indent=1))
    else:
        print(json.dumps({"tasks": got, "n": len(got),
                          "note": "Work these tasks AT THE SAME TIME: fetch all their pages, then start one worker "
                                  "subagent per page for every page at once (parallel Agent calls in one turn). "
                                  "Finish each task with its own `done`."}, indent=1))


# A claim gives up after CLAIM_SECONDS (QUEUE_CLAIM_SECONDS), returning what it has: feeder.py kills a claim at 600 s,
# and a kill mid-git leaves the worktree locked. Without a limit, 6 batch attempts and then up to 8 single attempts
# per task, each with up to 12 pushes, ran for half an hour on a busy queue (2026-12-07 report).
CLAIM_SECONDS = float(os.environ.get("QUEUE_CLAIM_SECONDS", "420"))
CLAIM_DEADLINE = [float("inf")]


def claim_late():
    return time.time() > CLAIM_DEADLINE[0]


LATER_PRIORITY = 1000   # deprioritised tasks (screen_state "later") sort after every open task of every priority


def _later_key(key, later):
    """A pool sort key; a deprioritised task's goes after all open work: (LATER_PRIORITY + priority, 2, ...)."""
    return (LATER_PRIORITY + key[0], 2, key[2], max(key[3], 0)) if later else key


def no_rereads(a):
    """No second readings (<id>_R) for this claim: non-Claude models never get them, and `claim --no-rereads` (a
    feeder whose Haiku screen keeps failing: a re-read there would only repeat the OCR-only verdict) asks for none."""
    return non_claude(a.who) or bool(getattr(a, "no_rereads", False))


def no_portal(a):
    """claim --no-portal: this machine cannot prepare portal issues (feeder.py portal_ok: their page images come only
    from Hugging Face, which its network or Python does not reach), so it gets none: no candidate of a source marked
    "portal" (tasks/sources/markets_portal.json) and no open task made from one (a released portal issue). Before
    (2026-12-12), such machines claimed portal issues and released every one at once ("prelocate failed").
    Also without the flag while the machine's portal state (feeder.py portal_ok, kept in PORTAL_STATE) says a portal
    issue failed to prepare here and no probe has read a portal page since: a claim made by any other path (an
    agent's own workflow calling `queue.py claim`) is filtered the same way."""
    if getattr(a, "no_portal", False):
        return True
    return (getattr(a, "type", None) or "market_local") == "market_local" and bool(portal_blocked_here())


# the machine's portal capability, written by feeder.py (portal_ok / portal_failed), read by every claim here
PORTAL_STATE = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / "_portal.json"


def portal_blocked_here(now_=None):
    """Why this machine must not claim portal issues now (feeder.py recorded a failed portal preparation or probe,
    and the block has not run out), else None."""
    try:
        st = json.loads(PORTAL_STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(st, dict) or st.get("ok") is not False:
        return None
    if (now_ or time.time()) >= float(st.get("until") or 0):
        return None
    return st.get("why") or "a portal issue failed to prepare here"


# A portal issue released this often for a failed preparation goes behind all other open work, and the person who
# released it that way in the last PORTAL_BOUNCE_HOURS does not get it again (2026-12-12 evening: 32 portal issues
# released 49 times, the same issues 3-4 times, by two machines that kept claiming them back).
PORTAL_BOUNCE_MAX = int(os.environ.get("QUEUE_PORTAL_BOUNCE_MAX", "3"))
PORTAL_BOUNCE_HOURS = 24
_BOUNCES = {}


def portal_fail_release(note):
    """True for a release note that says the issue could not be prepared (feeder.py: "prelocate failed",
    "portal zooms failed"; a session's own words about portal page images that could not be fetched)."""
    n = (note or "").lower()
    return n.startswith(("prelocate failed", "portal zooms failed")) or "could not be fetched" in n


def portal_bounces():
    """{task id: (releases for a failed preparation, {slug of who released it so in the last PORTAL_BOUNCE_HOURS})}
    from released/log.csv (read once per process)."""
    if "b" not in _BOUNCES:
        out = {}
        try:
            txt = (WT / "released" / "log.csv").read_text(encoding="utf-8")
        except (OSError, ValueError):
            txt = ""
        cut = (now() - dt.timedelta(hours=PORTAL_BOUNCE_HOURS)).isoformat()
        for r in csv.reader(txt.splitlines()):
            if len(r) >= 4 and portal_fail_release(r[3]):
                n, who = out.get(r[1], (0, set()))
                if r[0] >= cut:
                    who.add(slug(r[2]))
                out[r[1]] = (n + 1, who)
        _BOUNCES["b"] = out
    return _BOUNCES["b"]


def drop_portal(a, open_, sources):
    """open_ without the tasks of portal sources when the claim asks for --no-portal (else unchanged), and without
    the portal tasks this person released for a failed preparation lately (portal_bounces)."""
    names = {n for n, s in sources if s.get("portal")}
    if no_portal(a):
        return [t for t in open_ if t.get("source") not in names]
    if not names or not any(t.get("source") in names for t in open_):
        return open_
    b, me = portal_bounces(), slug(a.who)
    return [t for t in open_ if t.get("source") not in names or me not in b.get(t["task_id"], (0, ()))[1]]


def portal_later(open_, sources):
    """The open portal tasks released PORTAL_BOUNCE_MAX times or more for a failed preparation: claimed after all
    other open work (_later_key)."""
    names = {n for n, s in sources if s.get("portal")}
    if not names:
        return set()
    b = portal_bounces() if any(t.get("source") in names for t in open_) else {}
    return {t["task_id"] for t in open_ if t.get("source") in names
            and b.get(t["task_id"], (0, ()))[0] >= PORTAL_BOUNCE_MAX}


# Papers read strictly last (owner, 2026-12-13): the UNL student papers of the portal source (Hesperian student, The
# Nebraskan, The daily Nebraskan; .github/scripts/portal_titles_fix.py STUDENT_LCCNS moves their rows to the end of
# index_markets_portal). Their place in the index was not enough: a batch claim picks at random from a 2,000-wide
# window of the queue's front, and with fewer than 2,000 portal issues left the window reached them (live queue,
# 2026-12-13: 39% of their issues claimed vs 74% of the other portal issues). hold_last keeps them out of every claim
# (candidates and released open tasks) while any other portal or preferred (--prefer) work is in the pool. A source
# may name more such papers: "last_lccns": [...].
HOLD_LAST_LCCNS = frozenset({"unlsn96080316", "unlsn96080313", "unlsn96080312"})


def _lccn_of(tid):
    """The paper of a task id (<PREFIX>_<lccn>_<date>e<ed>[_pNN][_R...])."""
    p = tid.split("_")
    return p[1] if len(p) > 2 else ""


def hold_last(pool, sources):
    """The claim pool (_claim_pool, claim_one) without the tasks of HOLD_LAST_LCCNS (and the sources' "last_lccns")
    while any other portal task or preferred candidate is in it (deprioritised "later" ones aside); the whole pool
    once none is left."""
    last = set(HOLD_LAST_LCCNS).union(*(s.get("last_lccns") or () for _, s in sources))
    tid = lambda x: x[1]["task_id"] if x[1] else x[2][2][0]
    held = [x for x in pool if _lccn_of(tid(x)) in last]
    if not held:
        return pool
    portal = {n for n, s in sources if s.get("portal")}
    rest = [x for x in pool if _lccn_of(tid(x)) not in last]
    if any(x[0][0] < LATER_PRIORITY - 100 and ((x[1].get("source") if x[1] else x[2][0]) in portal
                                               or (x[2] is not None and x[0][3] < 0)) for x in rest):
        return rest
    return pool


def _claim_pool(a, n, wide):
    """Every candidate a batch claim may pick from, sorted: open tasks, then each source's first `wide` candidates."""
    tasks = [t for t in load_tasks() if (not a.type or t["type"] == a.type)]
    open_ = [t for t in tasks if t["status"] == "ready" and task_state(t) in ("ready", "stale")
             and calibrated(a.who, t["type"])]
    blocked, later = screen_split([t["task_id"] for t in open_])
    open_ = [t for t in open_ if t["task_id"] not in blocked]
    if no_rereads(a):
        open_ = [t for t in open_ if not t["task_id"].endswith("_R")]
    open_ = [t for t in open_ if not _own_first_reading(t["task_id"], a.who)]
    sources = load_sources()
    open_ = drop_portal(a, open_, sources)
    later = set(later) | portal_later(open_, sources)
    taken = {p.stem for d in ("claims", "done") for p in (WT / d).glob("*.json")} | {t["task_id"] for t in tasks}
    done_ids = {p.stem for p in (WT / "done").glob("*.json")}
    nc, chk = no_rereads(a), check_ids()
    parts, pref = [], prefer_batches(a)
    for name, src in sources:
        if src.get("portal") and no_portal(a):
            continue
        if src.get("status", "ready") == "ready" and (not a.type or src["type"] == a.type) and calibrated(a.who, src["type"]):
            pc = source_candidates(src, taken, done_ids, wide, chk, not nc, a.who,
                                   rows=_prefer_rows(src, pref, prefer_first(a))) if pref else []
            seen = {c[0] for c in pc}
            parts.append((name, src, [(name, src, c, True) for c in pc] +
                          [(name, src, c, False) for c in source_candidates(src, taken, done_ids, wide, chk, not nc, a.who)
                           if c[0] not in seen]))
    cands = merge_after(parts)      # the portal source right after CA's Nebraska rows, preferred or not
    pool = [(_later_key((int(t.get("priority") or 9), 0, t["task_id"], 0), t["task_id"] in later), t, None)
            for t in open_]
    # --prefer: within its priority, an issue of a preferred batch sorts before the source's own order
    pool += [(_later_key((int(src.get("priority", 5)), 1, "", i - (len(cands) if p and c[0] not in _LATER else 0)),
                         c[0] in _LATER), None, (name, src, c))
             for i, (name, src, c, p) in enumerate(cands)]
    pool.sort(key=lambda x: x[0])
    pool = hold_last(pool, sources)     # the student papers only once no other portal or preferred work is left
    # deprioritised tasks (a decade whose sample and runs showed no local market) only once fewer than n open ones
    # are left: the batch picks spread over a window of the pool, which must not reach them while open work remains
    if sum(1 for x in pool if x[0][0] < LATER_PRIORITY - 100) >= n:
        pool = [x for x in pool if x[0][0] < LATER_PRIORITY - 100]
    return pool


# Batch claims pick at random from a wide window of the queue's front, weighted toward the front. Every volunteer
# picks from the same front, so a narrow window (4n+40, 136 for 24 picks) made most claims collide before pushing:
# replaying 90 min of real claims (2026-12-08), 23% of 24-pick attempts were clean at 136 and 68% at 2,000 (uniform).
# A re-run on 30 of those claims: old rule 18% clean; this rule (W 2,000, decay 1) 50% against the real claims and
# 42% with every claimer on it, picks' median rank 590 (old: 68).
# Weight of the r-th candidate (0-based) in a window of W: (1 - r/W)**CLAIM_DECAY, so reading stays roughly in queue
# order (median pick at about 0.29 W for decay 1). Preferred issues (--prefer, the same list for every feeder) are
# drawn the same way from the preferred candidates, at most CLAIM_PREFER_SHARE of the picks and, in expectation, at
# most CLAIM_PREFER_TAKE of the preferred candidates in view: taking all of them first gave every claimer the same few
# (5 left at the front were all taken by others within 60 s, and every replayed attempt collided).
CLAIM_WINDOW = max(1, int(os.environ.get("QUEUE_CLAIM_WINDOW", "2000")))
CLAIM_DECAY = float(os.environ.get("QUEUE_CLAIM_DECAY", "1"))
CLAIM_PREFER_SHARE = min(1.0, max(0.0, float(os.environ.get("QUEUE_CLAIM_PREFER_SHARE", "0.5"))))
CLAIM_PREFER_TAKE = min(1.0, max(0.0, float(os.environ.get("QUEUE_CLAIM_PREFER_TAKE", "0.25"))))


def _front_sample(xs, k, decay=None):
    """k items of xs (in queue order) at random without replacement, the r-th weighted (1 - r/len)**decay
    (Efraimidis-Spirakis: the k largest u**(1/w))."""
    k = min(k, len(xs))
    if k <= 0:
        return []
    if k == len(xs):
        return list(xs)
    d, m = CLAIM_DECAY if decay is None else decay, len(xs)
    keys = [(random.random() ** (1.0 / max((1.0 - r / m) ** d, 1e-9)), r) for r in range(m)]
    return [xs[r] for _, r in sorted(keys, reverse=True)[:k]]


def _claim_picks(pool, n, window=None, share=None, take=None):
    """The picks of one batch claim from the sorted pool: re-reads (`first`) first, then up to `share` of the rest
    from preferred candidates (and about `take` of those in view at most) and the others from the window, each drawn
    by _front_sample."""
    W = CLAIM_WINDOW if window is None else window
    share = CLAIM_PREFER_SHARE if share is None else share
    take = CLAIM_PREFER_TAKE if take is None else take
    first = [x for x in pool if x[0][0] <= -2][:n]       # Claude re-reads of non-Claude readings go first
    after = [x for x in pool if x[0][0] > -2]
    if not after:
        return first
    top = after[0][0][0]
    pw = [x for x in after if x[0][3] < 0 and x[0][0] == top][:W]      # preferred, at the front's priority
    rest = [x for x in after if not (x[0][3] < 0 and x[0][0] == top)][:W]
    m = n - len(first)
    cap = len(pw) * take                # e.g. 0.25 of 5 preferred: 1 a quarter of the time (rounded at random)
    kp = min(len(pw), int(round(m * share)), int(cap) + (random.random() < cap - int(cap)))
    kr = min(len(rest), m - kp)
    kp = min(len(pw), m - kr)          # too few others: fill up with preferred ones
    return sorted(first + _front_sample(pw, kp) + _front_sample(rest, kr), key=lambda x: x[0])


def claim_where(a):
    """The claiming machine (machine_id) and its cap (claim_cap) for a claim record: open_claims_by_machine counts
    claims per machine, and person_cap adds up the caps of a person's active machines (2026-12-13)."""
    return {"machine": machine_id(), "cap": getattr(a, "claim_cap_m", None) or claim_cap(a)}


def claim_many(a, n):
    """Claim up to n tasks in ONE commit and push (claiming one at a time costs a push, about 5 s, per task).
    Returns the claimed task dicts, possibly fewer than n; [] when nothing is open."""
    pool, wide = None, max(CLAIM_WINDOW, 4 * n + 40)   # candidates per source (and preferred ones) in the pool
    for attempt in range(6):
        if claim_late():
            return []
        if attempt:
            time.sleep(random.uniform(0.5, 2.0))    # machines that collided keep colliding if they retry in step
        if pool is not None:
            # a collision: keep the candidates built last time and drop only those claimed or finished since (the
            # fetched commits); a full rebuild costs a minute on a busy queue, by when the new picks are taken too
            taken = {p.stem for d in ("claims", "done") for p in (WT / d).glob("*.json")}
            pool = [x for x in pool if (x[1]["task_id"] if x[1] else x[2][2][0]) not in taken]
            if len(pool) < 2 * n:
                pool = None
        if pool is None:
            pool = _claim_pool(a, n, wide)
        if not pool:
            return []
        pick = _claim_picks(pool, n)       # spread simultaneous claimers over a wide, front-weighted window
        (WT / "claims").mkdir(exist_ok=True)
        recs = []
        for _, t, cand in pick:
            if cand:
                t = materialize(*cand)
            tid = t["task_id"]
            f = WT / "claims" / f"{tid}.json"
            if f.exists():
                f.unlink()
            f.write_text(json.dumps({"task_id": tid, "type": t["type"], "who": a.who, "claimed_at": now().isoformat(),
                                     "session": session_id(), "main_commit": main_commit(), **claim_where(a)},
                                    indent=1))
            recs.append((t, tid))
        if not getattr(a, "no_status", False):      # --no-status: the feeder's own `status` loop keeps it fresh
            write_status(max_age=ACTION_STATUS_EVERY)
        if push_change(["claims", "tasks", "STATUS.md", "status.json", "progress.json"],
                       f"queue: {a.who} claims {len(recs)} tasks ({recs[0][1]} ...)"):
            return [{"claimed": tid, "type": t["type"], "params": _task_params_out(t, tid), "est_minutes": t.get("est_minutes"),
                     "instructions": str(ROOT / "work" / "types" / f"{t['type']}.md"),
                     "results_dir": f"results/{t['type']}/{tid}"} for t, tid in recs]
        print("(someone claimed at the same moment; retrying the batch)", file=sys.stderr)
        ensure_worktree()
    return []


def claim_one(a, quiet_empty=False):
    for attempt in range(8):
        if claim_late():
            return None
        if attempt:
            time.sleep(random.uniform(0.5, 2.0))    # machines that collided keep colliding if they retry in step
        tasks = [t for t in load_tasks() if (not a.type or t["type"] == a.type)]
        want = ("pilot",) if a.pilot else ("ready",)
        open_ = [t for t in tasks if t["status"] in want and task_state(t) in (t["status"], "stale")]
        sl = set()
        if not a.pilot:
            sb, sl = screen_split([t["task_id"] for t in open_])
            open_ = [t for t in open_ if t["task_id"] not in sb]
            if no_rereads(a):
                open_ = [t for t in open_ if not t["task_id"].endswith("_R")]
        open_ = [t for t in open_ if not _own_first_reading(t["task_id"], a.who)]
        sources = load_sources()
        open_ = drop_portal(a, open_, sources)
        sl = set(sl) | portal_later(open_, sources)
        cands = []  # (name, src, cand) from task sources, in source order
        if not a.pilot:
            taken = {p.stem for d in ("claims", "done") for p in (WT / d).glob("*.json")} | {t["task_id"] for t in tasks}
            done_ids = {p.stem for p in (WT / "done").glob("*.json")}
            nc, chk = no_rereads(a), check_ids()
            parts = []
            for name, src in sources:
                if src.get("portal") and no_portal(a):
                    continue
                if src.get("status", "ready") == "ready" and (not a.type or src["type"] == a.type) \
                        and calibrated(a.who, src["type"]):
                    parts.append((name, src, [(name, src, c) for c in
                                              source_candidates(src, taken, done_ids, 20, chk, not nc, a.who)]))
            cands = merge_after(parts)
        if not a.pilot:
            blocked = sorted({t["type"] for t in open_ if not calibrated(a.who, t["type"])} |
                             {s["type"] for _, s in sources if s.get("kind") == "pages"     # a table source: say why
                              and s.get("status", "ready") == "ready" and (not a.type or s["type"] == a.type)
                              and not calibrated(a.who, s["type"])})
            open_ = [t for t in open_ if t["type"] not in blocked]
            if blocked and not open_ and not cands:
                if quiet_empty:
                    return None
                print("CALIBRATION NEEDED before claiming: " + ", ".join(blocked) +
                      '. Run: python3 scripts/queue.py calibrate --who "<name>" --type <type>')
                sys.exit(5)
        if not open_ and not cands:
            if quiet_empty:
                return None
            held = sum(1 for t in tasks if t["status"] == "held")
            print("NO WORK OPEN" + (f" ({held} tasks are held until the pilot is validated)" if held else ""))
            sys.exit(3)
        pool = [(_later_key((int(t.get("priority") or 9), 0, t["task_id"], 0), t["task_id"] in sl), t, None)
                for t in open_]
        pool += [(_later_key((int(src.get("priority", 5)), 1, "", i), c[0] in _LATER), None, (name, src, c))
                 for i, (name, src, c) in enumerate(cands)]
        pool.sort(key=lambda x: x[0])
        pool = hold_last(pool, sources)
        top = [x for x in pool if x[0][0] <= -2]
        now_ = [x for x in pool if x[0][0] < LATER_PRIORITY - 100] or pool   # deprioritised only when nothing else
        _, t, cand = top[0] if top else random.choice(now_[:20])  # spread simultaneous claimers over different tasks
        if cand:
            t = materialize(*cand)
        tid = t["task_id"]
        (WT / "claims").mkdir(exist_ok=True)
        stale = (WT / "claims" / f"{tid}.json").exists()
        if stale:
            (WT / "claims" / f"{tid}.json").unlink()
            sh("git", "commit", "--quiet", "-am", f"queue: drop stale claim {tid}" + TRAILER)
        rec = {"task_id": tid, "type": t["type"], "who": a.who, "claimed_at": now().isoformat(),
               "session": session_id(), "main_commit": main_commit(), **claim_where(a)}
        (WT / "claims" / f"{tid}.json").write_text(json.dumps(rec, indent=1))
        if not getattr(a, "no_status", False):
            write_status(max_age=ACTION_STATUS_EVERY)
        if push_change(["claims", "tasks", "STATUS.md", "status.json", "progress.json"], f"queue: {a.who} claims {tid}"):
            instr = ROOT / "work" / "types" / f"{t['type']}.md"
            params = _task_params_out(t, tid)
            return {"claimed": tid, "type": t["type"], "params": params,
                    "est_minutes": t.get("est_minutes"), "instructions": str(instr),
                    "results_dir": f"results/{t['type']}/{tid}"}
        print(f"(task {tid} was taken by someone else at the same moment; trying another)", file=sys.stderr)
    if quiet_empty:
        return None
    print("Could not claim after several attempts; wait a minute and retry.")
    sys.exit(4)


def own_claim(tid, who):
    c = read_json(WT / "claims" / f"{tid}.json")
    if not c:
        sys.exit(f"No claim found for {tid}.")
    if slug(c["who"]) != slug(who):
        sys.exit(f"{tid} is claimed by {c['who']}, not {who}.")
    return c


def trial_check(tid, ttype, who):
    """A reading by a non-Claude model of a type on trial: pick it (all of the first CHECK_ALL_FIRST, then 1 in
    CHECK_EVERY) for a Claude re-read, which becomes a ready task at once (priority -2), for Claude only."""
    if ttype not in ON_TRIAL or not non_claude(who) or tid.endswith("_R"):
        return []
    mod = model_in_who(who)
    cd = WT / "checks"; cd.mkdir(exist_ok=True)
    seen = sum(1 for p in cd.iterdir() if p.read_text().strip() == mod)
    if seen < CHECK_ALL_FIRST or int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % CHECK_EVERY == 0:
        (cd / tid).write_text(mod + "\n")
        out = [f"checks/{tid}"]
        t0 = next((t for t in load_tasks() if t["task_id"] == tid), None)
        pf0 = json.loads((t0 or {}).get("params") or "{}").get("file")
        if pf0 and (WT / pf0).exists():
            P = json.loads((WT / pf0).read_text())
            P.update({"task_id": tid + "_R", "replicate_of": tid, "reread": "check"})
            (WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
            (WT / "tasks" / "params" / f"{tid}_R.json").write_text(json.dumps(P, indent=1))
            (WT / "tasks" / "virtual" / f"{tid}_R.json").write_text(json.dumps(
                {**t0, "task_id": tid + "_R", "priority": "-2", "status": "ready",
                 "params": json.dumps({"file": f"tasks/params/{tid}_R.json"})}, indent=1))
            out += [f"tasks/params/{tid}_R.json", f"tasks/virtual/{tid}_R.json"]
        return out
    return []


def unscreened_rescue(tid, ttype, who):
    """A market_local first reading by a non-Claude model (Codex, Gemini) that found NO local report while the Haiku
    page screen did not see every page (no claude CLI on the lane's machine: an OCR-only close, "0 regions: nothing to
    read", or a reader that saw only the OCR's regions) is not left as the issue's verdict: <id>_R becomes a ready
    RESCUE re-read at once ("reread": "rescue", the first reading's priority), offered to Claude only (claim:
    non-Claude models never get <id>_R). Claude's feeder screens every page and reads what it flags; in the panel the
    rescue replaces the first reading if it finds rows (commodities.superseding_rereads).
    Why (notes/codex_audit.md, 2026-12-14): in Claude's blind check re-reads of such closes, Claude found a local report
    in 14-18% of GPT-6.1 Terra's OCR-only closes of English papers and 62% of foreign-language ones (the OCR keyword
    locator is English, and only the Haiku screen reads Fraktur pages), against 0.9% of Claude lanes' screened closes.
    Called after trial_check: an issue it picked for a check already has its Claude re-read. Returns the paths written.
    QUEUE_UNSCREENED_RESCUE=0 turns it off."""
    if os.environ.get("QUEUE_UNSCREENED_RESCUE", "1") == "0":
        return []
    if ttype not in ON_TRIAL or not non_claude(who) or tid.endswith("_R") or (WT / "checks" / tid).exists():
        return []
    res = WT / "results" / ttype / tid
    if _facts_of(read_json(res / "issue.json"), tid)[2] or _haiku_of(read_json(res / "regions.json")):
        return []
    r = tid + "_R"
    if any((WT / d / f"{r}.json").exists() for d in ("tasks/virtual", "tasks/params", "claims", "done")):
        return []
    t0 = read_json(WT / "tasks" / "virtual" / f"{tid}.json") or \
        next((t for t in load_tasks() if t["task_id"] == tid), None)
    pf0 = json.loads((t0 or {}).get("params") or "{}").get("file")
    if not pf0 or not (WT / pf0).exists():
        return []
    P = json.loads((WT / pf0).read_text())
    P.update({"task_id": r, "replicate_of": tid, "reread": "rescue"})
    (WT / "tasks" / "params").mkdir(parents=True, exist_ok=True)
    (WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
    (WT / "tasks" / "params" / f"{r}.json").write_text(json.dumps(P, indent=1))
    row = {k: v for k, v in t0.items() if k != "skip_screen"}
    row.update({"task_id": r, "status": "ready", "params": json.dumps({"file": f"tasks/params/{r}.json"})})
    (WT / "tasks" / "virtual" / f"{r}.json").write_text(json.dumps(row, indent=1))
    return [f"tasks/params/{r}.json", f"tasks/virtual/{r}.json"]


def done_paths(tid, ttype):
    """The files a finish writes, as exact paths: `git add -A results done ...` walks ~40,000 files (0.5 s)."""
    return [f"results/{ttype}/{tid}", f"done/{tid}.json", f"wip/{tid}"]


def cmd_done(a):
    ensure_worktree()
    c = own_claim(a.id, a.who)
    src = Path(a.results).resolve()
    if not src.is_dir():
        sys.exit(f"results directory not found: {src}")
    big = [p for p in src.rglob("*") if p.is_file() and p.stat().st_size > 20 * 1024 * 1024]
    if big:
        sys.exit(f"Refusing files over 20 MB in results (keep images out): {big[:3]}")
    bad = table_check(c["type"], a.id, src)
    if bad:     # stat_table / news_items: the same checks as scripts/stat_tables/validate.py
        print(f"FIX NEEDED {a.id} (nothing was pushed; fix the files, then run `done` again):")
        for e in bad[:40]:
            print(" -", e)
        sys.exit(6)
    dst = WT / "results" / c["type"] / a.id
    if dst.exists():
        QV.rmtree(dst)
    shutil.copytree(src, dst)
    rec = {"task_id": a.id, "type": c["type"], "who": a.who, "claimed_at": c["claimed_at"], "done_at": now().isoformat(),
           "session": session_id(), "machine": machine_id(), "main_commit": main_commit(), "code_changes": code_changes(),
           "items": a.items,
           "tokens": a.tokens, "notes": a.notes,
           "limits": (other_probe(a.who) if non_claude(a.who) else None) or limits_probe()}
    if c["type"] == "adv_fetch":    # the HF shards this fetch shipped (results summary.json, adv_scrape fetch-block)
        sm = read_json(src / "summary.json") or {}
        rec["shards"] = sm.get("shards", [])
        rec["host"] = c.get("host")
        # where they are: [{"repo", "path", "sha256", "bytes"}]; a volunteer's shards are on their own HF dataset
        # until scripts/portal/adv_mirror.py (GitHub Actions) checks and copies them (adv_fetch/mirrored/<id>.json)
        rec["uploads"] = sm.get("files", [])
        rec["shard_repo"] = sm.get("repo", "")
    hits = pending_cap_hits()
    if hits:
        rec["claim_cap"] = hits     # this machine's CLAIM CAP hits since its last finished task (note_cap_hit)
    (WT / "done").mkdir(exist_ok=True)
    (WT / "done" / f"{a.id}.json").write_text(json.dumps(rec, indent=1))
    paths = done_paths(a.id, c["type"]) + trial_check(a.id, c["type"], a.who) + adv_pending_paths(a.id, rec)
    paths += unscreened_rescue(a.id, c["type"], a.who)
    if (WT / "wip" / a.id).exists():
        QV.rmtree(WT / "wip" / a.id)
    if not push_change(paths, f"queue: {a.who} finished {a.id}"):
        # a real conflict (or a push refused for a moment): start from the branch again and retry once
        ensure_worktree()
        shutil.copytree(src, dst, dirs_exist_ok=True)
        (WT / "done" / f"{a.id}.json").write_text(json.dumps(rec, indent=1))
        if not push_change(done_paths(a.id, c["type"]) + adv_pending_paths(a.id, rec), f"queue: {a.who} finished {a.id}"):
            sys.exit("Push failed twice; results are still in your local directory. Retry `done` in a minute.")
    clear_cap_hits(hits)
    print(f"DONE {a.id}: results pushed to branch {BRANCH} at results/{c['type']}/{a.id}")
    update_main(); owner_notice()


def cmd_done_many(a):
    """Finish several of your tasks in ONE commit, with one usage reading. --file is a JSON list of
    {"id", "results", "items", "tokens", "notes"}. Used by scripts/markets/feeder.py for empty issues and, batched,
    for finished readings. Safe to retry: an id this person already finished is skipped (ALREADY). An id that cannot
    be finished (not your claim, results missing) does not hold up the rest: the others are committed, it is printed
    as `NOT_DONE <id>: <why>` and the exit code is 2."""
    ensure_worktree()
    entries = json.load(open(a.file))
    cc = code_changes()
    lim = (other_probe(a.who) if non_claude(a.who) else None) or limits_probe()
    done, already, failed, paths = [], [], [], []
    hits = pending_cap_hits()      # this machine's CLAIM CAP hits, recorded with the first record of the batch
    for e in entries:
        tid = e["id"]
        prev = read_json(WT / "done" / f"{tid}.json")
        if prev and slug(prev.get("who", "")) == slug(a.who):
            already.append(tid)
            continue
        c = read_json(WT / "claims" / f"{tid}.json")
        if prev or not c or slug(c.get("who", "")) != slug(a.who):
            failed.append((tid, "finished by " + prev.get("who", "?") if prev else
                           "not claimed" if not c else "claimed by " + c.get("who", "?")))
            continue
        src = Path(e["results"]).resolve()
        if not src.is_dir():
            failed.append((tid, f"results directory not found: {src}"))
            continue
        bad = table_check(c["type"], tid, src)
        if bad:
            failed.append((tid, "FIX NEEDED: " + "; ".join(bad[:5])))
            continue
        dst = WT / "results" / c["type"] / tid
        if dst.exists():
            QV.rmtree(dst)
        shutil.copytree(src, dst)
        rec = {"task_id": tid, "type": c["type"], "who": a.who, "claimed_at": c["claimed_at"], "done_at": now().isoformat(),
               "session": session_id(), "machine": machine_id(), "main_commit": main_commit(), "code_changes": cc,
               "items": int(e.get("items", 0)),
               "tokens": int(e.get("tokens", 0)), "notes": e.get("notes", ""), "limits": lim}
        if hits and not done:
            rec["claim_cap"] = hits
        (WT / "done").mkdir(exist_ok=True)
        (WT / "done" / f"{tid}.json").write_text(json.dumps(rec, indent=1))
        paths += done_paths(tid, c["type"]) + trial_check(tid, c["type"], a.who)
        paths += unscreened_rescue(tid, c["type"], a.who)
        if (WT / "wip" / tid).exists():
            QV.rmtree(WT / "wip" / tid)
        done.append(tid)
    if done and not push_change(paths,
                                f"queue: {a.who} finished {len(done)} tasks"):
        sys.exit("Push failed; results are still in your local directories. Retry done-many in a minute.")
    if done:
        clear_cap_hits(hits)
    print(f"DONE {len(done)} tasks: " + " ".join(done))
    if already:
        print(f"ALREADY {len(already)} tasks (finished before): " + " ".join(already))
    for tid, why in failed:
        print(f"NOT_DONE {tid}: {why}")
    if failed:
        sys.exit(2)


def cmd_heartbeat(a):
    """Refresh the heartbeat of some of your claims in one commit (feeder.py: the issues it is preparing, holds ready
    or is reading), so they are not taken again STALE_UNWORKED_HOURS after the claim. Prints LOST <id> for an id that
    is no longer your open claim (finished, released, or re-claimed by someone else after it went stale)."""
    ensure_worktree()
    for attempt in range(4):
        beat, lost = [], []
        for tid in a.id:
            f = WT / "claims" / f"{tid}.json"
            c = read_json(f)
            if not c or slug(c.get("who", "")) != slug(a.who) or (WT / "done" / f"{tid}.json").exists():
                lost.append(tid)
                continue
            c["heartbeat"] = now().isoformat()
            c["machine"] = machine_id()     # the machine that holds it now (claims made before 2026-12-13 had none)
            f.write_text(json.dumps(c, indent=1))
            beat.append(tid)
        for t in lost:
            print(f"LOST {t}")
        if not beat:
            return
        if push_change(["claims"], f"queue: {a.who} heartbeats {len(beat)} claims"):
            print(f"HEARTBEAT {len(beat)}")
            return
        ensure_worktree()
    sys.exit("Heartbeat push failed; retry later.")


def cmd_release(a):
    """Release one or more of your claims in one commit. An id that is no longer claimed by you (finished, or already
    released) is skipped with a note, so a release can always be retried safely."""
    ensure_worktree()
    done_ids, skipped = [], []
    for tid in a.id:
        c = read_json(WT / "claims" / f"{tid}.json")
        if not c or slug(c["who"]) != slug(a.who):
            skipped.append(f"{tid} ({'not claimed' if not c else 'claimed by ' + c['who']})")
            continue
        (WT / "claims" / f"{tid}.json").unlink()
        if (WT / "wip" / tid).exists():
            QV.rmtree(WT / "wip" / tid)
        (WT / "released").mkdir(exist_ok=True)
        with open(WT / "released" / "log.csv", "a", newline="") as fh:
            csv.writer(fh).writerow([now().isoformat(), tid, a.who, a.notes or ""])
        done_ids.append(tid)
    for x in skipped:
        print(f"SKIPPED {x}: nothing to release.")
    if not done_ids:
        if len(a.id) == 1 and skipped:
            sys.exit(f"Nothing released: {skipped[0]}.")
        return
    if not getattr(a, "no_status", False):
        write_status(max_age=ACTION_STATUS_EVERY)
    what = done_ids[0] if len(done_ids) == 1 else f"{len(done_ids)} issues"
    if push_change(["claims", "released", "wip", "STATUS.md", "status.json", "progress.json"], f"queue: {a.who} releases {what}"):
        for tid in done_ids:
            print(f"RELEASED {tid}; it is open for others again.")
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
    local = Path(os.environ.get("QUEUE_TASKS_DIR", str(ROOT / "work" / "queue-tasks"))) / f"CAL_{a.type}"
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
    write_status(max_age=ACTION_STATUS_EVERY)
    if not push_change(["calibration", "STATUS.md", "status.json", "progress.json"], f"queue: calibration {a.type} for {a.who}: {'pass' if rec['pass'] else 'fail'}"):
        sys.exit("Could not record the calibration result; retry in a minute.")
    print("CALIBRATION PASSED: you can now claim tasks of this type." if rec["pass"] else
          "CALIBRATION NOT PASSED: do not claim tasks of this type. Tell the person running this session, and include the summary above.")


def cmd_sync(a):
    """Create or update the local queue folder only (no push, no record): used by scripts/doctor.py."""
    ensure_worktree()
    how = "sparse: only its small folders are checked out" if is_sparse() else "full checkout"
    print(f"ok      queue folder {WT} is up to date with {BRANCH} ({how})")


def cmd_sparse(a):
    """Make an existing full queue folder sparse in place (or a new one sparse); `git -C <folder> sparse-checkout
    disable` makes it full again (analysis that reads results/ with plain file tools)."""
    if not sparse_supported():
        sys.exit(f"git {'.'.join(map(str, SPARSE_MIN_GIT))} or newer is needed for a sparse queue folder; this git is "
                 f"{'.'.join(map(str, QV.git_version()))}. Update git (https://git-scm.com/downloads).")
    if not (WT / ".git").exists() or _broken_clone():
        os.environ.pop("QUEUE_FULL_CHECKOUT", None)
        ensure_worktree()
        print(f"ok      queue folder {WT} cloned sparse")
        return
    if is_sparse():
        print(f"ok      queue folder {WT} is already sparse ({', '.join(QV.view(WT).cone())} checked out)")
        return
    before, after = make_sparse()
    _take_clean_mark()
    sync()
    print(f"ok      queue folder {WT} is now sparse: {before:,} files checked out before, {after:,} now")


def cmd_status(a):
    """Rebuild and publish the summaries (STATUS.md, status.json, progress.json). Without --refresh, a copy younger
    than STATUS_EVERY is only printed (see status_fast, which needs no lock)."""
    ensure_worktree()
    if not getattr(a, "refresh", False) and status_age() < STATUS_EVERY:
        print(status_head())
        return
    print(write_status(force=True))
    push_change(["STATUS.md", "status.json", "progress.json"], "queue: status refresh")


def status_fast(a):
    """`status` without the queue lock when the summaries in the queue folder are fresh: only reads STATUS.md (a
    reader running `status` no longer waits for, or holds up, every claim and finish on the machine)."""
    if getattr(a, "refresh", False) or not (WT / ".git").exists():
        return False
    try:
        if status_age() < STATUS_EVERY:
            print(status_head())
            return True
    except Exception:
        pass
    return False


HAVE_LOCK = [False]     # set by __main__ once take_lock() holds the per-worktree queue lock


def take_lock():
    """One queue command at a time per worktree: many reader processes (scripts/lanes.py) finish issues at once, and
    concurrent git commands in one worktree fail on git's index lock. Returns the open lock file, or None when there
    is no writable place for it or no locking module (then it runs unlocked, which is fine for a single session)."""
    lockf = None
    for lp in (Path(str(WT) + ".lock"), ROOT / "work" / ".newspaper-queue.lock",
               Path(__import__("tempfile").gettempdir()) / f"newspaper-queue-{slug(str(WT))[-40:]}.lock"):
        try:
            lp.parent.mkdir(parents=True, exist_ok=True)
            lockf = open(lp, "a+")
            break
        except OSError:
            continue
    if lockf is None:
        print("note: no writable place for the queue lock; running without it (fine for a single session)", file=sys.stderr)
        return None
    try:
        import fcntl
        fcntl.flock(lockf, fcntl.LOCK_EX)
        return lockf
    except ImportError:
        pass
    try:
        import msvcrt       # Windows
    except ImportError:
        print("note: no file-locking module here; running without the queue lock (fine for a single session)",
              file=sys.stderr)
        return lockf
    while True:
        try:
            lockf.seek(0); msvcrt.locking(lockf.fileno(), msvcrt.LK_LOCK, 1)
            return lockf
        except OSError:
            time.sleep(0.1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "claim", "done", "release", "status", "calibrate", "calibrate-score", "checkpoint", "done-many",
                 "sync", "sparse", "heartbeat", "adv-signal", "adv-publish"):
        q = sp.add_parser(name)
        if name not in ("status", "sync", "sparse"):
            q.add_argument("--who", required=True)
        if name == "status":
            q.add_argument("--refresh", action="store_true", help="rebuild and publish the summaries even if fresh")
        if name in ("calibrate", "calibrate-score"):
            q.add_argument("--type", required=True)
        if name == "calibrate-score":
            q.add_argument("--results", required=True)
        if name == "claim":
            q.add_argument("--type")
            q.add_argument("--pilot", action="store_true", help="claim owner-run pilot tasks instead of open ones")
            q.add_argument("--daily-limit", type=int, default=None,
                           help="refuse to claim a new task if this person finished this many in the last 24 hours")
            q.add_argument("--batch", type=int, default=None,
                           help="claim this many tasks at once (prints {\"tasks\": [...]}) so they can be worked in parallel")
            q.add_argument("--prefer", default=None,
                           help="LoC batch names (comma separated, or a file of them): claim issues of these batches "
                                "first (with --batch), then the usual order")
            q.add_argument("--no-status", action="store_true",
                           help="do not rebuild the status summaries (STATUS.md, status.json) with this claim: a "
                                "running feeder refreshes them itself every minute (`status`), off its claims' path")
            q.add_argument("--no-rereads", action="store_true",
                           help="claim no second readings (<id>_R): the feeder asks for this while its Haiku screen fails")
            q.add_argument("--no-portal", action="store_true",
                           help="claim no portal issues (sources marked \"portal\"): the feeder asks for this while it "
                                "cannot read their page images from Hugging Face")
            q.add_argument("--lanes", type=int, default=None,
                           help="the caller's lane count: caps this machine's open market_local claims at max(50, 4 x lanes) "
                                "(the person's: the sum over their active machines, at most 256)")
            q.add_argument("--unattended", action="store_true",
                           help="scheduled run: resume your own unfinished claim first; stop (exit 6) if another session of yours is active")
        if name == "done":
            q.add_argument("--id", required=True)
            q.add_argument("--notes", default="")
        if name == "release":
            q.add_argument("--id", required=True, nargs="+", help="one or more task ids (released in one commit)")
            q.add_argument("--notes", default="")
            q.add_argument("--no-status", action="store_true", help="do not rebuild the status summaries (as claim)")
        if name == "heartbeat":
            q.add_argument("--id", required=True, nargs="+", help="your claimed task ids (one commit)")
        if name == "adv-signal":
            q.add_argument("--id", required=True, help="your adv_fetch claim")
            q.add_argument("--code", required=True, help="429, 503, slow, timeout, 403, challenge or moved")
            q.add_argument("--seconds", type=float, default=0.0, help="the answer's time")
            q.add_argument("--url", default="")
            q.add_argument("--retry-after", type=float, default=0.0, help="the server's Retry-After, in seconds")
        if name == "adv-publish":
            q.add_argument("--file", required=True, help="blocks.jsonl.gz from scripts/portal/adv_fetch.py blocks")
        if name == "checkpoint":
            q.add_argument("--id", required=True)
            q.add_argument("--results", required=True)
        if name == "done-many":
            q.add_argument("--file", required=True, help='JSON list of {"id","results","items","tokens","notes"}')
        if name == "done":
            q.add_argument("--results", required=True)
            q.add_argument("--items", type=int, default=0)
            q.add_argument("--tokens", type=int, default=0,
                           help="total tokens this task used: the sum of the token counts its subagents reported")
    a = p.parse_args()
    if a.cmd == "status" and status_fast(a):
        sys.exit(0)
    _lock = take_lock()     # keep a reference: the lock lasts as long as the file stays open
    HAVE_LOCK[0] = _lock is not None
    try:
        {"check": cmd_check, "claim": cmd_claim, "done": cmd_done, "done-many": cmd_done_many, "release": cmd_release,
         "status": cmd_status, "calibrate": cmd_calibrate, "calibrate-score": cmd_calibrate_score,
         "checkpoint": cmd_checkpoint, "sync": cmd_sync, "sparse": cmd_sparse, "heartbeat": cmd_heartbeat,
         "adv-signal": cmd_adv_signal, "adv-publish": cmd_adv_publish}[a.cmd](a)
    except QueueCloneError as e:
        print(f"FAILED  {e}", file=sys.stderr)
        sys.exit(11)
