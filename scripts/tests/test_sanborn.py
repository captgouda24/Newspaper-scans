"""Tests of the Sanborn map manifest and image staging (scripts/sanborn/build_manifest.py, stage_images.py). No network:
saved LoC samples (scripts/tests/fixtures/sanborn/: S3 bulk-package records and manifest lines for four Kansas atlases,
loc.gov item records of two), fake HF, fake LoC, fake GitHub API.

  python3 scripts/tests/test_sanborn.py      # or: python3 -m pytest scripts/tests/test_sanborn.py

1. build_manifest.parse_state on the S3 samples: one row per sheet, LoC's places, derived IIIF / jp2 ids (sheet 1's id
   plus the position, also for an atlas whose numbering starts at 0000), market towns joined, claim order.
2. stage_images.parse_item_json on saved item records: exact jp2, IIIF service and size per sheet; for a regular atlas
   they equal the derived ids.
3. Shard naming on the HF dataset captgouda24/sanborn-maps: images/<state slug>/<item>.tar, .failed.json,
   .rights.json; index/staged/<state slug>.parquet; <item>/<sheet:04d>.jpg inside the tar.
4. Tar offsets: tar_members / staged_rows give each member's data offset and size (also behind pax headers for long
   names), so bytes offset..offset+size-1 of the tar are the JPEG; merge_index replaces an item's rows.
5. Staging run against fakes: shards in claim order with the staged offset index (parquet) in the same commit; resume (a second run stages nothing, a third
   after one shard is removed stages only that one); never overwrites a shard that appeared on HF meanwhile; a failing
   item gets a .failed.json count and is given up after 3; a stop mid-item uploads nothing partial; only paths under
   images/ and index/staged/ of captgouda24/sanborn-maps are ever written.
6. Sharing with loc_prep: yields when a loc_prep job waits for a runner, not for its keepalive job; reads block.json.
7. LoC budget modes: 120 jp2 requests a minute only with LOC_PREP_CHAIN '0' and no loc_prep run queued or running,
   else 15 (also when unknown); --per-min only lowers; Budget re-checks and drops the pace at once; Pace.set_rate;
   item records 15 a minute in high mode, 6 in low, switched with the image pace, --json-per-min only lowers.
8. Reduced-resolution jp2 decode: same output size as the full decode + resize (odd sizes too), nearly the same pixels.
"""
import base64, csv, gzip, io, json, os, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "scripts" / "tests" / "fixtures" / "sanborn"
sys.path.insert(0, str(ROOT / "scripts" / "sanborn"))
import build_manifest as BM  # noqa: E402
import stage_images as SI  # noqa: E402
SI.WORK = Path(tempfile.mkdtemp(prefix="sanborn_test_"))     # never the real work/sanborn/stage log


def s3_rows(market=None):
    meta = json.loads((FX / "s3_kansas_metadata.json").read_text())
    man = (FX / "s3_kansas_manifest.txt").read_text()
    return BM.parse_state("Kansas", meta, man, market or {})


def test_manifest_parse():
    rows = s3_rows({("Kansas", "topeka"): 10376})
    by = {}
    for r in rows:
        by.setdefault(r["item_id"], []).append(r)
    assert set(by) == {"sanborn02881_001", "sanborn02881_004", "sanborn03094_001", "sanborn03094_005"}  # not undigitized
    assert [len(by[i]) for i in sorted(by)] == [4, 9, 13, 114]
    r = by["sanborn02881_004"][2]
    assert (r["state"], r["county"], r["city"], r["date"], r["year"], r["sheet"], r["n_sheets"]) == \
        ("Kansas", "Dickinson County", "Abilene", "1905-08", "1905", 3, 9)
    assert r["place_subjects"] == "United States | Kansas | Dickinson County | Abilene"
    assert r["iiif_service"].endswith("service:gmd:gmd420m:g4204m:g4204am:g4204am_g028811905:02881_1905-0003")
    assert r["jp2_url"] == ("https://tile.loc.gov/storage-services/service/gmd/gmd420m/g4204m/g4204am/"
                            "g4204am_g028811905/02881_1905-0003.jp2")
    assert r["s3_jpg"] == "sanborn02881_004_3.jpg" and int(r["s3_bytes"]) > 0 and r["id_source"] == "derived"
    t = by["sanborn03094_005"]                    # Topeka 1913 numbers its sheets from 0000 (index sheet)
    assert t[0]["iiif_service"].endswith("03094_1913-0000") and t[113]["iiif_service"].endswith("03094_1913-0113")
    assert t[0]["market_issues"] == 10376 and by["sanborn02881_001"][0]["market_issues"] == 0
    rows.sort(key=BM.order_key)                   # market town (Topeka) first, editions oldest first
    assert [r["item_id"] for r in rows[:1]] == ["sanborn03094_001"] and rows[13]["item_id"] == "sanborn03094_005"
    assert BM.order_key(dict(rows[0], state="Ohio"))[0] == 3 and BM.order_key(dict(rows[0], state="Utah"))[0] == 5
    assert BM.norm_town("St. Joseph") == BM.norm_town("Saint Joseph") == "st joseph"


def test_manifest_write_read():
    with tempfile.TemporaryDirectory() as t:
        BM.OUT = Path(t)
        p = BM.write_state("Kansas", s3_rows())
        items = SI.load_items(["Kansas", "Nebraska"], t)        # Nebraska has no manifest here: skipped
        assert p.name == "manifest_kansas.csv.gz"
        assert [it["item"] for it in items][:2] == ["sanborn02881_001", "sanborn02881_004"]
        assert [int(r["sheet"]) for r in items[1]["sheets"]] == list(range(1, 10))
        assert p.read_bytes() == BM.write_state("Kansas", s3_rows()).read_bytes()    # same input, same bytes
        s = BM.summarize("Kansas", s3_rows())
        assert (s["items"], s["sheets"], s["first_year"], s["last_year"]) == (4, 140, 1883, 1913)
        pt = SI.parquet_rows(BM.sheets_parquet([p]))              # manifest/sheets.parquet: same rows, typed
        assert len(pt) == 140 and pt[0]["state"] == "Kansas" and isinstance(pt[0]["sheet"], int)
        assert [r["order"] for r in pt] == list(range(140)) and pt[0]["width"] is None


def test_item_json():
    d = json.loads((FX / "item_sanborn02881_004.json").read_text())
    sh = SI.parse_item_json(d)
    assert len(sh) == 9 and [s["sheet"] for s in sh] == list(range(1, 10))
    assert sh[0]["width"] == 6450 and sh[0]["height"] == 7650 and sh[0]["src_bytes"] == 5966813
    derived = {r["sheet"]: r for r in s3_rows() if r["item_id"] == "sanborn02881_004"}
    for s in sh:                                  # regular atlas: derived ids are the exact ones
        assert s["jp2_url"] == derived[s["sheet"]]["jp2_url"]
        assert s["iiif_service"] == derived[s["sheet"]]["iiif_service"]
    one = SI.parse_item_json(json.loads((FX / "item_sanborn03138_001.json").read_text()))
    assert len(one) == 1 and one[0]["jp2_url"].endswith(".jp2")
    assert SI.parse_item_json({}) == []


def test_shard_names():
    assert SI.REPO == "captgouda24/sanborn-maps"
    assert SI.shard_paths("Kansas", "sanborn02881_004") == (
        "images/kansas/sanborn02881_004.tar", "index/staged/kansas.parquet",
        "images/kansas/sanborn02881_004.failed.json", "images/kansas/sanborn02881_004.rights.json")
    assert SI.shard_paths("District of Columbia", "x")[0] == "images/district_of_columbia/x.tar"
    assert SI.sheet_file("sanborn02881_004", 3) == "sanborn02881_004/0003.jpg"
    assert BM.slug("Baja California") == "baja_california"


def test_tar_offsets():
    """Offsets from tar_members / staged_rows point at the members' exact bytes, also after pax extended headers (long
    member names) and for the GNU format; the rows round-trip through parquet; merge_index replaces an item's rows."""
    import hashlib
    with tempfile.TemporaryDirectory() as t:
        item = "sanborn99999_001"
        payload = {f"{item}/{k:04d}.jpg": os.urandom(1000 + 517 * k) for k in (1, 2, 3)}
        long = f"{item}/" + "x" * 150 + ".jpg"            # over 100 characters: needs a pax / GNU long-name header
        payload[long] = b"long name member"
        lines = [{"item": item, "sheet": k, "file": f"{item}/{k:04d}.jpg", "width": 10, "height": 12} for k in (1, 2, 3)]
        lines.append({"item": item, "sheet": 4, "file": None, "note": "download failed"})
        idx = "".join(json.dumps(l) + "\n" for l in lines).encode()
        for fmt in (tarfile.PAX_FORMAT, tarfile.GNU_FORMAT):
            tp = Path(t) / f"{item}.tar"
            with tarfile.open(tp, "w", format=fmt) as tf:
                for name, data in [(f"{item}/index.jsonl", idx)] + list(payload.items()):
                    ti = tarfile.TarInfo(name)
                    ti.size = len(data)
                    tf.addfile(ti, io.BytesIO(data))
            raw = tp.read_bytes()
            mem = SI.tar_members(str(tp))
            assert set(mem) == {f"{item}/index.jsonl"} | set(payload)
            for name, data in payload.items():
                off, size = mem[name]
                assert size == len(data) and raw[off:off + size] == data and off % 512 == 0
            with open(tp, "rb") as f:
                assert SI.tar_members(f) == mem                # file object works too
            rows = SI.staged_rows(tp, "images/x/" + tp.name)
            assert [r["sheet"] for r in rows] == [1, 2, 3, 4] and set(rows[0]) == set(SI.STAGED_COLS)
            for r in rows[:3]:
                b = raw[r["offset"]:r["offset"] + r["size"]]
                assert b == payload[r["file"]] and hashlib.sha256(b).hexdigest() == r["sha256"]
                assert r["tar"] == "images/x/" + tp.name
            assert rows[3]["tar"] is None and rows[3]["offset"] is None and rows[3]["note"] == "download failed"
            back = SI.parquet_rows(SI.rows_to_parquet(rows))
            assert [(r["item"], r["sheet"], r["offset"], r["size"], r["sha256"]) for r in back] == \
                [(r["item"], r["sheet"], r["offset"], r["size"], r["sha256"]) for r in rows]
    old = [{"item": "a", "sheet": 1}, {"item": "b", "sheet": 1}, {"item": "b", "sheet": 2}]
    assert SI.merge_index(old, [{"item": "b", "sheet": 1}]) == [{"item": "a", "sheet": 1}, {"item": "b", "sheet": 1}]
    assert SI.merge_index([], old) == old


def staged_index(hf, state="kansas"):
    return SI.parquet_rows(hf[f"index/staged/{state}.parquet"])


# ---------------------------------------------------------------- staging against fakes
def fake_jp2(w=64, h=80):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), (240, 200, 120)).save(b, "JPEG2000")
    return b.getvalue()


class Fakes:
    def __init__(self, t):
        self.hf = {}                 # path -> bytes
        self.commits = []
        self.jp2 = fake_jp2()
        self.fail_urls = set()
        self.stop_after = None
        self.gets = 0
        self.t = t

    def install(self):
        SI.WORK = Path(self.t) / "work"
        SI.hf_files = lambda: set(self.hf)
        SI.read_fails = lambda on: {json.loads(self.hf[f])["item"]: json.loads(self.hf[f])["fails"]
                                    for f in on if f.endswith(".failed.json")}
        SI.read_index = lambda path, on: SI.parquet_rows(self.hf[path]) if path in on else []

        def commit(ops, msg):
            for o in ops:
                assert o[0] == "add" and o[1].startswith(("images/", "index/staged/")), o
                self.hf[o[1]] = o[2] if isinstance(o[2], bytes) else Path(o[2]).read_bytes()
            self.commits.append(msg)
        SI.commit = commit

        def get(url, pace, binary=True, tries=5):
            self.gets += 1
            if self.stop_after and self.gets >= self.stop_after:
                SI.STOP.set()
            return None if any(u in url for u in self.fail_urls) else self.jp2
        SI.get = get
        SI.Records.fetch = lambda self_, item: None          # www.loc.gov refuses: derived ids
        SI.loc_prep_waiting = lambda **k: False
        SI.loc_block_left = lambda **k: 0

    def run(self, *args):
        SI.STOP.clear(); SI.BLOCKED.clear()
        return SI.main(["--states", "Kansas", "--manifests", str(Path(self.t) / "m"), "--per-min", "60000",
                        "--json-per-min", "60000", "--convert-procs", "1", "--yield-to", "", *args])


def small_manifest(t):
    BM.OUT = Path(t) / "m"
    rows = [r for r in s3_rows() if r["item_id"] != "sanborn03094_005"]     # 3 atlases, 26 sheets
    BM.write_state("Kansas", rows)


def test_stage_resume_idempotent():
    with tempfile.TemporaryDirectory() as t:
        small_manifest(t)
        f = Fakes(t)
        f.install()
        assert f.run() == 0
        tars = sorted(p for p in f.hf if p.endswith(".tar"))
        assert tars == ["images/kansas/sanborn02881_001.tar", "images/kansas/sanborn02881_004.tar",
                        "images/kansas/sanborn03094_001.tar"]
        assert sorted(f.hf) == tars + ["index/staged/kansas.parquet"]      # no sidecar index files
        raw = f.hf["images/kansas/sanborn02881_004.tar"]
        tf = tarfile.open(fileobj=io.BytesIO(raw))
        names = tf.getnames()
        assert names[0] == "sanborn02881_004/index.jsonl" and names[1:] == [f"sanborn02881_004/{k:04d}.jpg"
                                                                          for k in range(1, 10)]
        allrows = staged_index(f.hf)
        assert len(allrows) == 26 and len({r["item"] for r in allrows}) == 3
        idx = [r for r in allrows if r["item"] == "sanborn02881_004"]
        assert [{k: r[k] for k in SI.INDEX_KEYS} for r in idx] == \
            [json.loads(l) for l in tf.extractfile(names[0]).read().decode().splitlines()]
        assert [x["sheet"] for x in idx] == list(range(1, 10)) and set(idx[0]) == set(SI.STAGED_COLS)
        for r in idx:                                               # a Range request on the tar gives the JPEG
            assert r["tar"] == "images/kansas/sanborn02881_004.tar"
            assert raw[r["offset"]:r["offset"] + r["size"]] == tf.extractfile(r["file"]).read()
        assert (idx[0]["width"], idx[0]["height"], idx[0]["src_width"]) == (32, 40, 64)    # scale 0.5
        assert idx[0]["id_source"] == "derived" and idx[0]["city"] == "Abilene"
        assert not list((Path(t) / "work").glob("*.tar"))          # local tars removed after upload
        n = f.gets
        assert f.run() == 0 and f.gets == n                         # second run: nothing to do
        del f.hf["images/kansas/sanborn02881_004.tar"]
        assert f.run() == 0 and f.gets == n + 9                     # only the missing shard is redone
        again = staged_index(f.hf)                                  # its rows replaced, not duplicated
        assert len(again) == 26 and sorted((r["item"], r["sheet"]) for r in again) == \
            sorted((r["item"], r["sheet"]) for r in allrows)


def test_no_overwrite():
    with tempfile.TemporaryDirectory() as t:
        small_manifest(t)
        f = Fakes(t)
        f.install()
        orig = SI.stage_item

        def stage_then_race(it, *a):                # another machine uploads this shard while we work
            res = orig(it, *a)
            f.hf.setdefault(SI.shard_paths(it["state"], it["item"])[0], b"theirs")
            return res
        SI.stage_item = stage_then_race
        try:
            assert f.run() == 0
        finally:
            SI.stage_item = orig
        assert all(v == b"theirs" for k, v in f.hf.items() if k.endswith(".tar"))
        assert not any(k.startswith("index/") for k in f.hf)


def test_failures_and_stop():
    with tempfile.TemporaryDirectory() as t:
        small_manifest(t)
        f = Fakes(t)
        f.install()
        f.fail_urls = {"02881_1905-0003", "02881_1905-0004"}       # 2 of 9 sheets: over 5%, item fails
        for k in range(1, 4):
            assert f.run() == 0
            assert json.loads(f.hf["images/kansas/sanborn02881_004.failed.json"])["fails"] == k
            assert "images/kansas/sanborn02881_004.tar" not in f.hf
        n = f.gets
        assert f.run() == 0 and f.gets == n                         # given up after 3
        # a stop in the middle of an atlas uploads nothing partial; the next run redoes that atlas
        f2 = Fakes(t)
        f2.install()
        f2.stop_after = 6                                          # during the first atlas (4 sheets) ... second
        assert f2.run() == 0
        done = {k for k in f2.hf if k.endswith(".tar")}
        assert done == {"images/kansas/sanborn02881_001.tar"}
        assert {r["item"] for r in staged_index(f2.hf)} == {"sanborn02881_001"}
        f2.stop_after = None
        assert f2.run() == 0 and "images/kansas/sanborn03094_001.tar" in f2.hf


def test_rights_gate():
    d = json.loads((FX / "item_sanborn02881_004.json").read_text())
    ok, text = SI.rights_ok(d)
    assert ok and text.startswith("The content of the Library of Congress online Sanborn Maps Collection is in the public")
    assert not SI.rights_ok({"item": {"rights": ["<p>Rights status not evaluated.</p>"]}})[0]
    assert not SI.rights_ok({"item": dict(d["item"], access_restricted=True)})[0]
    with tempfile.TemporaryDirectory() as t:
        BM.OUT = Path(t) / "m"
        rows = [r for r in s3_rows() if r["item_id"] in ("sanborn02881_001", "sanborn02881_004")]
        for r in rows:
            if r["item_id"] == "sanborn02881_004":
                r.update(date="1950-05", year="1950")              # a post-1930 edition
        BM.write_state("Kansas", rows)
        f = Fakes(t)
        f.install()
        assert f.run() == 0                       # no item record: the 1884 edition is staged, the 1950 one deferred
        assert "images/kansas/sanborn02881_001.tar" in f.hf
        assert not any("sanborn02881_004" in k for k in f.hf)
        rec = {"sheets": SI.parse_item_json(d), "rights_ok": False, "rights": "Rights status not evaluated."}
        SI.Records.fetch = lambda self_, item: rec
        assert f.run() == 0                       # record without a public-domain statement: marker, never staged
        assert json.loads(f.hf["images/kansas/sanborn02881_004.rights.json"])["item"] == "sanborn02881_004"
        assert "images/kansas/sanborn02881_004.tar" not in f.hf
        n = f.gets
        rec["rights_ok"] = True
        assert f.run() == 0 and f.gets == n       # the marker keeps it out of later runs
        f.hf.pop("images/kansas/sanborn02881_004.rights.json")
        assert f.run() == 0                       # with a public-domain record and exact ids it is staged
        idx = [r for r in staged_index(f.hf) if r["item"] == "sanborn02881_004"]
        assert len(idx) == 9 and idx[0]["id_source"] == "item_json" and idx[0]["jp2_url"].endswith("02881_1905-0001.jp2")


def test_commit_paths_guarded():
    import huggingface_hub
    calls = []

    class Api:
        def create_commit(self, *a, **k):
            calls.append((a, k))
    SI.hf = lambda: Api()
    import importlib
    real = importlib.reload(SI)                     # undo the fakes of earlier tests
    real.WORK = Path(tempfile.mkdtemp(prefix="sanborn_test_"))
    real.hf = lambda: Api()
    for bad in ("census_manufactures/cmfdata/all_data.zip", "market_local/page_images/x.tar",
                "images/../census_manufactures/x", "sanborn/images/kansas/a.tar", "manifest/SUMMARY.csv"):
        try:
            real.commit([("add", bad, b"x")], "m")
        except AssertionError:
            continue
        raise AssertionError(f"commit allowed {bad}")
    real.commit([("add", "images/kansas/a.tar", b"x"), ("add", "index/staged/kansas.parquet", b"x")], "m")
    assert len(calls) == 1 and calls[0][0][0] == "captgouda24/sanborn-maps"


def test_yield_and_block():
    importlib = __import__("importlib")
    S = importlib.reload(SI)
    S.WORK = Path(tempfile.mkdtemp(prefix="sanborn_test_"))
    runs = {"repos/o/r/actions/workflows/loc_prep.yml/runs?per_page=20":
            {"workflow_runs": [{"id": 1, "status": "in_progress"}, {"id": 2, "status": "completed"}]},
            "repos/o/r/actions/runs/1/jobs?per_page=100":
            {"jobs": [{"name": "images (one at a time)", "status": "in_progress"},
                      {"name": "dispatch the next run", "status": "queued"}]}}
    api = lambda path, tok: runs.get(path, {})
    assert S.loc_prep_waiting("o/r", "tok", api=api) is False              # only its keepalive is queued
    runs["repos/o/r/actions/runs/1/jobs?per_page=100"]["jobs"].append({"name": "prelocate 3/16", "status": "queued"})
    assert S.loc_prep_waiting("o/r", "tok", api=api) is True
    runs["repos/o/r/actions/workflows/loc_prep.yml/runs?per_page=20"] = {"workflow_runs": [{"id": 9, "status": "queued"}]}
    assert S.loc_prep_waiting("o/r", "tok", api=api) is True
    assert S.loc_prep_waiting(None, None, api=api) is False                # not on GitHub Actions: never yields
    until = time.time() + 600
    blk = {"content": base64.b64encode(json.dumps({"until": until}).encode()).decode()}
    assert 500 < S.loc_block_left("o/r", "tok", api=lambda p, t: blk) <= 600
    assert S.loc_block_left("o/r", "tok", api=lambda p, t: {}) == 0


def test_budget_modes():
    S = SI
    assert S.budget_limit("0", False) == ("high", 120.0)
    for chain, active in [("0", True), ("0", None), ("1", False), ("", False), (None, False), ("false", False),
                          ("00", False)]:
        assert S.budget_limit(chain, active) == ("low", 15.0), (chain, active)
    assert S.budget_limit(" 0 ", False)[0] == "high"
    assert S.effective_rate(120, "0", False) == ("high", 120.0)
    assert S.effective_rate(500, "0", False) == ("high", 120.0)        # never above the mode's limit
    assert S.effective_rate(40, "0", False) == ("high", 40.0)          # an input can lower it
    assert S.effective_rate(120, "0", True) == ("low", 15.0)
    assert S.effective_rate(10, "1", None) == ("low", 10.0)
    assert S.effective_rate(None, "0", False) == ("high", 120.0)
    runs = {"workflow_runs": [{"status": "completed"}, {"status": "completed"}]}
    api = lambda path, tok: runs if "/runs?" in path else {}
    assert S.loc_prep_active("o/r", "t", api=api) is False
    for st in ("queued", "in_progress", "waiting", "requested", "pending"):
        runs["workflow_runs"].append({"status": st})
        assert S.loc_prep_active("o/r", "t", api=api) is True
        runs["workflow_runs"].pop()
    assert S.loc_prep_active("o/r", "t", api=lambda p, t: {}) is None               # unexpected answer: unknown

    def boom(p, t):
        raise RuntimeError("HTTP 500")
    assert S.loc_prep_active("o/r", "t", api=boom) is None
    assert S.chain_var_now("0", "o/r", "t", api=lambda p, t: {"name": "LOC_PREP_CHAIN", "value": "1"}) == "1"
    assert S.chain_var_now("0", "o/r", "t", api=boom) == "0"                         # token may not read vars
    assert S.chain_var_now("0", "o/r", "t", api=lambda p, t: {}) == "0"


def test_budget_switch():
    S = SI
    env = {k: os.environ.get(k) for k in ("GITHUB_REPOSITORY", "GH_TOKEN")}
    os.environ.update(GITHUB_REPOSITORY="o/r", GH_TOKEN="tok")
    try:
        state = {"runs": [{"status": "completed"}], "var": "0"}

        def api(path, tok):
            if path.startswith("repos/o/r/actions/workflows/loc_prep.yml/runs"):
                return {"workflow_runs": state["runs"]}
            if path == "repos/o/r/actions/variables/LOC_PREP_CHAIN":
                return {"value": state["var"]}
            return {}
        pace = S.Pace(15)
        b = S.Budget(pace, 120, "0", api=api, var_every=0)
        assert b.decide() == ("high", 120.0) and abs(pace.per_min - 120) < 1e-9
        state["runs"].append({"status": "queued"})                 # loc_prep queued: low at once
        assert b.decide() == ("low", 15.0) and abs(pace.per_min - 15) < 1e-9
        state["runs"].pop()
        assert b.decide()[0] == "high"
        state["var"] = "1"                                         # owner re-enables the chain
        assert b.decide() == ("low", 15.0)
        assert S.Budget(S.Pace(15), 120, "1", api=api, var_every=1e9).decide()[0] == "low"     # job-start value
        state["var"] = "0"
        assert S.Budget(S.Pace(15), 60, "0", api=api).decide() == ("high", 60.0)
        os.environ.pop("GH_TOKEN")
        assert S.Budget(S.Pace(15), 120, "0").decide() == ("low", 15.0)   # cannot check: low
    finally:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # Pace: a lower rate applies to requests already waiting; a higher one shortens the gap
    p = S.Pace(6000)
    for _ in range(3):
        p.wait()
    p.set_rate(60)                                          # 1 a second from the last granted request
    t = time.time()
    p.wait()
    assert 0.8 < time.time() - t < 1.5, time.time() - t
    p.set_rate(6000)
    t = time.time()
    p.wait(); p.wait()
    assert time.time() - t < 1.2


def test_reduce_decode():
    from PIL import Image, ImageChops, ImageStat
    assert [SI.reduce_level(s) for s in (1, 0.75, 0.5, 0.3, 0.25, 0.2, 0.01, 0)] == [0, 0, 1, 1, 2, 2, 5, 0]
    assert SI.target_size(6450, 7650, 0.5) == (3225, 3825) and SI.target_size(6451, 7653, 0.5) == (3226, 3826)
    with tempfile.TemporaryDirectory() as t:
        for (w, h) in [(6450 // 10, 7650 // 10), (645, 767), (647, 765), (101, 77), (3, 3)]:
            src = Image.radial_gradient("L").resize((w, h)).convert("RGB")
            src.paste((20, 20, 20), (w // 4, h // 4, w // 2, h // 2))            # an edge, like ink on paper
            b = io.BytesIO()
            src.save(b, "JPEG2000", irreversible=True, num_resolutions=min(6, 1 + max(1, min(w, h).bit_length() - 2)))
            jp2 = b.getvalue()
            outs = []
            for red in (True, False):
                o = Path(t) / f"{w}x{h}_{red}.jpg"
                res = SI.convert(jp2, o, 0.5, 85, reduce=red)
                assert res == (*SI.target_size(w, h, 0.5), w, h), (w, h, red, res)
                im = Image.open(o)
                assert im.size == SI.target_size(w, h, 0.5) and im.mode == "RGB"
                outs.append(im.convert("L"))
            if min(w, h) >= 32:
                diff = ImageStat.Stat(ImageChops.difference(*outs)).mean[0]
                assert diff < 4, ((w, h), diff)                      # visually the same picture
        jpg = Path(t) / "plain.jpg"                                  # not a jp2: the plain path, no reduce
        Image.new("RGB", (64, 80), (1, 2, 3)).save(jpg)
        assert SI.convert(jpg.read_bytes(), Path(t) / "o.jpg", 0.5, 85) == (32, 40, 64, 80)


def test_json_pace_follows_mode():
    S = SI
    assert S.json_rate(None, "high") == 15.0 and S.json_rate(None, "low") == 6.0
    assert S.json_rate(60000, "high") == 15.0 and S.json_rate(100, "low") == 6.0     # never raised
    assert S.json_rate(4, "high") == 4.0 and S.json_rate(4, "low") == 4.0            # lowered
    env = {k: os.environ.get(k) for k in ("GITHUB_REPOSITORY", "GH_TOKEN")}
    os.environ.update(GITHUB_REPOSITORY="o/r", GH_TOKEN="tok")
    try:
        runs = [{"status": "completed"}]
        api = lambda path, tok: {"workflow_runs": runs} if "/runs?" in path else {}
        pace, jp = S.Pace(15), S.Pace(6)
        b = S.Budget(pace, 120, "0", api=api, json_pace=jp)
        b.decide()
        assert abs(pace.per_min - 120) < 1e-9 and abs(jp.per_min - 15) < 1e-9
        runs.append({"status": "in_progress"})
        b.decide()
        assert abs(pace.per_min - 15) < 1e-9 and abs(jp.per_min - 6) < 1e-9
        b2 = S.Budget(S.Pace(15), 120, "0", api=lambda p, t: {"workflow_runs": [{"status": "completed"}]},
                      json_pace=S.Pace(6), json_requested=10)
        b2.decide()
        assert abs(b2.json_pace.per_min - 10) < 1e-9
    finally:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # a request already waiting for a slot at the high JSON pace takes a new one when the mode drops
    import threading
    jp = S.Pace(15)
    jp.wait()                                           # one granted now; the next slot is 4 s away
    done = []
    th = threading.Thread(target=lambda: (jp.wait(), done.append(time.time())))
    t0 = time.time()
    th.start()
    time.sleep(0.2)
    jp.set_rate(6)                                      # low mode: 10 s from the last granted request
    th.join(15)
    assert done and done[0] - t0 > 9, done[0] - t0 if done else None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
