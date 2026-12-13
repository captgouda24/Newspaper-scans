#!/usr/bin/env python3
"""Fetch the decennial county agriculture census files 1840-1920 (Haines, Fishback & Rhode, ICPSR 35206,
DS0001-DS0011) from a public replication package that redistributes them unchanged:

  Harvard Dataverse doi:10.7910/DVN/TAQCKK ("Replication Data for: Political Symbols and Social Order:
  Confederate Monuments ...", package licence CC BY 4.0), folder census_crosswalk/ICPSR_35206/.

The files keep ICPSR's TermsOfUse.html (no redistribution without ICPSR's consent), so this project does NOT
re-host them (not in git, not on Hugging Face); this script re-downloads them on demand into
work/crops/icpsr35206/ (gitignored) and checks SHA-256. Cite: Haines, Michael, Fishback, Price, and Rhode,
Paul. United States Agriculture Data, 1840-2012. ICPSR35206-v4.

Usage: python3 scripts/crops/fetch_haines_ag.py [--out work/crops/icpsr35206]
"""
import argparse, hashlib, json, os, sys, time, urllib.request

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
API = "https://dataverse.harvard.edu/api"
DOI = "doi:10.7910/DVN/TAQCKK"
WANT = {f"DS{n:04d}" for n in range(1, 12)}  # 1 = farm land values 1850-1959; 2..11 = 1840..1920
EXTRA = {"35206-manifest.txt", "TermsOfUse.html", "35206-Documentation-readme.pdf", "35206-descriptioncitation.html"}
SUMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "haines_ag_sha256.json")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="work/crops/icpsr35206")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    meta = json.loads(get(f"{API}/datasets/:persistentId/?persistentId={DOI}"))
    sums = json.load(open(SUMS)) if os.path.exists(SUMS) else {}
    new = {}
    for f in meta["data"]["latestVersion"]["files"]:
        d, df = f.get("directoryLabel", ""), f["dataFile"]
        if not d.startswith("census_crosswalk/ICPSR_35206"):
            continue
        ds = d.rsplit("/", 1)[-1]
        name = df["filename"]
        if not ((ds in WANT and "Data" in name) or (ds in WANT and name.endswith("Codebook.pdf")) or name in EXTRA):
            continue
        # ingested .tab files: ask for the original upload format (Stata .dta / tab-delimited as deposited)
        orig = df.get("originalFileName") or name
        url = f"{API}/access/datafile/{df['id']}" + ("?format=original" if df.get("originalFileName") else "")
        path = os.path.join(a.out, orig)
        if not os.path.exists(path):
            data = get(url); open(path, "wb").write(data); time.sleep(1)
        h = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if orig in sums and sums[orig] != h:
            sys.exit(f"checksum mismatch for {orig}")
        new[orig] = h
        print(os.path.getsize(path), h[:16], path)
    if not os.path.exists(SUMS):
        json.dump(new, open(SUMS, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
