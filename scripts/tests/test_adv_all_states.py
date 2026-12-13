"""Tests of the Advantage Archives scrape in every state (scripts/portal/adv_inventory.py, adv_places.py,
adv_scrape.py sample / fetch order / manifests, reading_stage.py's source for Advantage outside Nebraska, the
workflow's adv checkout). No network, a few seconds.

  python3 scripts/tests/test_adv_all_states.py      # or: python3 -m pytest scripts/tests/test_adv_all_states.py
"""
import csv, gzip, json, os, subprocess, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import adv_inventory as I     # noqa: E402
import adv_places as AP       # noqa: E402
import adv_scrape as A        # noqa: E402


# ---------------------------------------------------------------- inventory parsing
def test_home_titles_both_layouts():
    s = ("<a onclick=\"BindUrl('The Casey Vindicator','37512',null,null,null,null)\">x<br />\n"
         "<label class='a'>17,107&nbsp;Pages<br />1881-1971</label></a>"
         "<a onclick=\"BindUrl('Farmer\\'s Friend','40',null,null,null,null)\">x<br />  "
         "<span> &#40;1860-1869&#41; &nbsp; 1,200 Pages</span></a>")
    t = I.home_titles(s)
    assert [(x["pub_id"], x["title"], x["y0"], x["y1"], x["pages"]) for x in t] == \
        [("37512", "The Casey Vindicator", 1881, 1971, 17107), ("40", "Farmer's Friend", 1860, 1869, 1200)]


def test_fn_place_and_classes():
    assert I.fn_place("new_york_albany") == ("NY", "albany")
    assert I.fn_place("north_dakota_devils_lake") == ("ND", "devils_lake")
    assert I.fn_place("iowa_le_mars") == ("IA", "le_mars")
    assert I.fn_place("west_virginia_x") == ("WV", "x") and I.fn_place("virginia_x") == ("VA", "x")
    assert I.classify(200, "") == "live"
    assert I.classify(301, "https://x.historyarchives.online/") == "moved_newer"
    assert I.classify(302, "/Error/WebsiteNotFound") == "not_found"
    assert I.classify(403, "") == "restricted"
    # iowa_inventory.py's one-word state split repaired
    assert I.fix_iowa_state({"state": "new", "towns": "york_albany"}) == ("NY", "albany")
    assert I.fix_iowa_state({"state": "iowa", "towns": "casey"}) == ("IA", "casey")


def test_places_and_ca_match():
    g = AP.place("le_mars", "IA")
    assert g["name"] == "Le Mars" and g["county"] == "Plymouth" and g["lat"]
    assert AP.place("nowhere_at_all", "IA") == {}
    m = AP.ca_match("The Abbeville Banner", "Abbeville", "SC")
    assert m and m[0] == "sn85026945" and m[2] == "1847-1869"
    assert AP.ca_match("The Abbeville Banner", "Greenwood", "SC") is None      # same name, other town: no match
    assert AP.ca_match("Farmers Gazette", "Abbeville", "SC") is None
    assert AP.is_newspaper("The Casey Vindicator") and not AP.is_newspaper("Casey High School Annual")



def test_place_fallbacks():
    h = "casscountyne.advantage-preservation.com"
    assert AP.place_fallback("Elmwood Leader Echo", "", h, "NE")["approx"] == "title"
    g = AP.place_fallback("Richardson County Courier", "", h, "NE")       # a county the title names: its mean point
    assert g["approx"] == "title_county" and g["county"] == "Richardson" and g["lat"]
    g = AP.place_fallback("Weekly Gazette", "", h, "NE")                  # nothing in the title: the host's county
    assert g["approx"] == "county" and g["county"] == "Cass"


def test_build_home_only_titles():
    """Live hosts whose titles were not read yet: their home page's titles are in titles_all.tsv (meta "home"), with
    the state the name was a candidate for; a title read later replaces its home row; the window is this code's."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        run = t / "run"
        (run / "home").mkdir(parents=True)
        (run / "candidates.tsv").write_text("name\tsource\tstate\nacton\tknown\tMA\n")
        (run / "probe.tsv").write_text("name\tsource\tstatus\tlocation\tclass\tsite_title\tprobed\n"
                                       "acton\tknown\t200\t\tlive\tDigital Archives of the Acton Memorial Library"
                                       "\t2026-12-13\n")
        html_ = ("<a onclick=\"BindUrl('Acton Enterprise','37000',null,null,null,null)\">x<br />\n"
                 "<label class='a'>1,062&nbsp;Pages<br />1890-1937</label></a>"
                 "<a onclick=\"BindUrl('Concord Enterprise','37001',null,null,null,null)\">x<br />\n"
                 "<label class='a'>61,705&nbsp;Pages<br />1888-1963</label></a>")
        (run / "home" / "acton.html").write_text(html_)
        assert len(I.home_titles(html_)) == 2
        out = t / "out"
        I.build(types.SimpleNamespace(runs=[str(run)], out=str(out)))
        rows = list(csv.DictReader(open(out / "titles_all.tsv"), delimiter="\t"))
        hosts = list(csv.DictReader(open(out / "hosts.csv")))
        assert hosts[0]["state"] == "MA" and hosts[0]["n_titles"] == str(len(rows))
        assert rows and all(r["meta"] == "home" and r["st"] == "MA" and r["in_period"] == "1" for r in rows)
        assert all(r["lat"] for r in rows)          # placed by the title (Acton, Concord) or the host


# ---------------------------------------------------------------- sample
def _ca_year():
    """(lccn, year) of a real CA title-year with >= CA_YEAR_ISSUES issues (data/raw)."""
    with open(ROOT / "data/raw/ca_title_year_issues_1850_1922.csv") as f:
        for r in csv.DictReader(f):
            if int(r["n_issues"]) >= A.CA_YEAR_ISSUES:
                return r["lccn"], int(r["year"])


def _write(d, titles, years, old):
    cols = ["host", "pub_id", "title", "y0", "y1", "pages", "in_period", "state", "st", "town", "county", "lat",
            "lon", "place_src", "language", "newspaper", "pages_in_period", "years_in_period", "pages_pre1870",
            "ca_lccn", "ca_title", "ca_years", "page_names"]
    with open(d / "titles_all.tsv", "w") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", restval="")
        w.writeheader(); w.writerows(titles)
    with gzip.open(d / "title_years.tsv.gz", "wt") as f:
        f.write("host\tpub_id\tyear\tpages\n")
        for (h, p, y), n in years.items():
            f.write(f"{h}\t{p}\t{y}\t{n}\n")
    with gzip.open(d / "sample.tsv.gz", "wt") as f:
        oc = ["unit", "host", "pub_id", "title", "town", "year", "month", "layer", "gap", "title_pages"]
        w = csv.DictWriter(f, oc, delimiter="\t")
        w.writeheader(); w.writerows(old)


def test_sample_keeps_nebraska_and_orders_states():
    lccn, cy = _ca_year()
    t = lambda h, p, st, state, town, **k: dict(dict(host=h, pub_id=p, title=f"Paper {p}", y0="1850", y1="1922",
                                                     pages="9000", in_period="1", state=state, st=st, town=town,
                                                     county="C", newspaper="1"), **k)
    titles = [t("ne1.advantage-preservation.com", "1", "NE", "Nebraska", "Zzneb"),
              t("ia1.advantage-preservation.com", "2", "IA", "Iowa", "Zzia"),
              t("ks1.advantage-preservation.com", "3", "KS", "Kansas", "Zzks"),
              t("ma1.advantage-preservation.com", "4", "MA", "Massachusetts", "Zzma"),
              t("ma1.advantage-preservation.com", "5", "MA", "Massachusetts", "Zzma", newspaper="0"),
              t("pa1.advantage-preservation.com", "6", "PA", "Pennsylvania", "Zzpa", ca_lccn=lccn),
              t("ks1.advantage-preservation.com", "7", "KS", "Kansas", "Zzks", page_names="scan")]
    years = {("ia1.advantage-preservation.com", "2", 1855): 200, ("ia1.advantage-preservation.com", "2", 1856): 10,
             ("ks1.advantage-preservation.com", "3", 1880): 300,
             ("ma1.advantage-preservation.com", "4", 1880): 300, ("ma1.advantage-preservation.com", "4", 1881): 300,
             ("ma1.advantage-preservation.com", "5", 1880): 300,
             ("pa1.advantage-preservation.com", "6", cy): 300, ("pa1.advantage-preservation.com", "6", 1923): 300,
             ("ne1.advantage-preservation.com", "1", 1890): 300, ("ks1.advantage-preservation.com", "7", 1880): 300}
    old = [dict(unit=f"Padv_ne1_1_1890{m:02d}", host="ne1.advantage-preservation.com", pub_id="1", title="Paper 1",
                town="Zzneb", year="1890", month=str(m), layer="1" if m == 10 else "3", gap="1", title_pages="9000")
           for m in (10, 11)]
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _write(d, titles, years, old)
        units = A.sample(d / "titles_all.tsv", d / "title_years.tsv.gz", d / "sample.tsv.gz")
        with gzip.open(d / "sample.tsv.gz", "rt") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
    ids = [r["unit"] for r in rows]
    # Nebraska's first-sample rows kept as they were (only those two: its title is not sampled again)
    assert ids[:2] == ["Padv_ne1_1_189010", "Padv_ne1_1_189011"] and len([i for i in ids if "_ne1_" in i]) == 2
    assert rows[0]["state"] == "Nebraska" and rows[0]["group"] == "0"
    # Iowa next; 1855 kept (railroad before-period), 1856 too thin (10 pages)
    ia = [r for r in rows if r["st"] == "IA"]
    assert {r["year"] for r in ia} == {"1855"} and len(ia) == 12 and {r["group"] for r in ia} == {"1"}
    assert ia[0]["unit"] == "Padv_ia1_2_185510"          # layer 1 (October) first
    # then the others by expected yield: MA (2 gap title-years) before KS (1); PA's only year is on CA -> no rows
    order = [r["st"] for r in rows]
    assert order.index("MA") < order.index("KS") and "PA" not in order
    assert not any(r["pub_id"] in ("5", "7") for r in rows)     # not a newspaper; scan-named page files
    gm = {r["st"]: int(r["group"]) for r in rows}
    assert gm["NE"] == 0 and gm["IA"] == 1 and gm["MA"] < gm["KS"]
    assert all(r["county"] == "C" for r in rows if r["st"] != "NE")
    # fetch order: groups in turn, tiers kept within a group
    todo = [("A", {"group": "2"}), ("B", {"group": "0"}), ("A", {"group": "0"}), ("C", {"group": "1"})]
    assert [t for t, _ in A.group_order(todo)] == ["B", "A", "C", "A"]


def test_weekly_plan_towns_of_two_states_apart():
    def u(st, pub, m):
        return dict(unit=f"Padv_h{st}_{pub}_1880{m:02d}", host=f"h{st}.advantage-preservation.com", pub_id=pub,
                    title="T", town="Clinton", year="1880", month=str(m), layer="1", gap="1", title_pages="500",
                    state=st)
    units = [u("Iowa", "1", m) for m in (1, 2)] + [u("Massachusetts", "2", m) for m in (1, 2)]
    done, res = {}, {}
    for x in units[:2]:              # Iowa's Clinton: two hits -> open
        iss = x["unit"] + "_x"; done[x["unit"]] = iss
        res[iss] = {"issue": iss, "pages": [{"page_seq": 1}], "regions": [{"page_seq": 1, "ocr_hint": "Produce"}]}
    plan, st = A.weekly_plan(units, done, res)
    assert st[("Iowa", "Clinton", 1880)]["status"] == "open"
    assert st[("Massachusetts", "Clinton", 1880)]["status"] == "pending"
    assert [t for t, x in plan if x["state"] == "Massachusetts"] == ["A", "A"]


class FakePrelocate:
    def page_regions(self, path, meta):
        return {"page_seq": meta["page_seq"], "ocr": True}, [{"page_seq": meta["page_seq"], "box": [0, 0, 1, 1],
                                                              "ocr_hint": "Wheat 60 corn 30"}]


def test_manifest_has_the_papers_state():
    words = "".join(f'<word xMin="{10 * i}" yMin="10" xMax="{10 * i + 8}" yMax="20">w{i}</word>' for i in range(25))
    xh = ('<page width="600" height="800"><block xMin="0" yMin="0" xMax="600" yMax="30">'
          f'<line xMin="0" yMin="10" xMax="600" yMax="20">{words}</line></block></page>')
    og, opi, orun, ow = A.U.get, A.page_ids, subprocess.run, A.W
    A.U.get = lambda url, **k: b"%PDF-1.4 x"
    A.page_ids = lambda pages: {p: 100 + p for p, _ in pages}
    subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=xh.encode())
    try:
        with tempfile.TemporaryDirectory() as d:
            A.W = Path(d)
            u = dict(unit="Padv_casey_37512_188110", host="casey.advantage-preservation.com", pub_id="37512",
                     title="Casey Vindicator", town="Casey", year="1881", month="10", layer="1", gap="1",
                     state="Iowa", st="IA", county="Guthrie", in_ca="0")
            rec = A.fetch_issue(u, "18811006", [(1, "v1")], FakePrelocate())
            m = rec["manifest"]
            assert (m["state"], m["county"], m["town"], m["in_ca"]) == ("Iowa", "Guthrie", "Casey", 0)
            u.pop("state")                                  # a Nebraska row of the first sample: no state column
            assert A.fetch_issue(u, "18811006", [(1, "v1")], FakePrelocate())["manifest"]["state"] == "Nebraska"
    finally:
        A.U.get, A.page_ids, subprocess.run, A.W = og, opi, orun, ow


def test_user_agent():
    assert A.U.UA == I.UA == "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"


# ---------------------------------------------------------------- reading queue
def test_reading_stage_other_states_source():
    import reading_stage as RS

    def staged(state, date, layer=1, strong=True, pub="9"):
        man = {"issue": f"Padv_h_{pub}_{date[:4]}10_{date.replace('-', '')}", "pub_id": pub, "title": "Paper",
               "town": "Casey", "state": state, "county": "Guthrie", "in_ca": 0, "host": "h.advantage-preservation.com",
               "date": date, "n_pages": 4, "rank": layer,
               "pages": [{"page_seq": 2, "file": "a.pdf", "src_url": "https://h/viewer/GetPdfFile?1"}]}
        hint = "Wheat 60 corn 30 oats 20" if strong else "Produce"
        rec = {"issue": man["issue"], "pages": [{"page_seq": 2}],
               "regions": [{"page_seq": 2, "box": [0, 0, 1, 1], "ocr_hint": hint}]}
        mline, brec, _ = RS.convert("adv", man, rec, "s0", None)
        return ("portal/adv-s0", mline, brec)
    ia = [staged("Kansas", "1862-10-02"), staged("Kansas", "1880-10-07", layer=2)]
    ne = [staged("Nebraska", "1880-10-07", pub="8")]
    iowa = [staged("Iowa", "1870-10-07", pub="7")]
    assert [RS.adv_other(x) for x in ia + ne + iowa] == [True, True, False, False]
    # markets_portal: Nebraska's portal rows first (all layers), then Iowa's
    nr, _ = RS.queue_rows(iowa + [staged("Nebraska", "1890-10-02", layer=3, pub="8")])
    assert [r["lccn"] for r in nr] == ["adv8", "adv7"]
    assert ia[0][2]["portal"]["county"] == "Guthrie" and ia[0][2]["portal"]["state"] == "Kansas"
    rows, titles, left = RS.unt_queue(ia)
    assert [r["date"] for r in rows] == ["1862-10-02", "1880-10-07"]        # pre-1870 kept (scripts/markets/years.py)
    assert left["out_of_period"] == 0
    _, _, left2 = RS.unt_queue(ia, years=(1870, 1922))
    assert left2["out_of_period"] == 1
    # the weekly row of a decade with no strong monthly issue is held (dead decade)
    weak = [staged("Kansas", "1890-10-02", strong=False), staged("Kansas", "1890-10-16", layer=5)]
    r3, _, l3 = RS.unt_queue(weak)
    assert l3["dead_decade_weekly"] == 1 and [r["date"] for r in r3] == ["1890-10-02"]
    # towns: the inventory's place (titles_all.tsv) when it has coordinates, else the state's gazetteer
    hk = (titles["adv9"]["host"], "9")         # keyed by host and pub id (pub ids repeat across hosts)
    RS._ADVT["t"] = {hk: {"pub_id": "9", "town": "Casey", "county": "Guthrie", "lat": "41.5", "lon": "-94.5",
                          "state": "Kansas", "language": "english"}}
    try:
        town_of = RS.place_titles(titles)
        assert town_of["adv9"][0] == "Casey" and town_of["adv9"][1]["lat"] == "41.5"
        tr = RS.title_rows(titles, town_of)
        assert tr[0]["state"] == "Kansas" and tr[0]["county"] == "guthrie" and tr[0]["lat"] == "41.5"
        # a row without a town (placed by host / county mean only) is not used: paper_town decides
        RS._ADVT["t"] = {hk: dict(RS._ADVT["t"][hk], town="", lat="38.0", lon="-97.0")}
        assert RS.place_titles(titles)["adv9"][1].get("lat") != "38.0"
        RS._ADVT["t"] = {}
        _, t2 = RS.queue_rows(iowa)
        g = RS.place_titles(t2)["adv7"]
        assert g[0] == "Casey" and g[1]["state"] == "IA" and g[1]["lat"]           # Iowa's GNIS Casey
    finally:
        RS._ADVT.pop("t", None)


def test_queue_files_split(tmp=None):
    """queue-files writes Nebraska's Advantage issues to markets_portal and the others to markets_portal_adv."""
    import reading_stage as RS
    src = (ROOT / "scripts/portal/reading_stage.py").read_text()
    assert 'ADV_SOURCE = "markets_portal_adv"' in src and "adv_other(x)" in src
    sh = (ROOT / ".github/scripts/portal_queue.sh").read_text()
    for f in ("markets_portal_adv.json", "index_markets_portal_adv.tsv.gz", "portal_adv_titles.json"):
        assert sh.count(f) >= 2, f
    assert RS.ADV_SOURCE == "markets_portal_adv"
    # portal_queue.sh stages tx/ok/fl/sc itself first (their scrape jobs never staged tx/ok before d79aa459ac), not
    # in a dry run, and before queue-files
    i, j = sh.index("reading_stage.py stage \\\n"), sh.index("python3 -I scripts/portal/reading_stage.py queue-files")
    assert i < j and "adv unl tx ok fl sc" in sh[i - 300:i + 300] and '[ "$DRY" = 0 ]' in sh[i - 300:i]


def test_paper_town_any_state():
    """reading_stage.paper_town (Advantage papers without an inventory row): the paper's own state's gazetteer, and
    the host-name fall-back drops that state's code or name (not only Nebraska's "ne")."""
    import reading_stage as RS
    pt = lambda st, host, title: RS.paper_town({"host": host, "source_title": title, "state": st},
                                               RS.gazetteer(RS.STATE_ABBR[st]))
    assert pt("Nebraska", "kimballpublicne.x", "The Western Nebraska Observer")[0] == "Kimball"
    assert pt("Iowa", "maynardiowa.x", "The News")[0] == "Maynard"
    assert pt("Iowa", "manchesteria.x", "The Press")[0] == "Manchester"
    town, g = pt("Iowa", "x.x", "The Le Mars Sentinel")
    assert town == "Le Mars" and g["state"] == "IA" and g["county"] == "Plymouth"


def test_workflow_runs_adv_from_main():
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/scrape_portals.yml").read_text())
    steps = wf["jobs"]["scrape"]["steps"]
    co = [s for s in steps if s.get("uses", "").startswith("actions/checkout")][0]
    ref = co["with"]["ref"]       # every site checks out main (tx / ok / unl too, since 2026-12-13)
    assert ref == "main"
    for f in ("scripts/portal/adv_scrape.py", "scripts/portal/unt_scrape.py", "scripts/portal/weekly.py",
              "scripts/portal/stage_new.sh", "scripts/portal/adv_places.py", "data/portal/adv/sample.tsv.gz",
              "scripts/markets/prelocate.py", "scripts/portal/adv_fetch.py",
              # tx / ok / unl run from main too (copied from claude/nebraska-sources 2026-12-13)
              "scripts/nebraska/unl_gha.sh", "scripts/nebraska/unl_scrape.py", "data/nebraska/unl/sample.tsv.gz",
              "data/portal/tx/sample.tsv.gz", "data/portal/ok/sample.tsv.gz"):
        assert (ROOT / f).exists(), f
    run = [s for s in steps if s.get("id") == "work"][0]["run"]
    assert "adv_fetch.py work" in run and "QUEUE_REPO_URL" in run     # one more capped adv_fetch client


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1; print("ok", k)
    print(f"{n} tests passed")
