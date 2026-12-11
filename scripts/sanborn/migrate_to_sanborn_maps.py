"""One-off (2026-12-11): move the Sanborn data from the HF dataset captgouda24/newspaper-ads-data (sanborn/) to its own
dataset captgouda24/sanborn-maps, in the layout described in data/sanborn/hf_dataset_card.md.

  python3 -I scripts/sanborn/migrate_to_sanborn_maps.py SRC DST inventory.json build    # check SRC, lay out DST
  python3 -I scripts/sanborn/migrate_to_sanborn_maps.py SRC DST inventory.json upload   # DST -> sanborn-maps
  python3 -I scripts/sanborn/migrate_to_sanborn_maps.py SRC DST inventory.json verify   # remote == DST, ranges

SRC: a download of newspaper-ads-data's sanborn/ (SRC/sanborn/...); inventory.json: [{path, size, lfs_sha256,
blob_id}] of that folder as HF lists it. build checks every SRC file against the inventory (sha256 for LFS files, git
blob id otherwise), then writes DST: manifest/ (as is, plus sheets.parquet), images/<state>/<item>.tar (as is),
index/staged/<state>.parquet (stage_images.staged_rows; each tar's index.jsonl must equal its old <item>.index.jsonl
sidecar, which is folded in and not carried over), README.md and the reserved output folders' READMEs. verify compares
the remote file list, sizes and sha256 with DST and fetches sheets by HTTP Range against resolve/main.
The deletion of sanborn/ from newspaper-ads-data is not done here (by hand, after verify; never census_manufactures/).
"""
import hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest as BM  # noqa: E402
import stage_images as SI  # noqa: E402

ROOT = HERE.parents[1]
REPO = "captgouda24/sanborn-maps"
CARD = ROOT / "data" / "sanborn" / "hf_dataset_card.md"
RESERVED = ["georef", "footprints", "labels", "gold"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git_blob(p):
    d = Path(p).read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest()


def build(src, dst, inv):
    bad = []
    for r in inv:
        p = src / r["path"]
        ok = p.exists() and p.stat().st_size == r["size"] and (
            sha256(p) == r["lfs_sha256"] if r["lfs_sha256"] else git_blob(p) == r["blob_id"])
        if not ok:
            bad.append(r["path"])
    assert not bad, f"{len(bad)} files differ from the HF inventory: {bad[:5]}"
    print(f"source: {len(inv)} files match the HF inventory")
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "manifest").mkdir(parents=True)
    for p in sorted((src / "sanborn" / "manifest").iterdir()):
        shutil.copy2(p, dst / "manifest" / p.name)
    (dst / "manifest" / "sheets.parquet").write_bytes(
        BM.sheets_parquet(sorted((dst / "manifest").glob("manifest_*.csv.gz"))))
    rows_by_state, other = {}, []
    for sd in sorted((src / "sanborn" / "images").iterdir()):
        (dst / "images" / sd.name).mkdir(parents=True)
        for p in sorted(sd.iterdir()):
            if p.name.endswith(".tar"):
                item = p.name[:-4]
                tar_in_repo = f"images/{sd.name}/{p.name}"
                shutil.copy2(p, dst / tar_in_repo)
                rows = SI.staged_rows(p, tar_in_repo)
                side = sd / f"{item}.index.jsonl"
                old = [json.loads(l) for l in side.read_text().splitlines() if l.strip()]
                assert old == [{k: r[k] for k in SI.INDEX_KEYS} for r in rows], f"{item}: sidecar != tar index"
                rows_by_state.setdefault(sd.name, []).extend(rows)
            elif p.name.endswith(".index.jsonl"):
                assert (sd / p.name.replace(".index.jsonl", ".tar")).exists(), p
            else:                                  # .failed.json / .rights.json markers: carried over
                shutil.copy2(p, dst / "images" / sd.name / p.name)
                other.append(p.name)
    (dst / "index" / "staged").mkdir(parents=True)
    for st, rows in rows_by_state.items():
        (dst / "index" / "staged" / f"{st}.parquet").write_bytes(SI.rows_to_parquet(rows))
        print(f"index/staged/{st}.parquet: {len(rows)} sheets, {len({r['item'] for r in rows})} atlases")
    shutil.copy2(CARD, dst / "README.md")
    for d in RESERVED:
        (dst / d).mkdir()
        shutil.copy2(ROOT / "data" / "sanborn" / "hf_folders" / f"{d}.md", dst / d / "README.md")
    print(f"markers carried over: {len(other)}")


def upload(dst):
    from huggingface_hub import HfApi, CommitOperationAdd
    api = HfApi()
    files = sorted(p for p in dst.rglob("*") if p.is_file())
    tars = [p for p in files if p.suffix == ".tar"]
    rest = [p for p in files if p.suffix != ".tar"]
    for k in range(0, len(tars), 70):              # ~1.4 GB a commit
        batch = tars[k:k + 70]
        ops = [CommitOperationAdd(str(p.relative_to(dst)), str(p)) for p in batch]
        api.create_commit(REPO, ops, repo_type="dataset",
                          commit_message=f"images: {len(batch)} Kansas atlases moved from newspaper-ads-data/sanborn")
        print(f"committed {k + len(batch)} of {len(tars)} tars", flush=True)
    ops = [CommitOperationAdd(str(p.relative_to(dst)), str(p)) for p in rest]
    api.create_commit(REPO, ops, repo_type="dataset",
                      commit_message="manifest, staged offset index, dataset card, reserved output folders")
    print(f"committed {len(rest)} other files")


def verify(dst, n_range=5):
    import io, random, requests
    from huggingface_hub import HfApi
    from PIL import Image
    api = HfApi()
    remote = {f.path: f for f in api.list_repo_tree(REPO, repo_type="dataset", recursive=True, expand=True)
              if hasattr(f, "size")}
    local = {str(p.relative_to(dst)): p for p in dst.rglob("*") if p.is_file()}
    bad = []
    for rel, p in local.items():
        f = remote.get(rel)
        if f is None or f.size != p.stat().st_size or (
                (f.lfs.sha256 != sha256(p)) if f.lfs else (f.blob_id != git_blob(p))):
            bad.append(rel)
    extra = sorted(set(remote) - set(local) - {".gitattributes"})
    print(f"remote: {len(local) - len(bad)} of {len(local)} files match (size + sha256/blob id); "
          f"mismatched {bad[:5]}; extra {extra[:5]}")
    rows = [r for p in sorted((dst / "index" / "staged").glob("*.parquet")) for r in SI.parquet_rows(str(p))
            if r["tar"]]
    random.seed(11)
    ok = 0
    for r in random.sample(rows, n_range):
        resp = requests.get(SI.RESOLVE + r["tar"], timeout=120,
                            headers={"Range": f"bytes={r['offset']}-{r['offset'] + r['size'] - 1}"})
        b = resp.content
        with open(dst / r["tar"], "rb") as f:
            f.seek(r["offset"])
            same = f.read(r["size"]) == b
        im = Image.open(io.BytesIO(b))
        im.load()
        good = (resp.status_code == 206 and same and hashlib.sha256(b).hexdigest() == r["sha256"]
                and im.size == (r["width"], r["height"]))
        ok += good
        print(f"range {r['tar']} sheet {r['sheet']}: HTTP {resp.status_code}, {len(b)} bytes, member equal {same}, "
              f"sha256 ok {hashlib.sha256(b).hexdigest() == r['sha256']}, JPEG {im.size} -> {'OK' if good else 'BAD'}")
    assert not bad and not extra and ok == n_range
    print("verified")


if __name__ == "__main__":
    src, dst, inv, step = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()), sys.argv[4]
    {"build": lambda: build(src, dst, inv), "upload": lambda: upload(dst), "verify": lambda: verify(dst)}[step]()
