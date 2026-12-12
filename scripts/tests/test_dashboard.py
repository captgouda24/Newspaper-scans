"""Browser test of the dashboard (docs/index.html) on a status.json: it loads without errors and the headline counts
only live claims (2026-12-12: "20 people working on 4,259 tasks" when 3,648 of the claims were stale, open to others
again since nobody had worked on them for 12 hours). The page's two fetches (status.json on queue-state,
docs/issue_target.json on main) are answered from local files, so no network is used.

  python3 scripts/tests/test_dashboard.py [--status PATH]     # default: a small synthetic status.json
      --status ~/.newspaper-queue/status.json checks the page against the live queue summary.
Needs Playwright with Chromium (pip install playwright && python3 -m playwright install chromium); skipped without.
"""
import argparse, datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def synthetic():
    now = dt.datetime.now(dt.timezone.utc)
    t = lambda h: (now - dt.timedelta(hours=h)).isoformat()
    ip = [{"task_id": f"ML_sn1_1900010{i}e1", "type": "market_local", "who": w, "claimed_at": t(h), "stale": h > 12}
          for i, (w, h) in enumerate((("A", 1), ("A", 2), ("B", 3), ("C", 20), ("C", 30), ("D", 50)))]
    return {"generated": t(0.05), "in_progress": ip,
            "by_type": {"market_local": {"ready": 10, "held": 0, "pilot": 0, "claimed": 3, "stale": 3, "done": 7}},
            "activity": {"working_now": 2, "done_1h": 5, "done_24h": 7, "people": [], "types": {}}}


def render(status_text):
    from playwright.sync_api import sync_playwright
    target = (ROOT / "docs" / "issue_target.json").read_text()
    errs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type == "error" else None)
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
        out = {k: pg.inner_text(k) for k in ("#title", "#sub", "#strip", "#runsum")}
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--status")
    a = ap.parse_args()
    if a.status:
        o = check(Path(a.status).expanduser().read_text())
        print(o["#title"], "|", o["#sub"][:160])
        print("ok   live status.json")
    else:
        test_dashboard_synthetic()
        print("ok   test_dashboard_synthetic")
