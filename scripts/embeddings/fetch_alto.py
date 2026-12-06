"""Fetch LoC ALTO OCR XML for whole issues or single pages (tile.loc.gov storage-services, ~2 requests/s).

python3 -I scripts/embeddings/fetch_alto.py issues ISSUES.csv OUTDIR   # rows: lccn,pub_date,batch,reel,dateed,min_file,max_file
python3 -I scripts/embeddings/fetch_alto.py pages PAGES.csv OUTDIR     # rows: page_id,lccn,batch,reel,dateed,seq
For issues, pages below min_file and above max_file are probed until the first miss, so the whole issue is fetched.
Writes OUTDIR/<lccn>_<dateed>_<seq>.xml and OUTDIR/pages.csv.
"""
import csv, os, sys, time, urllib.error, urllib.request

UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}


def url(batch, lccn, reel, dateed, seq):
    return f"https://chroniclingamerica.loc.gov/data/batches/{batch}/data/{lccn}/{reel}/{dateed}/{int(seq):04d}.xml"


def fetch(u, path):
    if os.path.exists(path):
        return True
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r:
                b = r.read()
            open(path, "wb").write(b)
            time.sleep(0.45)
            return True
        except urllib.error.HTTPError as e:
            time.sleep(0.45)
            if e.code == 404:
                return False
            time.sleep(5 * (k + 1))
        except Exception:
            time.sleep(5 * (k + 1))
    return False


def main():
    mode, src, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    got = []
    for r in csv.DictReader(open(src)):
        if mode == "pages":
            p = os.path.join(out, f"{r['page_id']}.xml")
            if fetch(url(r["batch"], r["lccn"], r["reel"], r["dateed"], r["seq"]), p):
                got.append([r["page_id"], r["lccn"], r["dateed"], r["seq"], p])
            continue
        lo, hi = int(r["min_file"]), int(r["max_file"])
        seqs = list(range(lo, hi + 1))
        s = lo - 1
        while s > 0 and fetch(url(r["batch"], r["lccn"], r["reel"], r["dateed"], s),
                              os.path.join(out, f"{r['lccn']}_{r['dateed']}_{s:04d}.xml")):
            seqs.append(s); s -= 1
        s = hi + 1
        while fetch(url(r["batch"], r["lccn"], r["reel"], r["dateed"], s),
                    os.path.join(out, f"{r['lccn']}_{r['dateed']}_{s:04d}.xml")):
            seqs.append(s); s += 1
        for s in sorted(seqs):
            p = os.path.join(out, f"{r['lccn']}_{r['dateed']}_{s:04d}.xml")
            if fetch(url(r["batch"], r["lccn"], r["reel"], r["dateed"], s), p):
                got.append([f"{r['lccn']}_{r['dateed']}_{s:04d}", r["lccn"], r["dateed"], s, p])
        print(r["lccn"], r["pub_date"], len(seqs), "pages", flush=True)
    with open(os.path.join(out, "pages.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["page_id", "lccn", "dateed", "seq", "path"]); w.writerows(got)
    print("pages fetched:", len(got))


if __name__ == "__main__":
    main()
