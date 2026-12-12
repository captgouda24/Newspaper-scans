"""Tests of portal issues in the market_local reading queue (tasks/sources/markets_portal.json; scripts/portal/
reading_stage.py), on a small fake queue worktree and a fake staged shard. No network, a few seconds.

  python3 scripts/tests/test_portal_reading.py      # or: python3 -m pytest scripts/tests/test_portal_reading.py

1. Order: the portal source's candidates come right after the CA source's Nebraska candidates and before every other
   state's (merge_after, "after" in the source), among the preferred candidates (claim --prefer) as among the others;
   without a portal source the CA candidates and their order are exactly
   as before; a portal source whose target source is missing keeps its own place.
2. Tasks: a portal row becomes a task of only its staged pages, each marked portal (no loc.gov resolve) with its
   source address; a CA row's task is unchanged.
3. The CA paper-decade screen never holds a portal task back (screen_split), though it would hold back a CA-like id.
4. Feeder: a portal issue is never prepared from live OCR / loc.gov (portal_unready gives the reason, so it is
   released); a CA issue is unaffected. A staged 1-bit page is read as grayscale; its zooms (prefetch) and a reader's
   own extra zoom (fetch_page_tiles.py --zoom) are cut from the staged image with no loc.gov request.
5. reading_stage.py: selection (non-distant region on a kept page), ids, regions record (no IIIF address), index rows.
"""
import contextlib, gzip, importlib.util, io, json, os, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ.setdefault("MARKET_HAIKU_SCREEN", "0")

CA_COLS = ["date", "lccn", "edition", "n_pages", "batch", "reel", "dateed", "era", "screen", "month_rank", "layer"]


def write_tsv(p, cols, rows):
    with gzip.open(p, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(c, "")) for c in cols) + "\n")


def ca_row(lccn, d, n=4):
    return {"date": d, "lccn": lccn, "edition": 1, "n_pages": n, "batch": "b_" + lccn, "reel": "1",
            "dateed": d.replace("-", "") + "01", "era": f"{lccn}:{int(d[:4]) // 10 * 10}", "screen": "0",
            "month_rank": "0", "layer": "1"}


def make_wt(tmp, portal=True, after="markets_local"):
    wt = tmp / "wt"
    (wt / "tasks/sources/titles").mkdir(parents=True)
    (wt / "done").mkdir(); (wt / "claims").mkdir()
    ne = [ca_row("snne", f"18{80 + k}-10-01") for k in range(3)]
    ks = [ca_row("snks", f"18{80 + k}-10-01") for k in range(3)]
    for r in ne + ks:
        r["screen"] = "1"            # screen samples: read in index order, whatever the decade state
    src = {"type": "market_local", "index": "tasks/sources/idx.tsv.gz", "screen_index": "tasks/sources/scr.tsv.gz",
           "titles": "tasks/sources/titles/ca.json", "id_prefix": "ML", "pages_per_task": 0, "priority": -1,
           "screen": True, "focus": {"states": ["Nebraska", "Kansas"]}}
    (wt / "tasks/sources/markets_local.json").write_text(json.dumps(src))
    (wt / src["titles"]).write_text(json.dumps({"snne": {"title": "NE paper", "city": "lincoln", "state": "Nebraska"},
                                                "snks": {"title": "KS paper", "city": "abilene", "state": "Kansas"}}))
    write_tsv(wt / src["index"], CA_COLS, ne + ks)
    write_tsv(wt / src["screen_index"], CA_COLS, ne + ks)
    if portal:
        import reading_stage as RS
        ps = {"type": "market_local", "portal": True, "index": "tasks/sources/pidx.tsv.gz",
              "titles": "tasks/sources/titles/portal.json", "id_prefix": "ML", "pages_per_task": 0, "priority": -1,
              "screen": False, "status": "ready", "after": {"source": after, "states": ["Nebraska"]}}
        (wt / "tasks/sources/markets_portal.json").write_text(json.dumps(ps))
        (wt / ps["titles"]).write_text(json.dumps({"adv1": {"title": "Osceola Record", "city": "Osceola",
                                                            "state": "Nebraska", "site": "adv", "host": "h",
                                                            "source_title": "Osceola Record",
                                                            "source_title_id": "1"}}))
        rows = [{"date": f"187{k}-10-0{k + 1}", "lccn": "adv1", "edition": "1", "n_pages": "4", "batch": "portal/adv-s0",
                 "reel": "", "dateed": f"187{k}100{k + 1}01", "era": "adv1:1870", "screen": "0", "month_rank": "",
                 "layer": "1", "pages": "2,4", "page_src": "https://h/viewer/GetPdfFile?1|https://h/viewer/GetPdfFile?2",
                 "site": "adv", "strong": "1"} for k in range(2)]
        write_tsv(wt / ps["index"], RS.INDEX_COLS, rows)
    return wt


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"queue_portal_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m.BULK_REGIONS = wt / "no_bulk"
    m.BULK_SCORE_CACHE = wt / "scores.json"
    m.calibrated = lambda who, t: True
    m.PORTAL_STATE = wt / "no_portal_state.json"     # not this machine's own portal verdict (work/market-feed/)
    return m


def pool_ids(q, wt):
    a = type("A", (), {"type": "market_local", "who": "tester", "prefer": None, "no_rereads": True})()
    return [x[2][2][0] for x in q._claim_pool(a, 1, 100) if x[2]]


def test_order():
    with tempfile.TemporaryDirectory() as t:
        q0 = load_queue(make_wt(Path(t) / "a", portal=False))
        base = pool_ids(q0, q0.WT)
        assert base == [f"ML_snne_18{80 + k}1001e1" for k in range(3)] + [f"ML_snks_18{80 + k}1001e1" for k in range(3)], base
        q = load_queue(make_wt(Path(t) / "b"))
        got = pool_ids(q, q.WT)
        portal = ["ML_adv1_18701001e1", "ML_adv1_18711002e1"]
        assert got == base[:3] + portal + base[3:], got           # right after CA Nebraska, before Kansas
        assert [x for x in got if x not in portal] == base        # the CA order is untouched
        # claim_one's candidate list goes through the same merge
        parts = [(n, s, [(n, s, c) for c in q.source_candidates(s, set(), set(), 20)]) for n, s in q.load_sources()]
        assert [x[2][0] for x in q.merge_after(parts)] == got
        # every Nebraska issue read or claimed: the portal issues lead
        taken = set(base[:3])
        parts = [(n, s, [(n, s, c) for c in q.source_candidates(s, taken, set(), 20)]) for n, s in q.load_sources()]
        assert [x[2][0] for x in q.merge_after(parts)][:2] == portal
        q2 = load_queue(make_wt(Path(t) / "c", after="no_such_source"))
        assert pool_ids(q2, q2.WT) == base + portal               # no target: the portal source keeps its own place


def pref_pool(q, prefer):
    """(preferred ids, other ids) of a claim pool for `claim --prefer <prefer>`, each in claim order (as
    _claim_picks splits them: preferred keys are negative)"""
    a = type("A", (), {"type": "market_local", "who": "tester", "prefer": prefer, "no_rereads": True})()
    pool = [x for x in q._claim_pool(a, 1, 100) if x[2]]
    return [x[2][2][0] for x in pool if x[0][3] < 0], [x[2][2][0] for x in pool if x[0][3] >= 0]


def test_order_preferred():
    """--prefer (every feeder; since main 0fa80d8ab93 its list holds the portal batches): the portal candidates come
    right after CA's Nebraska candidates in the preferred window too, not after every preferred CA candidate (live
    queue 2026-12-12: 2,000 preferred CA candidates first, the portal out of every claim's window of 2,000)"""
    with tempfile.TemporaryDirectory() as t:
        ne = [f"ML_snne_18{80 + k}1001e1" for k in range(3)]
        ks = [f"ML_snks_18{80 + k}1001e1" for k in range(3)]
        portal = ["ML_adv1_18701001e1", "ML_adv1_18711002e1"]
        q0 = load_queue(make_wt(Path(t) / "a", portal=False))
        # Kansas batches staged ("!": first among the preferred), Nebraska's preferred too
        assert pref_pool(q0, "!b_snks,b_snne") == (ks + ne, [])          # no portal source: CA order as before
        assert pref_pool(q0, "!b_snks") == (ks, ne)
        q = load_queue(make_wt(Path(t) / "b"))
        pw, rest = pref_pool(q, "!b_snks,b_snne,!portal/adv-s0")
        assert (pw, rest) == (ne + portal + ks, []), (pw, rest)          # Nebraska, portal, then the other states
        pw, rest = pref_pool(q, "!b_snks,!portal/adv-s0")
        assert (pw, rest) == (portal + ks, ne), (pw, rest)               # no preferred Nebraska left: portal leads
        pw, rest = pref_pool(q, "!b_snks")                               # portal not preferred: in the other window
        assert (pw, rest) == (ks, ne + portal), (pw, rest)
        pw, rest = pref_pool(q, "b_snne")
        assert (pw, rest) == (ne, portal + ks), (pw, rest)
        # with a window of 3 (live: 2,000) the portal candidates are in view of a preferred pick
        a = type("A", (), {"type": "market_local", "who": "tester", "prefer": "!b_snks,!portal/adv-s0",
                           "no_rereads": True})()
        pool = q._claim_pool(a, 1, 100)
        seen = set()
        for _ in range(200):
            seen |= {x[2][2][0] for x in q._claim_picks(pool, 2, window=3, share=0.5, take=1.0)}
        assert set(portal) <= seen, seen
        # a CA list whose preferred Nebraska and Kansas candidates interleave: Nebraska's first, then the portal
        srcs = dict(q.load_sources())
        cs, ps = srcs["markets_local"], srcs["markets_portal"]
        cc = {c[0]: c for c in q.source_candidates(cs, set(), set(), 20)}
        pc = q.source_candidates(ps, set(), set(), 20)
        mix = [ks[0], ne[0], ks[1], ne[1]]
        parts = [("markets_local", cs, [("markets_local", cs, cc[i], True) for i in mix] +
                  [("markets_local", cs, cc[i], False) for i in (ks[2], ne[2])]),
                 ("markets_portal", ps, [("markets_portal", ps, pc[0], True), ("markets_portal", ps, pc[1], False)])]
        assert [x[2][0] for x in q.merge_after(parts)] == [ne[0], ne[1], portal[0], ks[0], ks[1],
                                                           ne[2], portal[1], ks[2]]
        assert [x[2][0] for x in q.merge_after(parts[:1])] == mix + [ks[2], ne[2]]    # no portal: unchanged


def test_tasks():
    with tempfile.TemporaryDirectory() as t:
        q = load_queue(make_wt(Path(t)))
        srcs = dict(q.load_sources())
        ps, cs = srcs["markets_portal"], srcs["markets_local"]
        c = q.source_candidates(ps, set(), set(), 1)[0]
        assert c[0] == "ML_adv1_18701001e1" and c[2] == [2, 4]
        row = q.materialize("markets_portal", ps, c)
        P = json.loads((q.WT / "tasks/params" / f"{c[0]}.json").read_text())
        assert [p["page_seq"] for p in P["pages"]] == [2, 4]
        p2 = P["pages"][0]
        assert p2["portal"] == "adv" and p2["resolve"] is False and p2["source_url"].endswith("?1")
        assert p2["page_id"] == "adv1_18701001_e1_s02" and p2["paper"] == "Osceola Record" and p2["state"] == "Nebraska"
        assert p2["issue_n_pages"] == 4 and p2["batch"] == "portal/adv-s0"
        assert P["portal"]["site"] == "adv" and P["portal"]["title_id"] == "adv1" and P["portal"]["pub_date"] == "1870-10-01"
        assert row["source"] == "markets_portal" and row["type"] == "market_local"
        cc = q.source_candidates(cs, set(), set(), 1)[0]
        q.materialize("markets_local", cs, cc)
        C = json.loads((q.WT / "tasks/params" / f"{cc[0]}.json").read_text())
        assert "portal" not in C and [p["page_seq"] for p in C["pages"]] == [1, 2, 3, 4]
        assert all(set(p) == {"page_id", "lccn", "paper", "place", "state", "pub_date", "edition", "page_seq",
                              "issue_n_pages", "batch", "reel", "resolve"} and p["resolve"] is True for p in C["pages"])
        assert C["pages"][0]["paper"] == "NE paper"          # each source reads its own titles file


def test_screen_never_holds_portal():
    with tempfile.TemporaryDirectory() as t:
        q = load_queue(make_wt(Path(t)))
        tid = "ML_adv1_18701001e1"
        held, later = q.screen_split([tid, "ML_snks_18851001e1"])
        assert tid not in held and tid not in later
        assert "ML_snks_18851001e1" in held                  # a CA issue outside the sample is still held
        # second and third readings (queue.issue_root): a portal re-read is never held, a CA one like its first reading
        held, later = q.screen_split([tid + "_R", tid + "_R_R", "ML_snks_18851001e1_R_R"])
        assert tid + "_R" not in held | later and tid + "_R_R" not in held | later
        assert "ML_snks_18851001e1_R_R" in held
        q0 =load_queue(make_wt(Path(t) / "x", portal=False))
        assert tid in q0.screen_split([tid])[0]              # what would happen without the portal rule


# ---------------------------------------------------------------- feeder and images
LCCN, DATE, BATCH = "adv1", "1877-10-03", "portal/adv-s0"


def ppage(k):
    return {"page_id": f"{LCCN}_18771003_e1_s{k:02d}", "lccn": LCCN, "paper": "Osceola Record", "place": "Osceola",
            "state": "Nebraska", "pub_date": DATE, "edition": 1, "page_seq": k, "issue_n_pages": 4, "batch": BATCH,
            "reel": "", "resolve": False, "portal": "adv", "source_url": "https://h/viewer/GetPdfFile?9"}


def fake_shard(d):
    """A staged portal shard as reading_stage.py packs it: page 4 a 1-bit PNG (2000 x 3000) with a black box."""
    import reading_stage as RS
    from PIL import Image, ImageDraw
    im = Image.new("1", (2000, 3000), 1)
    ImageDraw.Draw(im).rectangle([1000, 1500, 1400, 2000], fill=0)
    pdir = d / "pages"; pdir.mkdir()
    name = f"{LCCN}_18771003_e1_s04.png"
    im.save(pdir / name, "PNG")
    line = {"issue": f"ML_{LCCN}_18771003e1", "lccn": LCCN, "date": DATE, "edition": 1, "n_pages": 4,
            "pages": [{"page_seq": 4, "file": name, "width": 2000, "height": 3000, "bytes": (pdir / name).stat().st_size}]}
    sub = d / "portal"; sub.mkdir()
    man = RS.pack(sub / "adv-s0.tar", [line], pdir)
    (sub / "adv-s0.manifest.jsonl").write_bytes(man)


@contextlib.contextmanager
def staged(d):
    import staged_images as SI
    import haiku_screen, prefetch_zooms
    SI._BATCH.clear(); SI._SHARD.clear(); SI._MEM.clear(); SI._LOCKS.clear()
    old = (SI._dl, SI._cached_tar)
    SI._dl = lambda name: (str(d / name) if (d / name).exists() else (_ for _ in ()).throw(FileNotFoundError(name)))
    SI._cached_tar = lambda shard: None          # read with range requests, as from Hugging Face
    SI._range = lambda shard, start, n: open(d / f"{shard}.tar", "rb").read()[start:start + n]
    calls = []

    def get(url, *a, **k):
        calls.append(url)
        raise RuntimeError("loc.gov request: " + url)
    for F in (haiku_screen._fetcher(), prefetch_zooms._tiles()):
        F.get = get
    run0 = prefetch_zooms._run
    prefetch_zooms._run = lambda args: calls.append(args) or ""
    try:
        yield SI, calls
    finally:
        SI._dl, SI._cached_tar = old
        prefetch_zooms._run = run0


def wait_image(SI, pg):
    t0 = time.time()
    while SI.page_image(pg) is None and time.time() - t0 < 10:
        time.sleep(0.05)
    return SI.page_image(pg)


def test_feeder_and_zooms():
    import feeder, prefetch_zooms
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); fake_shard(d)
        with staged(d) as (SI, calls):
            im = wait_image(SI, ppage(4))
            assert im is not None and im.mode == "L" and im.size == (2000, 3000)   # 1-bit page read as grayscale
            rec = {"issue": f"ML_{LCCN}_18771003e1", "pages": [], "regions": [], "pages_without_ocr": []}
            assert feeder.portal_unready({"pages": [ppage(4)]}, rec) is None
            assert "regions" in feeder.portal_unready({"pages": [ppage(4)]}, None)
            assert "[2]" in feeder.portal_unready({"pages": [ppage(2), ppage(4)]}, rec)   # page 2 not staged
            ca = dict(ppage(4)); ca.pop("portal")
            assert feeder.portal_unready({"pages": [ca]}, None) is None             # CA: unchanged (live OCR etc.)
            W = d / "w"; W.mkdir()
            P = W / "params.json"
            P.write_text(json.dumps({"task_id": f"ML_{LCCN}_18771003e1", "pages": [ppage(4)]}))
            (W / "regions.json").write_text(json.dumps({"regions": [{"page_id": ppage(4)["page_id"], "page_seq": 4,
                                                                      "box": [0.5, 0.5, 0.7, 0.67]}],
                                                        "pages_without_ocr": []}))
            assert feeder.portal_issue(str(P))
            z = prefetch_zooms.prefetch(str(P), str(W))
            assert z and all(x["kind"] == "zoom" for x in z), z
            zi = Image.open(z[0]["path"]).convert("L")
            assert zi.getextrema()[0] < 60 and zi.getextrema()[1] > 200   # the black box and white paper are in it
            # a reader's own extra zoom (prompt step 2): from the staged page, not loc.gov
            ft = prefetch_zooms._tiles()
            argv0 = sys.argv
            sys.argv = ["fetch_page_tiles.py", "--zoom", ppage(4)["page_id"], "0.4", "0.4", "0.8", "0.8", str(P),
                        str(W / "pages")]
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    ft.main()
            finally:
                sys.argv = argv0
            path = out.getvalue().split()[0]
            assert path.endswith(".jpg") and os.path.exists(path), out.getvalue()
            assert calls == [], calls


# ---------------------------------------------------------------- reading_stage
def test_stage_convert():
    import reading_stage as RS
    man = {"issue": "Padv_polk_32482_187710_18771003", "unit": "u", "rank": 1, "host": "polk.example", "pub_id": "32482",
           "title": "Osceola Record", "town": "Osceola", "state": "Nebraska", "date": "1877-10-03", "n_pages": 4,
           "pages": [{"page_seq": 4, "file": "Padv_polk_32482_187710_18771003_s04.pdf", "src_url": "https://x?1",
                      "regions": [[0.4, 0.6, 0.7, 0.8]]}]}
    rec = {"issue": man["issue"], "pages": [{"page_seq": k, "ocr": True, "iiif_base": "https://iiif/x"} for k in (1, 2, 3, 4)],
           "regions": [{"page_id": "x_s04", "page_seq": 4, "box": [0.4, 0.6, 0.7, 0.8],
                        "ocr_hint": "Wheat No. 2 .... 1 58\nCorn 42 Oats 26", "distant_hint": False},
                       {"page_id": "x_s02", "page_seq": 2, "box": [0, 0, 1, 1], "ocr_hint": "Wheat 1", "distant_hint": False}],
           "pages_without_ocr": [3]}
    assert len(RS.select("adv", {rec["issue"]: rec}, {man["issue"]: man})) == 1
    dist = {**rec, "regions": [{**rec["regions"][0], "distant_hint": True}, rec["regions"][1]]}
    assert RS.select("adv", {rec["issue"]: dist}, {man["issue"]: man}) == []     # only a distant region on the kept page
    mline, brec, files = RS.convert("adv", man, rec, "s0", None)
    assert mline["issue"] == "ML_adv32482_18771003e1" and mline["lccn"] == "adv32482"
    assert files == {"adv32482_18771003_e1_s04.png": man["pages"][0]["file"]}
    assert [r["page_id"] for r in brec["regions"]] == ["adv32482_18771003_e1_s04"]   # page 2 (no image) dropped
    assert brec["pages_without_ocr"] == [] and all("iiif_base" not in p for p in brec["pages"])
    assert brec["portal"]["site"] == "adv" and brec["portal"]["source_issue"] == man["issue"]
    rows, titles = RS.queue_rows([("portal/adv-s0", mline, brec)])
    r = rows[0]
    assert r["pages"] == "4" and r["dateed"] == "1877100301" and r["layer"] == "1" and r["strong"] == "1"
    assert titles["adv32482"]["city"] == "Osceola"
    u = {**man, "issue": "ML_sn84022825_18650607e1", "lccn": "sn84022825", "pub_id": None,
         "pages": [{**man["pages"][0], "file": "sn84022825_18650607_e1_s04.jpg"}]}
    ul, ub, _ = RS.convert("unl", {k: v for k, v in u.items() if k not in ("title", "town")}, rec, "sn84022825", None)
    assert ul["issue"] == "ML_unlsn84022825_18771003e1"
    assert ub["portal"]["town"] == "Plattsmouth" and ub["portal"]["source_title"] == "Nebraska herald"   # unl_titles.tsv


def test_paper_town():
    """Towns and coordinates of portal papers: the scrape's town (St. Paul = GNIS Saint Paul); an empty town (some
    Advantage titles) from the title's words (not "Western": The Western Nebraska Observer is Kimball's) or the host."""
    import reading_stage as RS
    gz = RS.gazetteer()
    t = lambda title, host, city="": RS.paper_town({"title": title, "source_title": title, "city": city,
                                                    "host": host + ".advantage-preservation.com"}, gz)
    assert t("Phonograph", "saintpaulne", "St. Paul")[1]["county"] == "Howard"
    assert t("Osceola Record", "polk", "Osceola")[1]["county"] == "Polk"
    for title, host, town, county in [("The Scribner News", "scribner", "Scribner", "Dodge"),
                                      ("The Snyder Banner", "scribner", "Snyder", "Dodge"),
                                      ("The Allen News", "dixoncounty", "Allen", "Dixon"),
                                      ("The Loyalist", "northloup", "North Loup", "Valley"),
                                      ("The North Loup Loyalist", "northloup", "North Loup", "Valley"),
                                      ("The Pierce Times - Call", "liedpiercelibraryne", "Pierce", "Pierce"),
                                      ("The Western Nebraska Observer", "kimballpublicne", "Kimball", "Kimball"),
                                      ("The Wilber Republican", "dvoracekmemorialne", "Wilber", "Saline"),
                                      ("The Howells Journal", "howellspublicne", "Howells", "Colfax")]:
        town_, g = t(title, host)
        assert (town_, g.get("county")) == (town, county), (title, town_, g)
    assert t("The Weekly News", "nowherene") == ("", {})


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
