#!/usr/bin/env python3
"""Setup doctor: run this first, on any computer, before working on the queue.

    python3 scripts/doctor.py --who "Your Name"                         (Windows: py scripts\\doctor.py --who "Your Name")
    python3 scripts/doctor.py --who "Your Name (GPT-6.1 Terra, xhigh)"   (Codex / OpenAI; Gemini: its model and setting)

It checks everything a new volunteer needs and fixes what is safe to fix (it updates your copy of the repository with
`git pull --ff-only`). Each problem is one line starting with FAILED, followed by what to do. Run it again until its
last line is READY (exit code 0); it then prints the exact command to start working.

Checks: Python version; git; free disk, a usable temporary folder, and free inodes for the queue folder (sparse by
default: ~4,000 files; an existing full one is made sparse when inodes run short); this checkout is the project's main branch and up to date; the queue folder can be made
and written; the queue branch can be fetched and pushed (a dry-run push, plus the queue's own setup check, which
records your name on the dashboard); network to www.loc.gov, tile.loc.gov and huggingface.co; which agent you are
running (Claude Code, Codex, Gemini) and whether the `claude` or `codex` command that scripts/lanes.py needs is
installed and logged in (with one tiny live test call: a login that has expired is a blocker, with the command to
sign in again); whether your plan's usage meter can be read here (if not, it says so and prints commands
with an explicit budget: --no-meter --max-issues N / --hours H; Codex runs unmetered and needs neither: they stop when
Codex's own usage limit is hit); whether this is OpenAI Codex Cloud (there it
recommends feeder.py solo: nested `codex exec` readers can't run in a cloud task); the --who naming rules; and
whether the queue lets your model work on market_local; Pillow (PIL), which the feeder's Haiku page screen needs
wherever the `claude` command is installed (missing: the doctor installs it with `python3 -m pip install --user
pillow`; if it can't, a blocker: `pip install pillow`).

Options: --no-fix (don't run git pull or install Pillow), --skip-network (no outside web requests; for tests), --engine claude|codex|gemini
(which reader you will run, if the guess from your environment and --who is wrong).
"""
import argparse, importlib.util, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = "py" if os.name == "nt" else "python3"
SEP = "\\" if os.name == "nt" else "/"
PROJECT_RE = re.compile(r"captgouda24/newspaper-scans(\.git)?/?$", re.I)
PLACEHOLDERS = {"your name", "name", "jane doe", "jane", "anon", "anonymous", "me", "test", "user", "volunteer", "who"}
LOC_ITEM = "https://www.loc.gov/item/sn85032575/1885-11-27/ed-1/?fo=json"     # one real issue (JSON API)
TILE = "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:jan1910v167p1:0300/info.json"
HF = ("https://huggingface.co/datasets/captgouda24/newspaper-ads-data/resolve/main/market_local/bulk_regions/"
      "ct_animals_ver01.jsonl.gz")   # a real file: tests the download CDN too (us.aws.cdn.hf.co)

try:
    sys.stdout.reconfigure(errors="replace")     # never crash on a console that can't print a character
except Exception:
    pass

FAILS, NOTES, WARNS = [], [], []
# Blockers (FAILED, NOT READY) are only what really stops work: no Python 3.9, no git checkout or no fetch from GitHub,
# no write access to the queue branch, no --who, a model the queue refuses, a reader CLI whose login is dead (a live
# test call says "sign in again" / "invalid API key"), no Pillow where the Haiku page screen runs (the doctor installs
# it first; 2026-12-10). Everything else (no usage meter, a busy
# queue branch, low disk, a slow or flaky network, an optional tool missing) is a warning: READY, with the warning.
AGENT_RULE = ("Agents: start the run unless this prints NOT READY. Warnings are not reasons to stop. Retry transient "
              "git/network errors yourself; don't stop to ask the owner. Automatic deletion of regenerable caches "
              "under work/ is expected and allowed. If a run prints LOGIN EXPIRED, don't retry: tell the human the "
              "one command it gives to sign in again (Codex: `codex logout && codex login`; Claude: `claude /login`), "
              "then start again.")
METER = {"known": None, "reason": ""}
CLI = {"ok": True}       # False: the claude/codex command lanes.py needs is missing or not logged in     # check_meter(): was the plan usage meter readable here, and if not, why


def ok(msg):
    print("ok      " + msg, flush=True)


def note(msg):
    NOTES.append(msg)
    print("note    " + msg, flush=True)


def warn(msg, fix=""):
    """Not a blocker: READY is still printed (with this in its WARNINGS list)."""
    WARNS.append(msg)
    print("WARN    " + msg + (("  " + " ".join(fix.split())) if fix else ""), flush=True)


def fail(msg, fix):
    FAILS.append(msg)
    print("FAILED  " + msg + "  FIX: " + " ".join(fix.replace("Fix: ", "").split()), flush=True)


def cmd(script, *args):
    """A command line to show the person, with the right Python command and path separator for this computer."""
    return " ".join([PY, "scripts" + SEP + script.replace("/", SEP)] + list(args))


def codex_label(who):
    """the --who lanes.py records a Codex run under: the name with the central model and setting
    (scripts/reader_settings.json; self_update.who_label)"""
    spec = importlib.util.spec_from_file_location("self_update_doc", ROOT / "scripts" / "self_update.py")
    su = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(su)
    c = su.reader_settings("codex")
    return su.who_label(who, c.get("model") or "gpt-6.1-terra", c.get("effort") or "xhigh")


def run(args, cwd=ROOT, timeout=120, env=None):
    try:
        r = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                           env=env, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, f"{args[0]}: command not found"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    except OSError as e:
        return 126, str(e)


def git(*args, timeout=120, cwd=ROOT):
    return run(["git", *args], cwd=cwd, timeout=timeout)


def load_reader_auth():
    spec = importlib.util.spec_from_file_location("reader_auth", ROOT / "scripts" / "markets" / "reader_auth.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def check_login_live(a, engine, exe):
    """One tiny live model call with the reader CLI (reply OK, cheapest setting; a success is remembered for 10 min).
    `auth status` / `login status` can say "logged in" while the login is dead (an expired or already-used refresh
    token): then every reader fails at once. A login failure is a blocker, with the command that signs in again; a
    timeout, the network or a usage limit is only a warning."""
    if a.skip_network or os.environ.get("DOCTOR_AUTH_PROBE") == "0":
        return True
    ra = load_reader_auth()
    model = None
    if engine == "codex":
        try:
            spec = importlib.util.spec_from_file_location("self_update_doc2", ROOT / "scripts" / "self_update.py")
            su = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(su)
            model = su.reader_settings("codex").get("model") or "gpt-6.1-terra"
        except Exception:
            model = "gpt-6.1-terra"
    r = ra.probe(engine, exe, model)
    if r["status"] == "ok":
        ok(f"`{engine}` answered a test call (its login works)" + (" [checked in the last 10 min]" if r["cached"] else ""))
        return True
    if r["status"] == "env":
        CLI["ok"] = False
        fail(f"could not test `{engine}`: {r['detail']}.",
             "free disk space or inodes (`df -h; df -i`), or `mkdir -p ~/tmp && export TMPDIR=~/tmp`, then run this "
             "doctor again.")
        return False
    if r["status"] == "auth":
        CLI["ok"] = False
        fail(f"`{engine}` is installed but its login has expired or was refused: {r['detail']}. Every reader would "
             "fail at once.", f"run {ra.login_fix(engine)}, then run this doctor again.")
        return False
    warn(f"the test call to `{engine}` did not answer cleanly ({r['detail']}); not a login failure, so carry on "
         "(a timeout, the network or a usage limit; lanes.py waits and retries).")
    return True


SCREEN_CACHE_TTL = 6 * 3600     # a passed Haiku-screen self-test is not repeated for this long
PILLOW_FIX = "pip install pillow"


def screen_would_run():
    """The feeder runs the Haiku page screen wherever the claude CLI is installed and MARKET_HAIKU_SCREEN is not 0
    (haiku_screen.available()), whatever reader the person runs."""
    return os.environ.get("MARKET_HAIKU_SCREEN", "1") != "0" and shutil.which("claude") is not None


def pillow_import_error(py=None):
    """None if Pillow imports in this Python (or in `py`, checked in a fresh process: a module installed a moment ago
    is not always importable in the running one), else the error line."""
    code = "from PIL import Image, ImageDraw"
    if py is None:
        try:
            exec(code, {})
            return None
        except Exception as e:
            return f"{type(e).__name__}: {e}"
    rc, out = run([py, "-c", code], timeout=60)
    return None if rc == 0 else ((out.strip().splitlines() or ["import failed"])[-1])


def install_pillow():
    """`python -m pip install --user pillow` with this Python (plain `install` inside a virtual environment, where
    --user is refused). Returns (ok, detail). Never forces past a system-managed Python (PEP 668): then the person
    installs it their way."""
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    args = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
            *(() if in_venv else ("--user",)), "pillow"]
    rc, out = run(args, timeout=600)
    if rc == 0 and pillow_import_error(sys.executable) is None:
        return True, " ".join(args[2:])
    return False, ((out.strip().splitlines() or [f"pip exited {rc}"])[-1])[:300]


def check_pillow(a):
    """BLOCKER: Pillow (PIL) must import wherever the feeder runs the Haiku page screen. Without it every page fails
    ("No module named 'PIL'") and before 2026-12-10 the feeder went on anyway: issues the OCR alone found empty were
    closed as EMPTY without the screen (an estimated 23% of those hold a local report), the others were read unscreened
    (~16,000 issues on one volunteer's machines, 2026-12-09/10). The doctor installs it itself
    (`python3 -m pip install --user pillow`, like its `git pull`: a fix that is safe) unless --no-fix; if that fails,
    the fix is `pip install pillow`. Returns True if Pillow is there (or the screen does not run here)."""
    if not screen_would_run():
        return True
    err = pillow_import_error()
    if err is None:
        ok("Pillow (PIL) is installed (the Haiku page screen needs it)")
        return True
    if not a.no_fix and not a.skip_network:
        print("        Pillow (PIL) is missing: installing it (`python -m pip install --user pillow`)...", flush=True)
        good, detail = install_pillow()
        if good:
            ok(f"Pillow (PIL) was missing and is now installed (pip {detail})")
            return True
        why = f"{err}; installing it here failed: {detail}"
    else:
        why = err
    fail(f"Pillow (PIL) is not installed for {sys.executable} ({why}). The Haiku page screen fails on every page "
         "without it, and the feeder now refuses to claim issues.",
         f"run `{PILLOW_FIX}` (or `{PY} -m pip install --user pillow`; on a system Python that refuses it, your "
         "package manager's Pillow, e.g. `sudo apt install python3-pil`, or a virtual environment), then run this "
         "doctor again.")
    return False


def check_haiku_screen(a):
    """WARNING check (never a blocker): one Haiku screen call on the bundled test page, cut into views exactly as the
    feeder cuts a real page (scripts/markets/haiku_screen.py --self-test, about $0.0015; a pass is remembered for 6
    hours). The feeder runs this screen on every issue wherever the claude CLI is installed; when it fails, issues are
    screened by the OCR alone, readers get more images, and empty issues are less safe (2026-12-09: it failed on every
    issue on two volunteers' machines for a day, unseen)."""
    if a.skip_network or os.environ.get("MARKET_HAIKU_SCREEN", "1") == "0" or os.environ.get("DOCTOR_SCREEN_PROBE") == "0":
        return
    exe = shutil.which("claude")
    if not exe:
        note("no `claude` command here, so the feeder's Haiku page screen is off (issues are screened by the OCR "
             "alone). Fine for Codex/Gemini; with Claude Code installed and logged in it runs by itself.")
        return
    cache = ROOT / "work" / "haiku-selftest.json"
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("ok") and time.time() - c.get("at", 0) < SCREEN_CACHE_TTL:
            ok(f"the Haiku page screen works here [checked in the last {SCREEN_CACHE_TTL // 3600} hours]")
            return
    except Exception:
        pass
    try:
        spec = importlib.util.spec_from_file_location("haiku_screen_doc", ROOT / "scripts" / "markets" / "haiku_screen.py")
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        good, why = hs.self_test(exe=exe)
    except Exception as e:
        good, why = False, f"{type(e).__name__}: {e}"
    if good:
        ok(f"the Haiku page screen works here (test page: {why})")
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"ok": True, "at": time.time(), "detail": why}), encoding="utf-8")
        except OSError:
            pass
        return
    fix = "run `python3 scripts/markets/haiku_screen.py --self-test` after fixing it, and send its line to the owner."
    low = why.lower()
    if re.search(r"modulenotfounderror|importerror|no module named|cannot import name", low):
        # a module missing on THIS machine fails every page of every issue: a blocker, not a warning
        fail(f"the Haiku page screen FAILED here with a local import error ({why}). Every page would fail; the "
             "feeder refuses to claim issues until it is fixed.",
             (f"run `{PILLOW_FIX}`" if "pil" in low else f"install the missing module (`{PY} -m pip install --user "
              "<module>`)") + ", then run this doctor again.")
        return
    if "pil" in low or "pillow" in low:
        fix = f"install Pillow: `{'py' if os.name == 'nt' else 'python3'} -m pip install pillow`, then " + fix
    elif load_reader_auth().is_auth_error(why):
        fix = "sign in again: `claude /login`, then " + fix
    elif "timeout" in low:
        fix = "check the network (or a usage limit), then " + fix
    elif "cannot run" in low:
        fix = "reinstall Claude Code or put `claude` on PATH, then " + fix
    elif "model" in low or "not found" in low or "not available" in low:
        fix = "this account may not offer the `haiku` model alias (try `claude -p hi --model haiku`), then " + fix
    warn(f"the Haiku page screen FAILED here ({why}). Issues would be screened by the OCR alone: readers get more "
         "images and empty issues are less safe. Not a blocker.", fix)


def load_queue():
    """scripts/queue.py loaded by path (putting scripts/ on sys.path would shadow Python's own `queue` module)."""
    spec = importlib.util.spec_from_file_location("newspaper_queue", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------- checks
def check_python():
    v = sys.version_info
    if v < (3, 9):
        fail(f"Python {v.major}.{v.minor} is too old (3.9 or newer is needed).",
             "install Python 3.11 or newer from https://www.python.org/downloads/ (Windows: tick 'Add python.exe to PATH'"
             ", then use `py`), and run this again with the new Python.")
        return False
    ok(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    if os.name == "nt" and not sys.flags.utf8_mode:
        note("Windows without Python's UTF-8 mode: if a script fails with UnicodeDecodeError or UnicodeEncodeError, "
             "run `setx PYTHONUTF8 1`, open a new terminal, and try again.")
    return True


def check_disk():
    """A reading run keeps page images only until the queue has the results (scripts/disk_guard.py), but it still needs
    a few GB of room; cloud sessions have a per-session allowance that `df` doesn't show."""
    free = shutil.disk_usage(ROOT).free / 1e9
    if free < 4:
        warn(f"only {free:.1f} GB free on this disk: the feeder stops claiming below 4 GB until space is freed.",
             "`python3 scripts/disk_guard.py` deletes the images of issues already submitted (it runs by itself during "
             "a run too); also delete old scratch copies of your own.")
        return
    (ok if free >= 10 else note)(f"{free:.0f} GB free on this disk" + ("" if free >= 10 else
                                 " (a 32-lane run wants about 10 GB; scripts/disk_guard.py prunes as it goes)"))


def check_tempdir():
    """Readers, the doctor's test calls and git all need a temporary folder. Python raises "No usable temporary
    directory found" when none of TMPDIR, /tmp, /var/tmp, ... can take a new file (a full disk, or a filesystem out of
    inodes: a half-made queue clone used them all, 2026-12-10)."""
    import tempfile
    try:
        d = tempfile.mkdtemp(prefix="doctor_")
        os.rmdir(d)
        return True
    except OSError as e:
        fail(f"no usable temporary folder here ({e}).",
             "this usually means the disk is full or out of inodes (`df -h; df -i`); a half-made queue folder "
             f"({Path.home() / '.newspaper-queue'}) can hold most of them: delete it. Or point TMPDIR at a folder you "
             "can write (`mkdir -p ~/tmp && export TMPDIR=~/tmp`). Then run this again.")
        return False


INODE_HEADROOM = 50_000      # free inodes to keep beyond the queue folder (page images, OCR, logs, git's own files)
INODE_TIGHT = 150_000        # an existing FULL queue folder is made sparse below this many free inodes


def check_inodes(q):
    """The number of files (inodes) a filesystem can hold is fixed when it is made; some cloud sandboxes have few
    (Codex Cloud: 524,288). A full queue folder takes ~700,000; a sparse one (the default) ~4,000. Checks the room
    before the queue folder is made, and makes an existing full one sparse in place when inodes run short."""
    wt = Path(q.WT)
    free = q.free_inodes(wt if wt.exists() else wt.parent)
    if free is None:
        return True              # this filesystem has no fixed inode count (Windows, btrfs, ...)
    have = (wt / ".git").exists()
    if have and q._broken_clone():
        note(f"the queue folder {wt} is a clone that never finished (out of inodes or disk). It is removed and "
             "cloned again, sparse, in the next step.")
        return True
    sparse_ok = q.want_sparse()
    if have:
        if q.is_sparse():
            ok(f"queue folder is sparse (only its small folders are checked out); {free:,} free inodes")
            return True
        if free >= INODE_TIGHT:
            ok(f"{free:,} free inodes (full queue folder)")
            return True
        if not q.sparse_supported():
            fail(f"only {free:,} free inodes left (the filesystem's limit on the NUMBER of files) and your full queue "
                 f"folder keeps growing by ~4 files per issue read; git {'.'.join(map(str, q.QV.git_version()))} is too "
                 "old to make it sparse.", f"update git to {'.'.join(map(str, q.SPARSE_MIN_GIT))} or newer, then run "
                 "this again (it makes the queue folder sparse: ~4,000 files instead of ~700,000).")
            return False
        rc, out = run([sys.executable, str(ROOT / "scripts" / "queue.py"), "sparse"], timeout=1800)
        if rc != 0:
            fail(f"only {free:,} free inodes and making the queue folder sparse failed: "
                 + ((out.strip().splitlines() or ["?"])[-1][:300]),
                 f"delete the queue folder ({wt}) and run this again: it is cloned sparse.")
            return False
        ok(f"queue folder made sparse to free inodes ({free:,} were free): "
           + ((out.strip().splitlines() or [""])[-1][:200]))
        return True
    need = q.QUEUE_SPARSE_ENTRIES_EST if sparse_ok else (q.QUEUE_FULL_ENTRIES_EST)
    if not sparse_ok and free >= q.QUEUE_SPARSE_ENTRIES_EST + INODE_HEADROOM and free < need + INODE_HEADROOM:
        fix = ("unset QUEUE_FULL_CHECKOUT" if q.sparse_supported() else
               f"update git to {'.'.join(map(str, q.SPARSE_MIN_GIT))} or newer")
        fail(f"only {free:,} free inodes here (the filesystem's limit on the NUMBER of files, separate from disk "
             f"space), and a FULL queue folder needs about {need:,}.",
             f"{fix}, so the queue folder is sparse (~{q.QUEUE_SPARSE_ENTRIES_EST:,} files); then run this again.")
        return False
    if free < need + INODE_HEADROOM:
        fail(f"only {free:,} free inodes here (the filesystem's limit on the NUMBER of files, separate from disk "
             f"space); the queue folder needs about {need:,} plus room to work.",
             "free inodes (delete old clones, caches, node_modules; `df -i` shows the count), then run this again.")
        return False
    if not sparse_ok:
        why = ("QUEUE_FULL_CHECKOUT is set" if q.sparse_supported() else
               f"git {'.'.join(map(str, q.QV.git_version()))} is older than "
               f"{'.'.join(map(str, q.SPARSE_MIN_GIT))}, which a sparse queue folder needs")
        ok(f"{free:,} free inodes; the queue folder will be a full checkout ({why}: ~{need:,} files)")
        return True
    ok(f"{free:,} free inodes (the queue folder will be sparse: ~{need:,} files, not ~{q.QUEUE_FULL_ENTRIES_EST:,})")
    return True


def check_git():
    if not shutil.which("git"):
        fail("git is not installed.", "install it from https://git-scm.com/downloads (macOS: `xcode-select --install`), "
             "open a new terminal, and run this again.")
        return False
    rc, out = git("--version")
    ok(out.strip() or "git")
    return True


def check_repo(a):
    rc, top = git("rev-parse", "--show-toplevel")
    if rc != 0:
        fail(f"{ROOT} is not a git checkout.", "clone the project: `git clone https://github.com/captgouda24/Newspaper-scans.git`, "
             f"`cd Newspaper-scans`, then `{cmd('doctor.py', '--who', chr(34) + 'Your Name' + chr(34))}`.")
        return False
    rc, url = git("remote", "get-url", "origin")
    url = url.strip()
    if rc != 0:
        fail("this checkout has no `origin` remote.",
             "`git remote add origin https://github.com/captgouda24/Newspaper-scans.git`, then run this again.")
        return False
    if not PROJECT_RE.search(url) and not os.environ.get("QUEUE_REPO_URL"):
        note(f"origin is {url}, not github.com/captgouda24/Newspaper-scans (a fork or a proxy address). That is fine "
             "if it is a copy of the project.")
    rc, br = git("rev-parse", "--abbrev-ref", "HEAD")
    br = br.strip()
    if br != "main":
        warn(f"this checkout is on branch `{br}`, not `main` (the queue hands out work only to main's code).",
             "run `git checkout main` before starting.")
    for i in range(3):             # a network hiccup is retried before it counts
        rc, out = git("fetch", "--quiet", "origin", "main", timeout=180)
        if rc == 0:
            break
        time.sleep(5 * (i + 1) * (0 if os.environ.get("DOCTOR_FAST") else 1))
    if rc != 0:
        fail("could not fetch main from GitHub: " + out.strip().splitlines()[-1][:200] if out.strip() else
             "could not fetch main from GitHub.",
             "check your internet connection (and that github.com is allowed, in a cloud sandbox), then run this again.")
        return False
    behind = int((git("rev-list", "--count", "HEAD..origin/main")[1].strip() or "0"))
    ahead = int((git("rev-list", "--count", "origin/main..HEAD")[1].strip() or "0"))
    dirty = [l for l in git("status", "--porcelain", "--untracked-files=no")[1].splitlines() if l.strip()]
    if behind and not a.no_fix:
        rc, out = git("pull", "--ff-only", "--quiet", "origin", "main", timeout=300)
        if rc == 0:
            ok(f"updated your copy of the repository ({behind} new commits from main). Re-read the instructions "
               "(README.md, then COLLABORATE.md or AGENTS.md): they may have changed.")
            behind = 0
            note("doctor.py itself may have changed with this update: run it once more to use the newest checks.")
        else:
            warn(f"your copy is {behind} commits behind main and `git pull --ff-only` failed: "
                 + (out.strip().splitlines() or ["?"])[-1][:200],
                 "you have local changes or commits in the way; the queue refuses work to changed scripts. Keep them "
                 "elsewhere if you need them, then `git stash` and `git pull` (or clone again).")
    elif behind:
        warn(f"your copy is {behind} commits behind main (old instructions and scripts).", "run `git pull` before starting.")
    else:
        ok("this checkout is up to date with main")
    if ahead:
        note(f"you have {ahead} local commit(s) not on main. Never push to main; the queue scripts push your work to "
             "the queue-state branch by themselves.")
    if dirty:
        note(f"{len(dirty)} file(s) of the repository are changed locally (e.g. {dirty[0][3:]}). Don't edit the "
             "project's scripts or instructions; `git checkout -- <file>` puts one back.")
    return True


def check_queue(q, a):
    """The queue folder (a git worktree of the queue-state branch) exists or can be made, and can be written."""
    wt = Path(q.WT)
    home_wt = Path.home() / ".newspaper-queue"
    if wt != home_wt and not os.environ.get("_DOCTOR_QWT"):     # chosen by queue.py, not set by the person
        note(f"your home folder is not writable here, so the queue folder is {wt} (that works).")
    parent = wt if wt.exists() else wt.parent
    if not q._writable(parent):
        fail(f"cannot write the queue folder {wt}.",
             "set QUEUE_WORKTREE to a folder you can write (e.g. inside this checkout's work/ folder), then run this again.")
        return False
    env = dict(os.environ)
    for i in range(3):             # a network hiccup or a busy branch is retried before it counts
        rc, out = run([sys.executable, str(ROOT / "scripts" / "queue.py"), "sync"], timeout=600, env=env)
        if rc == 0 or re.search(r"could not read Username|Authentication|403|denied", out, re.I):
            break
        time.sleep(5 * (i + 1) * (0 if os.environ.get("DOCTOR_FAST") else 1))
    if rc != 0:
        last = [l for l in out.strip().splitlines() if l.strip()]
        why = last[-1][:240] if last else "unknown error"
        space = re.search(r"FAILED\s+(OUT OF (?:INODES|DISK SPACE).*)", out)
        if space:          # queue.py named it (inodes or bytes) and said what to do
            fail(space.group(1).split(" Fix: ")[0], space.group(1).split(" Fix: ", 1)[1]
                 if " Fix: " in space.group(1) else "free space, delete the partial queue folder, run this again.")
            return False
        kind = q._space_reason(out, wt)
        if kind:
            fail(q.space_advice(kind, wt), "as above; then run this again.")
            return False
        if re.search(r"could not read Username|Authentication|403|denied", out, re.I):
            fix = q.push_refusal_advice(out, a.who)
        else:
            fix = ("check your internet connection and that github.com is reachable; in a sandboxed agent (Codex, "
                   f"Gemini) allow writing to {wt} and network access, then run this again.")
        fail(f"could not fetch the queue branch into {wt}: {why}", fix)
        return False
    ok(f"queue folder {wt} is up to date with the queue-state branch")
    # race-free: a dry run to a new branch name checks the login and write access but can't lose a race to someone
    # else's push (a dry run to queue-state itself was refused as non-fast-forward whenever anyone pushed meanwhile)
    good, out = False, ""
    for i in range(3):
        good, out = q.push_permission(wt)
        if good or q.push_error_kind(out) == "auth":
            break
        time.sleep(5 * (i + 1) * (0 if os.environ.get("DOCTOR_FAST") else 1))
    if not good and q.push_error_kind(out) == "auth":
        fail("you cannot push to the queue branch (dry run).", q.push_refusal_advice(out, a.who))
        return False
    if not good:
        warn("the dry-run push to the queue repository did not answer cleanly ("
             + ((out.strip().splitlines() or ["?"])[-1][:160]) + "); not a permission refusal, so carry on.",
             "the queue commands retry by themselves.")
        return True
    ok("dry-run push to the queue repository accepted (login and write access are fine)")
    return True


def probe(url):
    """None if the URL answers like it should; else a one-line reason."""
    import urllib.error, urllib.request
    try:
        try:
            spec = importlib.util.spec_from_file_location("loc_rate", ROOT / "scripts" / "loc_rate.py")
            lr = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(lr)
            lr.wait(url)                     # keep this machine inside loc.gov's request limits
        except Exception:
            pass
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "newspaper-scans-doctor"}), timeout=45).read(2000)
        return None
    except urllib.error.HTTPError as e:
        q = sys.modules.get("newspaper_queue")
        if q and q.blocked_page(e):
            return (f"HTTP {e.code}: a bot-check (Cloudflare/CAPTCHA) page", "the Library of Congress is blocking this "
                    "network. Use another network (home internet rather than a VPN, cloud server or office proxy), or "
                    "your own computer instead of a cloud sandbox, and run this again.")
        if e.code in (404, 400, 405):
            return None                      # the host answered: reachable
        return (f"HTTP {e.code}", "the server refused the request; wait a few minutes and run this again. If it "
                "keeps failing, tell the project owner.")
    except Exception as e:
        msg = str(getattr(e, "reason", e))
        host = re.sub(r"^https?://([^/]+).*", r"\1", url)
        if re.search(r"tunnel|proxy|407|403", msg, re.I):
            fix = (f"your network or sandbox does not allow {host}. Add www.loc.gov, tile.loc.gov, huggingface.co and "
                   "us.aws.cdn.hf.co to the allowed hosts (Claude cloud: the environment's network settings; Codex: run it with network "
                   "access on), then run this again.")
        else:
            fix = f"check your internet connection and that {host} is reachable, then run this again."
        return (msg[:160], fix)


def check_network(a):
    if a.skip_network:
        note("network checks skipped (--skip-network).")
        return True
    good = True
    for name, url in (("www.loc.gov (newspaper lookups)", LOC_ITEM), ("tile.loc.gov (page images and OCR)", TILE),
                      ("huggingface.co (pre-located OCR regions)", HF)):
        r = probe(url)
        if r is None:
            ok("network " + name)
        elif url == HF:     # optional: the pre-located OCR is in the repo; HF adds batches made since, and the
            # page images of the Nebraska portal issues (feeder.py portal_ok: without them none is claimed here)
            note(f"network {name}: {r[0]}. Optional; reading works without it, but this machine then gets no "
                 "Nebraska portal issues (their page images are only on Hugging Face). Allow huggingface.co and "
                 "us.aws.cdn.hf.co for them and for the newest pre-located OCR.")
        elif re.search(r"bot-check|tunnel|proxy|407|403", r[0], re.I) or "does not allow" in r[1]:
            good = False
            fail(f"network {name}: {r[0]}.", r[1])
        else:          # a timeout or a server error: probably passing; the scripts retry
            warn(f"network {name}: {r[0]} (a timeout or server error, probably passing; the scripts retry).")
    if importlib.util.find_spec("huggingface_hub") is None:     # the feeder reads portal page images with it
        note("Python package huggingface_hub is missing: this machine gets no Nebraska portal issues (their page "
             f"images come from Hugging Face). Optional; to read them too: {PY} -m pip install huggingface_hub")
    return good


def guess_engine(q, a):
    if a.engine:
        return a.engine
    mod = q.model_in_who(a.who or "").lower()
    kind = q.agent_kind()
    if q.codex_cloud() and not re.search(r"gemini", mod):
        return "codex"
    if re.search(r"gemini", mod) or kind == "gemini":
        return "gemini"
    if re.search(r"gpt|openai|codex|\bo\d", mod) or kind == "codex":
        return "codex"
    return "claude"


def check_agent(q, a, engine):
    kind = q.agent_kind()
    if q.codex_cloud():
        ok(f"running inside OpenAI Codex Cloud (a chatgpt.com/codex task container); reader engine: {engine}")
        note("Codex Cloud: scripts/lanes.py can't run here (it starts nested `codex exec` readers, which need the "
             "Codex CLI logged in on this machine, and a cloud task has a time limit). Work with feeder.py solo "
             "instead: you, the cloud agent, read each issue yourself with your own model (printed below).")
        return True
    ok("running inside " + {"claude": "Claude Code", "codex": "Codex", "gemini": "Gemini (CLI or Antigravity)",
                            None: "a plain terminal (no agent detected)"}[kind]
       + f"; reader engine: {engine}" + ("" if a.engine else " (guessed; override with --engine)"))
    good = True
    settings = ROOT / ".claude" / "headless-settings.json"
    try:
        json.loads(settings.read_text(encoding="utf-8"))
        ok(".claude/headless-settings.json is present (headless readers run with its permissions, no prompts)")
    except Exception as e:
        (warn if engine != "claude" else note)(
            f".claude/headless-settings.json is missing or broken ({e.__class__.__name__}): headless Claude readers "
            "(lanes.py --engine claude) need it. Run `git checkout -- .claude/headless-settings.json`.")
        if engine == "claude":
            CLI["ok"] = False
    if engine == "claude":
        if not (ROOT / ".claude" / "agents" / "scan-worker.md").exists():
            note(".claude/agents/scan-worker.md is missing: in-session feeder workers would cost more. `git checkout -- .claude`.")
        exe = shutil.which("claude")
        if not exe:
            CLI["ok"] = False
            warn("the `claude` command (Claude Code) is not installed or not on PATH, so scripts/lanes.py can't start "
                 "readers from this shell; the in-chat feeder loop below works without it.",
                 "for lanes.py: install Claude Code (https://docs.claude.com/en/docs/claude-code/setup) and log in.")
            return good
        rc, out = run([exe, "auth", "status"], timeout=60)
        try:
            st = json.loads(out[out.index("{"):out.rindex("}") + 1])
        except ValueError:
            st = None
        if st is None:
            note("could not tell whether `claude` is logged in (old Claude Code?). Run `claude update`; make sure "
                 "`claude` starts without asking you to log in.")
        elif not st.get("loggedIn"):
            CLI["ok"] = False
            warn("the `claude` command is not logged in, so lanes.py can't start readers yet.",
                 "run `claude auth login` (or start `claude` once and log in with your Claude subscription).")
        elif os.environ.get("ANTHROPIC_API_KEY") or re.search(r"api.?key", str(st.get("authMethod", "")), re.I):
            good = False
            fail("`claude` would use a paid API key (ANTHROPIC_API_KEY), and the project uses no paid APIs.",
                 "unset ANTHROPIC_API_KEY and log in with your Claude subscription (`claude auth login`), then run this again.")
        else:
            ok(f"`claude` is installed and logged in ({st.get('authMethod', 'logged in')})")
        if good and (st is None or st.get("loggedIn")) and not os.environ.get("ANTHROPIC_API_KEY"):
            good = check_login_live(a, "claude", exe) and good
    elif engine == "codex":
        exe = shutil.which("codex")
        if not exe:
            if kind == "codex":
                note("the `codex` command is not on PATH here, so scripts/lanes.py can't start Codex readers from this "
                     "shell; work inside this chat with feeder.py solo (printed below), or install the Codex CLI.")
                return good
            CLI["ok"] = False
            warn("the `codex` command (Codex CLI) is not installed or not on PATH, so lanes.py --engine codex can't run "
                 "here; feeder.py solo inside a Codex chat (below) works without it.",
                 "for lanes.py: `npm install -g @openai/codex`, then `codex login` with your ChatGPT plan.")
            return good
        rc, out = run([exe, "login", "status"], timeout=60)
        if rc != 0 or re.search(r"not logged in", out, re.I):
            CLI["ok"] = False
            warn("the `codex` command is not logged in, so lanes.py can't start Codex readers yet.",
                 "run `codex login` and sign in with your ChatGPT plan.")
        elif re.search(r"api key", out, re.I):
            good = False
            fail("`codex` is logged in with a paid API key, and the project uses no paid APIs.",
                 "run `codex logout`, then `codex login` with your ChatGPT plan, then run this again.")
        else:
            ok("`codex` is installed and logged in")
            good = check_login_live(a, "codex", exe) and good
    return good


def check_who(q, a, engine, have_queue):
    who = (a.who or "").strip()
    if not who:
        fail("no --who given.", f'run `{cmd("doctor.py", "--who", chr(34) + "Your Name" + chr(34))}` with your own name '
             "(the name on the dashboard; use exactly the same name every time).")
        return False
    name = q.person_in_who(who)
    if name.lower().strip("<>\"' ") in PLACEHOLDERS or "<" in who or len(name) < 2:
        fail(f'--who "{who}" looks like a placeholder, not your name.',
             'use your real first and last name, e.g. --who "Ada Lovelace", the same name every time.')
        return False
    mod = q.model_in_who(who)
    kind = q.agent_kind()
    if engine == "claude":
        if mod and q.non_claude(who):
            fail(f'--who "{who}" names a non-Claude model but you will run Claude.',
                 f'drop the brackets: --who "{name}", or pass --engine codex / --engine gemini if that is what you run.')
            return False
        ok(f'--who "{who}" (Claude sessions put no model in the name)')
    else:
        # judge the name as the queue will when this engine runs (lanes.py sets QUEUE_METER=codex for Codex readers)
        os.environ.setdefault("QUEUE_METER" if engine == "codex" else "GEMINI_CLI", "codex" if engine == "codex" else "1")
        # no model in --who: lanes.py adds the central one (and the queue records it); a model named in --who is what
        # a solo chat records, so it is checked as given
        label = codex_label(who) if engine == "codex" and not mod else who
        g = q.model_gate(label, "market_local")
        if g:
            first, rest = g.split("\n", 1)[0], " ".join(l.strip() for l in g.split("\n")[1:])
            fail(first, rest or "see AGENTS.md.")
            return False
        if label != who:
            ok(f'--who "{who}": scripts/lanes.py reads with the project\'s central Codex setting and records your '
               f'issues as "{label}" (Claude re-reads a share to check them)')
        else:
            ok(f'--who "{who}" names the model; the queue lets it work on market_local (Claude re-reads a share to check it)')
    if have_queue:
        rec = Path(q.WT) / "collaborators" / f"{q.slug(who)}.json"
        same = sorted(p.stem for p in (Path(q.WT) / "collaborators").glob("*.json")
                      if p.stem != q.slug(who) and p.stem.startswith(q.slug(name)))
        if rec.exists():
            ok("this name has checked in before: keep using exactly this --who")
        if same:
            note("other names on the dashboard start like yours: " + ", ".join(same[:4]) + ". If one of them is you, "
                 "use that exact --who so your work is counted together.")
    return True


def check_meter(q, a, engine):
    """Can the plan usage meter be read here? lanes.py and feeder.py stop at a usage percentage only if it can; without
    it they refuse to run unless given an explicit budget (--no-meter with --max-issues N or --hours H). Codex is
    unmetered by default (queue.CODEX_UNMETERED): nothing is read and nothing is warned about."""
    if hasattr(q, "meter_off") and q.meter_off(engine):
        METER.update(known=None, reason="")
        ok("usage meter: " + q.CODEX_UNMETERED)
        return
    cloud = q.codex_cloud()
    if engine == "codex" and not cloud and shutil.which("codex"):
        lim = q.meter_reading("codex")
        if lim is None:
            METER.update(known=None, reason="")
            note("usage meter: no Codex reading yet (no session log of the last 6 hours with rate limits). It appears "
                 "once Codex has answered: lanes.py reads it after its first issues and stops if it never appears; "
                 "inside a Codex chat it appears after the chat's first reply.")
            return
    else:
        lim = q.meter_reading(engine, a.who)
    if lim is not None:
        METER.update(known=True)
        five, week = lim.get("five_hour") or {}, lim.get("seven_day") or {}
        ok(f"usage meter readable: 5-hour {five.get('used_pct', '?')}%, weekly {week.get('used_pct', '?')}% (runs stop "
           "at the limits you give, e.g. --week-stop-at 90)")
        return
    METER.update(known=False, reason=q.meter_unavailable_reason(engine))
    print("WARNING USAGE METER NOT AVAILABLE: " + METER["reason"], flush=True)
    print("        What it means: nothing here can stop work at a usage percentage (for example 90% of your weekly "
          "limit). The scripts therefore won't run unmetered by default: start them with an explicit budget, "
          "`--no-meter --max-issues N` (a number of issues) or `--no-meter --hours H`, as printed below, and check "
          "your plan's usage page yourself.", flush=True)
    WARNS.append("usage meter not available here: start with --no-meter and a budget (--max-issues N or --hours H)")


def setup_check(q, a):
    """The queue's own setup check: records the name on the dashboard and proves a real push works."""
    env = dict(os.environ, QUEUE_NO_NET_PROBE="1")       # the network was probed above
    rc, out = run([sys.executable, str(ROOT / "scripts" / "queue.py"), "check", "--who", a.who], timeout=900, env=env)
    if "can push to the queue branch" in out:
        ok("setup check recorded on the dashboard; a real push to the queue branch worked")
        return True
    if "WARN    the queue branch was busy" in out:
        warn("the queue branch was busy (others pushing at the same moment), so the setup check's dashboard record "
             "did not land; your write access is fine.", "start working: the queue commands retry by themselves.")
        return True
    i = out.find("FAILED  could not push")
    detail = out[i:].split("\n\n")[0] if i >= 0 else (out.strip().splitlines() or ["no output"])[-1]
    lines = [l.strip() for l in detail.splitlines()]
    fix = " ".join(l for l in lines[1:] if l) or q.push_refusal_advice("", a.who)
    fail("the queue's setup check could not push to the queue branch.", fix.replace("Fix: ", ""))
    return False


def next_steps(q, a, engine):
    who = a.who
    name = q.person_in_who(who)
    nm = METER["known"] is False          # the meter can't be read here: every command carries an explicit budget
    budget = " --no-meter --max-issues 20" if nm else ""
    print("\nNEXT: start working (from this folder):")
    if q.codex_cloud():
        sw = who if q.model_in_who(who) else f"{name} (GPT-6.1 Terra, xhigh)"
        print(f'  {cmd("markets/feeder.py", "solo", "--who", chr(34) + sw + chr(34)) + budget}')
        print("    Codex Cloud: you (the cloud agent) read each issue yourself, one at a time; follow what it prints "
              "(AGENTS.md, \"The loop\"). The --who must name the model that really reads: run the task on GPT-6.1 "
              "Terra at xhigh reasoning (or GPT-6.1 Sol at medium); the queue refuses other GPT models.")
        if nm:
            print("    Budget: the usage meter can't be read here, so ask the human for a number of issues "
                  "(--max-issues N) or a time (--hours H, keep it inside the task's time limit, e.g. --hours 1) and "
                  "pass it on the first call; later `solo --who ...` calls keep it. It prints FINISHED at the budget.")
        else:
            print("    Codex runs unmetered: no usage meter is read; stop when Codex says its usage limit is reached "
                  "(then run the `feeder.py stop` below). If the human gave a budget, add --max-issues N or --hours H "
                  "on the first call (keep it inside the task's time limit); it prints FINISHED there.")
        print(f'  Before the task ends: {cmd("markets/feeder.py", "stop", "--who", chr(34) + sw + chr(34))} (releases '
              "claimed issues you didn't read). Every finished issue is pushed to the queue at once; nothing in the "
              "repository needs committing. To continue, start a new task and run the same commands (it resumes).")
        cache_note(q)
        return
    if not CLI["ok"]:
        if engine == "claude":
            print(f'  Inside this Claude Code chat: {cmd("markets/feeder.py", "run", "--who", chr(34) + who + chr(34), "--budget window" + (" --no-meter --max-issues 20" if nm else ""))}')
            print("    then follow COLLABORATE.md, \"What the session does\" (feeder.py next / finish). The `claude` "
                  "command lanes.py needs isn't usable here (see the warning); install and log in to use lanes.py:")
        else:
            print(f'  Inside this Codex chat: {cmd("markets/feeder.py", "solo", "--who", chr(34) + name + " (GPT-6.1 Terra, xhigh)" + chr(34)) + budget}')
            print("    you read each issue yourself (AGENTS.md, \"The loop\"). The `codex` command lanes.py needs isn't "
                  "usable here (see the warning); install and log in to use lanes.py:")
    if engine == "claude":
        print(f'  {cmd("lanes.py", "--who", chr(34) + who + chr(34), "--engine claude --auto --every-week --lanes 20" + budget)}')
        print("    recommended: headless Claude readers in a terminal, with the project's central reader settings (Sonnet "
              "single-shot); --auto --every-week moves the lane count so your weekly allowance is used by its reset. "
              "Ctrl-C stops and releases unread issues.")
        print("  Inside one Claude Code chat instead: COLLABORATE.md, \"What the session does\" (feeder.py run / next / "
              "finish). That loop reads with the chat's own model, not the central Sonnet single-shot reader.")
    elif engine == "codex":
        print(f'  {cmd("lanes.py", "--who", chr(34) + name + chr(34), "--engine codex --auto --every-week --lanes 40" + budget)}')
        print("    recommended: headless Codex readers from a normal terminal (not inside Codex), with the project's "
              "central model and setting (scripts/reader_settings.json); the queue records them in your name.")
        print(f'  Inside one Codex chat instead: {cmd("markets/feeder.py", "solo", "--who", chr(34) + name + " (GPT-6.1 Terra, xhigh)" + chr(34)) + budget}'
              "   (set the chat to that model and setting first; then follow what it prints; AGENTS.md, \"The loop\")")
    else:
        print(f'  {cmd("markets/feeder.py", "solo", "--who", chr(34) + who + chr(34)) + (budget or " --no-meter --max-issues 20")}')
        print("    you read each issue yourself, one at a time; follow what it prints (AGENTS.md, \"The loop\"). Gemini "
              "keeps no usage meter a script can read: ask the human for a number of issues or hours and pass it as "
              "--max-issues N or --hours H with --no-meter.")
    if engine in ("claude", "codex"):
        w = who if engine == "claude" else name
        print(f'  Stop lanes.py gently with: {cmd("lanes.py", "--who", chr(34) + w + chr(34), "--stop")} (readers finish '
              f'their issue; unread issues are released).')
    else:
        print(f'  Stop early with: {cmd("markets/feeder.py", "stop", "--who", chr(34) + who + chr(34))} (releases unread issues).')
    if nm and engine in ("claude", "codex"):
        print("  No usage meter here: the commands above carry --no-meter --max-issues 20. Put the human's budget there "
              "(--max-issues N or --hours H); without --no-meter they stop rather than run without a usage limit.")
    cache_note(q)


def cache_note(q):
    if q.codex_cloud():
        print("  Disk: feeder.py solo deletes no cached files (only its own temporary downloads). (Background runs delete only regenerable caches under "
              "work/: page images and OCR of issues already submitted, old reader logs; --keep-cache or "
              "MARKET_KEEP_CACHE=1 turns even that off. Never results, data or your own files.)")
        return
    print("  Disk: a run deletes only regenerable caches under work/ (page images and OCR of issues already submitted, "
          "reader logs older than 2 days); never results, data or your own files. If your agent must never delete "
          "files, add --keep-cache (lanes.py / feeder.py run) or set MARKET_KEEP_CACHE=1; then watch the free disk "
          "space (a 32-lane run once filled 30 GB in a few hours).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", default="", help='your name; non-Claude models add the model, e.g. "Jane Roe (GPT-6.1 Terra, xhigh)"')
    ap.add_argument("--engine", choices=["claude", "codex", "gemini"], default=None)
    ap.add_argument("--no-fix", action="store_true", help="only check; don't run git pull or install Pillow")
    ap.add_argument("--skip-network", action="store_true", help="skip the web requests to loc.gov and huggingface.co")
    a = ap.parse_args()
    print(f"Newspaper-scans setup doctor ({ROOT})\n")
    if not check_python():
        print("\nNOT READY: fix the FAILED line above and run this again.")
        sys.exit(1)
    if not check_git():
        print("\nNOT READY: fix the FAILED line above and run this again.")
        sys.exit(1)
    check_disk()
    check_tempdir()
    if os.environ.get("QUEUE_WORKTREE"):
        os.environ["_DOCTOR_QWT"] = "1"
    repo_ok = check_repo(a)
    q = load_queue()
    room = check_inodes(q)
    have_queue = check_queue(q, a) if repo_ok and room else False
    check_network(a)
    engine = guess_engine(q, a)
    check_agent(q, a, engine)
    if check_pillow(a) and engine in ("claude", "codex") and not q.codex_cloud():
        check_haiku_screen(a)
    who_ok = check_who(q, a, engine, have_queue)
    check_meter(q, a, engine)
    if have_queue and who_ok and not FAILS:
        setup_check(q, a)
    sys.exit(report(q, a, engine, who_ok))


def report(q, a, engine, who_ok):
    """The end of the doctor's output: the start command (always, also when NOT READY), the warnings, the rule for
    agents, then NOT READY (blockers; exit code 1) or READY (exit code 0) as the last line."""
    if who_ok or a.who:
        next_steps(q, a, engine)
    if WARNS:
        print("\nWARNINGS (not reasons to stop):")
        for w in WARNS:
            print("  - " + w)
    print("\n" + AGENT_RULE)
    if FAILS:
        print(f"\nNOT READY: {len(FAILS)} blocker(s). Fix each FAILED line above, then run "
              f"`{cmd('doctor.py', '--who', chr(34) + (a.who or 'Your Name') + chr(34))}` again; then start with "
              "the command above.")
        return 1
    if METER["known"] is False:
        print("\nNO USAGE METER HERE: start with an explicit budget (--no-meter --max-issues N or --hours H), "
              "as printed above.")
    if WARNS:
        print(f"\n{len(WARNS)} warning(s), no blockers: start now with the command above.")
    print("\nREADY")
    return 0

if __name__ == "__main__":
    main()
