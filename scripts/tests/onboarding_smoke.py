#!/usr/bin/env python3
"""End-to-end smoke tests of a new volunteer's first steps, in throwaway sandboxes.

    python3 scripts/tests/onboarding_smoke.py            # all tests; prints PASS/FAIL per test, exit 0 if all pass
    python3 scripts/tests/onboarding_smoke.py -k codex   # only tests whose name contains "codex"
    python3 scripts/tests/onboarding_smoke.py --keep     # keep the sandbox folder (printed) for a look afterwards

What is real and what is not:
  * "GitHub" is a local bare copy of this repository's main branch at HEAD (plus this checkout's uncommitted changes to
    the onboarding files, so they can be tested before they are committed; --head-only skips that). Each volunteer
    is a fresh clone of it (only scripts/, work/types/, .claude/ and the top-level files are checked out).
  * The queue branch is a small synthetic `queue-state` repository built per test (QUEUE_REPO_URL), with a few
    made-up market_local issues. The real queue-state branch is never touched.
  * No outside network: every process gets an HTTP(S) proxy that refuses connections, and network probes are off
    (doctor --skip-network, QUEUE_NO_NET_PROBE). Pre-location comes from a stub `huggingface_hub` (PYTHONPATH) that
    serves bulk-OCR region records for the made-up issues, so nothing is looked up on loc.gov. No model is called:
    the test writes the reader's issue.json itself. `claude` and `codex` on PATH are stubs that report "logged in".
Run as root for the read-only home test (HOME=/proc); otherwise that test is skipped.
"""
import argparse, gzip, json, os, re, shutil, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# this checkout's own versions of these files go into the test "GitHub" copy (so uncommitted fixes are tested)
OVERLAY = ["scripts/queue.py", "scripts/queue_view.py", "scripts/markets/reader_auth.py", "scripts/doctor.py", "scripts/loc_rate.py", "scripts/tests/onboarding_smoke.py",
           "scripts/markets/feeder.py", "scripts/markets/haiku_screen.py", "scripts/lanes.py", "scripts/disk_guard.py",
           "scripts/markets/prefetch_zooms.py", "scripts/markets/staged_images.py", "scripts/markets/prep_profile.py",
           "README.md", "COLLABORATE.md", "AGENTS.md", "GEMINI.md", "scripts/region/rail_vs_papers.py",
           "scripts/region/shocks.py", "scripts/ads/recall/07_portal_ocr_vs_loc.py",
           "scripts/markets/local_test/fetch_rural.py", "scripts/markets/local_test/evalw.py",
           "scripts/markets/local_test/mkparams.py"]
SPARSE = ["scripts", "work/types", ".claude"]
DOCS = ["README.md", "COLLABORATE.md", "AGENTS.md", "GEMINI.md"]
DEAD_PROXY = "http://127.0.0.1:9"
RESULTS = []


# ---------------------------------------------------------------- helpers
def sh(args, cwd=None, env=None, check=True, timeout=600):
    r = subprocess.run(args, cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if check and r.returncode != 0:
        raise RuntimeError(f"$ {' '.join(map(str, args))}\n{r.stdout}{r.stderr}")
    return r


def git(*args, cwd=None, env=None, check=True):
    return sh(["git", *args], cwd=cwd, env=env, check=check)


class Sandbox:
    def __init__(self, base, head_only=False):
        self.base = Path(base)
        self.n = 0
        self.stubs = self.base / "stubs"
        self.bulk = self.base / "bulk"
        self.bin = self.base / "bin"
        self.genv = {"GIT_AUTHOR_NAME": "Smoke Test", "GIT_AUTHOR_EMAIL": "smoke@example.invalid",
                     "GIT_COMMITTER_NAME": "Smoke Test", "GIT_COMMITTER_EMAIL": "smoke@example.invalid",
                     "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(self.base / "devhome"), "PATH": os.environ["PATH"],
                     "GIT_TERMINAL_PROMPT": "0"}
        (self.base / "devhome").mkdir(parents=True)
        self._origin(head_only)
        self._stubs()

    # "GitHub": a bare copy of main at HEAD (+ overlay)
    def _origin(self, head_only):
        self.origin = self.base / "origin.git"
        git("clone", "--quiet", "--bare", "--shared", "--branch", "main", str(ROOT), str(self.origin), env=self.genv)
        # a worktree's local `main` is often stale (it is never checked out there): use GitHub's main as fetched
        # (origin/main) when this checkout has it, so the sandbox has today's scripts (self_update.py...)
        # (SMOKE_MAIN_REF=HEAD tests this checkout's commit as main, e.g. a branch before it is merged)
        ref = os.environ.get("SMOKE_MAIN_REF", "refs/remotes/origin/main")
        r = sh(["git", "rev-parse", "--verify", "-q", ref], cwd=ROOT, env=self.genv, check=False)
        if r.returncode == 0 and r.stdout.strip():
            git("update-ref", "refs/heads/main", r.stdout.strip(), cwd=self.origin, env=self.genv)
        self.stage = self.base / "stage"
        self._sparse_clone(self.origin, self.stage, self.genv)
        changed = []
        if not head_only:
            for rel in OVERLAY:
                src, dst = ROOT / rel, self.stage / rel
                if src.exists() and (not dst.exists() or src.read_bytes() != dst.read_bytes()):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    changed.append(rel)
        if changed:
            git("add", "--sparse", *changed, cwd=self.stage, env=self.genv)
            git("commit", "--quiet", "-m", "smoke test: this checkout's onboarding files", cwd=self.stage, env=self.genv)
            git("push", "--quiet", "origin", "HEAD:main", cwd=self.stage, env=self.genv)
        self.overlaid = changed

    def advance_origin(self):
        """A new commit on "GitHub" main, so existing clones are behind."""
        f = self.stage / "work" / "types" / "_smoke_marker.txt"
        f.write_text(f"newer main {time.time()}\n")
        git("add", "--sparse", str(f.relative_to(self.stage)), cwd=self.stage, env=self.genv)
        git("commit", "--quiet", "-m", "smoke test: newer main", cwd=self.stage, env=self.genv)
        git("push", "--quiet", "origin", "HEAD:main", cwd=self.stage, env=self.genv)

    @staticmethod
    def _sparse_clone(src, dst, env):
        git("clone", "--quiet", "--shared", "--no-checkout", "--branch", "main", str(src), str(dst), env=env)
        git("sparse-checkout", "set", *SPARSE, cwd=dst, env=env)
        git("checkout", "--quiet", "main", cwd=dst, env=env)

    def volunteer(self, name):
        """A fresh clone of main, as a newcomer makes it."""
        d = self.base / "vol" / name
        d.parent.mkdir(parents=True, exist_ok=True)
        self._sparse_clone(self.origin, d, self.genv)
        return d

    # the queue branch: a synthetic queue-state repository
    def queue(self, name, issues, reject_push=False):
        src = self.base / "qsrc" / name
        src.mkdir(parents=True)
        rows = ["task_id,type,status,priority,est_minutes,params"]
        (src / "tasks" / "params").mkdir(parents=True)
        for tid, _ in issues:
            lccn, date = tid.split("_")[1], tid.split("_")[2][:8]
            P = {"task_id": tid, "type": "market_local", "instructions_version": "v2", "replicate_of": None,
                 "source": "smoke", "pages": [
                     {"page_id": f"{lccn}_{date}_e1_s{k:02d}", "lccn": lccn, "paper": "The Smoke Test Gazette",
                      "place": "Testville", "state": "Kansas", "pub_date": f"{date[:4]}-{date[4:6]}-{date[6:]}",
                      "edition": 1, "page_seq": k, "issue_n_pages": 2, "batch": "smoke_batch", "reel": "",
                      "resolve": True} for k in (1, 2)]}
            (src / "tasks" / "params" / f"{tid}.json").write_text(json.dumps(P, indent=1))
            rows.append(f'{tid},market_local,ready,-1,4,"{{""file"": ""tasks/params/{tid}.json""}}"')
        (src / "tasks" / "tasks.csv").write_text("\n".join(rows) + "\n")
        (src / "models_tested.md").write_text(
            "# Non-Claude models\n\n| Model and setting | Status | Tested by | Date |\n|---|---|---|---|\n"
            "| GPT-6.2 Astra, ultra | tested, awaiting owner | someone | 2026-12-06 |\n")
        (src / "README.md").write_text("synthetic queue-state for scripts/tests/onboarding_smoke.py\n")
        git("init", "--quiet", "-b", "queue-state", cwd=src, env=self.genv)
        git("add", "-A", cwd=src, env=self.genv)
        git("commit", "--quiet", "-m", "synthetic queue", cwd=src, env=self.genv)
        bare = self.base / "queues" / f"{name}.git"
        git("clone", "--quiet", "--bare", str(src), str(bare), env=self.genv)
        if reject_push:
            hook = bare / "hooks" / "pre-receive"
            hook.write_text("#!/bin/sh\necho 'remote: Permission to captgouda24/Newspaper-scans.git denied to "
                            "smoke-volunteer.' >&2\necho 'fatal: unable to access: The requested URL returned error: 403' >&2\n"
                            "exit 1\n")
            hook.chmod(0o755)
        # bulk OCR regions for these issues (served by the huggingface_hub stub)
        with gzip.open(self.bulk / "smoke_batch.jsonl.gz", "at") as f:
            for tid, n_regions in issues:
                lccn, date = tid.split("_")[1], tid.split("_")[2][:8]
                regs = [{"page_id": f"{lccn}_{date}_e1_s02", "page_seq": 2, "box": [0.1, 0.5, 0.3, 0.7],
                         "ocr_hint": "LOCAL MARKETS. Wheat 85 Corn 30", "distant_hint": False}][:n_regions]
                f.write(json.dumps({"issue": tid, "pages": [{"page_seq": 1, "ocr": True, "candidates": 0, "iiif_base": None},
                                                            {"page_seq": 2, "ocr": True, "candidates": n_regions,
                                                             "iiif_base": None}],
                                    "regions": regs, "pages_without_ocr": []}) + "\n")
        return "file://" + str(bare)

    def _stubs(self):
        hf = self.stubs / "huggingface_hub"
        hf.mkdir(parents=True)
        (hf / "__init__.py").write_text(textwrap.dedent('''
            """Test stub: serves bulk-OCR region files from SMOKE_BULK_DIR (no network)."""
            import os
            def hf_hub_download(repo_id, filename, repo_type=None, **kw):
                p = os.path.join(os.environ["SMOKE_BULK_DIR"], os.path.basename(filename))
                if not os.path.exists(p):
                    raise FileNotFoundError(p)
                return p
            '''))
        # fake Windows: no fcntl; a msvcrt stand-in that records its calls
        (self.stubs / "winsim.py").write_text(textwrap.dedent('''
            """Run a script as on Windows: `import fcntl` fails; msvcrt is a stand-in (or missing, WINSIM_NO_MSVCRT=1)."""
            import os, runpy, sys, types
            class Block:
                def find_spec(self, name, path=None, target=None):
                    if name == "fcntl" or (name == "msvcrt" and os.environ.get("WINSIM_NO_MSVCRT")):
                        raise ImportError(f"No module named {name!r} (simulated Windows)")
                    return None
            # the standard library decides "am I on Windows?" by trying `import msvcrt` (subprocess, for one): load
            # those modules first, so only the project's own lock code sees the stand-in
            import subprocess, tempfile, shutil, getpass, platform, concurrent.futures, urllib.request, asyncio  # noqa
            sys.modules.pop("fcntl", None)
            sys.meta_path.insert(0, Block())
            if not os.environ.get("WINSIM_NO_MSVCRT"):
                m = types.ModuleType("msvcrt")
                m.LK_LOCK, m.LK_UNLCK, m.LK_NBLCK = 1, 0, 2
                def locking(fd, mode, n):
                    with open(os.environ["WINSIM_LOG"], "a") as f:
                        f.write(f"locking {mode}\\n")
                m.locking = locking
                sys.modules["msvcrt"] = m
            script = sys.argv[1]
            sys.argv = sys.argv[1:]
            sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
            runpy.run_path(script, run_name="__main__")
            '''))
        self.bulk.mkdir()
        self.bin.mkdir()
        (self.bin / "claude").write_text('#!/bin/sh\nif [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": true, '
                                         '"authMethod": "claude.ai"}\'; exit 0; fi\necho "claude stub: no model calls in tests" >&2\nexit 3\n')
        (self.bin / "codex").write_text('#!/bin/sh\nif [ "$1 $2" = "login status" ]; then echo "Logged in using ChatGPT"; '
                                        'exit 0; fi\necho "codex stub: no model calls in tests" >&2\nexit 3\n')
        for f in self.bin.iterdir():
            f.chmod(0o755)

    def env(self, queue_url, home=None, **extra):
        """A newcomer's environment: none of this session's agent variables, a proxy that refuses every outside
        connection, the synthetic queue, and stub claude/codex/huggingface_hub."""
        e = {k: v for k, v in os.environ.items()
             if not re.match(r"(CLAUDE|CODEX|GEMINI|ANTIGRAVITY|QUEUE_|MARKET_|ANTHROPIC|OPENAI|GIT_|HTTPS?_PROXY|"
                             r"https?_proxy|NO_PROXY|no_proxy|ALL_PROXY|all_proxy|PYTHON)", k)}
        if home is None:
            self.n += 1
            home = self.base / "homes" / f"h{self.n}"
            home.mkdir(parents=True)
        e.update(self.genv)
        e.update({"HOME": str(home), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                  "QUEUE_REPO_URL": queue_url, "QUEUE_NO_LIMITS": "1", "QUEUE_NO_NET_PROBE": "1",
                  "HTTP_PROXY": DEAD_PROXY, "HTTPS_PROXY": DEAD_PROXY, "http_proxy": DEAD_PROXY,
                  "https_proxy": DEAD_PROXY, "ALL_PROXY": DEAD_PROXY, "NO_PROXY": "", "no_proxy": "",
                  "PYTHONPATH": str(self.stubs), "PYTHONDONTWRITEBYTECODE": "1", "SMOKE_BULK_DIR": str(self.bulk),
                  "WINSIM_LOG": str(self.base / "winsim.log")})
        e.update({k: v for k, v in extra.items() if v is not None})
        return e


def py(clone, env, *args, timeout=600, win=None):
    pre = [sys.executable, str(Path(env["PYTHONPATH"]) / "winsim.py")] if win else [sys.executable]
    return sh([*pre, *args], cwd=clone, env=env, check=False, timeout=timeout)


def out(r):
    return (r.stdout or "") + (r.stderr or "")


def queue_has(url, path):
    bare = url.removeprefix("file://")
    return git("--git-dir", bare, "cat-file", "-e", f"queue-state:{path}", check=False).returncode == 0


def expect(cond, what, r=None):
    if not cond:
        raise AssertionError(what + (f"\n--- exit {r.returncode}; output:\n{out(r)[-2500:]}" if r is not None else ""))


def last_line(r):
    lines = [l for l in (r.stdout or "").splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


# ---------------------------------------------------------------- tests
def t_docs_consistent(sb):
    """Every doc starts with doctor.py; every script and subcommand the docs mention exists; Gemini points to AGENTS."""
    c = sb.volunteer("docs")
    for d in ("README.md", "COLLABORATE.md", "AGENTS.md"):
        head = "\n".join((c / d).read_text(encoding="utf-8").splitlines()[:15])
        expect("scripts/doctor.py" in head, f"{d}: the first 15 lines don't say to run scripts/doctor.py")
    expect("AGENTS.md" in (c / "GEMINI.md").read_text(encoding="utf-8"), "GEMINI.md doesn't point to AGENTS.md")
    feeder_src = (c / "scripts/markets/feeder.py").read_text(encoding="utf-8")
    feeder_cmds = set(re.findall(r'"(\w+)"', feeder_src[feeder_src.index('for n in ("run"'):][:120]))
    queue_src = (c / "scripts/queue.py").read_text(encoding="utf-8")
    queue_cmds = set(re.findall(r'"([\w-]+)"', queue_src[queue_src.index('for name in ("check"'):][:200]))
    for d in DOCS:
        txt = (c / d).read_text(encoding="utf-8")
        for p in set(re.findall(r"scripts/[\w/]+\.py", txt)):
            expect((c / p).exists(), f"{d} mentions {p}, which does not exist")
        for sub in re.findall(r"feeder\.py (\w+)", txt):
            expect(sub in feeder_cmds, f"{d} uses `feeder.py {sub}`, which is not a feeder command")
        for sub in re.findall(r"queue\.py ([a-z][\w-]+)", txt):
            expect(sub in queue_cmds, f"{d} uses `queue.py {sub}`, which is not a queue command")
        expect("market_local" in txt or d == "GEMINI.md", f"{d} does not mention market_local")


def t_stdlib_queue_not_shadowed(sb):
    """scripts/queue.py must never hide Python's own `queue` module (it crashed the feeder once)."""
    c = sb.volunteer("shadow")
    e = sb.env("file:///nonexistent")
    r = py(c, e, "-c", "import sys; sys.path.insert(0, 'scripts/markets'); import feeder; import queue, concurrent.futures; "
                       "assert hasattr(queue, 'Queue'), queue.__file__; print('stdlib queue ok')")
    expect(r.returncode == 0 and "stdlib queue ok" in r.stdout, "importing feeder made `import queue` load scripts/queue.py", r)
    for f in sorted((c / "scripts").glob("*.py")):
        s = f.read_text(encoding="utf-8", errors="replace")
        expect(not re.search(r"sys\.path\.(insert|append)\([^)]*(Path\(__file__\)\.resolve\(\)\.parent\)|dirname\(__file__\))",
                             s), f"{f.name} puts scripts/ on sys.path (shadows the stdlib queue module)")


def t_no_personal_paths(sb):
    """No collaborator's or machine's own paths in the project's scripts and docs."""
    c = sb.volunteer("paths")
    bad = re.compile(r"[A-Za-z]:\\\\?Users\\\\?\w|/Users/\w+/|/home/\w+/|/root/\w|/tmp/claude-")
    hits, soft = [], []
    for f in [*(c / "scripts").rglob("*.py"), *(c / d for d in DOCS), *(c / "work" / "types").glob("*.md")]:
        if f.name == "onboarding_smoke.py":
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if bad.search(line) and "example" not in line.lower() and "~/" not in line:
                # task instruction files show the owner's checkout in prompt examples: reported, not fatal
                (soft if f.parent.name == "types" else hits).append(f"{f.relative_to(c)}:{i}: {line.strip()[:90]}")
    expect(not hits, "personal or machine paths:\n  " + "\n  ".join(hits[:10]))
    if soft:
        return "PASS   (warning, machine path in an instruction file: " + "; ".join(soft[:3]) + ")"


def t_normal_home(sb):
    """A newcomer on an ordinary computer: doctor says READY, the setup check is recorded on the queue branch."""
    url = sb.queue("normal", [("ML_sntest01_18800105e1", 1)])
    c = sb.volunteer("normal")
    e = sb.env(url)
    r = py(c, e, "scripts/doctor.py", "--who", "Test Volunteer", "--skip-network")
    expect(r.returncode == 0 and last_line(r) == "READY", "doctor is not READY on a normal computer", r)
    expect("lanes.py --who \"Test Volunteer\" --engine claude" in r.stdout, "doctor did not print the lanes command", r)
    expect(queue_has(url, "collaborators/test-volunteer.json"), "setup check was not recorded on the queue branch", r)
    expect((Path(e["HOME"]) / ".newspaper-queue" / ".git").exists(), "queue folder not in ~/.newspaper-queue", r)
    r = py(c, e, "scripts/queue.py", "check", "--who", "Test Volunteer")
    expect(r.returncode == 0 and "SETUP OK" in r.stdout, "queue.py check is not SETUP OK", r)
    r = py(c, e, "scripts/doctor.py", "--skip-network")
    expect(r.returncode == 1 and "FAILED  no --who" in r.stdout and last_line(r) != "READY", "doctor without --who must fail", r)
    r = py(c, e, "scripts/doctor.py", "--who", "Your Name", "--skip-network")
    expect(r.returncode == 1 and "placeholder" in r.stdout, "doctor accepted a placeholder name", r)


def t_behind_main(sb):
    """A clone made before main changed: doctor updates it (git pull --ff-only); with --no-fix it warns to pull (a
    warning, not a blocker: every claim pulls main itself)."""
    url = sb.queue("behind", [("ML_sntest02_18800105e1", 0)])
    c1, c2 = sb.volunteer("behind1"), sb.volunteer("behind2")
    sb.advance_origin()
    r = py(c1, sb.env(url), "scripts/doctor.py", "--who", "Late Volunteer", "--skip-network", "--no-fix")
    expect(r.returncode == 0 and last_line(r) == "READY" and "WARN    your copy is 1 commits behind main" in r.stdout
           and "git pull" in r.stdout, "doctor --no-fix missed an old checkout (or made it a blocker)", r)
    r = py(c2, sb.env(url), "scripts/doctor.py", "--who", "Late Volunteer", "--skip-network")
    expect(r.returncode == 0 and "updated your copy" in r.stdout and last_line(r) == "READY", "doctor did not update", r)
    expect((c2 / "work/types/_smoke_marker.txt").exists(), "the pull did not bring the new commit", r)


def t_readonly_home(sb):
    """Cloud sandboxes with a read-only home folder: the queue folder falls back into the checkout's work/."""
    if os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() != 0 or not Path("/proc").is_dir():
        return "SKIP (needs root on Linux, for HOME=/proc)"
    try:
        Path("/proc/.write-test").touch()
        return "SKIP (/proc is writable here)"
    except OSError:
        pass
    url = sb.queue("rohome", [("ML_sntest03_18800105e1", 0)])
    c = sb.volunteer("rohome")
    e = sb.env(url, home=Path("/proc"))
    r = py(c, e, "scripts/doctor.py", "--who", "Sandbox Volunteer", "--skip-network")
    expect(r.returncode == 0 and last_line(r) == "READY", "doctor is not READY with a read-only home", r)
    expect((c / "work" / ".newspaper-queue" / ".git").exists(), "queue folder did not fall back to work/", r)
    expect("home folder is not writable" in r.stdout, "doctor did not explain the fallback", r)
    r = py(c, e, "scripts/queue.py", "check", "--who", "Sandbox Volunteer")
    expect(r.returncode == 0 and "SETUP OK" in r.stdout, "queue.py check failed with a read-only home", r)


def t_no_push_access(sb):
    """A volunteer who can read but not write: both the check and doctor say to ask the owner for collaborator access."""
    url = sb.queue("nopush", [("ML_sntest04_18800105e1", 0)], reject_push=True)
    c = sb.volunteer("nopush")
    e = sb.env(url)
    r = py(c, e, "scripts/queue.py", "check", "--who", "Reader Only")
    expect(r.returncode == 1, "check passed without push access", r)
    expect("ask them to add you as a collaborator" in r.stdout and "invitations" in r.stdout
           and "smoke-volunteer" in r.stdout, "check did not say to ask the owner for collaborator access", r)
    r = py(c, e, "scripts/doctor.py", "--who", "Reader Only", "--skip-network")
    expect(r.returncode == 1 and last_line(r) != "READY", "doctor READY without push access", r)
    fl = [l for l in r.stdout.splitlines() if l.startswith("FAILED")]
    expect(any("collaborator" in l and "FIX:" in l for l in fl), "doctor's FAILED line lacks the collaborator fix", r)
    expect(not queue_has(url, "collaborators/reader-only.json"), "a refused push still changed the queue")


def t_codex_wrong_model(sb):
    """Codex with no model or the wrong model in --who: refused (exit 9) with the exact command to run instead."""
    url = sb.queue("codexwrong", [("ML_sntest05_18800105e1", 0)])
    c = sb.volunteer("codexwrong")
    e = sb.env(url, CODEX_SANDBOX="seatbelt", CODEX_THREAD_ID="smoke")
    good = '"Codex Tester (GPT-6.1 Terra, xhigh)"'
    r = py(c, e, "scripts/queue.py", "claim", "--who", "Codex Tester", "--type", "market_local")
    expect(r.returncode == 9 and "MODEL NAME NEEDED" in r.stdout and f"feeder.py solo --who {good}" in r.stdout,
           "no-model refusal lacks the exact command", r)
    r = py(c, e, "scripts/queue.py", "claim", "--who", "Codex Tester (GPT-6.2 Astra, ultra)", "--type", "market_local")
    expect(r.returncode == 9 and "WRONG MODEL" in r.stdout and f"lanes.py --who {good} --engine codex" in r.stdout
           and "/model" in r.stdout, "wrong-model refusal lacks the exact command", r)
    r = py(c, e, "scripts/markets/feeder.py", "solo", "--who", "Codex Tester (GPT-6.2 Astra, ultra)")
    expect(r.returncode == 9 and "WRONG MODEL" in out(r) and good in out(r), "feeder solo did not relay the refusal", r)
    r = py(c, e, "scripts/doctor.py", "--who", "Codex Tester (GPT-6.2 Astra, ultra)", "--skip-network")
    expect(r.returncode == 1 and "FAILED  WRONG MODEL" in r.stdout and good in r.stdout, "doctor accepted the wrong model", r)
    e2 = sb.env(url, QUEUE_METER="codex")         # how lanes.py marks Codex readers
    r = py(c, e2, "scripts/queue.py", "claim", "--who", "Codex Tester", "--type", "market_local")
    expect(r.returncode == 9 and "MODEL NAME NEEDED" in r.stdout, "QUEUE_METER=codex alone was not treated as Codex", r)
    expect(not queue_has(url, "claims/ML_sntest05_18800105e1.json"), "a refused claim was recorded")


def t_gemini_name(sb):
    """Gemini without a model in --who: refused with a Gemini example and the solo command; doctor picks solo."""
    url = sb.queue("gemini", [("ML_sntest08_18800105e1", 0)])
    c = sb.volunteer("gemini")
    e = sb.env(url, GEMINI_CLI="1")
    r = py(c, e, "scripts/queue.py", "claim", "--who", "Gem Tester", "--type", "market_local")
    expect(r.returncode == 9 and "MODEL NAME NEEDED" in r.stdout and 'feeder.py solo --who "Gem Tester (Gemini' in r.stdout
           and "lanes.py" not in r.stdout, "Gemini refusal lacks the solo command", r)
    r = py(c, e, "scripts/doctor.py", "--who", "Gem Tester (Gemini 3 Pro, high)", "--skip-network")
    expect(r.returncode == 0 and last_line(r) == "READY" and "engine: gemini" in r.stdout
           and 'feeder.py solo --who "Gem Tester (Gemini 3 Pro, high)"' in r.stdout, "doctor not READY for Gemini", r)


def _solo_cycle(sb, c, e, who, url, read_id, empty_id, win=None):
    # stub the zoom pre-fetch (the only loc.gov step left after bulk pre-location): a cached zooms.json with one image
    wd0 = c / "work" / "queue-tasks" / read_id
    (wd0 / "pages").mkdir(parents=True, exist_ok=True)
    img = wd0 / "pages" / "zoom_p2.jpg"
    img.write_bytes(b"\xff\xd8\xff\xd9")
    (wd0 / "zooms.json").write_text(json.dumps([{"path": str(img), "page_seq": 2, "page_id": read_id.split("_")[1] + "_"
                                                 + read_id.split("_")[2][:8] + "_e1_s02", "box": [0.08, 0.48, 0.32, 0.72],
                                                 "kind": "zoom"}]))
    # no usage meter in the sandbox (QUEUE_NO_LIMITS, no Codex session log): with the meter on (Codex: opt-in,
    # QUEUE_CODEX_METER=1; Codex runs unmetered by default) and without a budget, solo refuses (exit 8)
    r = py(c, dict(e, QUEUE_CODEX_METER="1"), "scripts/markets/feeder.py", "solo", "--who", who, "--max-seconds", "120",
           win=win)
    expect(r.returncode == 8 and "METER UNAVAILABLE" in r.stdout and "--no-meter" in r.stdout,
           "solo ran without a meter or a budget", r)
    r = py(c, e, "scripts/markets/feeder.py", "solo", "--who", who, "--max-seconds", "120", "--no-meter",
           "--max-issues", "5", win=win, timeout=900)
    expect(r.returncode == 0 and f"READ {read_id}" in r.stdout, "solo did not hand out the issue to read", r)
    m = re.search(r"python3 scripts/markets/feeder\.py finish (\S+) --who \"([^\"]+)\"", r.stdout)
    expect(m and m.group(1) == read_id and m.group(2) == who, "solo did not print the finish command", r)
    expect(queue_has(url, f"done/{empty_id}.json"), "the issue with nothing to read was not finished automatically", r)
    r2 = py(c, e, "scripts/markets/feeder.py", "solo", "--who", who, win=win)
    expect(r2.returncode == 0 and "RESUME" in r2.stdout and f"READ {read_id}" in r2.stdout,
           "an unfinished issue was not handed out again", r2)
    wdir = c / "work" / "queue-tasks" / read_id         # queue.py's default task folder (QUEUE_TASKS_DIR)
    issue = json.loads((wdir / "out" / "issue.json").read_text())
    issue.update(pages_checked=[2], notes="smoke test reading", reports=[{
        "page_seq": 2, "bbox": [0.1, 0.5, 0.3, 0.7], "distant": False, "heading": "LOCAL MARKETS.",
        "market_place": "Testville", "date_text": None, "source_text": None, "note": None,
        "rows": [{"section": None, "commodity_text": "Wheat", "grade_text": None, "price_text": "85", "per_text": "bu",
                  "side": "buying", "legible": True}]}])
    (wdir / "out" / "issue.json").write_text(json.dumps(issue, indent=1))
    r = py(c, e, "scripts/markets/feeder.py", "finish", read_id, "--who", who, "--tokens", "0", win=win)
    expect(r.returncode == 0 and f"DONE {read_id}" in r.stdout, "finish did not submit the issue", r)
    expect(queue_has(url, f"done/{read_id}.json") and queue_has(url, f"results/market_local/{read_id}/issue.json"),
           "the finished issue is not on the queue branch", r)
    r = py(c, e, "scripts/markets/feeder.py", "solo", "--who", who, "--max-seconds", "60", win=win)
    expect(r.returncode == 0 and "FINISHED" in r.stdout, "solo did not say FINISHED when the queue was empty", r)


def t_codex_solo_cycle(sb):
    """Codex with the right model: doctor READY (prints the Codex commands), then claim -> read -> finish -> done."""
    a, b = "ML_sntest06_18800105e1", "ML_sntest06_18800112e1"
    url = sb.queue("codexok", [(a, 1), (b, 0)])
    c = sb.volunteer("codexok")
    e = sb.env(url, CODEX_SANDBOX="seatbelt", CODEX_THREAD_ID="smoke")
    who = "Codex Tester (GPT-6.1 Terra, xhigh)"
    r = py(c, e, "scripts/doctor.py", "--who", who, "--skip-network")
    expect(r.returncode == 0 and last_line(r) == "READY", "doctor not READY for Codex with the right model", r)
    expect("engine: codex" in r.stdout and f'feeder.py solo --who "{who}"' in r.stdout
           and "--engine codex --auto --every-week --lanes 40" in r.stdout, "doctor did not give the Codex commands", r)
    _solo_cycle(sb, c, e, who, url, a, b)


def t_windows_locks(sb):
    """Fake Windows (no fcntl): the queue and feeder take their locks through msvcrt; a whole solo cycle works.
    With neither module, the queue still runs (unlocked) instead of crashing."""
    a, b = "ML_sntest07_18800105e1", "ML_sntest07_18800112e1"
    url = sb.queue("windows", [(a, 1), (b, 0)])
    c = sb.volunteer("windows")
    e = sb.env(url)
    log = Path(e["WINSIM_LOG"])
    log.unlink(missing_ok=True)
    r = py(c, e, "scripts/queue.py", "check", "--who", "Win Volunteer", win=True)
    expect(r.returncode == 0 and "SETUP OK" in r.stdout, "queue.py check failed without fcntl", r)
    expect(log.exists() and "locking 1" in log.read_text(), "queue.py did not lock through msvcrt", r)
    _solo_cycle(sb, c, e, "Win Volunteer", url, a, b, win=True)
    expect("locking 0" in log.read_text(), "the feeder did not unlock through msvcrt")
    e2 = sb.env(url, WINSIM_NO_MSVCRT="1")
    r = py(c, e2, "scripts/queue.py", "check", "--who", "Win Volunteer", win=True)
    expect(r.returncode == 0 and "SETUP OK" in r.stdout and "without the queue lock" in out(r),
           "queue.py crashed with neither fcntl nor msvcrt", r)


def t_push_advice_texts(sb):
    """The plain-language advice for each kind of refused push (git's real messages)."""
    c = sb.volunteer("advice")
    code = textwrap.dedent('''
        import importlib.util, sys
        s = importlib.util.spec_from_file_location("qm", "scripts/queue.py"); m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        cases = {
          "fatal: could not read Username for 'https://github.com': terminal prompts disabled": "gh auth login",
          "remote: Permission to captgouda24/Newspaper-scans.git denied to jroe.\\nfatal: unable to access "
          "'https://github.com/captgouda24/Newspaper-scans.git/': The requested URL returned error: 403": "(jroe) can read",
          "": "Wait a minute",
          "error: something odd happened": "Send this message to the project owner"}
        for err, want in cases.items():
            got = m.push_refusal_advice(err, "Jane Roe")
            assert want in got, (err, got)
            assert 'check --who "Jane Roe"' in got, got
        print("advice ok")
        ''')
    r = py(c, sb.env("file:///nonexistent"), "-c", code)
    expect(r.returncode == 0 and "advice ok" in r.stdout, "push advice texts", r)


TESTS = [t_docs_consistent, t_stdlib_queue_not_shadowed, t_no_personal_paths, t_push_advice_texts, t_normal_home,
         t_behind_main, t_readonly_home, t_no_push_access, t_codex_wrong_model, t_gemini_name, t_codex_solo_cycle, t_windows_locks]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-k", default="", help="run only tests whose name contains this")
    ap.add_argument("--keep", action="store_true", help="keep the sandbox folder")
    ap.add_argument("--head-only", action="store_true", help="test main at HEAD only (no uncommitted onboarding files)")
    a = ap.parse_args()
    base = Path(tempfile.mkdtemp(prefix="onboarding-smoke-"))
    print(f"sandbox: {base}")
    try:
        sb = Sandbox(base, a.head_only)
        if sb.overlaid:
            print("testing main at HEAD plus this checkout's: " + ", ".join(sb.overlaid))
        failed = 0
        for t in TESTS:
            name = t.__name__[2:]
            if a.k and a.k not in name:
                continue
            t0 = time.time()
            try:
                res = t(sb)
                status, extra = (res.split(" ", 1) + [""])[:2] if isinstance(res, str) else ("PASS", "")
                print(f"{status:<6} {name}  ({time.time() - t0:.0f} s) {extra.strip()}", flush=True)
            except Exception as ex:
                failed += 1
                print(f"FAIL   {name}  ({time.time() - t0:.0f} s)\n       " +
                      str(ex).replace("\n", "\n       ")[:4000], flush=True)
        print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
        sys.exit(1 if failed else 0)
    finally:
        if not a.keep:
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
