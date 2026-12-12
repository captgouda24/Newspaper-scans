"""Tests of the several-pages-a-call Haiku page screen (haiku_screen.classify_many, production default k=4 since
2026-12-12; MARKET_SCREEN_PAGES_PER_CALL=1 restores one page a call):
1. classify_many parses one JSON line a page, splits cost and tokens over the pages, and says why a page has none;
2. screen_issue batches the pages k to a call (as even groups: 5 pages -> 3 + 2), a lone page goes alone (classify);
   issues of 1-3 pages work; k=1 is the old path;
3. a failed multi-page call (timeout, error, reply not understood, a page left out) falls back to one call a page for
   those pages only; an account stop (usage limit, login) or a local import error does not (they fail every call),
   and its reason reaches regions.json (fail_reason) so feeder.account_screen_failure releases the issue;
4. the per-page records keep their format (haiku_screen.json pages, merge() summary, outcome() notes).
No network, no model calls (fake `claude` scripts), a few seconds.

  python3 scripts/tests/test_multipage_screen.py      # or: python3 -m pytest scripts/tests/test_multipage_screen.py
"""
import contextlib, json, os, stat, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="multipage-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import feeder  # noqa: E402
import haiku_screen as H  # noqa: E402

LIMIT = "You've hit your 5-hour limit · resets 5am (UTC)"
KEYS = {"market_report", "local_quarters", "confidence", "cost_usd", "tokens"}


def fake_cli(body, log=None):
    """an executable fake `claude`: reads the stream-json message, logs the PAGE numbers it was shown (one line a call)
    to `log`, then runs `body` with `pages` (the page numbers) and `n` defined"""
    d = tempfile.mkdtemp(prefix="fakecli-", dir=_TMP)
    p = Path(d) / "claude"
    p.write_text("#!" + sys.executable + "\nimport json, os, re, sys, time\n"
                 "m = json.loads(sys.stdin.readline())\n"
                 "txt = [c['text'] for c in m['message']['content'] if c['type'] == 'text']\n"
                 "pages = [int(t.split()[1]) for t in txt if re.fullmatch(r'PAGE \\d+', t)]\n"
                 "q = txt[-1]; n = len(pages)\n"
                 "single = not pages\n"
                 "if single: pages = [int(re.search(r'page (\\d+)\\)', q).group(1))]\n"
                 f"log = {log!r}\n"
                 "if log: open(log, 'a').write(json.dumps({'pages': pages, 'single': single, "
                 "'images': sum(c['type'] == 'image' for c in m['message']['content'])}) + '\\n')\n"
                 "def ok(lines): print(json.dumps({'type': 'result', 'is_error': False, 'result': lines, "
                 "'total_cost_usd': 0.004, 'usage': {'input_tokens': 4000 * len(pages), 'output_tokens': 40}}))\n"
                 "def verdict(s): return {'page': s, 'market_report': 'local' if s % 2 else 'none', "
                 "'local_quarters': ['r1c2', 'bogus'] if s % 2 else [], 'confidence': 'high'}\n"
                 + body)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


GOOD = ("if single:\n    v = verdict(pages[0]); v.pop('page'); ok(json.dumps(v))\n"
        "else:\n    ok('\\n'.join(json.dumps(verdict(s)) for s in pages))\n")


@contextlib.contextmanager
def setting(**kw):
    old = {k: getattr(H, k) for k in kw}
    for k, v in kw.items():
        setattr(H, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(H, k, v)


VIEWS = None


def views(*a, **k):
    global VIEWS
    if VIEWS is None:
        from PIL import Image
        d = tempfile.mkdtemp(prefix="views-", dir=_TMP)
        VIEWS = [os.path.join(d, n) for n in ["overview.jpg"] + [f"q_{q}.jpg" for q in H.QUARTERS]]
        im = Image.open(H.TEST_PAGE).convert("L")
        H.cut_views(im.resize((im.width // 8, im.height // 8)), VIEWS)
    return VIEWS


def issue(n):
    W = tempfile.mkdtemp(dir=_TMP)
    P = os.path.join(W, "params.json")
    json.dump({"pages": [{"page_seq": s, "page_id": f"x_s{s:02d}", "paper": "Test", "pub_date": "1900-01-01"}
                         for s in range(1, n + 1)]}, open(P, "w"))
    return P, W


def calls(log):
    return [json.loads(l) for l in open(log)] if os.path.exists(log) else []


def screen(n, body=GOOD, k=4, pages=None):
    """screen_issue on an n-page issue with a fake claude; returns (result, calls made, W)"""
    log = os.path.join(tempfile.mkdtemp(dir=_TMP), "calls.jsonl")
    exe = fake_cli(body, log)
    P, W = issue(n)
    with setting(PAGES_PER_CALL=k, CLAUDE=exe, page_views=views):
        out = H.screen_issue(P, W, pages=pages)
    return out, calls(log), W


# ------------------------------------------------------------------ 1. classify_many
def test_default_is_four_and_env_overrides():
    assert H._k("4") == 4 and H._k("1") == 1 and H._k("0") == 1 and H._k("x") == 4 and H._k(None) == 4
    for v, want in (("", 4), ("1", 1), ("6", 6)):
        env = dict(os.environ, PYTHONPATH="")
        env.pop("MARKET_SCREEN_PAGES_PER_CALL", None)
        if v:
            env["MARKET_SCREEN_PAGES_PER_CALL"] = v
        got = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import haiku_screen; "
                              "print(haiku_screen.PAGES_PER_CALL)", str(ROOT / "scripts" / "markets")],
                             capture_output=True, text=True, env=env).stdout.strip()
        assert got == str(want), (v, got)


def test_classify_many_parses_and_splits_cost():
    pages = [{"page_seq": s, "paper": "T", "pub_date": "1900"} for s in (3, 4, 7)]
    out = H.classify_many([views()] * 3, pages, exe=fake_cli(GOOD))
    assert set(out) == {3, 4, 7} and all(out.values()), out
    assert all(set(v) == KEYS for v in out.values())
    assert out[3]["market_report"] == "local" and out[3]["local_quarters"] == ["r1c2"] and out[4]["market_report"] == "none"
    assert abs(sum(v["cost_usd"] for v in out.values()) - 0.004) < 1e-4 and out[3]["tokens"] == (12000 + 40) // 3
    assert H.last_failure() is None


def test_classify_many_partial_and_failed_replies():
    pages = [{"page_seq": s} for s in (1, 2, 3)]
    # page 2 left out, one line not JSON, page 9 not asked for: 1 and 3 answered, the reason names page 2
    body = "ok('\\n'.join([json.dumps(verdict(1)), 'hmm', json.dumps(verdict(9)), json.dumps(verdict(3))]))\n"
    out = H.classify_many([views()] * 3, pages, exe=fake_cli(body))
    assert out[1] and out[3] and out[2] is None and "[2]" in H.last_failure(), (out, H.last_failure())
    assert abs(out[1]["cost_usd"] - 0.002) < 1e-9       # split over the pages answered
    for body, want in (("print(json.dumps({'type': 'result', 'is_error': True, 'subtype': 'success', 'result': "
                        f"{LIMIT!r}}}))\n", "hit your 5-hour limit"),
                       ("sys.stderr.write('boom\\n'); sys.exit(1)\n", "without a result: boom"),
                       ("ok('I cannot tell.')\n", "reply not understood")):
        out = H.classify_many([views()] * 3, pages, exe=fake_cli(body))
        assert not any(out.values()) and want in H.last_failure(), (want, H.last_failure())
    out = H.classify_many([views()] * 2, pages[:2], timeout=1, exe=fake_cli("time.sleep(5)\n"))
    assert not any(out.values()) and H.last_failure().startswith("timeout")


# ------------------------------------------------------------------ 2. batching
def test_groups_of():
    assert H.groups_of([], 4) == []
    assert [len(g) for g in H.groups_of(list(range(1)), 4)] == [1]
    assert [len(g) for g in H.groups_of(list(range(4)), 4)] == [4]
    assert [len(g) for g in H.groups_of(list(range(5)), 4)] == [3, 2]
    assert [len(g) for g in H.groups_of(list(range(8)), 4)] == [4, 4]
    assert [len(g) for g in H.groups_of(list(range(9)), 4)] == [3, 3, 3]
    assert [len(g) for g in H.groups_of(list(range(13)), 4)] == [4, 3, 3, 3]
    assert sum(H.groups_of(list(range(13)), 4), []) == list(range(13))
    assert [len(g) for g in H.groups_of(list(range(3)), 1)] == [1, 1, 1]


def test_screen_issue_batches_four_a_call():
    out, cl, W = screen(8)
    assert sorted(len(c["pages"]) for c in cl) == [4, 4] and not any(c["single"] for c in cl)
    assert sorted(s for c in cl for s in c["pages"]) == list(range(1, 9))
    assert all(c["images"] == 5 * len(c["pages"]) for c in cl)
    assert all(out["pages"][str(s)] for s in range(1, 9)) and out["errors"] == {}
    assert json.load(open(os.path.join(W, "haiku_screen.json")))["pages"] == out["pages"]
    assert abs(out["cost_usd"] - 0.008) < 1e-4


def test_small_issues():
    for n, want in ((1, [(1, True)]), (2, [(2, False)]), (3, [(3, False)]), (5, [(2, False), (3, False)])):
        out, cl, _ = screen(n)
        assert sorted((len(c["pages"]), c["single"]) for c in cl) == want, (n, cl)
        assert sorted(out["pages"]) == [str(s) for s in range(1, n + 1)] and all(out["pages"].values()), n


def test_k1_is_one_page_a_call():
    out, cl, _ = screen(5, k=1)
    assert len(cl) == 5 and all(c["single"] and c["images"] == 5 for c in cl) and all(out["pages"].values())


def test_usual_pages_then_rest_and_cache():
    """the feeder's two stages (usual pages, then all pages): the second screens only the pages not done yet"""
    log = os.path.join(tempfile.mkdtemp(dir=_TMP), "calls.jsonl")
    exe = fake_cli(GOOD, log)
    P, W = issue(8)
    with setting(PAGES_PER_CALL=4, CLAUDE=exe, page_views=views):
        a = H.screen_issue(P, W, pages={2, 3})
        b = H.screen_issue(P, W, pages=None)
        H.screen_issue(P, W, pages={5})
    cl = calls(log)
    assert sorted(a["pages"]) == ["2", "3"] and sorted(cl[0]["pages"]) == [2, 3]
    assert sorted(s for c in cl[1:] for s in c["pages"]) == [1, 4, 5, 6, 7, 8] and len(cl) == 3   # 6 pages: 3 + 3
    assert sorted(b["pages"], key=int) == [str(s) for s in range(1, 9)] and all(b["pages"].values())


def test_page_without_image_fails_alone():
    log = os.path.join(tempfile.mkdtemp(dir=_TMP), "calls.jsonl")
    exe = fake_cli(GOOD, log)
    P, W = issue(5)
    with setting(PAGES_PER_CALL=4, CLAUDE=exe, page_views=lambda pg, d, native=False: None if pg["page_seq"] == 2
                 else views()):
        out = H.screen_issue(P, W)
    assert out["pages"]["2"] is None and "not fetched" in out["errors"]["2"]
    assert all(out["pages"][str(s)] for s in (1, 3, 4, 5)) and [len(c["pages"]) for c in calls(log)] == [4]


# ------------------------------------------------------------------ 3. fallback and account stops
def test_failed_call_falls_back_to_one_page_a_call():
    # the multi-page call errors; the one-page calls work
    body = ("if not single: sys.stderr.write('overloaded\\n'); sys.exit(1)\n" + GOOD)
    out, cl, _ = screen(4, body)
    assert [len(c["pages"]) for c in cl if not c["single"]] == [4] and sum(c["single"] for c in cl) == 4
    assert all(out["pages"].values()) and out["errors"] == {}
    assert all(set(v) == KEYS for v in out["pages"].values())


def test_left_out_page_falls_back_alone():
    body = ("if not single: ok('\\n'.join(json.dumps(verdict(s)) for s in pages if s != 3))\nelse:\n" +
            "\n".join("    " + l for l in GOOD.splitlines()) + "\n")
    out, cl, _ = screen(4, body)
    assert [c["pages"] for c in cl if c["single"]] == [[3]] and all(out["pages"].values())


def test_timeout_falls_back_and_reason_kept_when_all_fail():
    body = "time.sleep(5)\n"
    log = os.path.join(tempfile.mkdtemp(dir=_TMP), "calls.jsonl")
    exe = fake_cli(body, log)
    P, W = issue(3)
    real = (H.classify, H.classify_many)
    with setting(PAGES_PER_CALL=4, CLAUDE=exe, page_views=views,
                 classify=lambda p, pg: real[0](p, pg, timeout=1),
                 classify_many=lambda p, pgs: real[1](p, pgs, timeout=1)):
        out = H.screen_issue(P, W)
    cl = calls(log)
    assert sum(not c["single"] for c in cl) == 1 and sum(c["single"] for c in cl) == 3
    assert not any(out["pages"].values()) and all(e.startswith("timeout") for e in out["errors"].values())


def test_account_limit_no_fallback_and_released():
    body = ("print(json.dumps({'type': 'result', 'is_error': True, 'subtype': 'success', 'result': "
            f"{LIMIT!r}}}))\n")
    out, cl, _ = screen(6, body)
    assert len(cl) == 2 and not any(c["single"] for c in cl)          # two calls of 3, no one-page retries
    assert not any(out["pages"].values()) and all(LIMIT in e for e in out["errors"].values())
    prm = {"pages": [{"page_seq": s, "page_id": f"x_s{s:02d}"} for s in range(1, 7)]}
    hs = H.merge({"regions": [], "pages_without_ocr": []}, out, prm)["haiku_screen"]
    assert hs["failed"] == list(range(1, 7)) and not hs["all_pages"]
    assert feeder.account_screen_failure(hs) and LIMIT in feeder.account_screen_failure(hs)
    assert "FAILED on all 6 pages" in H.outcome(hs)


def test_local_import_error_no_fallback():
    n = []
    real = H.classify

    def cl(p, pg):
        n.append(pg["page_seq"])
        return real(p, pg)

    def many(p, pgs):
        raise ModuleNotFoundError("No module named 'PIL'")
    P, W = issue(4)
    with setting(PAGES_PER_CALL=4, page_views=views, classify=cl, classify_many=many):
        out = H.screen_issue(P, W)
    assert n == [] and all("No module named" in e for e in out["errors"].values())


# ------------------------------------------------------------------ 4. record format downstream
def test_records_same_format_as_one_page_calls():
    a, _, _ = screen(5, k=4)
    b, _, _ = screen(5, k=1)
    assert set(a) == set(b) and a["pages"].keys() == b["pages"].keys()
    for s in a["pages"]:
        assert set(a["pages"][s]) == set(b["pages"][s]) == KEYS
        assert {k: a["pages"][s][k] for k in ("market_report", "local_quarters", "confidence")} == \
               {k: b["pages"][s][k] for k in ("market_report", "local_quarters", "confidence")}
    prm = {"pages": [{"page_seq": s, "page_id": f"x_s{s:02d}"} for s in range(1, 6)]}
    reg = {"regions": [{"page_seq": 2, "box": [0, 0, 1, 1], "ocr_hint": "x"}], "pages_without_ocr": []}
    ma, mb = H.merge(reg, a, prm), H.merge(reg, b, prm)
    for m in (ma, mb):
        m["haiku_screen"].pop("cost_usd")
    assert ma == mb and ma["haiku_screen"]["all_pages"] and ma["haiku_screen"]["local_pages"] == [1, 3, 5]
    assert H.outcome(H.merge(reg, a, prm)["haiku_screen"]).startswith("screen 5 pages (all), 3 local")


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, e)
    sys.exit(1 if fails else 0)
