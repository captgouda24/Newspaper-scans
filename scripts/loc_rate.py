"""One rate limiter for every Library of Congress request made on this machine, by every process.

loc.gov publishes per-service limits (https://www.loc.gov/apis/json-and-yaml/working-within-limits/, read 2026-12-06):
JSON API 20 requests a minute; image services and /storage-services/ 150 a minute each; exceeding one blocks the
address for an hour. Separate scripts each keeping their own one-a-second clock can add up past those limits (13
readers fetching zooms at once would make about 13 requests a second), and they also leave the generous services
idle. So all fetchers call wait(url) first: it reserves the next free slot for that service in a shared file
(work/loc-rate.json in the checkout, under an exclusive lock) and sleeps until it. We stay at 75-80% of each published limit.
After an HTTP 429 or a CAPTCHA page, call backoff(url): the whole machine pauses that service for 2 minutes.
"""
import json, os, time
try:
    import fcntl

    def _lock(f):
        fcntl.flock(f, fcntl.LOCK_EX)
except ImportError:            # Windows
    try:
        import msvcrt

        def _lock(f):
            f.seek(0)
            while True:
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                    return
                except OSError:
                    time.sleep(0.05)
    except ImportError:        # neither (unusual Python builds): run unlocked rather than crash
        def _lock(f):
            return None


def _unlock(f):
    """Release a lock taken with _lock (closing the file releases it too)."""
    try:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)
    except ImportError:
        try:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except (ImportError, OSError):
            pass
from pathlib import Path

GAP = {                 # seconds between requests, per service (published limit in brackets)
    "json": 4.0,        # www.loc.gov JSON API: 15 a minute (20)
    "storage": 0.5,     # tile.loc.gov/storage-services (ALTO OCR files): 120 a minute (150)
    "image": 0.5,       # tile.loc.gov/image-services (IIIF tiles and zooms): 120 a minute (150)
    "other": 1.0,
}
# inside the checkout (work/ is not committed), so sandboxed tools such as Codex can write it
STATE = Path(os.environ.get("LOC_RATE_FILE", str(Path(__file__).resolve().parents[1] / "work" / "loc-rate.json")))


def service(url):
    if "storage-services" in url:
        return "storage"
    if "image-services" in url or "/iiif/" in url:
        return "image"
    if "loc.gov" in url:
        return "json"
    return "other"


def _reserve(k, gap, min_start=0.0):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(str(STATE) + ".lock", "a+") as lk:
        _lock(lk)
        try:
            st = json.loads(STATE.read_text()) if STATE.exists() else {}
        except ValueError:
            st = {}
        now = time.time()
        slot = max(now, float(st.get(k, 0.0)), min_start)
        st[k] = slot + gap
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st))
        tmp.replace(STATE)
    return slot - now


# ---------------------------------------------------------------- preparation profiling (feeder.py)
# With LOC_RATE_STATS=<file> every LoC request reserved here (and the other events the feeder's preparation reports
# through stat(): staged-image hits, Haiku calls, stage times) is appended to that file as one JSON line, tagged with
# the issue being prepared: the thread's `prep_tag` (feeder.py pre() sets it) or LOC_RATE_TAG (its subprocesses).
# Off unless set (feeder.py `run --profile` sets it); scripts/markets/prep_profile.py sums the file up.
def tag():
    import threading
    return getattr(threading.current_thread(), "prep_tag", None) or os.environ.get("LOC_RATE_TAG") or None


def stat(kind, **kw):
    f = os.environ.get("LOC_RATE_STATS")
    if not f:
        return
    try:
        line = json.dumps({"t": round(time.time(), 3), "k": kind, "tag": tag(), "pid": os.getpid(), **kw}) + "\n"
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def gap(k):
    """Seconds between requests to service k. LOC_RATE_<SERVICE>_PER_MIN (e.g. LOC_RATE_STORAGE_PER_MIN=30) can only
    lower the rate below GAP: .github/workflows/loc_prep.yml's image job uses it so that it and the server that stages
    the same page images (scripts/server/run_downloader.sh, up to 120 a minute) stay within LoC's 150 together."""
    v = os.environ.get(f"LOC_RATE_{k.upper()}_PER_MIN", "")
    try:
        per = float(v)
    except ValueError:
        return GAP[k]
    return max(GAP[k], 60.0 / per) if per > 0 else GAP[k]


def wait(url):
    k = service(url)
    d = _reserve(k, gap(k))
    stat("loc", svc=k, wait=round(max(0.0, d), 3))
    if d > 0:
        time.sleep(d)


def backoff(url, seconds=120):
    k = service(url)
    _reserve(k, 0.0, min_start=time.time() + seconds)


# ---------------------------------------------------------------- LoC health (owner, 2026-12-14: LoC outage)
# Every LoC answer the preparation sees is noted here (note(url, code); code 0 = no HTTP answer: timeout, TLS error,
# connection reset). loc_down() is True while LoC is failing: in the last HEALTH_WINDOW seconds at least
# HEALTH_MIN_FAILS answers were 5xx (503 from www.loc.gov, Cloudflare 52x from tile.loc.gov) or no answer, and they
# are at least HEALTH_FAIL_SHARE of all answers. The feeder then hands its readers work that needs no LoC
# (bluebook_routes; feeder.py claim_fallback) until LoC answers normally again. Nothing here changes any rate.
HEALTH = Path(os.environ.get("LOC_HEALTH_FILE", str(STATE.parent / "loc-health.json")))
HEALTH_WINDOW = float(os.environ.get("LOC_HEALTH_WINDOW", "600"))
HEALTH_MIN_FAILS = int(os.environ.get("LOC_HEALTH_MIN_FAILS", "6"))
HEALTH_FAIL_SHARE = float(os.environ.get("LOC_HEALTH_FAIL_SHARE", "0.6"))


def failed_code(code):
    return code == 0 or 500 <= int(code) <= 599


def note(url, code):
    """record one LoC answer (HTTP status, 0 = none) for loc_down(); never raises. Other hosts are ignored."""
    if "loc.gov" not in str(url or ""):
        return
    try:
        code = int(code or 0)
    except (TypeError, ValueError):
        code = 0
    try:
        HEALTH.parent.mkdir(parents=True, exist_ok=True)
        with open(str(HEALTH) + ".lock", "a+") as lk:
            _lock(lk)
            try:
                try:
                    h = json.loads(HEALTH.read_text())
                except (OSError, ValueError):
                    h = []
                now = time.time()
                h = [x for x in h if now - x[0] <= HEALTH_WINDOW][-400:] + [[round(now, 1), service(url), code]]
                tmp = HEALTH.with_suffix(".tmp")
                tmp.write_text(json.dumps(h))
                tmp.replace(HEALTH)
            finally:
                _unlock(lk)
    except Exception:
        pass


def health(now=None):
    """(failed answers, all answers) in the window"""
    now = time.time() if now is None else now
    try:
        h = json.loads(HEALTH.read_text())
    except (OSError, ValueError):
        return 0, 0
    h = [x for x in h if now - x[0] <= HEALTH_WINDOW]
    return sum(1 for x in h if failed_code(x[2])), len(h)


def loc_down(now=None):
    f, n = health(now)
    return f >= HEALTH_MIN_FAILS and f >= HEALTH_FAIL_SHARE * n
