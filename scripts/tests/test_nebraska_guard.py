"""Tests of the Nebraska portal flow guards (owner, 2026-12-13: Nebraska county-archive issues must never stop flowing
into the queue). No network.

  python3 scripts/tests/test_nebraska_guard.py      # or: python3 -m pytest scripts/tests/test_nebraska_guard.py

1. nebraska_guard: counts unclaimed Nebraska rows of markets_portal (claims and done files taken out, other states
   left out) and raises the alarm only when they are below the minimum while unfetched or unstaged work remains.
2. adv_fetch work --parallel: the Actions job runs 3 capped workers; publish once, then one child per slot.
3. The workflows: staging after every scrape job (adv / unl included), portal_queue stages adv/unl first, the
   guard runs in both, the Actions adv job uses --parallel 3.
"""
import contextlib, gzip, importlib.util, io, json, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_CAP_HITS_FILE"] = os.path.join(tempfile.mkdtemp(), "cap_hits.json")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake_queue(t, rows, titles, taken=()):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks/sources/titles"):
        (wt / d).mkdir(parents=True)
    os.environ["QUEUE_WORKTREE"] = str(wt)
    q = load(f"q_guard_{id(wt)}", ROOT / "scripts" / "queue.py")
    q.WT = wt
    src = {"type": "market_local", "index": "tasks/sources/index_markets_portal.tsv.gz",
           "titles": "tasks/sources/titles/portal_titles.json", "id_prefix": "ML", "pages_per_task": 0}
    (wt / "tasks/sources/markets_portal.json").write_text(json.dumps(src))
    (wt / src["titles"]).write_text(json.dumps(titles))
    hdr = ["date", "lccn", "edition", "n_pages", "dateed"]
    body = "\t".join(hdr) + "\n" + "".join("\t".join(r) + "\n" for r in rows)
    (wt / src["index"]).write_bytes(gzip.compress(body.encode()))
    for tid in taken:
        (wt / "done" / f"{tid}.json").write_text("{}")
    return q


def test_guard_counts_and_alarm():
    G = load("nebraska_guard_t", ROOT / "scripts" / "portal" / "nebraska_guard.py")
    rows = [("1880-01-0%d" % i, "adv1", "1", "4", "188001%02d01" % i) for i in range(1, 6)] + \
           [("1880-02-01", "adv2", "1", "4", "1880020101")]
    titles = {"adv1": {"state": "Nebraska"}, "adv2": {"state": "Iowa"}}
    with tempfile.TemporaryDirectory() as t:
        q = fake_queue(t, rows, titles, taken=["ML_adv1_18800101e1"])
        (q.WT / "claims" / "ML_adv1_18800102e1.json").write_text("{}")
        assert G.unclaimed_nebraska(q) == (3, 5)
        G.unfetched_nebraska = lambda: (10, 100)
        G.unstaged = lambda: {"adv": 0, "unl": 0}
        r = G.check(q, 500)
        assert r["alarm"] and r["nebraska_unclaimed"] == 3
        out = []
        G.report(r, out.append)
        assert out[0].startswith("::error") and "3 unclaimed" in out[0]
        G.unfetched_nebraska = lambda: (0, 100)
        assert not G.check(q, 500)["alarm"]                      # nothing left to fetch or stage: no alarm
        G.unstaged = lambda: {"adv": 2, "unl": 0}
        assert G.check(q, 500)["alarm"] and not G.check(q, 3)["alarm"]
    print("ok guard")


def test_work_parallel():
    F = load("adv_fetch_par", ROOT / "scripts" / "portal" / "adv_fetch.py")
    started, pub = [], []
    F.hf_target = lambda: ("vol/newspaper-scans-shards", "")
    F._q = lambda: SimpleNamespace(ensure_worktree=lambda: None)
    F.maybe_publish = lambda who, force=False: pub.append(who)
    F.time.sleep = lambda s: None

    class P:
        def __init__(self, args):
            started.append(args)

        def wait(self):
            return 0
    F.subprocess = SimpleNamespace(Popen=P)
    with contextlib.redirect_stdout(io.StringIO()):
        assert F.work_parallel("GitHub Actions (adv_fetch)", 4.0, 3, publish=True) == 0
    assert pub == ["GitHub Actions (adv_fetch)"] and len(started) == 3
    assert all("work" in a and "--publish" not in a for a in started)
    print("ok work --parallel")


def test_workflows():
    import yaml
    sp = yaml.safe_load((ROOT / ".github/workflows/scrape_portals.yml").read_text())
    steps = sp["jobs"]["scrape"]["steps"]
    stage = [s for s in steps if s.get("name", "").startswith("stage new shards")][0]
    assert stage["if"] == "always() && steps.go.outputs.run == '1'"          # every site, adv and unl included
    work = [s for s in steps if s.get("id") == "work"][0]["run"]
    assert "adv_fetch.py work" in work and "--parallel 3" in work
    assert any("nebraska_guard.py" in s.get("run", "") for s in steps)
    pq = yaml.safe_load((ROOT / ".github/workflows/portal_queue.yml").read_text())
    assert any("nebraska_guard.py --write" in s.get("run", "") for s in pq["jobs"]["queue"]["steps"])
    assert any("keepalive" in s.get("name", "") for s in pq["jobs"]["queue"]["steps"])
    sh = (ROOT / ".github/scripts/portal_queue.sh").read_text()
    assert "PORTAL_QUEUE_STAGE_SITES:-adv unl tx ok fl sc" in sh
    print("ok workflows")


if __name__ == "__main__":
    for f in (test_guard_counts_and_alarm, test_work_parallel, test_workflows):
        f()
    print("all nebraska guard tests passed")
