"""Browser test of the dashboard (docs/index.html) on a status.json: it loads without errors and the headline counts
only live claims (2026-12-12: "20 people working on 4,259 tasks" when 3,648 of the claims were stale, open to others
again since nobody had worked on them for 12 hours). The page's two fetches (status.json on queue-state,
docs/issue_target.json on main) are answered from local files, so no network is used. Also queue.activity()'s
session hours, counted per machine (2026-12-12), and the 24-hour rate beside the 7-day one.

  python3 scripts/tests/test_dashboard.py [--status PATH]     # default: a small synthetic status.json
      --status ~/.newspaper-queue/status.json checks the page against the live queue summary.
Needs Playwright with Chromium (pip install playwright && python3 -m playwright install chromium); skipped without.
"""
import argparse, datetime as dt, importlib.util, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def synthetic():
    now = dt.datetime.now(dt.timezone.utc)
    t = lambda h: (now - dt.timedelta(hours=h)).isoformat()
    ip = [{"task_id": f"ML_sn1_1900010{i}e1", "type": "market_local", "who": w, "claimed_at": t(h), "stale": h > 12}
          for i, (w, h) in enumerate((("A", 1), ("A", 2), ("B", 3), ("C", 20), ("C", 30), ("D", 50)))]
    return {"generated": t(0.05), "in_progress": ip,
            "by_type": {"market_local": {"ready": 10, "held": 0, "pilot": 0, "claimed": 3, "stale": 3, "done": 7}},
            "activity": {"working_now": 2, "done_1h": 5, "done_24h": 7, "people": [],
                         "types": {"market_local": {"done_1h": 5, "done_24h": 7, "done_7d": 300, "hours_7d": 2.0,
                                                    "hours_24h": 0.5, "per_person_hour": 150.0,
                                                    "per_session_hour_24h": 14.0, "left": 10, "left_note": "",
                                                    "person_hours_left": 0, "tokens_per_task": None,
                                                    "week_pct_per_task": None, "weekly_allowances_left": None}}}}


def render(status_text):
    from playwright.sync_api import sync_playwright
    target = (ROOT / "docs" / "issue_target.json").read_text()
    errs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        # a relative fetch (the Nebraska section's last fallback, docs/nebraska_progress.json) cannot load from file://
        # in this test; served from a host it works, so that one error is not the page's
        pg.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type == "error" and not (
            "Fetch API cannot load file:" in m.text) else None)
        pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))

        def route(r):
            u = r.request.url
            if "status.json" in u:
                return r.fulfill(status=200, body=status_text, content_type="application/json")
            if "issue_target.json" in u:
                return r.fulfill(status=200, body=target, content_type="application/json")
            if u.startswith("http"):
                return r.fulfill(status=200, body="", content_type="text/css")      # fonts: no network
            return r.continue_()
        pg.route("**/*", route)
        pg.goto((ROOT / "docs" / "index.html").as_uri())
        pg.wait_for_function("document.getElementById('title').textContent.length > 0", timeout=20000)
        out = {k: pg.inner_text(k) for k in ("#title", "#sub", "#strip", "#runsum", "#rates")}
        n_cards = pg.locator("#board .card").count()
        n_stale = pg.locator("#board .card.stale").count()
        b.close()
    return out, n_cards, n_stale, errs


def check(status_text):
    d = json.loads(status_text)
    out, n_cards, n_stale, errs = render(status_text)
    assert not errs, errs
    ip = d.get("in_progress") or []
    live = [c for c in ip if not c.get("stale")]
    assert n_cards == len(ip) and n_stale == len(ip) - len(live), (n_cards, n_stale)
    want = (f"{len({c['who'] for c in live})} " if live else "Nobody")
    assert out["#title"].startswith(want), (out["#title"], want)
    if live:
        assert f"{len(live):,} task" in out["#title"], out["#title"]
    ml = d["by_type"]["market_local"]
    assert f"{ml['done']:,} / " in out["#strip"], out["#strip"]
    return out


def test_dashboard_synthetic():
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("skip: playwright not installed")
        return
    out = check(json.dumps(synthetic()))
    assert out["#title"] == "2 people working on 3 tasks", out["#title"]
    assert "3 stale claims are open again" in out["#sub"], out["#sub"]
    # the rates table: tasks per session hour over 7 days and over the last 24 hours, side by side
    assert "Tasks per session hour (7 d)" in out["#rates"] and "Tasks per session hour (24 h)" in out["#rates"], \
        out["#rates"]
    row = [l for l in out["#rates"].splitlines() if "150" in l]
    assert row and "\t150\t14\t" in row[0], out["#rates"]


def test_activity_per_machine():
    """queue.activity(): session hours summed over machines, not joined per name; the 24-hour rate beside the 7-day"""
    os.environ.setdefault("QUEUE_WORKTREE", str(ROOT / "work" / "no-queue"))     # nothing is read from it here
    spec = importlib.util.spec_from_file_location("queue_dash_test", ROOT / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    now = dt.datetime.now(dt.timezone.utc)
    iso = lambda h: (now - dt.timedelta(hours=h)).isoformat()

    def rec(who, h0, h1, **k):
        return {"task_id": f"T{len(done)}", "type": "market_local", "who": who, "claimed_at": iso(h0), "done_at": iso(h1),
                **k}
    done = []
    # A: two machines working the same hour, 10 tasks each, 2 days ago (7-day window only)
    for m in ("m-aaa", "m-bbb"):
        for i in range(10):
            done.append(rec("A", 49, 48 + i / 10, machine=m, session="unknown"))
    # B: one cloud session (session id), the same hour today: 30 tasks; and old lane sessions of 2 tasks each,
    # which count under the name (one machine), not as 5 machines
    for i in range(30):
        done.append(rec("B", 3, 2 + i / 30, session="sess-b"))
    for j in range(5):
        for i in range(2):
            done.append(rec("C", 100, 99.5 + i / 10, session=f"lane-{j}"))
    A = Q.activity(done, [], {}, {}, {})
    T = A["types"]["market_local"]
    # A: 2 h (per name it was 1 h); B: 1 h; C: one machine 0.5 h -> 3.5 h for 60 tasks
    assert abs(T["hours_7d"] - 3.5) < 0.02, T
    assert T["machines_7d"] == 4 and T["machines_24h"] == 1, T
    assert abs(T["per_person_hour"] - 60 / 3.5) < 0.2, T
    assert T["done_24h"] == 30 and abs(T["hours_24h"] - 1.0) < 0.02 and abs(T["per_session_hour_24h"] - 30) < 0.5, T
    pa = next(p for p in A["people"] if p["who"] == "A")
    assert abs(pa["hours_7d"] - 2.0) < 0.02 and pa["per_hour_7d"] == 10.0 and pa["machines_7d"] == 2, pa
    assert abs(A["hours_24h"] - 1.0) < 0.1, A["hours_24h"]
    m = Q.machine_id()
    assert m.startswith("m-") and len(m) == 14 and m == Q.machine_id()


def load_q(tag):
    os.environ.setdefault("QUEUE_WORKTREE", str(ROOT / "work" / "no-queue"))
    spec = importlib.util.spec_from_file_location(f"queue_dash_{tag}", ROOT / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    return Q


def test_machine_id_unique_per_install():
    """machine_id(): two checkouts at the same path on the same host name (two cloud containers) get different ids
    (a random token kept in the checkout, and the cloud session's id); one checkout keeps its id across processes."""
    import tempfile
    from pathlib import Path as P
    saved = {k: os.environ.pop(k, None) for k in ("CLAUDE_CODE_REMOTE_SESSION_ID", "CLAUDE_CODE_CONTAINER_ID")}
    try:
        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            ids = []
            for t in (t1, t2, t1):
                Q = load_q("mid")
                Q.ROOT = P(t) / "Newspaper-scans"          # the same path name in both "containers" ...
                Q.ROOT.mkdir(exist_ok=True)
                import socket
                real = socket.gethostname
                socket.gethostname = lambda: "vm"          # ... and the same host name
                try:
                    ids.append(Q.machine_id())
                finally:
                    socket.gethostname = real
                assert (Q.ROOT / "work" / ".machine-id").read_text().strip()
            assert ids[0] != ids[1] and ids[0] == ids[2], ids
            assert all(i.startswith("m-") and len(i) == 14 for i in ids), ids
            # a cloud session's id is part of it: two sessions on one (snapshotted) checkout differ
            os.environ["CLAUDE_CODE_REMOTE_SESSION_ID"] = "session_a"
            Q = load_q("mid2"); Q.ROOT = P(t1) / "Newspaper-scans"
            a = Q.machine_id()
            os.environ["CLAUDE_CODE_REMOTE_SESSION_ID"] = "session_b"
            Q = load_q("mid3"); Q.ROOT = P(t1) / "Newspaper-scans"
            assert a != Q.machine_id() and a != ids[0]
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_collided_cloud_id_split_by_session():
    """activity(): records under the old id every cloud session shared (m-1a9090c76518) count per session id; other
    machine ids stay one machine whatever their session ids."""
    Q = load_q("split")
    now = dt.datetime.now(dt.timezone.utc)
    iso = lambda h: (now - dt.timedelta(hours=h)).isoformat()
    done = []
    for s in ("sess-1", "sess-2", "sess-3"):        # three cloud sessions working the same hour under the old id
        for i in range(25):
            done.append({"task_id": f"T{len(done)}", "type": "market_local", "who": "P", "claimed_at": iso(3),
                         "done_at": iso(2 + i / 25), "session": s, "machine": "m-1a9090c76518"})
    for s in ("sess-4", "sess-5"):                   # one new-style machine, two sessions: still one machine
        for i in range(25):
            done.append({"task_id": f"T{len(done)}", "type": "market_local", "who": "R", "claimed_at": iso(3),
                         "done_at": iso(2 + i / 25), "session": s, "machine": "m-0123456789ab"})
    T = Q.activity(done, [], {}, {}, {})["types"]["market_local"]
    assert T["machines_24h"] == 4, T
    assert abs(T["hours_24h"] - 4.0) < 0.05, T      # 3 sessions x 1 h + 1 machine x 1 h
    assert "m-1a9090c76518" in Q.COLLIDED_MACHINE_IDS
    import hashlib
    cloud = "/".join(("", "home", "user", "Newspaper-scans"))      # the cloud containers' checkout
    assert "m-" + hashlib.sha256(f"vm|{cloud}".encode()).hexdigest()[:12] in Q.COLLIDED_MACHINE_IDS


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--status")
    a = ap.parse_args()
    if a.status:
        o = check(Path(a.status).expanduser().read_text())
        print(o["#title"], "|", o["#sub"][:160])
        print("ok   live status.json")
    else:
        test_activity_per_machine()
        test_machine_id_unique_per_install()
        test_collided_cloud_id_split_by_session()
        print("ok   test_activity_per_machine")
        test_dashboard_synthetic()
        print("ok   test_dashboard_synthetic")
