#!/usr/bin/env python3
"""Download the Ord Quiz (Ord, Valley County, NE) PDFs for 1870-1922 from the Ord Township Library archive page
and store them in the PRIVATE Hugging Face dataset captgouda24/newspaper-scans-data (reuse terms unstated, so not the
public newspaper-ads-data). Owner approved 2026-12-13; see notes/ord_quiz.md.

Polite: one file at a time, >= 3 s between requests, honest User-Agent; stops on 403/429.
Each file: download -> sha256 -> pdftotext (page-separated, kept locally for the assessment) -> batch upload to HF
-> verify remote size + LFS sha256 -> delete the local PDF. Writes data/sources/ord_quiz_files.csv.

usage: nice -n 19 python3 scripts/portal/ord_quiz_fetch.py --work DIR [--batch 8] [--limit N]
HF path: ord_quiz/<year>/<year>_<mm>.pdf; whole-year files (1895-1897) -> ord_quiz/<year>/<year>_year.pdf.
"""
import argparse, csv, hashlib, html, os, re, subprocess, sys, time, urllib.parse
from datetime import datetime, timezone

import requests
from huggingface_hub import HfApi, CommitOperationAdd

PAGE = "https://ordlibrary.org/ord-quiz-archives-2/"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
REPO = "captgouda24/newspaper-scans-data"
GAP = 3.5
FIELDS = ["year", "month", "source_url", "hf_path", "http_status", "bytes", "sha256", "pages", "retrieved_utc"]


def links(sess):
    r = sess.get(PAGE, timeout=60)
    r.raise_for_status()
    out = []
    for u in sorted(set(html.unescape(x) for x in re.findall(r'href="([^"]*ordquiz/[^"]*\.pdf)"', r.text))):
        m = re.search(r"ordquiz/(\d{4})/\1(?:(?: |%20)(\d{2}))?\.pdf$", u)
        if not m:
            print("skip unparsed link", u); continue
        y = int(m.group(1))
        if 1870 <= y <= 1922:
            out.append((y, m.group(2) or "year", urllib.parse.quote(urllib.parse.unquote(u), safe=":/")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--csv", default="data/sources/ord_quiz_files.csv")
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    pdfdir, txtdir = os.path.join(a.work, "pdf"), os.path.join(a.work, "text")
    os.makedirs(pdfdir, exist_ok=True); os.makedirs(txtdir, exist_ok=True)
    done = {}
    if os.path.exists(a.csv):
        done = {r["source_url"]: r for r in csv.DictReader(open(a.csv))}
    sess = requests.Session(); sess.headers["User-Agent"] = UA
    api = HfApi(token="dummy")
    todo = [l for l in links(sess) if l[2] not in done]
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(todo)} to fetch ({len(done)} already recorded)", flush=True)
    pending = []

    def save():
        os.makedirs(os.path.dirname(a.csv) or ".", exist_ok=True)
        rows = sorted(done.values(), key=lambda r: (r["year"], r["month"]))
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, FIELDS); w.writeheader(); w.writerows(rows)

    def flush():
        if not pending:
            return
        ops = [CommitOperationAdd(path_in_repo=r["hf_path"], path_or_fileobj=p) for p, r in pending]
        api.create_commit(REPO, repo_type="dataset", operations=ops,
                          commit_message=f"Ord Quiz PDFs: {', '.join(r['hf_path'].split('/')[-1] for _, r in pending)}")
        info = {i.path: i for i in api.get_paths_info(REPO, [r["hf_path"] for _, r in pending], repo_type="dataset")}
        for p, r in pending:
            i = info.get(r["hf_path"])
            ok = i is not None and i.size == int(r["bytes"]) and (i.lfs is None or i.lfs.sha256 == r["sha256"])
            if not ok:
                sys.exit(f"HF verify failed for {r['hf_path']}; local copy kept at {p}")
            os.remove(p)
            done[r["source_url"]] = r
        print(f"uploaded+verified {len(pending)}; deleted local copies", flush=True)
        pending.clear(); save()

    last = 0.0
    for y, mm, url in todo:
        time.sleep(max(0, last + GAP - time.time()))
        last = time.time()
        r = sess.get(url, timeout=300, stream=True)
        st = r.status_code
        if st in (403, 429) or st >= 500:
            flush(); save()
            sys.exit(f"STOP: HTTP {st} for {url} (site may object); nothing more fetched")
        hf = f"ord_quiz/{y}/{y}_{mm}.pdf"
        row = dict(year=str(y), month=mm, source_url=url, hf_path="", http_status=str(st), bytes="", sha256="", pages="",
                   retrieved_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        if st != 200 or not r.headers.get("content-type", "").startswith("application/pdf"):
            r.close(); print(f"{y}-{mm}: HTTP {st} {r.headers.get('content-type')}", flush=True)
            done[url] = row; save(); continue
        p = os.path.join(pdfdir, f"{y}_{mm}.pdf")
        h = hashlib.sha256(); n = 0
        with open(p, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk); h.update(chunk); n += len(chunk)
        last = time.time()
        pages = ""
        try:
            info = subprocess.run(["pdfinfo", p], capture_output=True, text=True).stdout
            pages = re.search(r"Pages:\s+(\d+)", info).group(1)
            subprocess.run(["pdftotext", "-layout", p, os.path.join(txtdir, f"{y}_{mm}.txt")], check=False)
        except Exception as e:
            print("pdf read problem", p, e)
        row.update(hf_path=hf, bytes=str(n), sha256=h.hexdigest(), pages=pages)
        print(f"{y}-{mm}: {n/1e6:.1f} MB, {pages} pages", flush=True)
        pending.append((p, row))
        if len(pending) >= a.batch:
            flush()
    flush(); save()
    print("done", flush=True)


if __name__ == "__main__":
    main()
