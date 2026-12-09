#!/usr/bin/env python3
"""Setup doctor: run this first, on any computer, before working on the queue.

    python3 scripts/doctor.py --who "Your Name"                         (Windows: py scripts\\doctor.py --who "Your Name")
    python3 scripts/doctor.py --who "Your Name (GPT-6.1 Terra, xhigh)"   (Codex / OpenAI; Gemini: its model and setting)

It checks everything a new volunteer needs and fixes what is safe to fix (it updates your copy of the repository with
`git pull --ff-only`). Each problem is one line starting with FAILED, followed by what to do. Run it again until its
last line is READY (exit code 0); it then prints the exact command to start working.

Checks: Python version; git; this checkout is the project's main branch and up to date; the queue folder can be made
and written; the queue branch can be fetched and pushed (a dry-run push, plus the queue's own setup check, which
records your name on the dashboard); network to www.loc.gov, tile.loc.gov and huggingface.co; which agent you are
running (Claude Code, Codex, Gemini) and whether the `claude` or `codex` command that scripts/lanes.py needs is
installed and logged in; whether your plan's usage meter can be read here (if not, it says so and prints commands
with an explicit budget: --no-meter --max-issues N / --hours H); whether this is OpenAI Codex Cloud (there it
recommends feeder.py solo: nested `codex exec` readers can't run in a cloud task); the --who naming rules; and
whether the queue lets your model work on market_local.

Options: --no-fix (don't run git pull), --skip-network (no outside web requests; for tests), --engine claude|codex|gemini
(which reader you will run, if the guess from your environment and --who is wrong).
"""
import argparse, importlib.util, json, os, re, shutil, subprocess, sys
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

FAILS, NOTES = [], []
METER = {"known": None, "reason": ""}     # check_meter(): was the plan usage meter readable here, and if not, why


def ok(msg):
    print("ok      " + msg, flush=True)


def note(msg):
    NOTES.append(msg)
    print("note    " + msg, flush=True)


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
        fail(f"only {free:.1f} GB free on this disk.", "free space first: `python3 scripts/disk_guard.py` deletes the "
             "images of issues already submitted; also delete old scratch copies (queue clones, image caches).")
        return
    (ok if free >= 10 else note)(f"{free:.0f} GB free on this disk" + ("" if free >= 10 else
                                 " (a 32-lane run wants about 10 GB; scripts/disk_guard.py prunes as it goes)"))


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
        fail(f"this checkout is on branch `{br}`, not `main`.",
             "run `git checkout main` (the instructions and scripts on main are the current ones), then run this again.")
        return False
    rc, out = git("fetch", "--quiet", "origin", "main", timeout=180)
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
            fail(f"your copy is {behind} commits behind main and `git pull --ff-only` failed: "
                 + (out.strip().splitlines() or ["?"])[-1][:200],
                 "you have local changes or commits in the way. Keep them elsewhere if you need them, then run "
                 "`git stash` and `git pull` (or clone the repository again), and run this again.")
            return False
    elif behind:
        fail(f"your copy is {behind} commits behind main (old instructions and scripts).", "run `git pull`, then run this again.")
        return False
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
    rc, out = run([sys.executable, str(ROOT / "scripts" / "queue.py"), "sync"], timeout=600, env=env)
    if rc != 0:
        last = [l for l in out.strip().splitlines() if l.strip()]
        why = last[-1][:240] if last else "unknown error"
        if re.search(r"could not read Username|Authentication|403|denied", out, re.I):
            fix = q.push_refusal_advice(out, a.who)
        else:
            fix = ("check your internet connection and that github.com is reachable; in a sandboxed agent (Codex, "
                   f"Gemini) allow writing to {wt} and network access, then run this again.")
        fail(f"could not fetch the queue branch into {wt}: {why}", fix)
        return False
    ok(f"queue folder {wt} is up to date with the queue-state branch")
    rc, out = git("push", "--dry-run", "--quiet", "origin", "HEAD:queue-state", cwd=wt, timeout=180)
    if rc != 0:
        fail("you cannot push to the queue branch (dry run).", q.push_refusal_advice(out, a.who))
        return False
    ok("dry-run push to the queue branch accepted")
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
        elif url == HF:     # optional: the pre-located OCR is in the repo; HF only adds batches made since
            note(f"network {name}: {r[0]}. Optional; reading works without it. For the newest pre-located OCR, "
                 "allow huggingface.co and us.aws.cdn.hf.co.")
        else:
            good = False
            fail(f"network {name}: {r[0]}.", r[1])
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
        good = False
        fail(f".claude/headless-settings.json is missing or broken ({e.__class__.__name__}).",
             "run `git checkout -- .claude/headless-settings.json` (or clone the repository again), then run this again.")
    if engine == "claude":
        if not (ROOT / ".claude" / "agents" / "scan-worker.md").exists():
            note(".claude/agents/scan-worker.md is missing: in-session feeder workers would cost more. `git checkout -- .claude`.")
        exe = shutil.which("claude")
        if not exe:
            fail("the `claude` command (Claude Code) is not installed or not on PATH; scripts/lanes.py needs it.",
                 "install Claude Code (https://docs.claude.com/en/docs/claude-code/setup), run `claude` once and log in "
                 "with your Claude subscription, then run this again.")
            return False
        rc, out = run([exe, "auth", "status"], timeout=60)
        try:
            st = json.loads(out[out.index("{"):out.rindex("}") + 1])
        except ValueError:
            st = None
        if st is None:
            note("could not tell whether `claude` is logged in (old Claude Code?). Run `claude update`; make sure "
                 "`claude` starts without asking you to log in.")
        elif not st.get("loggedIn"):
            good = False
            fail("the `claude` command is not logged in.", "run `claude auth login` (or start `claude` once and log in "
                 "with your Claude subscription), then run this again.")
        elif os.environ.get("ANTHROPIC_API_KEY") or re.search(r"api.?key", str(st.get("authMethod", "")), re.I):
            good = False
            fail("`claude` would use a paid API key (ANTHROPIC_API_KEY), and the project uses no paid APIs.",
                 "unset ANTHROPIC_API_KEY and log in with your Claude subscription (`claude auth login`), then run this again.")
        else:
            ok(f"`claude` is installed and logged in ({st.get('authMethod', 'logged in')})")
    elif engine == "codex":
        exe = shutil.which("codex")
        if not exe:
            if kind == "codex":
                note("the `codex` command is not on PATH here, so scripts/lanes.py can't start Codex readers from this "
                     "shell; work inside this chat with feeder.py solo (printed below), or install the Codex CLI.")
                return good
            fail("the `codex` command (Codex CLI) is not installed or not on PATH; scripts/lanes.py --engine codex needs it.",
                 "install it (`npm install -g @openai/codex`), run `codex login` with your ChatGPT plan, then run this again.")
            return False
        rc, out = run([exe, "login", "status"], timeout=60)
        if rc != 0 or re.search(r"not logged in", out, re.I):
            good = False
            fail("the `codex` command is not logged in.", "run `codex login` and sign in with your ChatGPT plan, then run this again.")
        elif re.search(r"api key", out, re.I):
            good = False
            fail("`codex` is logged in with a paid API key, and the project uses no paid APIs.",
                 "run `codex logout`, then `codex login` with your ChatGPT plan, then run this again.")
        else:
            ok("`codex` is installed and logged in")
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
    it they refuse to run unless given an explicit budget (--no-meter with --max-issues N or --hours H)."""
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
    NOTES.append("usage meter not available")


def setup_check(q, a):
    """The queue's own setup check: records the name on the dashboard and proves a real push works."""
    env = dict(os.environ, QUEUE_NO_NET_PROBE="1")       # the network was probed above
    rc, out = run([sys.executable, str(ROOT / "scripts" / "queue.py"), "check", "--who", a.who], timeout=900, env=env)
    if "can push to the queue branch" in out:
        ok("setup check recorded on the dashboard; a real push to the queue branch worked")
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
        print(f'  {cmd("markets/feeder.py", "solo", "--who", chr(34) + sw + chr(34), "--no-meter --max-issues 20")}')
        print("    Codex Cloud: you (the cloud agent) read each issue yourself, one at a time; follow what it prints "
              "(AGENTS.md, \"The loop\"). The --who must name the model that really reads: run the task on GPT-6.1 "
              "Terra at xhigh reasoning (or GPT-6.1 Sol at medium); the queue refuses other GPT models.")
        print("    Budget: the usage meter can't be read in Codex Cloud, so ask the human for a number of issues "
              "(--max-issues N) or a time (--hours H, keep it inside the task's time limit, e.g. --hours 1) and pass "
              "it on the first call; later `solo --who ...` calls keep it. It prints FINISHED at the budget.")
        print(f'  Before the task ends: {cmd("markets/feeder.py", "stop", "--who", chr(34) + sw + chr(34))} (releases '
              "claimed issues you didn't read). Every finished issue is pushed to the queue at once; nothing in the "
              "repository needs committing. To continue, start a new task and run the same commands (it resumes).")
        cache_note(q)
        return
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
    ap.add_argument("--no-fix", action="store_true", help="only check; don't run git pull")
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
    if os.environ.get("QUEUE_WORKTREE"):
        os.environ["_DOCTOR_QWT"] = "1"
    repo_ok = check_repo(a)
    q = load_queue()
    have_queue = check_queue(q, a) if repo_ok else False
    check_network(a)
    engine = guess_engine(q, a)
    check_agent(q, a, engine)
    who_ok = check_who(q, a, engine, have_queue)
    check_meter(q, a, engine)
    if have_queue and who_ok and not FAILS:
        setup_check(q, a)
    if FAILS:
        print(f"\nNOT READY: {len(FAILS)} problem(s). Fix each FAILED line above, then run "
              f"`{cmd('doctor.py', '--who', chr(34) + (a.who or 'Your Name') + chr(34))}` again.")
        sys.exit(1)
    next_steps(q, a, engine)
    if METER["known"] is False:
        print("\nNO USAGE METER HERE: start only with an explicit budget (--no-meter --max-issues N or --hours H), "
              "as printed above.")
    print("\nREADY")
    sys.exit(0)


if __name__ == "__main__":
    main()
