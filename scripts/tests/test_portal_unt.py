"""Tests of Texas / Oklahoma portal issues (UNT's Portal to Texas History and Gateway to Oklahoma History, sites tx and
ok) in the market_local reading queue: their own source markets_portal_unt (scripts/portal/reading_stage.py). On fake
shards and a fake queue worktree; no network, a few seconds.

  python3 scripts/tests/test_portal_unt.py      # or: python3 -m pytest scripts/tests/test_portal_unt.py

1. Ids: tx<lccn> / ok<lccn>, a paper without an LCCN by a hash of unt_scrape.py's paper key; issue and page ids as
   for adv / unl.
2. Selection: a paper on Chronicling America (its LCCN in ca_titles.csv, or the scrape's in_ca flag) or in an excluded
   market city (data/market_cities.csv: Galveston, Fort Worth) is never queued;
   weekly-fill rows (layers 4-5) only in a paper-decade whose monthly issues show a strong region (dead decades:
   monthly only).
3. Towns: the scrape's town in its own state's gazetteer (county first), a lost town at its county's mean; never a
   Nebraska place for a Texas paper (portal_titles_fix.py too).
4. queue-files: the Nebraska portal source's files are exactly as without UNT shards; the UNT source is written with
   "after" the five focus states; reading_titles.csv holds both, with language from unt_titles.tsv.
5. Claim order (queue.py merge_after with two sources after the same target): CA Nebraska, the Nebraska portal, the
   other focus states, the UNT portal, then every other state; preferred (claim --prefer) and not.
6. Tasks of UNT issues: only the staged pages (JPEG), marked portal, never held by the CA screen.
7. Staging: a UNT shard's JPEGs are copied as they are.
"""
import csv, gzip, importlib.util, io, json, os, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ.setdefault("MARKET_HAIKU_SCREEN", "0")

import reading_stage as RS  # noqa: E402
from test_portal_reading import CA_COLS, ca_row, load_queue, write_tsv  # noqa: E402


def tx_man(issue="Ptx_metapth1_18821011", lccn="sn86090216", date="1882-10-11", rank=1, in_ca=0, serial="The Messenger",
           town="Bonham", county="Fannin County", state="Texas", site="tx", pages=(8,)):
    host = "https://texashistory.unt.edu" if site == "tx" else "https://gateway.okhistory.org"
    return {"issue": issue, "rank": rank, "lccn": lccn, "date": date, "edition": 1, "n_pages": 8, "ark": "metapth1",
            "serial": serial, "town": town, "county": county, "state": state, "in_ca": in_ca, "source": host,
            "note": "", "pages": [{"page_seq": k, "file": f"{issue}_s{k:02d}.jpg", "width": 1500, "height": 2252,
                                   "bytes": 9, "src_url": f"{host}/iiif/ark:/67531/metapth1/m1/{k}/full/max/0/default.jpg",
                                   "regions": [[0.4, 0.8, 0.6, 0.9]]} for k in pages]}


def tx_rec(issue="Ptx_metapth1_18821011", hint="Wheat 1 05 Corn 45 Oats 30", distant=False, pages=(8,)):
    return {"issue": issue, "pages": [{"page_seq": k, "ocr": True, "iiif_base": f"https://x/iiif/m1/{k}"}
                                      for k in range(1, 9)],
            "regions": [{"page_id": f"{issue}_s{k:02d}", "page_seq": k, "box": [0.4, 0.8, 0.6, 0.9], "ocr_hint": hint,
                         "distant_hint": distant} for k in pages],
            "pages_without_ocr": [], "n_pages": 8}


def staged_of(man, rec, site="tx", shard="s0"):
    mline, brec, _ = RS.convert(site, man, rec, shard, None)
    return (f"portal/{site}-{shard}", mline, brec)


# ---------------------------------------------------------------- 1. ids
def test_ids():
    assert RS.unt_title_id("tx", "sn86090216") == "txsn86090216"
    assert RS.unt_title_id("ok", " SN 93-065965 ") == "oksn93065965"
    h = RS.unt_title_id("tx", "", "The Texas Enquirer", "Rusk")
    assert h.startswith("txx") and len(h) == 13 and "_" not in h
    assert h == RS.unt_title_id("tx", "", "The Texas Enquirer", "Rusk") != RS.unt_title_id("tx", "", "The Texas Enquirer", "Tyler")
    assert RS.title_id("ok", tx_man(lccn="sn1", site="ok")) == "oksn1"
    assert RS.title_id("adv", {"pub_id": "5"}) == "adv5" and RS.title_id("unl", {"lccn": "sn9"}) == "unlsn9"
    mline, brec, files = RS.convert("tx", tx_man(), tx_rec(), "s0", None)
    assert mline["issue"] == "ML_txsn86090216_18821011e1" and mline["lccn"] == "txsn86090216"
    assert files == {"txsn86090216_18821011_e1_s08.jpg": "Ptx_metapth1_18821011_s08.jpg"}
    assert [r["page_id"] for r in brec["regions"]] == ["txsn86090216_18821011_e1_s08"]
    assert all("iiif_base" not in p for p in brec["pages"]) and brec["pages"][0]["src_iiif"].startswith("https://x/")
    p = brec["portal"]
    assert (p["site"], p["state"], p["town"], p["county"], p["lccn"], p["host"]) == \
        ("tx", "Texas", "Bonham", "Fannin County", "sn86090216", "texashistory.unt.edu")
    assert p["source_title"] == "The Messenger" and p["source_title_id"] == "sn86090216" and p["in_ca"] == 0
    # a paper with no state in the scrape: the portal's state
    assert RS.convert("ok", tx_man(state="", site="ok"), tx_rec(), "s0", None)[1]["portal"]["state"] == "Oklahoma"


# ---------------------------------------------------------------- 2. selection
def test_ca_papers_never_queued():
    old = dict(RS._CA)
    try:
        RS._CA["s"] = frozenset({"sn83025702"})
        m1, m2, m3 = (tx_man(issue=f"Ptx_a{k}_18821011", lccn=l, in_ca=f)
                      for k, (l, f) in enumerate([("sn86090216", 0), ("sn83025702", 0), ("sn99999999", 1)]))
        recs = {m["issue"]: tx_rec(m["issue"]) for m in (m1, m2, m3)}
        mans = {m["issue"]: m for m in (m1, m2, m3)}
        assert [m["issue"] for m, _ in RS.select("tx", recs, mans)] == [m1["issue"]]
        assert len(RS.select("tx", recs, mans, skip_ca=False)) == 3
        # Advantage / UNL never by this rule (an UNL LCCN that CA also lists stays as it was)
        assert not RS.on_ca("unl", "sn83025702") and RS.on_ca("tx", "SN83025702 ")
        # queue-files' own check (the staging copy has no ca_titles.csv: the in_ca flag only)
        staged = [staged_of(m, recs[m["issue"]]) for m in (m1, m2, m3)]
        rows, titles, left = RS.unt_queue(staged)
        assert [r["lccn"] for r in rows] == ["txsn86090216"] and left["on_ca"] == 2
    finally:
        RS._CA.clear(); RS._CA.update(old)


def test_out_of_period_left_out():
    ms = [tx_man(issue=f"Ptx_y{k}_{d}", lccn=f"sn8609{k:04d}", in_ca=0, date=f"{d[:4]}-{d[4:6]}-{d[6:]}")
          for k, d in enumerate(["18651011", "18700107", "19221228", "19230104"])]
    staged = [staged_of(m, tx_rec(m["issue"])) for m in ms]
    rows, titles, left = RS.unt_queue(staged)
    # the study's years have no lower bound since 2026-12-13 (scripts/markets/years.py): 1865 is in, 1923 is out
    assert sorted(r["dateed"][:4] for r in rows) == ["1865", "1870", "1922"] and left["out_of_period"] == 1


def test_dead_decade_weekly_held():
    old = dict(RS._CA)
    RS._CA["s"] = frozenset()
    try:
        weak = "Country Produce bought"
        mk = lambda lccn, date, rank, hint: staged_of(tx_man(issue=f"Ptx_{lccn}{date}", lccn=lccn, date=date, rank=rank),
                                                      tx_rec(f"Ptx_{lccn}{date}", hint))
        st = [mk("sna", "1885-10-01", 1, "Wheat 1 05 Corn 45 Oats 30"),   # a strong monthly issue: 1880s open
              mk("sna", "1885-10-15", 4, weak), mk("sna", "1886-03-11", 5, weak),
              mk("sna", "1891-10-01", 1, weak),                             # 1890s: no strong monthly issue
              mk("sna", "1891-10-15", 4, "Wheat 1 05 Corn 45 Oats 30"),    # weekly, strong itself: still held
              mk("snb", "1885-10-15", 4, "Wheat 1 05 Corn 45 Oats 30")]    # another paper's decade: not open
        rows, titles, left = RS.unt_queue(st)
        got = [(r["lccn"], r["date"], r["layer"]) for r in rows]
        assert got == [("txsna", "1885-10-01", "1"), ("txsna", "1891-10-01", "1"), ("txsna", "1885-10-15", "4"),
                       ("txsna", "1886-03-11", "5")], got
        assert left == {"on_ca": 0, "market_city": 0, "out_of_period": 0, "dead_decade_weekly": 2}
        assert set(titles) == {"txsna"} and len(titles["txsna"]["dates"]) == 4
    finally:
        RS._CA.clear(); RS._CA.update(old)


def test_market_cities_left_out():
    """data/market_cities.csv exclude=1 (Galveston, Fort Worth): as for CA papers; Dallas (exclude 0) stays."""
    old = dict(RS._CA)
    RS._CA["s"] = frozenset()
    try:
        assert RS.market_city("Texas", "Galveston") and RS.market_city("Texas", "Fort Worth (Tarrant)")
        assert not RS.market_city("Texas", "Dallas") and not RS.market_city("Oklahoma", "Galveston")
        st = [staged_of(tx_man(issue=f"Ptx_{t}", lccn=f"sn{k}", town=t), tx_rec(f"Ptx_{t}"))
              for k, t in enumerate(["Galveston", "Dallas", "Fort Worth"])]
        rows, titles, left = RS.unt_queue(st)
        assert [r["lccn"] for r in rows] == ["txsn1"] and left["market_city"] == 2
    finally:
        RS._CA.clear(); RS._CA.update(old)


# ---------------------------------------------------------------- 3. towns
def test_unt_place():
    t, g = RS.unt_place("Bonham", "Fannin County", "Texas")
    assert t == "Bonham" and g["state"] == "TX" and g["county"] == "Fannin" and g["lat"]
    t, g = RS.unt_place("Guthrie", "Logan County", "Oklahoma")
    assert g["state"] == "OK" and g["county"] == "Logan"
    t, g = RS.unt_place("Guthrie", "King County", "Texas")
    assert g["state"] == "TX" and g["county"] == "King"
    assert RS.unt_place("Vinita (Indian Territory)", "Craig County", "Oklahoma")[1]["county"] == "Craig"
    t, g = RS.unt_place("La Kemp", "Beaver County", "Oklahoma")           # gone: its county's mean
    assert t == "La Kemp" and g["approx"] == "county" and g["county"] == "Beaver" and 36 < float(g["lat"]) < 37.1
    assert RS.unt_place("", "", "Texas") == ("", {}) and RS.unt_place("Bonham", "", "Tamaulipas") == ("Bonham", {})
    assert RS.gazetteer()[RS.gkey("Osceola")][0]["state"] == "NE"            # default: Nebraska, as before


def test_titles_fix_uses_the_papers_state():
    spec = importlib.util.spec_from_file_location("ptf", ROOT / ".github/scripts/portal_titles_fix.py")
    F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        rows = [{c: "" for c in RS.TITLE_COLS} | {"lccn": "txsn1", "title": "T", "state": "Texas", "city": "lincoln",
                                                  "site": "tx"},
                {c: "" for c in RS.TITLE_COLS} | {"lccn": "unlsn2", "title": "U", "state": "Nebraska",
                                                  "city": "Lincoln (UNL campus)", "site": "unl"}]
        with open(d / "t.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, RS.TITLE_COLS); w.writeheader(); w.writerows(rows)
        (d / "a.json").write_text(json.dumps({"unlsn2": {"city": "Lincoln (UNL campus)"}}))
        (d / "b.json").write_text(json.dumps({"txsn1": {"city": "lincoln"}}))
        out = io.StringIO()
        sys_out, sys.stdout = sys.stdout, out
        try:
            F.main(str(d / "t.csv"), f"{d / 'a.json'},{d / 'b.json'},{d / 'missing.json'}")
        finally:
            sys.stdout = sys_out
        got = {r["lccn"]: r for r in csv.DictReader(open(d / "t.csv"))}
        assert got["unlsn2"]["county"] == "lancaster" and got["unlsn2"]["lat"]
        assert got["txsn1"]["county"] in ("lee", "") and (not got["txsn1"]["lat"] or 29 < float(got["txsn1"]["lat"]) < 31)
        assert json.loads((d / "a.json").read_text())["unlsn2"]["city"] == "Lincoln"


# ---------------------------------------------------------------- 4. queue-files
def fake_hf(d, staged_by_name):
    """market_local/{bulk_regions,page_images}/portal/<name> files as `stage` uploads them."""
    for name, items in staged_by_name.items():
        rp = d / RS.STAGE_REGIONS / f"{name}.jsonl.gz"
        mp = d / RS.STAGE_IMAGES / f"{name}.manifest.jsonl"
        rp.parent.mkdir(parents=True, exist_ok=True); mp.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(rp, "wt") as fh:
            for _, _, b in items:
                fh.write(json.dumps(b) + "\n")
        mp.write_text("".join(json.dumps(m) + "\n" for _, m, _ in items))


def run_queue_files(hf, out, titles_csv):
    old = (RS.list_dir, RS.dl)
    RS.list_dir = lambda p: sorted(str(f.relative_to(hf)) for f in (hf / p).glob("*")) if (hf / p).exists() else []
    RS.dl = lambda p, local: str(hf / p)
    buf = io.StringIO()
    sys_out, sys.stdout = sys.stdout, buf
    try:
        RS.cmd_queue_files(type("A", (), {"out": str(out), "titles_csv": str(titles_csv), "regions_dir": ""})())
    finally:
        RS.list_dir, RS.dl = old
        sys.stdout = sys_out
    return json.loads(buf.getvalue().strip().splitlines()[-1])


def test_queue_files():
    adv_man = {"issue": "Padv_polk_32482_187710_18771003", "rank": 1, "host": "polk.example", "pub_id": "32482",
               "title": "Osceola Record", "town": "Osceola", "state": "Nebraska", "date": "1877-10-03", "n_pages": 4,
               "pages": [{"page_seq": 4, "file": "x_s04.pdf", "src_url": "https://x?1", "regions": []}]}
    adv_rec = {"issue": adv_man["issue"], "pages": [], "pages_without_ocr": [],
               "regions": [{"page_id": "x_s04", "page_seq": 4, "box": [0, 0, 1, 1], "ocr_hint": "Wheat 58 Corn 42",
                            "distant_hint": False}]}
    adv = [staged_of(adv_man, adv_rec, "adv", "a0")]
    tx = [staged_of(tx_man(), tx_rec()),
          staged_of(tx_man(issue="Ptx_m2_18900101", lccn="sn83025702", date="1890-01-01"), tx_rec("Ptx_m2_18900101"))]
    ok = [staged_of(tx_man(issue="Pok_m3_19050401", lccn="", serial="Baptist Signal", town="Ardmore",
                           county="Carter County", state="Oklahoma", date="1905-04-01", site="ok"),
                    tx_rec("Pok_m3_19050401"), "ok", "o0")]
    old_ca, old_unt, old_path = dict(RS._CA), dict(RS._UNT), RS.UNT_TITLES
    try:
        RS._CA["s"] = frozenset({"sn83025702"})
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            RS.UNT_TITLES = d / "unt_titles.tsv"; RS._UNT.clear()
            okid = RS.unt_title_id("ok", "", "Baptist Signal", "Ardmore")
            RS.UNT_TITLES.write_text("title_id\tsite\tlccn\ttitle\ttown\tcounty\tstate\tlanguage\tissues\tin_ca\n"
                                     "txsn86090216\ttx\tsn86090216\tThe Christian Messenger\tBonham\tFannin County\t"
                                     f"Texas\tger\t3\t0\n{okid}\tok\t\tBaptist Signal\tArdmore\tCarter County\t"
                                     "Oklahoma\teng\t11\t0\n")
            fake_hf(d / "hf1", {"adv-a0": adv})
            fake_hf(d / "hf2", {"adv-a0": adv, "tx-s0": tx, "ok-o0": ok})
            s1 = run_queue_files(d / "hf1", d / "o1", d / "t1.csv")
            s2 = run_queue_files(d / "hf2", d / "o2", d / "t2.csv")
            assert "unt" not in s1 and not (d / "o1" / "markets_portal_unt.json").exists()
            for f in ("markets_portal.json", "titles/portal_titles.json"):      # Nebraska source: unchanged
                assert (d / "o1" / f).read_bytes() == (d / "o2" / f).read_bytes(), f
            ix = lambda p: gzip.decompress(p.read_bytes())
            assert ix(d / "o1/index_markets_portal.tsv.gz") == ix(d / "o2/index_markets_portal.tsv.gz")
            src = json.loads((d / "o2/markets_portal_unt.json").read_text())
            assert src["portal"] is True and src["screen"] is False and src["id_prefix"] == "ML"
            assert src["after"] == {"source": "markets_local", "states": ["Nebraska", "Kansas", "Iowa", "Ohio",
                                                                          "Michigan"]}
            assert src["index"] == "tasks/sources/index_markets_portal_unt.tsv.gz"
            assert src["titles"] == "tasks/sources/titles/portal_unt_titles.json"
            assert src["n_issues"] == 2 and src["sites"] == {"tx": 1, "ok": 1} and src["left_out"]["on_ca"] == 1
            assert s2["unt"]["tasks"] == 2
            with gzip.open(d / "o2/index_markets_portal_unt.tsv.gz", "rt") as fh:
                rows = list(csv.DictReader(fh, delimiter="\t"))
            assert [r["lccn"] for r in rows] == ["txsn86090216", okid] and rows[0]["batch"] == "portal/tx-s0"
            assert rows[0]["pages"] == "8" and rows[0]["page_src"].startswith("https://texashistory.unt.edu/iiif/")
            tj = json.loads((d / "o2/titles/portal_unt_titles.json").read_text())
            assert tj["txsn86090216"]["city"] == "Bonham" and tj["txsn86090216"]["state"] == "Texas"
            t2 = {r["lccn"]: r for r in csv.DictReader(open(d / "t2.csv"))}
            t1 = {r["lccn"]: r for r in csv.DictReader(open(d / "t1.csv"))}
            assert t1["adv32482"] == t2["adv32482"] and set(t2) == {"adv32482", "txsn86090216", okid}
            tr = t2["txsn86090216"]
            assert (tr["city"], tr["county"], tr["state"], tr["language"], tr["site"]) == \
                ("bonham", "fannin", "Texas", "German", "tx") and tr["lat"] and tr["lon"]
            assert tr["title"] == "The Christian Messenger" and tr["source_title"] == "The Messenger"
            assert t2[okid]["city"] == "ardmore" and t2[okid]["county"] == "carter" and t2[okid]["language"] == "English"
    finally:
        RS._CA.clear(); RS._CA.update(old_ca); RS._UNT.clear(); RS._UNT.update(old_unt); RS.UNT_TITLES = old_path


# ---------------------------------------------------------------- 5-6. queue order and tasks
def make_wt3(tmp, unt=True):
    """CA source (Nebraska, Kansas focus; Texas other), the Nebraska portal source, and (unt) the UNT source."""
    wt = tmp / "wt"
    (wt / "tasks/sources/titles").mkdir(parents=True)
    (wt / "done").mkdir(); (wt / "claims").mkdir()
    rows = [ca_row(l, f"18{80 + k}-10-01") for l in ("snne", "snks", "sntx") for k in range(2)]
    for r in rows:
        r["screen"] = "1"
    src = {"type": "market_local", "index": "tasks/sources/idx.tsv.gz", "screen_index": "tasks/sources/scr.tsv.gz",
           "titles": "tasks/sources/titles/ca.json", "id_prefix": "ML", "pages_per_task": 0, "priority": -1,
           "screen": True, "focus": {"states": ["Nebraska", "Kansas"]}}
    (wt / "tasks/sources/markets_local.json").write_text(json.dumps(src))
    (wt / src["titles"]).write_text(json.dumps({"snne": {"title": "NE", "city": "lincoln", "state": "Nebraska"},
                                                "snks": {"title": "KS", "city": "abilene", "state": "Kansas"},
                                                "sntx": {"title": "TX", "city": "dallas", "state": "Texas"}}))
    write_tsv(wt / src["index"], CA_COLS, rows)
    write_tsv(wt / src["screen_index"], CA_COLS, rows)

    def portal(name, idx, tj, after, tid, site, state, batch):
        ps = {"type": "market_local", "portal": True, "index": f"tasks/sources/{idx}", "titles": f"tasks/sources/titles/{tj}",
              "id_prefix": "ML", "pages_per_task": 0, "priority": -1, "screen": False, "status": "ready",
              "after": {"source": "markets_local", "states": after}}
        (wt / f"tasks/sources/{name}.json").write_text(json.dumps(ps))
        (wt / ps["titles"]).write_text(json.dumps({tid: {"title": "P " + tid, "city": "Bonham", "state": state,
                                                         "site": site, "host": "h", "source_title": "P",
                                                         "source_title_id": "1"}}))
        write_tsv(wt / ps["index"], RS.INDEX_COLS,
                  [{"date": f"187{k}-10-0{k + 1}", "lccn": tid, "edition": "1", "n_pages": "8", "batch": batch,
                    "reel": "", "dateed": f"187{k}100{k + 1}01", "era": f"{tid}:1870", "screen": "0", "month_rank": "",
                    "layer": "1", "pages": "3,8", "page_src": "https://h/a.jpg|https://h/b.jpg", "site": site,
                    "strong": "1"} for k in range(2)])
    portal("markets_portal", "pidx.tsv.gz", "portal.json", ["Nebraska"], "adv1", "adv", "Nebraska", "portal/adv-s0")
    if unt:
        portal(RS.UNT_SOURCE, "uidx.tsv.gz", "unt.json", ["Nebraska", "Kansas"], "txsn1", "tx", "Texas",
               "portal/tx-s0")
    return wt


def ids_of(prefix, lccn):
    return [f"ML_{lccn}_18{prefix}{k}1001e1" for k in range(2)] if prefix == "8" else \
        [f"ML_{lccn}_187{k}100{k + 1}e1" for k in range(2)]


def test_order_after_focus_states():
    from test_portal_reading import pool_ids, pref_pool
    with tempfile.TemporaryDirectory() as t:
        ne, ks, tx = ids_of("8", "snne"), ids_of("8", "snks"), ids_of("8", "sntx")
        adv, unt = ids_of("7", "adv1"), ids_of("7", "txsn1")
        q0 = load_queue(make_wt3(Path(t) / "a", unt=False))
        assert pool_ids(q0, q0.WT) == ne + adv + ks + tx                 # as before (Nebraska portal after NE)
        q = load_queue(make_wt3(Path(t) / "b"))
        got = pool_ids(q, q.WT)
        assert got == ne + adv + ks + unt + tx, got                      # UNT after the focus states, before Texas CA
        parts = [(n, s, [(n, s, c) for c in q.source_candidates(s, set(), set(), 20)]) for n, s in q.load_sources()]
        assert [x[2][0] for x in q.merge_after(parts)] == got            # claim_one: the same order
        # preferred (claim --prefer, as the feeders: portal batches staged "!")
        pw, rest = pref_pool(q, "b_snne,b_snks,b_sntx,!portal/adv-s0,!portal/tx-s0")
        assert (pw, rest) == (ne + adv + ks + unt + tx, []), (pw, rest)
        pw, rest = pref_pool(q, "b_sntx,!portal/tx-s0")
        assert (pw, rest) == (unt + tx, ne + adv + ks), (pw, rest)
        # the UNT source's place is its "after": with Nebraska only it would follow the Nebraska portal
        srcs = dict(q.load_sources())
        u = dict(srcs[RS.UNT_SOURCE], after={"source": "markets_local", "states": ["Nebraska"]})
        parts = [(n, (u if n == RS.UNT_SOURCE else s), [(n, (u if n == RS.UNT_SOURCE else s), c)
                                                        for c in q.source_candidates(s, set(), set(), 20)])
                 for n, s in q.load_sources()]
        assert [x[2][0] for x in q.merge_after(parts)] == ne + adv + unt + ks + tx


def test_unt_tasks():
    with tempfile.TemporaryDirectory() as t:
        q = load_queue(make_wt3(Path(t)))
        srcs = dict(q.load_sources())
        us = srcs[RS.UNT_SOURCE]
        c = q.source_candidates(us, set(), set(), 1)[0]
        assert c[0] == "ML_txsn1_18701001e1" and c[2] == [3, 8]
        row = q.materialize(RS.UNT_SOURCE, us, c)
        P = json.loads((q.WT / "tasks/params" / f"{c[0]}.json").read_text())
        assert [p["page_seq"] for p in P["pages"]] == [3, 8] and row["source"] == RS.UNT_SOURCE
        p = P["pages"][0]
        assert p["portal"] == "tx" and p["resolve"] is False and p["batch"] == "portal/tx-s0"
        assert p["page_id"] == "txsn1_18701001_e1_s03" and p["state"] == "Texas" and p["place"] == "Bonham"
        assert "txsn1" in q.portal_ids() and "adv1" in q.portal_ids()
        held, later = q.screen_split([c[0], c[0] + "_R"])
        assert not held and not later                                     # the CA screen never holds them


# ---------------------------------------------------------------- 7. staging
def test_stage_unt_shard():
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        man = tx_man(pages=(3, 8))
        rec = tx_rec(pages=(8,))
        src = d / "src"; src.mkdir()
        jp = {}
        for p in man["pages"]:
            b = io.BytesIO(); Image.new("L", (1500, 2252), 200).save(b, "JPEG"); jp[p["file"]] = b.getvalue()
        tar = d / "hf" / "portal/tx/page_images/s0.tar"
        tar.parent.mkdir(parents=True)
        with tarfile.open(tar, "w") as t:
            mj = (json.dumps(man) + "\n").encode()
            ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(mj); t.addfile(ti, io.BytesIO(mj))
            for f, b in jp.items():
                ti = tarfile.TarInfo(f); ti.size = len(b); t.addfile(ti, io.BytesIO(b))
        old = RS.dl
        RS.dl = lambda p, local: str(Path(__import__("shutil").copy(d / "hf" / p, d / Path(p).name)))
        try:
            picked = RS.select("tx", {rec["issue"]: rec}, {man["issue"]: man})
            mp, tp, rp, lines = RS.stage_shard("tx", "s0", picked, d / "work", d / "cache")
        finally:
            RS.dl = old
        assert [p["page_seq"] for p in lines[0]["pages"]] == [3, 8]        # every kept page (one has the region)
        with tarfile.open(tp) as t:
            names = t.getnames()
            assert names == ["manifest.jsonl", "txsn86090216_18821011_e1_s03.jpg", "txsn86090216_18821011_e1_s08.jpg"]
            assert t.extractfile(names[2]).read() == jp["Ptx_metapth1_18821011_s08.jpg"]    # the JPEG as it was
        b = [json.loads(l) for l in gzip.open(rp, "rt")]
        assert b[0]["issue"] == "ML_txsn86090216_18821011e1" and b[0]["portal"]["source_shard"] == "s0"


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
