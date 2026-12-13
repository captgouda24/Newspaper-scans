#!/usr/bin/env python3
"""Upload pilot files to the public HF dataset captgouda24/newspaper-ads-data (never touches census_manufactures/).

  pages <book_id>...   yearbooks/pilot/pages/<id>/  <- the book's _jp2.zip (all page images, as scanned) + IA OCR
                       files (_djvu.xml, _djvu.txt, _page_numbers.json, _scandata.xml)
  units <book_id>...   yearbooks/pilot/crops/<id>.tar <- units/<id>/ (unit/, face/, page/ images + units.json)
Writes a log line per file to data/yearbooks/pilot/hf_uploads.csv (path, bytes, sha256).
"""
import csv, hashlib, sys, tarfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA, HF_REPO
from huggingface_hub import HfApi

api = HfApi()
LOG = DATA / "hf_uploads.csv"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def put(local, remote):
    assert remote.startswith("yearbooks/")
    for a in range(5):
        try:
            api.upload_file(path_or_fileobj=str(local), path_in_repo=remote, repo_id=HF_REPO, repo_type="dataset",
                            commit_message=f"yearbooks pilot: {remote}")
            break
        except Exception as e:
            print("retry", remote, repr(e)[:200], flush=True)
            time.sleep(20 * (a + 1))
    else:
        raise RuntimeError(remote)
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["hf_path", "bytes", "sha256", "uploaded"])
        w.writerow([remote, Path(local).stat().st_size, sha(local), time.strftime("%Y-%m-%d")])
    print("uploaded", remote, flush=True)


def main():
    cmd, ids = sys.argv[1], sys.argv[2:]
    done = {r["hf_path"] for r in csv.DictReader(open(LOG))} if LOG.exists() else set()
    for i in ids:
        if cmd == "pages":
            for f in sorted((CACHE / "books" / i).iterdir()):
                if f.name.endswith((".zip", "_djvu.xml", "_djvu.txt", "_page_numbers.json", "_scandata.xml")):
                    r = f"yearbooks/pilot/pages/{i}/{f.name}"
                    if r not in done:
                        put(f, r)
        elif cmd == "units":
            t = CACHE / "tars" / f"{i}_crops.tar"
            t.parent.mkdir(exist_ok=True)
            with tarfile.open(t, "w") as tf:
                tf.add(CACHE / "units" / i, arcname=i)
            put(t, f"yearbooks/pilot/crops/{i}.tar")


if __name__ == "__main__":
    main()
