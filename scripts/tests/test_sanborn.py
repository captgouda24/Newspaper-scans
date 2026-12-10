"""Tests of the Sanborn map manifest and image staging (scripts/sanborn/build_manifest.py, stage_images.py). No network:
saved LoC samples (scripts/tests/fixtures/sanborn/: S3 bulk-package records and manifest lines for four Kansas atlases,
loc.gov item records of two), fake HF, fake LoC, fake GitHub API.

  python3 scripts/tests/test_sanborn.py      # or: python3 -m pytest scripts/tests/test_sanborn.py

1. build_manifest.parse_state on the S3 samples: one row per sheet, LoC's places, derived IIIF / jp2 ids (sheet 1's id
   plus the position, also for an atlas whose numbering starts at 0000), market towns joined, claim order.
2. stage_images.parse_item_json on saved item records: exact jp2, IIIF service and size per sheet; for a regular atlas
   they equal the derived ids.
3. Shard naming: sanborn/images/<state slug>/<item>.tar, .index.jsonl, .failed.json; <item>/<sheet:04d>.jpg inside.
4. Staging run against fakes: shards in claim order with a staged index; resume (a second run stages nothing, a third
   after one shard is removed stages only that one); never overwrites a shard that appeared on HF meanwhile; a failing
   item gets a .failed.json count and is given up after 3; a stop mid-item uploads nothing partial; only paths under
   sanborn/images/ are ever written.
5. Sharing with loc_prep: yields when a loc_prep job waits for a runner, not for its keepalive job; reads block.json.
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
    assert SI.shard_paths("Kansas", "sanborn02881_004") == (
        "sanborn/images/kansas/sanborn02881_004.tar", "sanborn/images/kansas/sanborn02881_004.index.jsonl",
        "sanborn/images/kansas/sanborn02881_004.failed.json", "sanborn/images/kansas/sanborn02881_004.rights.json")
    assert SI.shard_paths("District of Columbia", "x")[0] == "sanborn/images/district_of_columbia/x.tar"
    assert SI.sheet_file("sanborn02881_004", 3) == "sanborn02881_004/0003.jpg"
    assert BM.slug("Baja California") == "baja_california"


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

        def commit(ops, msg):
            for o in ops:
                assert o[0] == "add" and o[1].startswith("sanborn/images/"), o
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
        assert tars == ["sanborn/images/kansas/sanborn02881_001.tar", "sanborn/images/kansas/sanborn02881_004.tar",
                        "sanborn/images/kansas/sanborn03094_001.tar"]
        tf = tarfile.open(fileobj=io.BytesIO(f.hf["sanborn/images/kansas/sanborn02881_004.tar"]))
        names = tf.getnames()
        assert names[0] == "sanborn02881_004/index.jsonl" and names[1:] == [f"sanborn02881_004/{k:04d}.jpg"
                                                                          for k in range(1, 10)]
        idx = [json.loads(l) for l in f.hf["sanborn/images/kansas/sanborn02881_004.index.jsonl"].decode().splitlines()]
        assert idx == [json.loads(l) for l in tf.extractfile(names[0]).read().decode().splitlines()]
        assert [x["sheet"] for x in idx] == list(range(1, 10)) and set(idx[0]) == set(SI.INDEX_KEYS)
        assert (idx[0]["width"], idx[0]["height"], idx[0]["src_width"]) == (32, 40, 64)    # scale 0.5
        assert idx[0]["id_source"] == "derived" and idx[0]["city"] == "Abilene"
        assert not list((Path(t) / "work").glob("*.tar"))          # local tars removed after upload
        n = f.gets
        assert f.run() == 0 and f.gets == n                         # second run: nothing to do
        del f.hf["sanborn/images/kansas/sanborn02881_004.tar"]
        assert f.run() == 0 and f.gets == n + 9                     # only the missing shard is redone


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
        assert not any(k.endswith(".index.jsonl") for k in f.hf)


def test_failures_and_stop():
    with tempfile.TemporaryDirectory() as t:
        small_manifest(t)
        f = Fakes(t)
        f.install()
        f.fail_urls = {"02881_1905-0003", "02881_1905-0004"}       # 2 of 9 sheets: over 5%, item fails
        for k in range(1, 4):
            assert f.run() == 0
            assert json.loads(f.hf["sanborn/images/kansas/sanborn02881_004.failed.json"])["fails"] == k
            assert "sanborn/images/kansas/sanborn02881_004.tar" not in f.hf
        n = f.gets
        assert f.run() == 0 and f.gets == n                         # given up after 3
        # a stop in the middle of an atlas uploads nothing partial; the next run redoes that atlas
        f2 = Fakes(t)
        f2.install()
        f2.stop_after = 6                                          # during the first atlas (4 sheets) ... second
        assert f2.run() == 0
        done = {k for k in f2.hf if k.endswith(".tar")}
        assert done == {"sanborn/images/kansas/sanborn02881_001.tar"}
        f2.stop_after = None
        assert f2.run() == 0 and "sanborn/images/kansas/sanborn03094_001.tar" in f2.hf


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
        assert "sanborn/images/kansas/sanborn02881_001.tar" in f.hf
        assert not any("sanborn02881_004" in k for k in f.hf)
        rec = {"sheets": SI.parse_item_json(d), "rights_ok": False, "rights": "Rights status not evaluated."}
        SI.Records.fetch = lambda self_, item: rec
        assert f.run() == 0                       # record without a public-domain statement: marker, never staged
        assert json.loads(f.hf["sanborn/images/kansas/sanborn02881_004.rights.json"])["item"] == "sanborn02881_004"
        assert "sanborn/images/kansas/sanborn02881_004.tar" not in f.hf
        n = f.gets
        rec["rights_ok"] = True
        assert f.run() == 0 and f.gets == n       # the marker keeps it out of later runs
        f.hf.pop("sanborn/images/kansas/sanborn02881_004.rights.json")
        assert f.run() == 0                       # with a public-domain record and exact ids it is staged
        idx = [json.loads(l) for l in f.hf["sanborn/images/kansas/sanborn02881_004.index.jsonl"].decode().splitlines()]
        assert len(idx) == 9 and idx[0]["id_source"] == "item_json" and idx[0]["jp2_url"].endswith("02881_1905-0001.jp2")


def test_commit_paths_guarded():
    import huggingface_hub
    calls = []

    class Api:
        def create_commit(self, *a, **k):
            calls.append(k)
    SI.hf = lambda: Api()
    import importlib
    real = importlib.reload(SI)                     # undo the fakes of earlier tests
    real.WORK = Path(tempfile.mkdtemp(prefix="sanborn_test_"))
    real.hf = lambda: Api()
    for bad in ("census_manufactures/cmfdata/all_data.zip", "market_local/page_images/x.tar",
                "sanborn/images/../census_manufactures/x"):
        try:
            real.commit([("add", bad, b"x")], "m")
        except AssertionError:
            continue
        raise AssertionError(f"commit allowed {bad}")
    real.commit([("add", "sanborn/images/kansas/a.tar", b"x")], "m")
    assert len(calls) == 1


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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
