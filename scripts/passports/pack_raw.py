"""Pack a pilot roll's raw full-resolution frames (+ download manifest) into one uncompressed tar and upload it
to the public HF dataset captgouda24/newspaper-ads-data at passports/pilot/raw/M1490-RRRR.tar (owner rule
2026-12-13: keep the raw frames). The upload is verified (remote size and LFS sha256 must equal the local tar's).
Once the tar is written and its member list checked, the loose frame files are folded into it (the tar keeps
them locally); the local tar itself is removed only with --remove-local-tar after a verified upload.
usage: python3 pack_raw.py ROLL RAWDIR TARDIR [--remove-local-tar]
Prints a JSON line with the tar size, sha256, frame count and HF path (for data/MANIFEST.md).
"""
import hashlib, json, os, sys, tarfile

from huggingface_hub import HfApi

roll, raw, tardir = int(sys.argv[1]), sys.argv[2], sys.argv[3]
os.makedirs(tardir, exist_ok=True)
name = f"M1490-{roll:04d}.tar"
tpath = os.path.join(tardir, name)
frames = sorted(f for f in os.listdir(raw) if f.endswith(".jpg"))
if not os.path.exists(tpath):
    with tarfile.open(tpath + ".part", "w") as t:
        for f in frames + ["manifest.jsonl"]:
            t.add(os.path.join(raw, f), arcname=f"M1490-{roll:04d}/{f}")
    os.replace(tpath + ".part", tpath)
with tarfile.open(tpath) as t:
    members = {os.path.basename(m.name): m.size for m in t.getmembers()}
assert all(members.get(f) == os.path.getsize(os.path.join(raw, f)) for f in frames), "tar member check failed"
h = hashlib.sha256()
with open(tpath, "rb") as fh:
    for b in iter(lambda: fh.read(1 << 22), b""):
        h.update(b)
sha, size = h.hexdigest(), os.path.getsize(tpath)
for f in frames:  # contents are now in the tar
    os.remove(os.path.join(raw, f))
api = HfApi(token="dummy")
repo, path = "captgouda24/newspaper-ads-data", f"passports/pilot/raw/{name}"
api.upload_file(path_or_fileobj=tpath, path_in_repo=path, repo_id=repo, repo_type="dataset",
                commit_message=f"passports pilot: raw M1490 roll {roll} frames (tar)")
info = api.get_paths_info(repo, [path], repo_type="dataset")[0]
ok = info.size == size and info.lfs is not None and info.lfs.sha256 == sha
out = {"roll": roll, "tar": path, "frames": len(frames), "bytes": size, "sha256": sha, "verified": ok}
print(json.dumps(out))
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "passports", "rolls")
with open(os.path.join(D, f"{roll}_rawtar.json"), "w") as fh:
    fh.write(json.dumps(out) + "\n")
if ok and "--remove-local-tar" in sys.argv:
    os.remove(tpath)
sys.exit(0 if ok else 1)
