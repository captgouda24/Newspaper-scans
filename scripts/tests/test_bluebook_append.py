"""bluebook_routes append mode (2026-12-17): newly staged volumes are added to the live queue source without changing
any existing task. Checks 32_bluebook_shards.py --append (new rows only, exclude file, SKIP override, plain 6-page
chunks for volumes without OCR), bluebook_seed_queue.py append_files (every existing index line byte-identical, hf_dir
included; nothing already queued, done, claimed or read added twice; n_tasks and tier counts recounted) and the
staging script's HF-PDF rules. No network, no real queue.

  python3 scripts/tests/test_bluebook_append.py
"""
import csv, gzip, importlib.util, io, json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "maps"))
import bluebook_seed_queue as SQ  # noqa: E402
import bluebook_stage_hf as ST  # noqa: E402

spec = importlib.util.spec_from_file_location("bb_shards32", ROOT / "scripts" / "maps" / "32_bluebook_shards.py")
SH = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SH)
SHARDS = ROOT / "data" / "maps" / "bluebook_shards.csv"
NEWV_COLS = ["series", "year", "volume", "territory", "identifier", "host", "source_url", "hf_path", "bytes", "md5",
             "pages", "has_page_ocr", "verified_title_page", "route_text", "notes"]


def live_index(hf_every=2):
    """an index like the live one: SQ.rows() of the current shards, hf_dir set on every other volume (as the queue's
    set-queue commits did), as gzip bytes, plus its json"""
    T = SQ.rows()
    vols = sorted({t["archive_id"] for t in T})
    for t in T:
        if vols.index(t["archive_id"]) % hf_every == 0:
            P = json.loads(t["params_json"])
            P["hf_dir"] = f"maps/bluebook/pages/{t['archive_id']}"
            t["params_json"] = json.dumps(P, separators=(",", ":"))
    files = SQ.source_files(T, "ready")
    return files["tasks/sources/index_bluebook_routes.tsv.gz"], files["tasks/sources/bluebook_routes.json"].decode()


def new_volumes_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, NEWV_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in NEWV_COLS})


def test_shards_append():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        before = SHARDS.read_bytes()
        nv = t / "new.csv"
        new_volumes_csv(nv, [
            dict(series="Automobile Blue Book", year="1918", volume="3", territory="NJ, PA", pages="100",
                 identifier="automobileblueb01unkngoog", hf_path="maps/bluebook/automobileblueb01unkngoog.pdf"),
            dict(series="Automobile Blue Book", year="1921", volume="1", territory="NY", pages="900",
                 identifier="OfficialAutomobileBlueBook", hf_path="maps/bluebook/OfficialAutomobileBlueBook_1921-01.pdf"),
            dict(series="White Route Book (The White Company)", year="1907", volume="Number Two", territory="NY-VA",
                 pages="60", identifier="whiteroute_x", hf_path="maps/bluebook/whiteroute_x.pdf"),
            dict(series="Red Road Book", year="1914", territory="New England", pages="114", identifier="redroad_x"),
            dict(series="Automobile Blue Book", year="1910", volume="1", territory="NY", pages="900",
                 identifier="case_gv_1024_a92_1910_vol_1")])           # already sharded
        ex = t / "exclude.csv"
        ex.write_text("archive_id,leaves,reason\nOfficialAutomobileBlueBook,,duplicates the queued 1921 vol. 1\n"
                      "redroad_x,,a road-map atlas\nwhiteroute_x,10-12;20,strip-map plates\n")
        rows, skipped = SH.append_rows("", str(nv), str(SHARDS), str(ex), ["automobileblueb01unkngoog"])
        assert SHARDS.read_bytes() == before
        ids = {r["archive_id"] for r in rows}
        assert ids == {"automobileblueb01unkngoog", "whiteroute_x"}, ids
        why = dict(skipped)
        assert "excluded" in why["OfficialAutomobileBlueBook"] and "excluded" in why["redroad_x"]
        assert "already sharded" in why["case_gv_1024_a92_1910_vol_1"]
        assert all(r["tier"] == 4 for r in rows)                      # no OCR, and a non-Blue Book series
        bb = [r for r in rows if r["archive_id"] == "automobileblueb01unkngoog"]
        assert bb[0]["leaf"] == 6 and all(len(r["leaves"].split(";")) <= 6 for r in bb)   # plain 6-page chunks
        w = [int(x) for r in rows if r["archive_id"] == "whiteroute_x" for x in (r["leaves"] + ";" + r["extra_leaves"]).split(";") if x]
        assert not {10, 11, 12, 20} & set(w) and 13 in w
        assert {r["series"] for r in rows if r["archive_id"] == "whiteroute_x"} == {"White Route Book (The White Company)"}
        # without --allow, the SKIP list still holds 1918 vol. 3 back
        rows2, sk2 = SH.append_rows("", str(nv), str(SHARDS), str(ex), [])
        assert "automobileblueb01unkngoog" not in {r["archive_id"] for r in rows2}
        assert not ({r["task_id"] for r in rows} & {r["task_id"] for r in csv.DictReader(open(SHARDS))})
    print("ok   32_bluebook_shards --append: new rows only, exclude file, SKIP override, 6-page chunks")


def write_shards(path, rows):
    cols = ["task_id", "tier", "archive_id", "series", "year", "volume", "region", "leaf", "leaves", "extra_leaves",
            "n_headers", "states", "focus_share"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def shard(i, leaf, series="Automobile Blue Book", year=1918, volume="3", tier=4):
    return dict(task_id=f"BB_{i}_n{leaf:04d}", tier=tier, archive_id=i, series=series, year=year, volume=volume,
                region="r", leaf=leaf, leaves=";".join(str(leaf + k) for k in range(6)),
                extra_leaves=";".join(str(leaf + 6 + k) for k in range(3)), n_headers=0, states="", focus_share=0.0)


def test_seed_append():
    old_gz, old_json = live_index()
    old_text = gzip.decompress(old_gz).decode("utf-8")
    old_lines = old_text.split("\n")[:-1]
    n_old = len(old_lines) - 1
    old_rows = list(csv.DictReader(io.StringIO(old_text), delimiter="\t"))
    with_hf = {r["task_id"] for r in old_rows if json.loads(r["params_json"])["hf_dir"]}
    assert with_hf and len(with_hf) < n_old
    q0 = old_rows[0]
    P0 = json.loads(q0["params_json"])
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "append.csv"
        write_shards(sp, [
            shard("newvol_a", 6), shard("newvol_a", 12), shard("newvol_a", 18),
            shard("newwhite", 3, series="White Route Book", year=1907, volume="Number Two"),
            dict(shard(q0["archive_id"], int(q0["leaf"])), task_id=q0["task_id"]),          # the same task_id
            shard(q0["archive_id"], 99990),                                                   # a queued volume
            shard("newvol_done", 6), shard("newvol_claimed", 6),                              # done / claimed ids
            shard("newvol_read", 6, year=1912, volume="1"),                                   # a volume already read
            shard("newvol_a", 6)])                                                            # a repeat in the file
        new = SQ.rows(sp, {"newvol_a": "maps/bluebook/pages/newvol_a"})
    taken = SQ.state_ids(["done/BB_newvol_done_n0006.json", "claims/BB_newvol_claimed_n0006.json",
                          "done/BB_x_n0001_R.json"])
    assert taken == {"BB_newvol_done_n0006", "BB_newvol_claimed_n0006", "BB_x_n0001"}
    files, added, skipped = SQ.append_files(old_gz, old_json, new, taken, {(1912, "1")})
    new_text = gzip.decompress(files["tasks/sources/index_bluebook_routes.tsv.gz"]).decode("utf-8")
    # every existing line byte-identical, in place; the new lines only at the end
    assert new_text.startswith(old_text)
    new_lines = new_text.split("\n")[:-1]
    assert new_lines[:len(old_lines)] == old_lines
    added_lines = new_lines[len(old_lines):]
    assert sorted(new_lines[:len(old_lines)]) == sorted(set(new_lines) - set(added_lines)) == sorted(old_lines)
    nr = list(csv.DictReader(io.StringIO(new_text), delimiter="\t"))
    for o, n in zip(old_rows, nr):
        assert o == n and json.loads(o["params_json"])["hf_dir"] == json.loads(n["params_json"])["hf_dir"]
    assert sum(1 for r in nr[:n_old] if json.loads(r["params_json"])["hf_dir"]) == len(with_hf)
    # nothing queued twice
    ids = [r["task_id"] for r in nr]
    assert len(ids) == len(set(ids))
    assert [t["task_id"] for t in added] == ["BB_newvol_a_n0006", "BB_newvol_a_n0012", "BB_newvol_a_n0018",
                                             "BB_newwhite_n0003"], [t["task_id"] for t in added]
    why = {t: w for t, w in skipped}
    assert why[q0["task_id"]] == "task_id already in the index"
    assert why[f"BB_{q0['archive_id']}_n99990"] == "volume already in the index"
    assert "done or claimed" in why["BB_newvol_done_n0006"] and "done or claimed" in why["BB_newvol_claimed_n0006"]
    assert "already read or queued" in why["BB_newvol_read_n0006"]
    assert json.loads(nr[n_old]["params_json"])["hf_dir"] == "maps/bluebook/pages/newvol_a"
    assert json.loads(nr[-1]["params_json"])["hf_dir"] == "" and nr[-1]["title"] == "White Route Book 1907, vol. Number Two"
    # the source json: counts recounted, everything else kept
    src, old_src = json.loads(files["tasks/sources/bluebook_routes.json"]), json.loads(old_json)
    assert src["n_tasks"] == n_old + 4 == len(nr)
    assert src["tiers"]["4"]["tasks"] == old_src["tiers"]["4"]["tasks"] + 4
    for k in ("1", "2", "3"):
        assert src["tiers"][k] == old_src["tiers"][k]
    for k in ("type", "kind", "index", "id_prefix", "priority", "status", "replicate_every", "instructions_version"):
        assert src[k] == old_src[k]
    # appending again adds nothing (every new task is now in the index)
    files2, added2, _ = SQ.append_files(files["tasks/sources/index_bluebook_routes.tsv.gz"],
                                        files["tasks/sources/bluebook_routes.json"].decode(), new, taken, {(1912, "1")})
    assert not added2
    assert gzip.decompress(files2["tasks/sources/index_bluebook_routes.tsv.gz"]).decode() == new_text
    # a new task whose leaves overlap a queued task of the same volume is not added either
    P = dict(P0, leaves=[int(q0["leaf"])])
    t = dict(new[0], task_id=f"BB_{q0['archive_id']}_x", archive_id=q0["archive_id"], params_json=json.dumps(P))
    _, a3, s3 = SQ.append_files(old_gz, old_json, [t])
    assert not a3 and s3
    # the committed append shards: none already queued, and every existing line kept
    if SQ.APPEND_SHARDS.exists():
        real = SQ.rows(SQ.APPEND_SHARDS)
        f4, a4, s4 = SQ.append_files(old_gz, old_json, real, (), SQ.already_covered())
        assert len(a4) == len(real) and not s4, s4[:3]
        assert gzip.decompress(f4["tasks/sources/index_bluebook_routes.tsv.gz"]).decode().startswith(old_text)
        assert not {t["archive_id"] for t in real} & {r["archive_id"] for r in old_rows}
    print(f"ok   seed --append: {n_old} existing index lines byte-identical ({len(with_hf)} with hf_dir), "
          f"4 new tasks at the end, nothing queued twice, counts updated")


def test_stage_hf_rules():
    nv = {"OfficialAutomobileBlueBook": {"hf_path": "maps/bluebook/OfficialAutomobileBlueBook_1921-01.pdf"},
          "x": {"hf_path": "maps/bluebook/x.pdf"}}
    assert ST.pdf_paths("OfficialAutomobileBlueBook", nv) == ["maps/bluebook/OfficialAutomobileBlueBook_1921-01.pdf",
                                                              "maps/bluebook/OfficialAutomobileBlueBook.pdf"]
    assert ST.pdf_paths("x", nv) == ["maps/bluebook/x.pdf"]
    assert ST.pdf_paths("old", nv) == ["maps/bluebook/old.pdf"]
    assert ST.offset_rule("x", nv) == (1, "hf pdf authoritative (leaf = page - 1)")
    assert ST.offset_rule("x", nv, check=True) == (None, None)
    assert ST.offset_rule("old", nv) == (None, None)
    assert ST.offset_rule("old", nv, offset=2) == (2, "forced offset 2")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "a.csv"
        write_shards(p, [shard("v1", 6, tier=4), shard("v1", 30, tier=4), shard("v0", 6, tier=3)])
        v = ST.volumes({3, 4}, [p])
        assert [x[0] for x in v] == ["v0", "v1"] and v[1][2][0] == 6 and v[1][2][-1] == 38
    print("ok   stage_hf: the PDF at hf_path first, HF PDF authoritative (offset 1) unless checked, --shards")


if __name__ == "__main__":
    test_shards_append()
    test_seed_append()
    test_stage_hf_rules()
    print("all ok")
