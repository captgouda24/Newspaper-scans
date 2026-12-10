"""Tests of staged page images for the weekly fill of the focus states (scope_order.py --weekly layers 4 and 5):
loc_prep.py plans .fill4 / .fill5 shards of the fill issues the queue will still hand out, in claim order;
bulk_images.py selects them; staged_images.py finds them. No network (fake queue worktree, fake HF / LoC / claims).

  python3 scripts/tests/test_fill_images.py      # or: python3 -m pytest scripts/tests/test_fill_images.py

1. open_plan on a fake queue worktree: no fill shard while the paper-decade is pending; once it is open, shards in claim
   order (focus monthly, then layer 4, then layer 5, then the other state) holding only unread fill issues.
2. bulk_images.read_index / choose: fill rows get rank 4 / 5 (a fall-back moved to a fill layer stays a fall-back
   too); a fill issue is never dropped as a fall-back.
3. loc_prep.py --mode images (one-shot) runs bulk_images for the shards in that order, passes the open fill issue ids,
   skips shards already on HF; --status counts fill shards in "images" (the keepalive job reads it).
4. staged_images reads a batch's .fill4 / .fill5 shards and looks a batch up again after RETRY.
"""
import csv, gzip, io, json, os, subprocess, sys, tarfile, tempfile, time, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import read, index_rows  # noqa: E402
from test_weekly_fill import setup, load  # noqa: E402
import loc_prep  # noqa: E402
import bulk_images  # noqa: E402
import staged_images as SI  # noqa: E402

BATCH = {"sn1": "ohio_b_ver01", "sn2": "iowa_b_ver01"}


def rebatch(wt):
    """One LoC batch per paper (the fake index has a single batch "b")."""
    p = wt / "tasks/sources/idx.tsv.gz"
    with gzip.open(p, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, line.rstrip("\n").split("\t"))) for line in fh]
    with gzip.open(p, "wt") as fh:
        fh.write("\t".join(hdr) + "\n")
        for r in rows:
            r["batch"] = BATCH[r["lccn"]]
            fh.write("\t".join(r[h] for h in hdr) + "\n")


def test_open_plan():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        rebatch(wt)
        rows = index_rows(wt)
        q = load(wt, ROOT / "scripts/queue.py", "q_fill_a")
        sid = lambda r: q._source_tid(r, 1, src)
        _, _, groups = loc_prep.open_plan(q, wt)
        assert not [k for k in groups if k[1] != "0"], "no fill shard while the decade is pending"
        for e in ("sn1:1880", "sn2:1890"):
            read(wt, next(sid(r) for r in rows if r["era"] == e and r["screen"] == "1"), local=True)
        f4 = [sid(r) for r in rows if r["layer"] == "4"]
        read(wt, f4[0])                                                   # one fill issue already read
        q = load(wt, ROOT / "scripts/queue.py", "q_fill_b")
        order, _, groups = loc_prep.open_plan(q, wt)
        ks = [k for k, _ in sorted(groups.items(), key=lambda kv: kv[1][0])]
        assert ks == [(BATCH["sn1"], "0"), (BATCH["sn1"], "4"), (BATCH["sn1"], "5"), (BATCH["sn2"], "0")], ks
        assert set(groups[(BATCH["sn1"], "4")][1]) == set(f4[1:]), "open layer-4 issues, the read one left out"
        assert set(groups[(BATCH["sn1"], "5")][1]) == {sid(r) for r in rows if r["layer"] == "5"}
        assert {b for b, _, _ in order} == set(BATCH.values())
        few = loc_prep.image_groups({("x", "*"): [5], ("x", "4"): [5]}, {("x", "4"): ["ML_a"]}, fill_min=2)
        assert list(few) == [("x", "0")], "a batch with fewer than fill_min open fill issues gets no fill shard"
        g = loc_prep.image_groups({("x", "*"): [5, 900], ("x", "5"): [900], ("y", "*"): [50], ("y", "0"): [50]},
                                  {("x", "5"): ["ML_a"]}, fill_min=1)
        ks = [k for k, _ in sorted(g.items(), key=lambda kv: kv[1][0])]
        assert ks == [("y", "0"), ("x", "5"), ("x", "0")], "rank-0 shard with no open rank-0 issue goes last"


def write_index(path, rows):
    cols = ["date", "lccn", "edition", "n_pages", "batch", "reel", "dateed", "era", "screen", "month_rank", "layer"]
    with gzip.open(path, "wt") as fh:
        w = csv.DictWriter(fh, cols, delimiter="\t")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def irow(date, mr="", layer="", screen="0"):
    return {"date": date, "lccn": "sn1", "edition": "1", "n_pages": "4", "batch": "bb_ver01", "reel": "1",
            "dateed": date.replace("-", "") + "01", "era": "sn1:1880", "screen": screen, "month_rank": mr, "layer": layer}


def test_bulk_images_select():
    with tempfile.TemporaryDirectory() as t:
        idx = Path(t) / "i.tsv.gz"
        write_index(idx, [irow("1881-03-15", "0", "3"), irow("1881-03-22", "1", "5"), irow("1881-03-01", "", "4"),
                          irow("1881-03-08", "", "5"), irow("1881-04-15", "0", "3")])
        sample, fill = bulk_images.read_index(str(idx), {0, 1, 2, 4, 5})
        s = sample["bb_ver01"]
        assert sorted(r["rank"] for r in s.values()) == [0, 0, 1]
        assert set(fill[4]["bb_ver01"]) == {"ML_sn1_18810301e1"}
        assert set(fill[5]["bb_ver01"]) == {"ML_sn1_18810322e1", "ML_sn1_18810308e1"}
        assert s["ML_sn1_18810322e1"]["rank"] == 1 and fill[5]["bb_ver01"]["ML_sn1_18810322e1"]["rank"] == 5
        sample0, fill0 = bulk_images.read_index(str(idx), {0})
        assert not fill0[4] and not fill0[5] and len(sample0["bb_ver01"]) == 2, "rank 0 alone: as before"
        reg = {t_: {"regions": [{"page_seq": 2, "box": [0, 0, 1, 1]}]} for t_ in fill[5]["bb_ver01"]}
        picked = bulk_images.choose(fill[5]["bb_ver01"], reg, False, True, {5})
        assert len(picked) == 2 and all(p[2] == {2: [[0, 0, 1, 1]]} for p in picked), "fill issues are never skipped"


def run_main(td, argv, groups, on_hf):
    """loc_prep.main() with plan, HF, claims, git and bulk_images faked; returns the bulk_images commands."""
    W = Path(td) / "w"
    W.mkdir(exist_ok=True)
    order = [("ohio_b_ver01", 900, 1000), ("iowa_b_ver01", 50, 400), ("ks_b_ver01", 10, 300)]
    cmds = []

    def fake_run(cmd, **k):
        ids = cmd[cmd.index("--issues") + 1] if "--issues" in cmd else None
        cmds.append((cmd[cmd.index("--batches") + 1], cmd[cmd.index("--ranks") + 1],
                     Path(ids).read_text().split() if ids else None))
        return types.SimpleNamespace(returncode=0)
    saved = {k: getattr(loc_prep, k) for k in ("W", "plan", "hf_files", "claims_read", "claim", "release", "git",
                                                 "loc_probe", "subprocess", "iiif_busy")}
    saved_on_hf = loc_prep.bulk_prelocate.on_hf
    try:
        loc_prep.W = W
        loc_prep.plan = lambda: (order, {b: {} for b, _, _ in order}, groups)
        loc_prep.hf_files = lambda: set(on_hf)
        loc_prep.claims_read = lambda: ({k: {} for k in (*loc_prep.KINDS, "legacy")}, None)
        loc_prep.claim = lambda kind, b: True
        loc_prep.release = lambda *a, **k: None
        loc_prep.git = lambda *a, **k: ""
        loc_prep.loc_probe = lambda b: 200
        loc_prep.iiif_busy = set
        loc_prep.subprocess = types.SimpleNamespace(run=fake_run, CalledProcessError=subprocess.CalledProcessError)
        loc_prep.bulk_prelocate.on_hf = lambda p: p in on_hf
        sys.argv = ["loc_prep.py", *argv]
        assert loc_prep.main() == 0
    finally:
        for k, v in saved.items():
            setattr(loc_prep, k, v)
        loc_prep.bulk_prelocate.on_hf = saved_on_hf
    return cmds


def test_images_mode_order():
    g = {("iowa_b_ver01", "0"): ((5000, "iowa_b_ver01", "0"), []),
         ("ohio_b_ver01", "0"): ((10, "ohio_b_ver01", "0"), []),
         ("ohio_b_ver01", "4"): ((300, "ohio_b_ver01", "4"), ["ML_sn1_18810301e1", "ML_sn1_18810405e1"]),
         ("ohio_b_ver01", "5"): ((800, "ohio_b_ver01", "5"), ["ML_sn1_18810308e1"]),
         ("ks_b_ver01", "0"): ((20, "ks_b_ver01", "0"), []),
         ("ks_b_ver01", "4"): ((250, "ks_b_ver01", "4"), ["ML_sn9_18810301e1"])}
    pre = {f"market_local/bulk_regions/{b}.jsonl.gz" for b in ("ohio_b_ver01", "iowa_b_ver01", "ks_b_ver01")}
    on_hf = pre | {"market_local/page_images/ohio_b_ver01.tar", "market_local/page_images/ohio_b_ver01.manifest.jsonl"}
    with tempfile.TemporaryDirectory() as td:
        cmds = run_main(td, ["--one-shot", "--mode", "images"], g, on_hf)
        assert cmds == [("ks_b_ver01", "0", None), ("ks_b_ver01", "4", ["ML_sn9_18810301e1"]),
                        ("ohio_b_ver01", "4", ["ML_sn1_18810301e1", "ML_sn1_18810405e1"]),
                        ("ohio_b_ver01", "5", ["ML_sn1_18810308e1"]), ("iowa_b_ver01", "0", None)], cmds
        assert not list((Path(td) / "w").glob("issues_*")), "id files are removed"
        st = Path(td) / "status.json"
        run_main(td, ["--status", str(st)], g, on_hf)
        d = json.loads(st.read_text())
        assert d["images"] == 5 and d["fill_images"] == 3 and d["prelocated_without_images"] == 2, d
        # prelocate mode never stages images; a batch not pre-located gets no fill shard
        assert run_main(td, ["--one-shot", "--mode", "images"], g, on_hf - {pre.pop()} - {
            "market_local/bulk_regions/ks_b_ver01.jsonl.gz"})[0][0] != "ks_b_ver01"


def test_staged_fill_shard():
    def shard(d, name, seq):
        from PIL import Image
        b = io.BytesIO(); Image.new("L", (300, 400), 200).save(b, "JPEG")
        f = f"sn1_18900523_e1_s{seq:02d}.jpg"
        man = {"issue": "ML_x", "lccn": "sn1", "date": "1890-05-23", "edition": 1,
               "pages": [{"page_seq": seq, "file": f, "width": 300, "height": 400, "regions": []}]}
        (d / f"{name}.manifest.jsonl").write_text(json.dumps(man) + "\n")
        with tarfile.open(d / f"{name}.tar", "w") as t:
            ti = tarfile.TarInfo(f); ti.size = len(b.getvalue()); t.addfile(ti, io.BytesIO(b.getvalue()))
    pg = lambda seq: {"lccn": "sn1", "pub_date": "1890-05-23", "edition": 1, "page_seq": seq, "batch": "bb_ver01"}

    def wait_img(p):
        t0 = time.time()
        while SI.page_image(p) is None and time.time() - t0 < 10:
            time.sleep(0.05)
        return SI.page_image(p)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        SI._BATCH.clear(); SI._SHARD.clear(); SI._MEM.clear(); SI._LOCKS.clear()
        SI._dl = lambda name: (str(d / name) if (d / name).exists() else (_ for _ in ()).throw(FileNotFoundError(name)))
        SI._cached_tar = lambda shard: str(d / f"{shard}.tar") if (d / f"{shard}.tar").exists() else None
        shard(d, "bb_ver01.fill4", 3)
        assert wait_img(pg(3)).size == (300, 400), "page of a .fill4 shard"
        assert SI.page_image(pg(5)) is None
        shard(d, "bb_ver01.fill5", 5)                     # uploaded later
        assert SI.page_image(pg(5)) is None, "not looked up again before RETRY"
        SI._BATCH["bb_ver01"] = (time.time() - SI.RETRY - 1, SI._BATCH["bb_ver01"][1])
        assert wait_img(pg(5)).size == (300, 400) and wait_img(pg(3)) is not None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
