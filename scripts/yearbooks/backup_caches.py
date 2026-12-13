#!/usr/bin/env python3
"""Back up yearbook/passport download caches to the HF dataset so they never need rebuilding.

Each directory is packed as one .tar (no recompression of already-gzipped files) and uploaded to
captgouda24/newspaper-ads-data under yearbooks/cache/<name>.tar. Local copies are NOT deleted.
Restore:  hf download captgouda24/newspaper-ads-data yearbooks/cache/<name>.tar --repo-type dataset
          tar -xf <name>.tar -C /home/user/yb_cache/
Usage: python3 scripts/yearbooks/backup_caches.py DIR [DIR ...]
"""
import hashlib, os, sys, tarfile, tempfile
from huggingface_hub import HfApi

REPO = "captgouda24/newspaper-ads-data"
api = HfApi(token="dummy")  # proxy injects auth
tmp = os.environ.get("BACKUP_TMP", "/home/user/yb_backup_tmp")
os.makedirs(tmp, exist_ok=True)
for d in sys.argv[1:]:
    d = d.rstrip("/")
    name = os.path.basename(d)
    tar_path = os.path.join(tmp, name + ".tar")
    with tarfile.open(tar_path, "w") as t:
        t.add(d, arcname=name)
    h = hashlib.sha256()
    with open(tar_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    size = os.path.getsize(tar_path)
    api.upload_file(path_or_fileobj=tar_path, path_in_repo=f"yearbooks/cache/{name}.tar",
                    repo_id=REPO, repo_type="dataset",
                    commit_message=f"Backup of download cache {name} (yearbooks project)")
    print(f"{name}\t{size}\t{h.hexdigest()}\thf://datasets/{REPO}/yearbooks/cache/{name}.tar", flush=True)
    os.remove(tar_path)  # the temporary tar only; the cache directory itself is kept
