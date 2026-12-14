"""Tests of the Nebraska browse follow-up (2026-12-14): adv_inventory.py browse (queue-state guard, stop rules, the
site's title list, resumable output), update (merge into the inventory), build keeping the NebraskAccess places,
adv_gapfill.py re-runs (tried title-years, stable picks, merge marking regular rows), adv_scrape.py sample for titles
with only gap-fill rows, and reading_stage.py's gap-fill-first order. No network.

  python3 scripts/tests/test_ne_browse.py      # or: python3 -m pytest scripts/tests/test_ne_browse.py
"""
import csv, datetime as dt, gzip, json, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import adv_inventory as I     # noqa: E402
import adv_gapfill as G       # noqa: E402
import adv_scrape as S        # noqa: E402
import reading_stage as RS    # noqa: E402

H = "testne.advantage-preservation.com"
NOW = dt.datetime(2026, 12, 14, 12, 0, tzinfo=dt.timezone.utc)


# ---------------------------------------------------------------- guard and stop rules
def _show(files):
    return lambda p: json.dumps(files[p]) if isinstance(files.get(p), dict) else files.get(p)


def test_queue_guard():
    iso = lambda m: (NOW - dt.timedelta(minutes=m)).isoformat()
    files = {"adv_fetch/pause.json": {"until": iso(-10), "reason": "timeout"},
             "adv_fetch/slots/0.json": {"task_id": "AF_a", "host": "a.advantage-preservation.com"},
             "adv_fetch/slots/1.json": {"task_id": "AF_b", "host": "b.advantage-preservation.com"},
             "adv_fetch/slots/2.json": {"task_id": "AF_c", "host": "c.advantage-preservation.com"},
             "adv_fetch/slots/3.json": {"task_id": "AF_d", "host": "d.advantage-preservation.com"},
             "claims/AF_a.json": {"claimed_at": iso(90), "heartbeat": iso(3)},     # heartbeated: open
             "claims/AF_b.json": {"claimed_at": iso(60)},                          # stale (45 min)
             "claims/AF_c.json": {"claimed_at": iso(5)}, "done/AF_c.json": {},     # finished
             "claims/AF_d.json": {"claimed_at": iso(10)}}                          # open
    pause, live = I.queue_guard(_show(files), now=NOW)
    assert pause and pause["reason"] == "timeout"
    assert live == {"AF_a": "a.advantage-preservation.com", "AF_d": "d.advantage-preservation.com"}
    files["adv_fetch/pause.json"] = {"until": iso(5)}                            # a pause that is over
    assert I.queue_guard(_show(files), now=NOW)[0] is None
    # Guard: a pause stops the run; a full cap (counting this client) waits, then gives up
    g = I.Guard(show_factory=lambda: _show({"adv_fetch/pause.json": {"until": "2999-01-01T00:00:00+00:00"}}))
    try:
        g.check(force=True); raise AssertionError("no stop on a pause")
    except I.Stop as e:
        assert "paused" in str(e)
    full = {f"adv_fetch/slots/{k}.json": {"task_id": f"AF_{k}", "host": f"h{k}"} for k in range(5)}
    full.update({f"claims/AF_{k}.json": {"claimed_at": dt.datetime.now(dt.timezone.utc).isoformat()} for k in range(5)})
    g = I.Guard(show_factory=lambda: _show(full), wait=0, max_wait=0)
    try:
        g.check(force=True); raise AssertionError("no stop with a full cap")
    except I.Stop as e:
        assert "other adv_fetch clients" in str(e)
    del full["claims/AF_4.json"]
    g = I.Guard(show_factory=lambda: _show(full), wait=0, max_wait=0)
    g.check(force=True)
    assert g.busy == {"h0", "h1", "h2", "h3"}
    print("ok queue guard")


def test_strict_stop_rules():
    for ans, sec in [((200, "", b"<html>ok</html>"), 11.0), ((503, "", b""), 0.5),
                     ((302, "https://x.historyarchives.online/", b""), 0.5),
                     ((200, "", b"<html><div class='cf-chl-widget'></div>"), 0.5),
                     ((200, "", b"<script src='https://challenges.cloudflare.com/turnstile/v0/api.js'>"), 0.5)]:
        try:
            I.strict_check("u", ans, sec); raise AssertionError(ans)
        except I.Stop:
            pass
    I.strict_check("u", (200, "", b'{"slItem": []}'), 0.4)
    I.strict_check("u", (404, "", b""), 0.4)
    assert I.UA == "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
    print("ok strict stop rules")


# ---------------------------------------------------------------- browse with a fake site
SEARCH = ('<input name="BrowseResultCount" type="hidden" value="42" />'
          '<a href="/viewer/?fn=the_tribune_usa_nebraska_north_platte_18900104_english_1&x">p</a>')
FACETS = "<div>Browse By Year</div><li>1890 <span>1,200&nbsp;Pages</span></li><li>1891 <span>800&nbsp;Pages</span></li>"


def fake_site(calls):
    def req(url, data=None, tries=3, probe=False, pace=None):
        calls.append(url)
        if url.endswith("/robots.txt"):
            return 200, "", b"User-agent: Twitterbot\nAllow: *"
        if "/Date/GetState" in url:
            return 200, "", json.dumps({"slItem": [{"Text": "Select State", "Value": None},
                                                   {"Text": "Nebraska", "Value": "Nebraska"}]}).encode()
        if "/Date/GetCity" in url:
            return 200, "", json.dumps({"slItem": [{"Text": "North Platte", "Value": "North Platte"}]}).encode()
        if "/Date/GetPublication" in url:
            return 200, "", json.dumps({"slItem": [{"Text": n, "Value": n} for n in
                                                   ("The Home Paper", "Western Nebraskian", "Late Paper")]}).encode()
        if "GetDateByPublicationId" in url:
            if "Western" in url:
                return 200, "", json.dumps({"YearList": {"AllYears": "1890,1891"}, "Id": "502"}).encode()
            return 200, "", json.dumps({"YearList": {"AllYears": "1950,1951"}, "Id": "503"}).encode()
        if "/search?" in url:
            return 200, "", SEARCH.encode()
        if "BrowseLeftSection" in url:
            return 200, "", FACETS.encode()
        raise AssertionError(url)
    return req


def _inventory(d):
    with open(d / "hosts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["name", "host", "class", "http_status", "redirect", "site_title", "state", "town",
                               "county", "lat", "lon", "n_titles", "n_titles_in_period", "found_by", "probed"])
        w.writeheader()
        w.writerow(dict(name="testne", host=H, **{"class": "live"}, http_status="200", redirect="",
                        site_title="Digital Archives of a Test Library", state="NE", town="Lincoln",
                        county="Lancaster", lat="40.8", lon="-96.7", n_titles="1", n_titles_in_period="1",
                        found_by="known", probed="2026-12-13"))
    cols = open(ROOT / "data/portal/adv/titles_all.tsv").readline().rstrip("\n").split("\t")
    with open(d / "titles_all.tsv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n", restval="")
        w.writeheader()
        w.writerow(dict(host=H, pub_id="501", title="The Home Paper", y0="1889", y1="1892", pages="3000",
                        in_period="1", state="Nebraska", st="NE", town="Lincoln", county="Lancaster", lat="40.8",
                        lon="-96.7", place_src="host", newspaper="1", meta="home"))
    with gzip.open(d / "title_years.tsv.gz", "wt") as f:
        f.write("host\tpub_id\tyear\tpages\n" f"other.advantage-preservation.com\t1\t1890\t10\n")


def test_browse_and_update():
    calls = []
    real = I.req
    I.req = fake_site(calls)
    try:
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            _inventory(t)
            run = t / "run"
            a = types.SimpleNamespace(out=str(run), states="NE", hosts="", titles=str(t / "titles_all.tsv"),
                                      hours=0, pace=3.0, no_guard=True)
            assert I.browse(a) is True
            lists = I.read_tsv(run / "lists.tsv")
            assert [(r["name"], r["pub_id"], r["on_home"]) for r in lists] == \
                [("The Home Paper", "501", "1"), ("Western Nebraskian", "502", "0"), ("Late Paper", "503", "0")]
            titles = I.read_tsv(run / "titles.tsv")
            assert [(r["pub_id"], r["source"], r["in_period"]) for r in titles] == \
                [("501", "home", "1"), ("502", "list", "1"), ("503", "list", "0")]
            assert titles[1]["towns"] == "north_platte" and titles[1]["pages"] == "2000"
            assert sum("GetDateByPublicationId" in c for c in calls) == 2       # names on the home page: no lookup
            n = len(calls)
            assert I.browse(a) is True and len(calls) == n + 1                  # resumed: only robots.txt again
            I.update(types.SimpleNamespace(runs=[str(run)], out=str(t), nebraskaccess=""))
            rows = {r["pub_id"]: r for r in I.read_tsv(t / "titles_all.tsv")}
            assert rows["501"]["meta"] == "browse" and rows["501"]["town"] == "North Platte"
            assert rows["501"]["county"] == "Lincoln" and rows["501"]["place_src"] == "gnis"
            assert rows["502"]["title"] == "Western Nebraskian" and rows["502"]["pages_in_period"] == "2000"
            assert rows["503"]["meta"] == "list" and rows["503"]["in_period"] == "0"
            with gzip.open(t / "title_years.tsv.gz", "rt") as f:
                ys = list(csv.DictReader(f, delimiter="\t"))
            assert len(ys) == 5 and {r["pub_id"] for r in ys} == {"1", "501", "502"}
            h = list(csv.DictReader(open(t / "hosts.csv")))[0]
            assert h["n_titles"] == "3" and h["n_titles_in_period"] == "2"
    finally:
        I.req = real
    print("ok browse and update")


# ---------------------------------------------------------------- NebraskAccess places kept by build / update
def test_fix_rows_keeps_own_places():
    places = {(H, "elginadvance"): dict(town="Elgin", county="Antelope", lat=41.98, lon=-98.08),
              (H, "ordquiz"): dict(town="Ord", county="Valley", lat=41.6, lon=-98.9)}
    rows = [dict(host=H, title="The Elgin Advance", st="NE", town="Lincoln", county="Lancaster", place_src="host",
                 lat="40.8", lon="-96.7", newspaper=0),
            dict(host=H, title="Ord Quiz", st="NE", town="Burwell", county="Garfield", place_src="gnis",
                 lat="41.7", lon="-99.1", newspaper=1),
            dict(host=H, title="Plat Book", st="NE", town="", county="", place_src="", lat="", lon="", newspaper=1)]
    assert G.fix_rows(rows, places) == 2
    assert rows[0]["town"] == "Elgin" and rows[0]["place_src"] == "nebraskaccess" and rows[0]["newspaper"] == "1"
    assert rows[1]["town"] == "Burwell"                 # its own page files placed it
    assert rows[2]["newspaper"] == "0"
    assert G.fix_rows(rows, places) == 0                 # idempotent
    print("ok fix rows")


def test_build_keeps_nebraskaccess_places():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        run = t / "run"
        (run / "home").mkdir(parents=True)
        (run / "candidates.tsv").write_text("name\tsource\tstate\ntestne\tknown\tNE\n")
        (run / "probe.tsv").write_text("name\tsource\tstatus\tlocation\tclass\tsite_title\tprobed\n"
                                       "testne\tknown\t200\t\tlive\tDigital Archives of the Test Library\t2026-12-13\n")
        (run / "home" / "testne.html").write_text(
            "<a onclick=\"BindUrl('The Advance','37000',null,null,null,null)\">x<br />\n"
            "<label class='a'>1,062&nbsp;Pages<br />1890-1937</label></a>")
        na = t / "na.csv"
        na.write_text("host,title,town,county,lat,lon\n"
                      "testne.historyarchives.online,The Advance,Elgin,Antelope,41.98,-98.08\n")
        out = t / "out"
        I.build(types.SimpleNamespace(runs=[str(run)], out=str(out), nebraskaccess=str(na)))
        r = I.read_tsv(out / "titles_all.tsv")[0]
        assert (r["town"], r["county"], r["place_src"], r["lat"]) == ("Elgin", "Antelope", "nebraskaccess",
                                                                       "41.9800000")
        I.build(types.SimpleNamespace(runs=[str(run)], out=str(out), nebraskaccess=str(t / "missing.csv")))
        assert I.read_tsv(out / "titles_all.tsv")[0]["place_src"] != "nebraskaccess"   # without the list: as before
    print("ok build keeps NebraskAccess places")


# ---------------------------------------------------------------- gap-fill re-runs
def _t(pub, ppy):
    return dict(host=H, pub_id=pub, title=f"P{pub}", town="T", county="C", st="NE", y0=1880, y1=1889,
                pages=int(ppy * 10), ppy=float(ppy), ca_lccn="", place_src="gnis")


def test_gapfill_rerun_stable_and_marks_rows():
    ts = [_t("1", 100), _t("2", 200), _t("3", 900)]
    county = {(H, t["pub_id"], y): "c1" for t in ts for y in range(1880, 1890)}
    targets = {("c1", 1881): 1}
    _, picks = G.plan(ts, county, targets, set(), prior={("c1", 1881): {(H, "1"), (H, "2")}})
    assert [p["pub_id"] for p in picks] == ["2", "1"]           # the earlier picks stay (title 3 has more pages)
    _, picks = G.plan(ts, county, targets, set())
    assert [p["pub_id"] for p in picks] == ["3", "2"]
    rows = [dict(unit="u1", host=H, pub_id="1", year="1881", gapfill=""),
            dict(unit="u2", host=H, pub_id="2", year="1881", gapfill="2"),
            dict(unit="u3", host=H, pub_id="3", year="1882", gapfill="")]
    assert G.tried(rows) == {(H, "1", 1881), (H, "3", 1882)}
    assert G.tried(rows, {"u3": "empty", "u2": "x"}) == {(H, "3", 1882)}
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "done.json"
        p.write_text(json.dumps({"u3": "empty"}))
        assert G.read_done(p) == {"u3": "empty"}
        p.write_text("u3\tempty\nu4\tshard_1\n")
        assert G.read_done(p) == {"u3": "empty", "u4": "shard_1"}
        sp = Path(d) / "sample.tsv.gz"
        units, _ = G.plan([_t("3", 900)], county, targets, set())
        reg = dict(units[0], gapfill="")                         # the same unit as a regular sample row
        with gzip.open(sp, "wt") as f:
            w = csv.DictWriter(f, S.SAMPLE_COLS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            w.writeheader(); w.writerow(reg)
        assert G.merge(sp, units) == len(units)                  # 3 added, 1 marked
        with gzip.open(sp, "rt") as f:
            out = list(csv.DictReader(f, delimiter="\t"))
        assert len(out) == len(units) and all(r["gapfill"] == "1" for r in out)
        assert G.merge(sp, units) == 0                           # a re-run adds and marks nothing
    print("ok gap-fill re-run")


def test_sample_regular_rows_for_gapfill_titles():
    """A title with only gap-fill rows gets its regular sample once its facets are read; the gap-fill rows stay."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        cols = ["host", "pub_id", "title", "y0", "y1", "pages", "in_period", "state", "st", "town", "county",
                "newspaper", "ca_lccn", "page_names"]
        with open(d / "titles_all.tsv", "w") as f:
            w = csv.DictWriter(f, cols, delimiter="\t")
            w.writeheader()
            w.writerow(dict(host=H, pub_id="7", title="P7", y0="1883", y1="1883", pages="900", in_period="1",
                            state="Nebraska", st="NE", town="T", county="C", newspaper="1", ca_lccn="", page_names=""))
        with gzip.open(d / "title_years.tsv.gz", "wt") as f:
            f.write(f"host\tpub_id\tyear\tpages\n{H}\t7\t1883\t900\n")
        t7 = dict(_t("7", 900), y0=1883, y1=1883)
        units, _ = G.plan([dict(t7, ppy=900.0)], {(H, "7", 1883): "c1"}, {("c1", 1883): 1}, set())
        with gzip.open(d / "sample.tsv.gz", "wt") as f:
            w = csv.DictWriter(f, S.SAMPLE_COLS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            w.writeheader(); w.writerows(units)
        S.sample(d / "titles_all.tsv", d / "title_years.tsv.gz", d / "sample.tsv.gz")
        with gzip.open(d / "sample.tsv.gz", "rt") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
    assert len(rows) == 12 and len({r["unit"] for r in rows}) == 12
    assert sorted(int(r["month"]) for r in rows if r["gapfill"] == "1") == list(range(1, 13))  # one-year title: thin
    print("ok sample for gap-fill titles")


# ---------------------------------------------------------------- reading order
def _staged(pub, date, rank, gap="", state="Nebraska", site="adv"):
    iss = f"Padv_testne_{pub}_{date[:6]}_{date}"
    m = {"issue": f"ML_adv{pub}_{date}e1", "rank": rank, "lccn": f"adv{pub}", "date": f"{date[:4]}-{date[4:6]}-"
         f"{date[6:]}", "edition": 1, "n_pages": 4, "pages": [{"page_seq": 2, "src_url": "u"}]}
    b = {"issue": m["issue"], "regions": [{"page_seq": 2, "ocr_hint": "wheat 55 corn 30 oats 22"}],
         "portal": {"site": site, "host": H, "source_title": f"P{pub}", "source_title_id": pub, "town": "T",
                    "state": state, "source_issue": iss, **({"gapfill": gap} if gap else {})}}
    return ("portal/adv-x", m, b)


def test_reading_order_gapfill_first():
    real = RS._GAP.get("u")
    RS._GAP["u"] = {"Padv_testne_9_188107": "2"}                 # a gap-fill unit staged before the manifest field
    try:
        staged = [_staged("1", "18801001", 1), _staged("2", "18900103", 3, gap="3"),
                  _staged("3", "18850405", 2, gap="1"), _staged("4", "18700105", 1, state="Iowa"),
                  _staged("9", "18810702", 2)]
        rows, _ = RS.queue_rows(staged)
        assert [(r["lccn"], r["gapfill"]) for r in rows] == [("adv3", "1"), ("adv9", "2"), ("adv2", "3"),
                                                             ("adv1", ""), ("adv4", "")]
        assert RS.INDEX_COLS[-1] == "gapfill"
        assert RS.gapfill_of("unl", "Padv_testne_9_188107_18810702") == ""
        man = {"issue": "Padv_testne_5_189010_18901004", "pub_id": "5", "date": "1890-10-04", "rank": 1,
               "gapfill": "1", "pages": [{"page_seq": 1, "file": "f.pdf"}]}
        _, brec, _ = RS.convert("adv", man, {"regions": [], "pages": []}, "s", None)
        assert brec["portal"]["gapfill"] == "1"
    finally:
        if real is None:
            RS._GAP.pop("u", None)
        else:
            RS._GAP["u"] = real
    print("ok reading order")


def test_manifest_carries_gapfill():
    src = (ROOT / "scripts/portal/adv_scrape.py").read_text()
    assert '"gapfill": str(u.get("gapfill") or "").strip()' in src
    print("ok manifest gapfill")


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
    print("all ne_browse tests passed")
