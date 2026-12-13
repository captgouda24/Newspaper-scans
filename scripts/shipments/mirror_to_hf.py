"""Mirror public-domain Internet Archive scans (PDF) + OCR (djvu.txt) to the public HF dataset
captgouda24/newspaper-ads-data under <prefix>/scans/<archive_id>/, and append to a checksum index.
usage: mirror_to_hf.py PREFIX INDEX_CSV ID [ID ...]      (PREFIX = shipments or terminal)"""
import sys, os, tempfile, json, csv, hashlib, urllib.request, time, shutil
from huggingface_hub import HfApi
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
TMP = os.environ.get("SHP_TMP", os.path.join(tempfile.gettempdir(), "shp_cache", "mirror"))
prefix, index = sys.argv[1], sys.argv[2]
api = HfApi(token="dummy"); repo = "captgouda24/newspaper-ads-data"
def get(u, p):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=600) as r, open(p, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            return
        except Exception as e:
            err = e; time.sleep(5 * (i + 1))
    raise err
new = not os.path.exists(index)
with open(index, "a", newline="") as fi:
    w = csv.writer(fi)
    if new: w.writerow(["archive_id", "file", "hf_path", "bytes", "sha256", "source_url", "retrieved"])
    for ident in sys.argv[3:]:
        m = json.load(urllib.request.urlopen(urllib.request.Request(f"https://archive.org/metadata/{ident}", headers={"User-Agent": UA}), timeout=120))
        files = [f["name"] for f in m.get("files", [])]
        pdfs = sorted([f for f in files if f.endswith(".pdf") and not f.endswith("_text.pdf")], key=lambda f: -int(next(x for x in m["files"] if x["name"] == f).get("size", 0)))
        want = pdfs[:1] + [f for f in files if f.endswith("_djvu.txt")][:1]
        d = os.path.join(TMP, ident); os.makedirs(d, exist_ok=True)
        for fn in want:
            p = os.path.join(d, os.path.basename(fn)); url = f"https://archive.org/download/{ident}/{fn}"
            get(url, p)
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            hp = f"{prefix}/scans/{ident}/{os.path.basename(fn)}"
            api.upload_file(path_or_fileobj=p, path_in_repo=hp, repo_id=repo, repo_type="dataset",
                            commit_message=f"{prefix}: mirror {ident} ({os.path.basename(fn)}) from archive.org (public domain)")
            w.writerow([ident, os.path.basename(fn), hp, os.path.getsize(p), h, url, time.strftime("%Y-%m-%d")]); fi.flush()
            print(ident, fn, os.path.getsize(p), flush=True)
            os.remove(p)
