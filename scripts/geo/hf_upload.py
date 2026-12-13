#!/usr/bin/env python3
"""Add-only upload of a local folder to the public HF dataset captgouda24/newspaper-ads-data.

  python3 scripts/geo/hf_upload.py LOCAL_DIR HF_PREFIX [--replace NAME ...]

Writes LOCAL_DIR/SHA256SUMS first, then commits every file under HF_PREFIX/ in one commit.
Refuses any prefix under census_manufactures/, and refuses to overwrite a file that already
exists on HF unless it is named with --replace (used only for files this script itself made,
e.g. SHA256SUMS or README.md of a geo/ folder). The HF token is injected by the session's proxy.
"""
import argparse, hashlib, os, sys
from huggingface_hub import HfApi, CommitOperationAdd

REPO = "captgouda24/newspaper-ads-data"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("local"); ap.add_argument("prefix"); ap.add_argument("--replace", nargs="*", default=["SHA256SUMS"])
    ap.add_argument("--message", default=None)
    a = ap.parse_args()
    prefix = a.prefix.strip("/")
    if prefix.startswith("census_manufactures") or not prefix.startswith("geo/"):
        sys.exit("refusing: this script only writes under geo/")
    names = sorted(n for n in os.listdir(a.local) if os.path.isfile(os.path.join(a.local, n)) and n != "SHA256SUMS")
    with open(os.path.join(a.local, "SHA256SUMS"), "w") as f:
        for n in names:
            h = hashlib.sha256()
            with open(os.path.join(a.local, n), "rb") as g:
                for chunk in iter(lambda: g.read(1 << 20), b""):
                    h.update(chunk)
            f.write(f"{h.hexdigest()}  {n}\n")
    names.append("SHA256SUMS")
    api = HfApi(token="dummy")
    existing = set(api.list_repo_files(REPO, repo_type="dataset"))
    sums = dict(l.split()[::-1] for l in open(os.path.join(a.local, "SHA256SUMS")))
    have = [f"{prefix}/{n}" for n in names if f"{prefix}/{n}" in existing and n not in a.replace]
    remote = {i.path: (i.lfs.sha256 if getattr(i, "lfs", None) else None)
              for i in (api.get_paths_info(REPO, have, repo_type="dataset", expand=True) if have else [])}
    ops = []
    for n in names:
        dest = f"{prefix}/{n}"
        if dest in existing and n not in a.replace:
            if remote.get(dest) == sums[n]:
                continue  # identical file already there: skip
            sys.exit(f"refusing to overwrite existing {dest} (different content)")
        ops.append(CommitOperationAdd(path_in_repo=dest, path_or_fileobj=os.path.join(a.local, n)))
    c = api.create_commit(REPO, repo_type="dataset", operations=ops,
                          commit_message=a.message or f"Add {prefix}/ ({len(ops)} files)")
    print(c.commit_url)
    print(open(os.path.join(a.local, "SHA256SUMS")).read())


if __name__ == "__main__":
    main()
