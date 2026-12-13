"""After process_roll.py finishes: upload a roll's half-page images and face crops to the public HF dataset
(captgouda24/newspaper-ads-data, under passports/pilot/roll_RRRR/ only), copy the jsonl outputs into
data/passports/rolls/ (gzipped), write a per-roll size/checksum summary, then delete the local images.
usage: python3 finalize_roll.py ROLL OUTDIR RAWDIR [--keep]
"""
import gzip, hashlib, json, os, shutil, sys

from huggingface_hub import HfApi

roll, out, raw = sys.argv[1], sys.argv[2], sys.argv[3]
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
D = os.path.join(ROOT, "data", "passports", "rolls")
os.makedirs(D, exist_ok=True)


def dirsize(p):
    tot = n = 0
    for f in os.listdir(p):
        tot += os.path.getsize(os.path.join(p, f)); n += 1
    return n, tot


summary = {"roll": int(roll)}
for sub in ("pages", "faces"):
    summary[sub + "_files"], summary[sub + "_bytes"] = dirsize(os.path.join(out, sub))
man = [json.loads(l) for l in open(os.path.join(raw, "manifest.jsonl"))]
ok = [m for m in man if m["status"] == "ok"]
summary["raw_frames"] = len(ok)
summary["raw_bytes"] = sum(m["bytes"] for m in ok)
summary["download_seconds_mean"] = round(sum(m["seconds"] for m in ok) / max(1, len(ok)), 3)
summary["non_ok"] = [m for m in man if m["status"] != "ok"]
for name in ("halves", "faces", "timing"):
    src = os.path.join(out, name + ".jsonl")
    dst = os.path.join(D, f"{roll}_{name}.jsonl.gz")
    with open(src, "rb") as a, gzip.open(dst, "wb") as b:
        shutil.copyfileobj(a, b)
    summary[name + "_sha256"] = hashlib.sha256(open(dst, "rb").read()).hexdigest()
api = HfApi(token="dummy")
api.upload_folder(repo_id="captgouda24/newspaper-ads-data", repo_type="dataset",
                  folder_path=out, path_in_repo=f"passports/pilot/roll_{roll}",
                  allow_patterns=["pages/*.jpg", "faces/*.jpg"],
                  commit_message=f"passports pilot: M1490 roll {roll} half-page images and face crops")
summary["hf_path"] = f"passports/pilot/roll_{roll}/"
json.dump(summary, open(os.path.join(D, f"{roll}_summary.json"), "w"), indent=1)
if "--keep" not in sys.argv:  # keep local images for the hand-check, delete afterwards
    shutil.rmtree(os.path.join(out, "pages")); shutil.rmtree(os.path.join(out, "faces"))
print(json.dumps({k: v for k, v in summary.items() if k != "non_ok"}))
