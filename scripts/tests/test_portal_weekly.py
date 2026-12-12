"""Tests for the weekly layer and page targeting of the UNT portal scraper (scripts/portal/weekly.py, unt_scrape.py).
No network: HTTP, Hugging Face and the region finder are replaced by fakes.

  python3 scripts/tests/test_portal_weekly.py      # or: python3 -m pytest scripts/tests/test_portal_weekly.py
"""
import json, os, sys, tempfile, types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "portal"))
sys.path.insert(0, str(HERE.parent / "markets"))
import weekly as W          # noqa: E402
import unt_scrape as U      # noqa: E402

FIELDS = dict(serial="Paper", state="Texas", county="C", pub_place="", pages="", language="eng", rights="",
              access="", partner="X")


def inv(ark, date, lccn, town="T"):
    return dict(FIELDS, ark=ark, date=date, lccn=lccn, town=town)


def srow(ark, date, lccn, town="T", layer="1"):
    r = inv(ark, date, lccn, town)
    return dict(r, issue=f"Ptx_{ark}_{date.replace('-', '')}", layer=layer, in_ca="0", paper=lccn)


def reg(issue, pages, hits=(), distant=(), hint="Produce"):
    rs = [{"page_seq": s, "box": [0, 0, 1, 1], "ocr_hint": hint, "distant_hint": False} for s in hits]
    rs += [{"page_seq": s, "box": [0, 0, 1, 1], "ocr_hint": "Chicago", "distant_hint": True} for s in distant]
    return {"issue": issue, "pages": [{"page_seq": s} for s in range(1, pages + 1)], "regions": rs,
            "pages_without_ocr": []}


def test_screen_open_empty_pending():
    sample = [srow(f"a{i}", f"1880-{i + 1:02d}-05", "p1", "Open") for i in range(3)]
    sample += [srow(f"b{i}", f"1880-{i + 1:02d}-05", "p2", "Empty") for i in range(7)]
    sample += [srow(f"c{i}", f"1880-{i + 1:02d}-05", "p3", "Pend") for i in range(8)]
    sample += [srow("d0", "1890-01-05", "p4", "Strong")]
    res = {sample[0]["issue"]: reg(sample[0]["issue"], 4, hits=[3]), sample[1]["issue"]: reg(sample[1]["issue"], 4, hits=[3])}
    for r in sample[3:10]:
        res[r["issue"]] = reg(r["issue"], 4)
    res[sample[10]["issue"]] = reg(sample[10]["issue"], 4, hits=[2])        # one weak hit only: not open
    res["Ptx_d0_18900105"] = reg("Ptx_d0_18900105", 4, hits=[2], hint="Wheat 1 05 corn 45 oats 30")
    st = W.screen(sample, res)
    assert st[("C|Open", 1880)]["status"] == "open"
    assert st[("C|Empty", 1880)]["status"] == "empty"
    assert st[("C|Pend", 1880)]["status"] == "pending"
    assert st[("C|Strong", 1890)]["status"] == "open"          # one strong hit opens


def test_screen_small_decade_closes_when_all_fetched():
    sample = [srow("a", "1880-01-05", "p1"), srow("b", "1880-02-05", "p1")]
    res = {r["issue"]: reg(r["issue"], 4) for r in sample}
    assert W.screen(sample, res)[("C|T", 1880)]["status"] == "empty"


def test_usual_pages():
    t = {"p": [(1880, 8, [3]), (1881, 8, [3, 5]), (1882, 8, [5]), (1883, 8, [3]), (1890, 8, [7])]}
    assert W.usual_pages(t, "p", 1881) == [3, 5]
    assert W.usual_pages(t, "p", 1890) == []                  # only one hit within +-3 years
    assert W.usual_pages(t, "q", 1881) == []


def test_weekly_rows_one_per_town_week_best_paper():
    # town T, decade 1880 open; papers p1 (hit rate 1/2) and p2 (2/2); both weekly
    sample = [srow("m1", "1880-01-02", "p1"), srow("m2", "1880-02-06", "p1"),
              srow("n1", "1880-01-03", "p2"), srow("n2", "1880-02-07", "p2")]
    res = {"Ptx_m1_18800102": reg("Ptx_m1_18800102", 4, hits=[3]), "Ptx_m2_18800206": reg("Ptx_m2_18800206", 4),
           "Ptx_n1_18800103": reg("Ptx_n1_18800103", 4, hits=[2]), "Ptx_n2_18800207": reg("Ptx_n2_18800207", 4, hits=[2])}
    invent = [inv(r["ark"], r["date"], r["lccn"]) for r in sample]
    import datetime as dt
    d = dt.date(1880, 1, 2)
    for k in range(1, 8):                         # p1 on Fridays, p2 on Saturdays, Jan 9 .. Feb 20
        a = d + dt.timedelta(weeks=k)
        invent.append(inv(f"x{k}", a.isoformat(), "p1"))
        invent.append(inv(f"y{k}", (a + dt.timedelta(days=1)).isoformat(), "p2"))
    invent.append(inv("z1", "1890-03-07", "p1"))   # decade 1890 not screened: no weekly rows
    rows = W.weekly_rows("tx", invent, sample, res)
    weeks = [W.isoweek(r["date"]) for r in rows]
    assert len(weeks) == len(set(weeks))         # one per town per week
    assert all(r["paper"] == "p2" for r in rows)  # best hit rate
    covered = {W.isoweek(r["date"]) for r in sample}
    assert not covered & set(weeks)               # weeks with a monthly issue are not filled again
    assert all(r["date"].startswith("1880") for r in rows)
    assert all(r["usual_pages"] == "2" for r in rows)
    # layer 4: one per town-month, the week nearest the 16th
    l4 = [r for r in rows if r["layer"] == "4"]
    assert sorted(r["date"][:7] for r in l4) == ["1880-01", "1880-02"]
    assert {r["date"] for r in l4} == {"1880-01-17", "1880-02-14"}


def test_plan_order():
    sample = [srow("a", "1880-01-05", "p1", "Open"), srow("a2", "1880-02-05", "p1", "Open"),
              srow("b", "1880-01-05", "p2", "Pend"), srow("c", "1880-01-05", "p3", "Empty")]
    st = {("C|Open", 1880): {"status": "open"}, ("C|Pend", 1880): {"status": "pending"},
          ("C|Empty", 1880): {"status": "empty"}}
    weekly = [dict(srow("w", "1880-01-16", "p1", "Open"), layer="4")]
    p = W.plan(sample, weekly, st, {"Ptx_a_18800105"})
    assert [(t, r["ark"]) for t, r in p] == [("A", "b"), ("B", "a2"), ("W", "w"), ("C", "c")]


def test_weekly_prefers_papers_not_on_ca():
    sample = [srow("m1", "1880-01-02", "p1"), srow("m2", "1880-02-06", "p1"),
              dict(srow("n1", "1880-01-03", "p2"), in_ca="1"), dict(srow("n2", "1880-02-07", "p2"), in_ca="1")]
    res = {r["issue"]: reg(r["issue"], 4, hits=[2]) for r in sample}
    res["Ptx_m2_18800206"] = reg("Ptx_m2_18800206", 4)                # p1 hit rate 1/2 < p2's 2/2, but p2 is on CA
    invent = [inv(r["ark"], r["date"], r["lccn"]) for r in sample]
    invent += [inv("x1", "1880-01-16", "p1"), inv("y1", "1880-01-17", "p2"), inv("y2", "1880-01-24", "p2")]
    rows = W.weekly_rows("tx", invent, sample, res)
    by = {r["date"]: (r["paper"], r["in_ca"]) for r in rows}
    assert by["1880-01-16"] == ("p1", "0") and by["1880-01-24"] == ("p2", "1")


# ---------------------------------------------------------------- fetch with fakes
class FakeSite:
    def __init__(self, n_pages, region_pages):
        self.n, self.region_pages, self.urls = n_pages, set(region_pages), []

    def get(self, url, **kw):
        U._nreq[0] += 1
        self.urls.append(url)
        if url.endswith("/manifest/"):
            cv = [{"width": 100, "height": 200,
                   "images": [{"resource": {"service": {"@id": f"https://x/iiif/ark/m1/{s}"}}}]}
                  for s in range(1, self.n + 1)]
            return json.dumps({"sequences": [{"canvases": cv}]}).encode()
        if "/annotations/ocr/" in url:
            s = int(url.split("/m1/")[1].split("/")[0])
            return json.dumps({"resources": [{"on": "c#xywh=1,1,5,5", "resource": {"chars": f"page{s}"}}]}).encode()
        if url.endswith(".jpg"):
            return b"\xff\xd8jpeg"
        return None


class FakePrelocate:
    def __init__(self, region_pages):
        self.region_pages = region_pages

    def page_regions(self, path, p, langs=None):
        s = p["page_seq"]
        rs = [{"page_seq": s, "box": [0, 0, 1, 1], "ocr_hint": "Wheat", "distant_hint": False}] if s in self.region_pages else []
        return {"page_seq": s, "ocr": True}, rs


def run_issue(n, region_pages, usual):
    site = FakeSite(n, region_pages)
    U.get, old = site.get, U.get
    try:
        with tempfile.TemporaryDirectory() as d:
            r = dict(srow("a", "1880-01-05", "p1"), usual_pages=usual)
            n0 = U._nreq[0]
            rec = U.fetch_issue("tx", "https://x", r, Path(d), FakePrelocate(set(region_pages)))
            return rec, U._nreq[0] - n0, site.urls
    finally:
        U.get = old


def test_targeted_hit_skips_other_pages():
    rec, req, urls = run_issue(8, [5], "5,6")
    assert req == 1 + 2 + 1                        # manifest, two usual pages' OCR, one image
    assert rec["regions"]["page_filter"]["skipped"] == [1, 2, 3, 4, 7, 8]
    assert [p["page_seq"] for p in rec["manifest"]["pages"]] == [5]
    assert rec["manifest"]["pages_skipped"] == [1, 2, 3, 4, 7, 8]


def test_targeted_miss_falls_back_to_all_pages():
    rec, req, urls = run_issue(8, [2], "5,6")
    assert req == 1 + 8 + 1
    assert rec["regions"]["page_filter"]["skipped"] == []
    assert [p["page_seq"] for p in rec["manifest"]["pages"]] == [2]


def test_untargeted_reads_every_page():
    rec, req, urls = run_issue(4, [3], "")
    assert req == 1 + 4 + 1 and "page_filter" not in rec["regions"]


def test_usual_page_beyond_issue_length_ignored():
    rec, req, urls = run_issue(4, [3], "9")
    assert req == 1 + 4 + 1


def test_challenge_page_is_blocked():
    import subprocess
    old = subprocess.run
    page = b"<!DOCTYPE html><html><title>DAM</title>Validating your request... altcha</html>\n200"
    subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=page)
    U._last[0] = 0; pace, U.PACE = U.PACE, 0
    try:
        try:
            U.get("https://x/ark:/67531/a/m1/1/ocr/")
            assert False, "challenge not detected"
        except U.Blocked:
            pass
        subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=b'{"resources": []}\n200')
        assert U.get("https://x/a") == b'{"resources": []}'
        jpeg = b"\xff\xd8" + b"altcha" + b"\x00" * 10
        subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=jpeg + b"\n200")
        assert U.get("https://x/a.jpg") == jpeg      # binary bodies are not scanned for challenge words
    finally:
        subprocess.run = old; U.PACE = pace


def run_fetch_with_missing_manifests(code):
    calls = []
    old = (U.hf_done, U.fetch_plan, U.fetch_issue, U.ship, U.ROOT)
    U._code[0] = code
    with tempfile.TemporaryDirectory() as d:
        U.ROOT = Path(d)
        U.hf_done = lambda site: (set(), 0)
        U.fetch_plan = lambda site, done, weekly_on=True: [("A", srow(f"a{i}", "1880-01-05", "p1")) for i in range(10)]
        U.fetch_issue = lambda *a: calls.append(1)
        U.ship = lambda *a, **k: 0
        sys.modules.setdefault("prelocate", types.ModuleType("prelocate"))
        try:
            U.fetch("tx", 0, 200, 0)
            return len(calls), None
        except SystemExit as e:
            return len(calls), e.code
        finally:
            U.hf_done, U.fetch_plan, U.fetch_issue, U.ship, U.ROOT = old


def test_dead_host_breaker():
    assert run_fetch_with_missing_manifests("000") == (U.DEAD_AFTER, 75)     # no answer: stop as refused
    assert run_fetch_with_missing_manifests("503") == (U.DEAD_AFTER, 75)
    assert run_fetch_with_missing_manifests("404") == (10, None)            # missing items: carry on


def test_ship_uploads_in_background():
    commits = []
    hub = types.ModuleType("huggingface_hub")

    class Api:
        def create_commit(self, *a, **k):
            commits.append(k["operations"])
    hub.HfApi = Api
    hub.CommitOperationAdd = lambda path, data: (path, data)
    old = sys.modules.get("huggingface_hub"); sys.modules["huggingface_hub"] = hub
    oroot = U.ROOT
    try:
        with tempfile.TemporaryDirectory() as d:
            U.ROOT = Path(d)
            w = Path(d) / "fetch"; (w / "images").mkdir(parents=True)
            (w / "images" / "x_s01.jpg").write_bytes(b"jpg")
            rec = {"issue": "x", "ocr": [], "regions": {"issue": "x"},
                   "manifest": {"issue": "x", "pages": [{"file": "x_s01.jpg"}]}}
            (w / "issues.jsonl").write_text(json.dumps(rec) + "\n")
            assert U.ship("tx", w, 7) == 8
            U.ship("tx", w, 8, final=True)             # waits for the upload; nothing new to pack
            assert len(commits) == 1 and any(p.endswith("done/" + p.split("/")[-1]) for p, _ in commits[0])
            assert not list(w.glob("*.tar")) and not (w / "issues.jsonl").exists()
            assert not (w / "images" / "x_s01.jpg").exists()
    finally:
        U.ROOT = oroot
        if old is not None:
            sys.modules["huggingface_hub"] = old
        else:
            del sys.modules["huggingface_hub"]


# ---------------------------------------------------------------- Advantage (adv_scrape.py): rest-of-month weekly units
import adv_scrape as A      # noqa: E402


def aunit(town, pub, y, m, layer="1", host="h.advantage-preservation.com"):
    return dict(unit=f"Padv_h_{pub}_{y}{m:02d}", host=host, pub_id=pub, title=f"T{pub}", town=town, year=str(y),
                month=str(m), layer=layer, gap="1", title_pages="500")


def test_adv_weekly_plan():
    units = [aunit("Crete", "1", 1880, m) for m in (1, 2, 3)] + [aunit("Crete", "2", 1880, m) for m in (1, 2, 3)]
    units += [aunit("Pend", "3", 1880, m) for m in (1, 2)] + [aunit("Empty", "4", 1880, m) for m in range(1, 9)]
    done, res = {}, {}
    for u in units[:6]:
        iss = u["unit"] + f"_{u['year']}{int(u['month']):02d}02"
        done[u["unit"]] = iss
        hits = [4] if u["pub_id"] == "2" or u["month"] == "1" else []
        res[iss] = reg(iss, 8, hits=hits)
    done[units[2]["unit"]] = "empty"                                   # title 1 has no March issue
    for u in units[8:15]:
        iss = u["unit"] + "_x"; done[u["unit"]] = iss; res[iss] = reg(iss, 4)
    plan, st = A.weekly_plan(units, done, res)
    tiers = [(t, u["unit"]) for t, u in plan]
    assert ("A", "Padv_h_3_188001") == tiers[0] and ("A", "Padv_h_3_188002") == tiers[1]
    rest = [u for t, u in plan if t == "W"]
    assert [u["unit"] for u in rest] == ["Padv_h_2_188001_rest", "Padv_h_2_188002_rest", "Padv_h_2_188003_rest"]
    assert all(u["usual_pages"] == "4" and u["first_issue"].endswith("02") for u in rest)
    assert tiers[-1] == ("C", "Padv_h_4_188008")
    # rest units already done are not planned again
    done["Padv_h_2_188001_rest"] = "x"
    assert "Padv_h_2_188001_rest" not in [u["unit"] for t, u in A.weekly_plan(units, done, res)[0]]


def test_adv_fetch_rest_skips_the_monthly_issue():
    seen = []
    om, of = A.month_issues, A.fetch_issue
    A.month_issues = lambda u: {"18800102": [(1, "a")], "18800109": [(1, "b")], "18800116": [(1, "c")]}
    A.fetch_issue = lambda u, date, pages, pl, usual=(): seen.append((date, tuple(usual))) or {"issue": date}
    try:
        u = dict(aunit("Crete", "2", 1880, 1), first_issue="Padv_h_2_188001_18800102", usual_pages="3,4")
        out = A.fetch_rest(u, None)
    finally:
        A.month_issues, A.fetch_issue = om, of
    assert seen == [("18800109", (3, 4)), ("18800116", (3, 4))] and len(out) == 2


def test_adv_fetch_issue_targeting():
    import subprocess
    words = "".join(f'<word xMin="{10 * i}" yMin="10" xMax="{10 * i + 8}" yMax="20">w{i}</word>' for i in range(25))
    xh = ('<page width="600" height="800"><block xMin="0" yMin="0" xMax="600" yMax="30">'
          f'<line xMin="0" yMin="10" xMax="600" yMax="20">{words}</line></block></page>')
    fetched = []
    og, opi, orun, ow = A.U.get, A.page_ids, subprocess.run, A.W
    A.U.get = lambda url, **k: fetched.append(url) or b"%PDF-1.4 x"
    A.page_ids = lambda pages: {p: 100 + p for p, _ in pages}
    subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=xh.encode())
    try:
        with tempfile.TemporaryDirectory() as d:
            A.W = Path(d)
            u = aunit("Crete", "2", 1880, 1)
            pages = [(p, f"v{p}") for p in range(1, 9)]
            rec = A.fetch_issue(u, "18800109", pages, FakePrelocate({4}), usual=[4])
            assert [x.rsplit("?", 1)[1] for x in fetched] == ["104"]
            assert rec["regions"]["page_filter"]["skipped"] == [1, 2, 3, 5, 6, 7, 8]
            fetched.clear()
            rec = A.fetch_issue(u, "18800116", pages, FakePrelocate({6}), usual=[4])
            assert len(fetched) == 8 and rec["regions"]["page_filter"]["skipped"] == []
            assert [f["page_seq"] for f in rec["manifest"]["pages"]] == [6]
    finally:
        A.U.get, A.page_ids, subprocess.run, A.W = og, opi, orun, ow


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1; print("ok", k)
    print(f"{n} tests passed")
