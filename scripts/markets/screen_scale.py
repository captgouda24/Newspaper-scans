"""How many Haiku page-screen processes, claim rounds and pre-locate workers the feeder runs on THIS machine.

Why (2026-12-12, 7-day queue figures): the per-page Haiku screen was the bottleneck of the whole feed. With the old
fixed defaults (12 screen processes, 2 claim rounds, a pool of 24) Claude sessions read about 188 issues a session hour;
sessions run with the sprint settings (24 / 3 / 32, scripts/lanes.py --sprint) about 503. So every machine now runs
at least the sprint's screen settings where its memory and CPU allow, never fewer than the old defaults.

Measured here (2026-12-12, a 4-core, 16 GB cloud session; scripts/markets/haiku_screen.py's call on its test page):
one headless `claude -p --model haiku` screen process peaks at 148-151 MB RSS (8 at once: 1,136 MB in all) and uses
about 0.55 CPU-seconds a call of 8-18 s wall time, i.e. ~0.05 of a core while it runs. Since 2026-12-12 a process
screens up to 4 pages of an issue (haiku_screen.classify_many, MARKET_SCREEN_PAGES_PER_CALL): it then peaks at
199-219 MB (8 at once: 1,533 MB in all), 10-12 s a call, so SCREEN_MB grows with the pages a call (235 MB at 4) and
the same rule plans fewer processes that each do about 4 times the work (a 16 GB session: 24 processes, ~96 pages
at once, instead of 32 one-page processes).

The rule (choose()):
  calls = the most that fit in HALF of the memory available now less MIN_FREE_MB (a 2x safety margin: the readers,
          the feeder's own image decoding and the OS need the rest), at most CALLS_PER_CORE a CPU core (~0.4 of each
          core at the measured CPU cost) and at most MAX_CALLS; never below the old default (12).
  fillers = 3 claim rounds at 20 calls or more (as the sprint), else 2.
  pool = calls + 8 pre-locate workers (24 calls -> 32, the sprint's pool), between 24 and 48.
A 16 GB / 4-core cloud session with ~13 GB available gets 24 / 3 / 32 at 4 pages a call (32 / 3 / 40 at one page a
call); an 8 GB laptop with 4 GB available gets 12 / 2 / 24 (as before). The Library of Congress limiter (scripts/loc_rate.py, 120 image requests a minute machine-wide) still
paces every page fetch: a screen process starts only once its page image is in hand, so more calls never mean more
loc.gov requests than the limiter allows; pages staged on Hugging Face (staged_images.py) or the portal bypass it,
which is where calls above ~24 pay off.

Each setting can still be given in the environment, and the environment wins: MARKET_SCREEN_CALLS, MARKET_FILLERS,
MARKET_PRE_POOL (MARKET_SCREEN_MAX caps the automatic choice; MARKET_SCREEN_AUTO=0 keeps the old fixed defaults).
"""
import os, subprocess, sys



def _pages_per_call(v):
    """haiku_screen.PAGES_PER_CALL, read the same way (not imported: haiku_screen loads the image modules)"""
    try:
        return max(1, int(v))
    except (TypeError, ValueError):
        return 4


PAGES_PER_CALL = _pages_per_call(os.environ.get("MARKET_SCREEN_PAGES_PER_CALL", "4"))
# one screen process, with room: 160 MB for one page a call (measured 148-151 MB) and 25 MB more for each further page
# in the call (measured 2026-12-12 on the test page's views, 1.4 MB of JPEG a page: 4 pages 199-219 MB peak, 8 at
# once 1,533 MB in all; 8 pages 310 MB), so 235 MB at the default 4 pages a call
SCREEN_MB = int(os.environ.get("MARKET_SCREEN_MB") or 160 + 25 * (PAGES_PER_CALL - 1))
MIN_FREE_MB = 1500          # as scripts/lanes.py: memory never planned for anything
SAFETY = 2                  # plan screens into 1/SAFETY of the spare memory only
CALLS_PER_CORE = 8
MAX_CALLS = int(os.environ.get("MARKET_SCREEN_MAX", "32"))
DEFAULT = {"calls": 12, "fillers": 2, "pool": 24}               # the fixed defaults before 2026-12-12: the floor
ENV = {"calls": "MARKET_SCREEN_CALLS", "fillers": "MARKET_FILLERS", "pool": "MARKET_PRE_POOL"}


def memory_mb():
    """(total, available) memory in MB; either may be None where the OS does not say (as lanes.memory_mb, plus an
    estimate of the available memory on macOS from vm_stat: free + inactive + purgeable + speculative pages)."""
    try:
        if sys.platform.startswith("linux"):
            m = {l.split(":")[0]: int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if ":" in l}
            return m.get("MemTotal"), m.get("MemAvailable")
        if sys.platform == "darwin":
            tot = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                     timeout=10).stdout) // 2**20
            avail = None
            try:
                out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout
                page = int(out.split("page size of")[1].split()[0]) if "page size of" in out else 4096
                v = {l.split(":")[0].strip(): int(l.split(":")[1].strip().rstrip(".")) for l in out.splitlines()[1:]
                     if ":" in l and l.split(":")[1].strip().rstrip(".").isdigit()}
                pages = sum(v.get(k, 0) for k in ("Pages free", "Pages inactive", "Pages purgeable", "Pages speculative"))
                avail = pages * page // 2**20 if pages else None
            except Exception:
                pass
            return tot, avail
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MS(); ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return ms.ullTotalPhys // 2**20, ms.ullAvailPhys // 2**20
    except Exception:
        pass
    return None, None


def cpus():
    return os.cpu_count() or 4


def choose(avail_mb, cpus, floor=None, cap=None):
    """{"calls", "fillers", "pool", "why"} for a machine with avail_mb MB of memory available (None: unknown, keep the
    defaults) and cpus cores. floor: the fewest calls wanted where memory allows them (lanes.py --sprint: 24)."""
    cap = MAX_CALLS if cap is None else cap
    cpus = max(1, cpus or 1)
    if avail_mb is None:
        calls, why = DEFAULT["calls"], "available memory unknown: the defaults"
    else:
        by_mem = max(0, avail_mb - MIN_FREE_MB) // (SAFETY * SCREEN_MB)
        by_cpu = CALLS_PER_CORE * cpus
        calls = int(min(by_mem, by_cpu, cap))
        why = (f"{avail_mb / 1024:.1f} GB available, {cpus} cores: memory allows {by_mem}, CPU {by_cpu}, cap {cap}")
        if floor and calls < floor and by_mem >= floor:
            calls = floor
    calls = max(DEFAULT["calls"], calls)
    fillers = 3 if calls >= 20 else DEFAULT["fillers"]
    pool = max(DEFAULT["pool"], min(48, calls + 8))
    return {"calls": calls, "fillers": fillers, "pool": pool, "why": why}


def settings(env=None, floor=None):
    """The settings for this machine now: choose() from its memory and cores, each overridden by its variable in env
    (default os.environ) where given. MARKET_SCREEN_AUTO=0: the old fixed defaults (env still wins)."""
    env = os.environ if env is None else env
    if env.get("MARKET_SCREEN_AUTO", "1") == "0":
        c = dict(DEFAULT, why="MARKET_SCREEN_AUTO=0: the fixed defaults")
    else:
        c = choose(memory_mb()[1], cpus(), floor=floor)
    given = []
    for k, v in ENV.items():
        try:
            if env.get(v):
                c[k] = max(1, int(env[v]))
                given.append(v)
        except ValueError:
            pass
    if given:
        c["why"] += "; set in the environment: " + ", ".join(given)
    return c


def apply(env=None, floor=None):
    """settings(), written into env (default os.environ) where not already set, so child processes and modules that
    read these variables see the same values. Returns the settings."""
    env = os.environ if env is None else env
    c = settings(env, floor=floor)
    for k, v in ENV.items():
        env[v] = str(c[k])
    return c


def note(c):
    """one log line"""
    return (f"screen settings: {c['calls']} Haiku screen processes at once, {c['fillers']} claim rounds, "
            f"{c['pool']} issues pre-located at once ({c['why']})")


if __name__ == "__main__":
    print(note(settings()))
