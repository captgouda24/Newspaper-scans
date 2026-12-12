"""The loc.gov issue lookup (fetch_page_tiles.resolve_issue) must not freeze other pages while one lookup is slow
(2026-12-12: haiku_screen held a module-wide lock across it, so one slow lookup stalled every page screen), must look
each issue up once when its pages ask together, and must keep _issues.json valid under concurrent writers.
No network: get() is replaced by a fake. A few seconds.

  python3 scripts/tests/test_issue_lookup_lock.py      # or: python3 -m pytest scripts/tests/test_issue_lookup_lock.py
"""
import importlib.util, json, os, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_TMP = tempfile.mkdtemp(prefix="issuelock-")
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ.setdefault("QUEUE_WORKTREE", os.path.join(_TMP, "queue"))
import haiku_screen  # noqa: E402

F = haiku_screen._fetcher()


def _no_network(url, tries=5, as_json=False):
    return None


F.get = _no_network     # never the real loc.gov, not even from a thread a failed test left running


def record(n):
    return {"resources": [{"files": [[{"info": f"https://tile.loc.gov/image-services/iiif/service:p{k}/info.json"}]
                                     for k in range(1, n + 1)]}]}


def page(lccn, seq=1):
    return {"page_id": f"{lccn}_s{seq}", "lccn": lccn, "pub_date": "1890-01-01", "page_seq": seq, "resolve": True}


class FakeGet:
    def __init__(self, slow=(), fail=(), delay=1.5):
        self.slow, self.fail, self.delay = set(slow), set(fail), delay
        self.calls, self.lock = [], threading.Lock()

    def __call__(self, url, tries=5, as_json=False):
        if "/item/" not in url:
            return None                     # image requests: "failed", so haiku_screen.native_page gives up at once
        lccn = url.split("/item/")[1].split("/")[0]
        with self.lock:
            self.calls.append(lccn)
        if lccn in self.slow:
            time.sleep(self.delay)
        else:
            time.sleep(0.01)
        return None if lccn in self.fail else record(4)


def with_get(fake):
    F.get = fake
    return _no_network


def test_slow_lookup_blocks_nobody_else():
    d = tempfile.mkdtemp(dir=_TMP)
    fake = FakeGet(slow={"slow1"}, delay=3.0)
    old = with_get(fake)
    try:
        done = {}
        def run(p):
            base, _ = F.page_service(p, d)
            done[p["page_id"]] = (time.monotonic(), base)
        t0 = time.monotonic()
        ts = [threading.Thread(target=run, args=(page("slow1"),))] + \
             [threading.Thread(target=run, args=(page(f"fast{i}", 2),)) for i in range(10)]
        for t in ts:
            t.start()
        time.sleep(0.05)
        f0 = time.monotonic()
        assert haiku_screen._fetcher() is F and time.monotonic() - f0 < 0.5     # _fetcher() does not wait either
        for t in ts[1:]:
            t.join(2.0)
            assert not t.is_alive(), "a fast issue waited for the slow lookup"
        assert all(done[f"fast{i}_s2"][0] - t0 < 2.0 for i in range(10))
        assert done["fast3_s2"][1] == "https://tile.loc.gov/image-services/iiif/service:p2"
        ts[0].join(10)
        assert done["slow1_s1"][1].endswith("service:p1")
        cache = json.load(open(os.path.join(d, "_issues.json")))
        assert len(cache) == 11 and all(v["n_pages"] == 4 for v in cache.values())
    finally:
        F.get = old


def test_haiku_screen_holds_no_lock_over_the_lookup():
    """the 2026-12-12 stall: haiku_screen.native_page held _FLOCK across page_service"""
    d = tempfile.mkdtemp(dir=_TMP)
    fake = FakeGet(slow={"slowhs"}, delay=3.0)
    old = with_get(fake)
    try:
        slow = threading.Thread(target=haiku_screen.native_page, args=(page("slowhs"), d)); slow.start()
        time.sleep(0.2)
        t0 = time.monotonic()
        fast = [threading.Thread(target=haiku_screen.native_page, args=(page(f"fasths{i}"), d)) for i in range(5)]
        for t in fast:
            t.start()
        for t in fast:
            t.join(2.0)
            assert not t.is_alive(), "a page screen waited for another issue's lookup"
        assert time.monotonic() - t0 < 2.0
        slow.join(10)
    finally:
        F.get = old


def test_pages_of_one_issue_share_one_lookup():
    d = tempfile.mkdtemp(dir=_TMP)
    fake = FakeGet(slow={"same"}, delay=1.0)
    old = with_get(fake)
    try:
        out = {}
        ts = [threading.Thread(target=lambda s=s: out.__setitem__(s, F.page_service(page("same", s), d)[0]))
              for s in range(1, 5)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        assert fake.calls.count("same") == 1, fake.calls
        assert out == {s: f"https://tile.loc.gov/image-services/iiif/service:p{s}" for s in range(1, 5)}
    finally:
        F.get = old


def test_failed_lookup_shared_by_waiters_then_retried_later():
    d = tempfile.mkdtemp(dir=_TMP)
    fake = FakeGet(slow={"bad"}, fail={"bad"}, delay=1.0)
    old = with_get(fake)
    try:
        out = []
        ts = [threading.Thread(target=lambda s=s: out.append(F.page_service(page("bad", s), d)[0])) for s in range(1, 4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        assert out == [None] * 3 and fake.calls.count("bad") == 1, fake.calls
        fake.fail.clear()
        assert F.page_service(page("bad", 2), d)[0].endswith("service:p2")       # a later call asks loc.gov again
        assert fake.calls.count("bad") == 2
    finally:
        F.get = old


def test_cache_file_valid_under_concurrent_writers():
    d = tempfile.mkdtemp(dir=_TMP)
    old = with_get(lambda url, tries=5, as_json=False: record(3))
    try:
        errs = []
        def reader(stop):
            p = os.path.join(d, "_issues.json")
            while not stop.is_set():
                if os.path.exists(p):
                    try:
                        json.load(open(p))
                    except ValueError as e:
                        errs.append(e)
        stop = threading.Event()
        r = threading.Thread(target=reader, args=(stop,)); r.start()
        ts = [threading.Thread(target=lambda i=i: [F.resolve_issue(page(f"w{i}_{j}"), d) for j in range(10)])
              for i in range(16)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        stop.set(); r.join()
        cache = json.load(open(os.path.join(d, "_issues.json")))
        assert not errs, errs[:3]
        assert len(cache) == 160, len(cache)              # no writer lost another's entry
        assert not [f for f in os.listdir(d) if f.endswith(".tmp")]
    finally:
        F.get = old


def test_cache_shared_with_another_module_instance():
    """prelocate/repeat_check import fetch_page_tiles themselves: a second module instance (its own thread locks)
    writing the same file must not lose entries either (the file lock covers it, as for separate processes)."""
    spec = importlib.util.spec_from_file_location("fpt2", ROOT / "scripts" / "ads" / "fetch_page_tiles.py")
    F2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(F2)
    d = tempfile.mkdtemp(dir=_TMP)
    old = with_get(lambda url, tries=5, as_json=False: record(2))
    F2.get = lambda url, tries=5, as_json=False: record(2)
    try:
        ts = [threading.Thread(target=lambda i=i, M=M: [M.resolve_issue(page(f"m{i}_{j}"), d) for j in range(15)])
              for i, M in enumerate([F, F2] * 6)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        assert len(json.load(open(os.path.join(d, "_issues.json")))) == 180
    finally:
        F.get = old


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
