"""Tests of the three open state sites (scripts/portal/open_scrape.py: ga Georgia Historic Newspapers, ma Digital
Commonwealth, nj DigiFind-It) and of Georgia in the reading queue (scripts/portal/reading_stage.py). No network (curl
is replaced by a fake), a few seconds.

  python3 scripts/tests/test_portal_open.py      # or: python3 -m pytest scripts/tests/test_portal_open.py

1. Access rules: robots.txt disallows (GA /data/, *.txt, *.xml, *.pdf; MA facets, downloads; MA's image server
   entirely), GA's Turnstile-gated OCR pages and unknown hosts are never requested, redirects included; a challenge
   page or 403/429 stops the job (Blocked).
2. Parsers of each site's listings (GA title JSON, MA search JSON, DigiFind-It home / view / year pages).
3. Sample: 1830-1922 (pre-1870 kept), papers on CA and in excluded market cities left out, one issue per paper-month,
   claim layers.
4. OCR helpers: tesseract TSV -> words -> ALTO -> the region finder finds a market column; MA's search-hit screen.
5. nj goes only to the private dataset; ma has no image step.
6. reading_stage.py: ga is a state-portal site (ids ga<lccn>, issues from 1830, CA / market-city rules as tx/ok, same
   queue source); ma and nj are not stageable.
7. The workflow schedules ga/ma/nj from main and stages only ga.
8. ga split fetch / OCR: an image-only raw shard (fetch --images-only) -> `ocr` -> the usual shard layout (regions,
   ocr, page_images of the region pages, done) under the same name; ocr-plan's matrix; the workflows wire it.
"""
import csv, gzip, json, os, subprocess, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
import open_scrape as O  # noqa: E402
import reading_stage as RS  # noqa: E402


# ---------------------------------------------------------------- 1. access rules
def test_robots():
    no = ["https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1890-01-02/ed-1/seq-1/ocr/",
          "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1890-01-02/ed-1/seq-1/ocr.txt",
          "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1890-01-02/ed-1/seq-1/ocr.xml",
          "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1890-01-02/ed-1/seq-1.pdf",
          "https://gahistoricnewspapers.galileo.usg.edu/data/batches/batch_x/",
          "https://gahistoricnewspapers.galileo.usg.edu/turnstile-challenge/?next=/x",
          "https://gahistoricnewspapers.galileo.usg.edu/ocr.json",
          "https://www.digitalcommonwealth.org/search?f[genre_basic_ssim][]=Newspapers",
          "https://www.digitalcommonwealth.org/search.json?q=x&f%5Bgenre_basic_ssim%5D%5B%5D=Newspapers",
          "https://www.digitalcommonwealth.org/search/facet/genre_basic_ssim",
          "https://www.digitalcommonwealth.org/downloads/abc", "https://www.digitalcommonwealth.org/start_download/x",
          "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:mw231844x/full/2000,/0/default.jpg",
          "http://www.digifind-it.com/plainfield/", "https://example.org/x"]
    yes = ["https://gahistoricnewspapers.galileo.usg.edu/newspapers.json",
           "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1.json",
           "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1890-01-02/ed-1.json",
           "https://iiif-ha.galib.uga.edu/iiif/2/newspapers/b%2Fdata%2Fsn1%2F0001.jp2/full/2600,/0/default.jpg",
           O.MA_Q.format(page=7), "https://www.digitalcommonwealth.org/search/commonwealth:sj13g4824/manifest",
           f"https://www.digitalcommonwealth.org/search/commonwealth:sj13g4824/iiif_search?q={O.MA_QUERIES[1]}",
           "https://www.digifind-it.com/plainfield/views/view.php?id=7&yr=1895",
           "https://www.digifind-it.com/plainfield/data2/newspapers/The%20Daily%20Press/1895/1895-01-02.pdf"]
    for u in no:
        assert not O.allowed(u), u
    for u in yes:
        assert O.allowed(u), u


class FakeCurl:
    """Stands in for subprocess.run(["curl", ...]): answers from a {url: (code, body, location)} table, logs URLs."""
    def __init__(self, table):
        self.table, self.urls = table, []

    def __call__(self, cmd, capture_output=True, **kw):
        if cmd[0] != "curl":
            return REAL_RUN(cmd, capture_output=capture_output, **kw)
        url = cmd[-1]
        self.urls.append(url)
        code, body, loc = self.table.get(url, ("404", b"", ""))
        return types.SimpleNamespace(returncode=0, stdout=body + f"\n{code} {loc}".encode(), stderr=b"")


REAL_RUN = subprocess.run


def with_curl(table, fn):
    fake = FakeCurl(table)
    old_run, old_pace = O.subprocess.run, dict(O.PACE)
    O.subprocess.run = fake
    for k in O.PACE:
        O.PACE[k] = 0.0
    try:
        return fn(), fake.urls
    except O.Blocked as e:
        return e, fake.urls
    finally:
        O.subprocess.run = old_run
        O.PACE.update(old_pace)


def test_get_never_requests_forbidden():
    ga = "https://gahistoricnewspapers.galileo.usg.edu"
    # a redirect into the Turnstile page: stopped before requesting it
    r, urls = with_curl({f"{ga}/lccn/sn1.json": ("302", b"", f"{ga}/turnstile-challenge/?next=/lccn/sn1.json")},
                        lambda: O.get(f"{ga}/lccn/sn1.json"))
    assert isinstance(r, O.Blocked) and urls == [f"{ga}/lccn/sn1.json"]
    # a redirect to a robots-disallowed host (MA image server): stopped before requesting it
    u = "https://www.digitalcommonwealth.org/search/commonwealth:x/manifest"
    r, urls = with_curl({u: ("302", b"", "https://iiif.digitalcommonwealth.org/iiif/2/x/full/full/0/default.jpg")},
                        lambda: O.get(u))
    assert isinstance(r, O.Blocked) and urls == [u]
    # a disallowed URL asked for directly: no request at all
    r, urls = with_curl({}, lambda: O.get(f"{ga}/data/batches/"))
    assert isinstance(r, O.Blocked) and urls == []
    # a challenge page served with 200, and a 403 / 429: Blocked
    page = b"<!DOCTYPE html><html><head><title>Just a moment...</title><script src='/cdn-cgi/challenge-platform/x'>"
    for code, body in (("200", page), ("403", b"no"), ("429", b"slow down")):
        r, _ = with_curl({f"{ga}/lccn/sn2.json": (code, body, "")}, lambda: O.get(f"{ga}/lccn/sn2.json"))
        assert isinstance(r, O.Blocked), code
    # an allowed redirect (ark -> www) is followed; a JSON body is returned
    a = "https://ark.digitalcommonwealth.org/ark:/50959/x/manifest"
    w = "https://www.digitalcommonwealth.org/search/commonwealth:x/manifest"
    r, urls = with_curl({a: ("302", b"", w), w: ("200", b'{"ok": 1}', "")}, lambda: O.getj(a))
    assert r == {"ok": 1} and urls == [a, w]
    # one politeness clock per server: ark / apex hosts share www's
    assert O.HOST_CLOCK["ark.digitalcommonwealth.org"] == "www.digitalcommonwealth.org"
    assert O.PACE["www.digitalcommonwealth.org"] >= 5.0          # robots Crawl-Delay: 5


# ---------------------------------------------------------------- 2. parsers
def test_parsers():
    js = {"collections": [{"@id": "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn89053197.json", "label": "A"},
                          {"@id": "https://x/other", "label": "B"}]}
    assert O.ga_titles_list(js) == [("sn89053197", "A")]
    t = {"label": "The Abbeville chronicle.", "metadata": [
        {"label": "title", "value": "The Abbeville chronicle."}, {"label": "city", "value": [{"@value": "Abbeville"}]},
        {"label": "county", "value": [{"@value": "Wilcox"}]}, {"label": "state", "value": [{"@value": "Georgia"}]},
        {"label": "language", "value": [{"@value": None}]}],
        "manifests": [{"@id": "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn89053197/1898-01-06/ed-1.json"},
                      {"@id": "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn89053197/1898-01-06/ed-2.json"}]}
    rows = O.ga_title_rows(t, "sn89053197", False)
    assert [(r["date"], r["edition"], r["town"], r["county"]) for r in rows] == \
        [("1898-01-06", "1", "Abbeville", "Wilcox"), ("1898-01-06", "2", "Abbeville", "Wilcox")]
    geo = json.dumps({"type": "Feature", "properties": {"state": "Massachusetts", "county": "Worcester", "city": "Barre"}})
    ms = {"data": [{"id": "commonwealth:sj13g4824", "type": "DigitalObject", "attributes": {
        "genre_basic_ssim": ["Newspapers"], "date_edtf_ssm": ["1894-08-31"], "identifier_lccn_ssim": ["sn83020072"],
        "admin_set_name_ssi": "Barre Gazette", "subject_hiergeo_geojson_ssm": [geo], "lang_term_ssim": ["English"],
        "filenames_ssim": ["4791", "4792", "4793", "4794", "sn83020072_1894083101"],
        "identifier_iiif_manifest_ss": "https://ark.digitalcommonwealth.org/ark:/50959/sj13g4824/manifest"}},
        {"id": "commonwealth:c1", "type": "Collection", "attributes": {"genre_basic_ssim": ["Newspapers"]}}]}
    r = O.ma_rows(ms)
    assert len(r) == 1 and (r[0]["key"], r[0]["date"], r[0]["lccn"], r[0]["town"], r[0]["county"], r[0]["n_pages"]) == \
        ("sj13g4824", "1894-08-31", "sn83020072", "Barre", "Worcester", 4)
    home = ('<section id=audios><a href="views/view.php?id=1">x</a></section><hr><!-- Newspapers -->'
            '<section class="c" id=newspapers><a href="views/view.php?id=3">a</a><a href="views/view.php?id=9">b</a>'
            '</section><!-- Yearbooks --><section id=yearbooks><a href="views/view.php?id=4">y</a></section>')
    assert O.dfi_view_ids(home) == ["3", "9"]
    view = ('<h3>Newspapers</h3> <h4>The Daily Press</h4><p>31 Items</p><a href="view.php?id=7&yr=1887">1887</a>'
            '<a href="view.php?id=7&amp;yr=1923">1923</a>')
    assert O.dfi_view(view) == ("The Daily Press", [1887, 1923])
    yr = ('<a href="https://www.digifind-it.com/IDIViewer/web/viewer.html?file=/plainfield/data2/newspapers/'
          'The Daily Press/1895/1895-01-02.pdf">x</a><a href="...viewer.html?file=/p/notes.pdf">n</a>')
    assert O.dfi_pdfs(yr) == [("1895-01-02", "/plainfield/data2/newspapers/The Daily Press/1895/1895-01-02.pdf")]
    assert O.issue_id("ga", {"key": "sn1", "lccn": "sn1", "edition": "2", "date": "1898-01-06"}) == "Pga_sn1e2_18980106"
    assert O.issue_id("nj", {"key": "brunswick-south-3", "date": "1898-01-06"}) == "Pnj_brunswick-south-3_18980106"


# ---------------------------------------------------------------- 3. sample
def test_sample(tmp=None):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "data" / "portal" / "ga").mkdir(parents=True)
        rows = []
        mk = lambda paper, date, town="Abbeville", in_ca=0: {
            "key": paper, "date": date, "edition": "1", "paper": paper, "title": "T", "lccn": paper, "town": town,
            "county": "", "state": "Georgia", "language": "English", "n_pages": "", "url": "u", "rights": "",
            "in_ca": in_ca}
        rows = [mk("sna", "1829-12-30"), mk("sna", "1835-04-02"), mk("sna", "1835-04-09"), mk("sna", "1835-10-01"),
                mk("sna", "1922-12-28"), mk("sna", "1923-01-04"), mk("snb", "1880-01-01", in_ca=1),
                mk("snc", "1880-10-07", town="Savannah"), mk("snd", "1880-07-01")]
        with gzip.open(d / "data" / "portal" / "ga" / "inventory.tsv.gz", "wt") as f:
            w = csv.DictWriter(f, O.INV_COLS, delimiter="\t"); w.writeheader(); w.writerows(rows)
        old = O.ROOT
        O.ROOT = d
        (d / "data").mkdir(exist_ok=True)
        for fn in ("market_cities.csv",):
            (d / "data" / fn).write_bytes((old / "data" / fn).read_bytes())
        try:
            out = O.sample("ga")
        finally:
            O.ROOT = old
        got = [(r["paper"], r["date"], r["layer"]) for r in out]
        assert got == [("sna", "1835-10-01", 1), ("snd", "1880-07-01", 1), ("sna", "1922-12-28", 1),
                       ("sna", "1835-04-02", 2)], got
        assert all(r["issue"].startswith("Pga_sn") for r in out)


# ---------------------------------------------------------------- 4. OCR helpers and screens
def test_tsv_and_regions():
    tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "5\t1\t1\t1\t1\t1\t10\t20\t50\t12\t91.2\tWheat\n5\t1\t1\t1\t1\t2\t70\t20\t30\t12\t-1\t \n"
           "4\t1\t1\t1\t1\t0\t10\t20\t100\t12\t-1\t\n5\t1\t1\t1\t1\t3\t110\t20\t30\t12\t88\t1.05\n")
    assert O.tsv_words(tsv) == [["Wheat", 10, 20, 50, 12], ["1.05", 110, 20, 30, 12]]
    import prelocate
    words, y = [], 1000
    words += [["HOME", 300, 900, 120, 30], ["MARKETS.", 430, 900, 160, 30]]
    for name, price in [("Wheat", "1.05"), ("Corn", ".45"), ("Oats", ".30"), ("Butter", ".20"), ("Eggs", ".15"),
                        ("Potatoes", ".60"), ("Hogs", "4.25"), ("Lard", ".10")]:
        words += [[name, 300, y, 110, 26], ["per", 420, y, 50, 26], ["bu", 480, y, 40, 26], [price, 640, y, 70, 26]]
        y += 34
    with tempfile.TemporaryDirectory() as d:
        pg, rs = O.regions_of("Pga_sn1e1_18800101", 3, words, 2600, 3800, Path(d), "sn1", prelocate)
    assert pg["page_seq"] == 3 and rs and rs[0]["page_seq"] == 3 and not rs[0]["distant_hint"]
    assert "Wheat" in rs[0]["ocr_hint"] and O.strong(rs[0])


def test_ma_screen():
    canv = [{"@id": "c1", "width": 1000, "height": 2000}, {"@id": "c2", "width": 1000, "height": 2000}]
    hit = lambda c, y, t: {"on": f"{c}#xywh=100,{y},50,20", "resource": {"chars": t}}
    s = {"resources": [hit("c2", 500, "Wheat per bu 1 05"), hit("c2", 530, "Corn 45 Oats 30"),
                       hit("c2", 560, "Butter 20 Eggs 15"), hit("c1", 100, "a wheat field")]}
    pages, regs = O.ma_screen(s, canv)
    assert [p["page_seq"] for p in pages] == [1, 2] and len(regs) == 1 and regs[0]["page_seq"] == 2
    assert regs[0]["terms"] == ["butter", "corn", "eggs", "oats", "wheat"] and not regs[0]["distant_hint"]
    b = regs[0]["box"]
    assert b[0] <= 0.1 and b[1] <= 0.25 and b[3] >= 0.29
    s2 = {"resources": [hit("c1", 100, "Boston markets: wheat 1 05, corn 45, oats 30")]}
    assert O.ma_screen(s2, canv)[1][0]["distant_hint"]


# ---------------------------------------------------------------- 5. where outputs go
def test_destinations():
    assert O.SITES["nj"]["repo"] == O.PRIVATE_REPO == "captgouda24/newspaper-scans-data"
    assert O.SITES["ga"]["repo"] == O.SITES["ma"]["repo"] == O.REPO == "captgouda24/newspaper-ads-data"
    assert O.SITES["ma"]["images"] is False and O.YEAR_MIN == 1830 and O.YEAR_MAX == 1922
    assert O.UA == "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"


# ---------------------------------------------------------------- 6. reading_stage
def ga_man(issue="Pga_sn89053197e1_18580107", lccn="sn89053197", date="1858-01-07", in_ca=0, town="Abbeville"):
    return {"issue": issue, "rank": 1, "lccn": lccn, "date": date, "edition": 1, "n_pages": 4, "key": lccn,
            "serial": "The Abbeville chronicle.", "town": town, "county": "Wilcox", "state": "Georgia", "in_ca": in_ca,
            "source": "https://gahistoricnewspapers.galileo.usg.edu", "item_url": "https://x/ed-1.json", "note": "",
            "pages": [{"page_seq": 3, "file": f"{issue}_s03.jpg", "width": 2600, "height": 3800, "bytes": 9,
                       "src_url": "https://iiif-ha.galib.uga.edu/iiif/2/x/full/2600,/0/default.jpg",
                       "regions": [[0.1, 0.2, 0.4, 0.5]]}]}


def ga_rec(issue="Pga_sn89053197e1_18580107"):
    return {"issue": issue, "pages": [{"page_seq": k, "ocr": True} for k in range(1, 5)],
            "regions": [{"page_id": f"{issue}_s03", "page_seq": 3, "box": [0.1, 0.2, 0.4, 0.5],
                         "ocr_hint": "Wheat 1 05 Corn 45 Oats 30", "distant_hint": False}],
            "pages_without_ocr": [], "n_pages": 4}


def test_reading_stage_ga():
    assert "ga" in RS.SITES and "ga" in RS.UNT_SITES and RS.UNT_STATE["ga"] == "Georgia"
    assert "ma" not in RS.SITES and "nj" not in RS.SITES and set(RS.NOT_STAGEABLE) == {"ma", "nj"}
    assert RS.UNT_SAMPLE_SITES == ("tx", "ok") and {"tx", "ok", "fl", "sc", "ga"} == set(RS.UNT_SITES)
    mline, brec, files = RS.convert("ga", ga_man(), ga_rec(), "s0", None)
    assert mline["issue"] == "ML_gasn89053197_18580107e1" and files == {
        "gasn89053197_18580107_e1_s03.jpg": "Pga_sn89053197e1_18580107_s03.jpg"}
    assert brec["portal"]["host"] == "gahistoricnewspapers.galileo.usg.edu" and brec["portal"]["state"] == "Georgia"
    old = dict(RS._CA)
    RS._CA["s"] = frozenset({"sn99999999"})
    try:
        st = []
        for k, (date, lccn, in_ca, town) in enumerate([("1858-01-07", "sn1", 0, "Abbeville"),   # pre-1870: kept for ga
                                                       ("1829-05-01", "sn2", 0, "Abbeville"),   # (the scrape samples from 1830)
                                                       ("1880-05-01", "sn99999999", 0, "Macon"),  # CA paper
                                                       ("1880-05-01", "sn3", 1, "Macon"),         # in_ca flag
                                                       ("1880-05-01", "sn4", 0, "Savannah")]):    # market city
            iss = f"Pga_{lccn}e1_{date.replace('-', '')}"
            mline, brec, _ = RS.convert("ga", ga_man(iss, lccn, date, in_ca, town), ga_rec(iss), "s0", None)
            st.append(("portal/ga-s0", mline, brec))
        # the study's years (scripts/markets/years.py) apply to every state-portal site: a 1923 issue stays out
        iss = "Pga_sn6e1_19230107"
        mline, brec, _ = RS.convert("ga", ga_man(iss, "sn6", "1923-01-07"), ga_rec(iss), "s0", None)
        st.append(("portal/ga-s0", mline, brec))
        rows, titles, left = RS.unt_queue(st)
        pre1830 = RS.UNT_YEAR_MIN <= 1829         # main's lower bound (1690 since 2026-12-13) keeps the 1829 issue
        assert sorted(r["lccn"] for r in rows) == (["gasn1", "gasn2"] if pre1830 else ["gasn1"]), rows
        assert left == {"on_ca": 2, "market_city": 1, "out_of_period": 1 if pre1830 else 2, "dead_decade_weekly": 0}, left
        town_of = RS.place_titles(titles)
        assert titles["gasn1"]["state"] == "Georgia" and town_of["gasn1"][1].get("state") == "GA"
    finally:
        RS._CA.clear(); RS._CA.update(old)


# ---------------------------------------------------------------- 7. workflow
def test_workflow():
    import yaml
    wf = yaml.safe_load(open(ROOT / ".github" / "workflows" / "scrape_portals.yml"))
    job = wf["jobs"]["scrape"]
    assert {"ga", "ma", "nj"} <= set(job["strategy"]["matrix"]["site"])
    ref = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout"))["with"]["ref"]
    assert ref == "main"          # every site checks out main (since 2026-12-13; notes/branches_2026-12-13.md)
    txt = (ROOT / ".github" / "workflows" / "scrape_portals.yml").read_text()
    assert "open_scrape.py fetch --site $SITE" in txt
    # staging: ma / nj are caught before the branch that runs reading_stage.py stage; ga goes through it
    i_skip, i_stage = txt.index('[ "$SITE" = ma ] || [ "$SITE" = nj ]'), txt.index('[ "$SITE" = ga ]; then')
    assert i_skip < i_stage < txt.index("reading_stage.py stage --sites")


# ---------------------------------------------------------------- 8. ga: image-only fetch, parallel OCR
def test_ga_raw_then_ocr():
    from PIL import Image
    words = [["HOME", 300, 900, 120, 30], ["MARKETS.", 430, 900, 160, 30]]
    y = 1000
    for name, price in [("Wheat", "1.05"), ("Corn", ".45"), ("Oats", ".30"), ("Butter", ".20"), ("Eggs", ".15"),
                        ("Potatoes", ".60"), ("Hogs", "4.25"), ("Lard", ".10")]:
        words += [[name, 300, y, 110, 26], ["per", 420, y, 50, 26], ["bu", 480, y, 40, 26], [price, 640, y, 70, 26]]
        y += 34
    old_root, old_tw = O.ROOT, O.tesseract_words
    with tempfile.TemporaryDirectory() as d:
        try:
            O.ROOT = Path(d)
            O.tesseract_words = lambda p: words if p.name.endswith("_s02.jpg") else [["Local", 10, 10, 50, 12]]
            w = Path(d) / "fetch"
            (w / "images").mkdir(parents=True)
            row = {"issue": "Pga_sn1e1_18800101", "key": "sn1", "date": "1880-01-01", "edition": "1", "paper": "sn1",
                   "title": "The Test.", "lccn": "sn1", "town": "Athens", "county": "Clarke", "state": "Georgia",
                   "language": "eng", "url": "https://gahistoricnewspapers.galileo.usg.edu/lccn/sn1/1880-01-01/ed-1.json",
                   "in_ca": "0", "layer": "1"}
            pages = []
            for s_ in (1, 2):
                fn = f"{row['issue']}_s{s_:02d}.jpg"
                Image.new("L", (260, 380), 255).save(w / "images" / fn)
                pages.append([s_, 2600, 3800, fn, f"https://iiif-ha.galib.uga.edu/x/full/2600,/0/default.jpg"])
            pages.append([3, None, None, None, "https://iiif-ha.galib.uga.edu/y/full/2600,/0/default.jpg"])
            with open(w / "raw.jsonl", "w") as f:
                f.write(json.dumps({"issue": row["issue"], "row": row, "meta": {"n_pages": 3}, "pages": pages}) + "\n")
            assert O.ship_raw("ga", w, 7, upload=False) == 8
            sh = next((w / "shards").iterdir()).name
            raw = w / "shards" / sh / O.RAW
            assert (raw / f"{sh}.tar").exists() and (raw / f"{sh}.jsonl").exists()
            assert not list((w / "images").glob("*.jpg"))
            O.ocr("ga", [sh], 0, local=str(w / "shards" / sh), upload=False)
            out = Path(d) / "work" / "portal" / "ga" / "ocr" / "shards" / sh
            rec = json.loads(gzip.open(out / "regions" / f"{sh}.jsonl.gz", "rt").read())
            man = json.loads((out / "page_images" / f"{sh}.manifest.jsonl").read_text())
            assert rec["issue"] == row["issue"] and [x["page_seq"] for x in rec["regions"]] == [2]
            assert [p["page_seq"] for p in man["pages"]] == [2] and man["town"] == "Athens"
            assert any(p.get("note") == "image not served" for p in rec["pages"])
            assert (out / "done" / f"{sh}.txt").read_text().split() == [row["issue"]]
            assert len(gzip.open(out / "ocr" / f"{sh}.jsonl.gz", "rt").read().splitlines()) == 2
            import tarfile
            assert tarfile.open(out / "page_images" / f"{sh}.tar").getnames() == ["manifest.jsonl", f"{row['issue']}_s02.jpg"]
        finally:
            O.ROOT, O.tesseract_words = old_root, old_tw


def test_ga_canvas_without_image():
    old = O.getj
    try:
        O.getj = lambda u, **k: {"sequences": [{"canvases": [{"label": "no image"}]}]}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "images").mkdir()
            assert O.fetch_ga({"url": "u", "issue": "Pga_x_18800101"}, Path(d), None) == \
                ({"n_pages": 1}, [(1, None, None, None, "", None)])
    finally:
        O.getj = old


def test_ocr_plan(capsys=None):
    import io, contextlib
    old = O.ocr_pending
    try:
        O.ocr_pending = lambda site: [f"s{k}" for k in range(5)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            O.ocr_plan("ga", 20, 2)
        m = json.loads(buf.getvalue())["include"]
        assert len(m) == 3 and sorted(" ".join(j["shards"] for j in m).split()) == [f"s{k}" for k in range(5)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            O.ocr_plan("ga", 2, 1)
        assert [j["shards"] for j in json.loads(buf.getvalue())["include"]] == ["s0", "s1"]
        O.ocr_pending = lambda site: []
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            O.ocr_plan("ga", 20, 2)
        assert json.loads(buf.getvalue()) == {"include": []}
    finally:
        O.ocr_pending = old


def test_ga_workflows():
    import yaml
    txt = (ROOT / ".github" / "workflows" / "scrape_portals.yml").read_text()
    assert '[ "$SITE" = ga ] && X="--images-only"' in txt
    wf = yaml.safe_load(open(ROOT / ".github" / "workflows" / "ga_ocr.yml"))
    assert set(wf["jobs"]) == {"plan", "ocr", "keepalive"}
    run = " ".join(s.get("run", "") for s in wf["jobs"]["ocr"]["steps"])
    assert "open_scrape.py ocr --site ga" in run and "galileo" not in run


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
