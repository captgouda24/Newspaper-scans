"""Pre-locate market reports for every issue of whole Chronicling America batches from LoC's bulk OCR files, with no
per-issue requests to loc.gov, and publish the result to Hugging Face.

  python3 -I scripts/markets/bulk_prelocate.py --index INDEX.tsv.gz --titles TITLES.json --batches B1 B2 ...
  python3 -I scripts/markets/bulk_prelocate.py --index ... --titles ... --states Kansas Nebraska Iowa Ohio Michigan

Why: the per-issue route needs one loc.gov JSON lookup per issue (limit 20 a minute) plus one OCR file per page, which
caps one machine at about 15 issues a minute. LoC also publishes each batch's OCR as one file
(https://chroniclingamerica.loc.gov/data/ocr/<batch>.tar.bz2: every page's ALTO, with the page image's file name).
One download covers thousands of issues. From the ALTO this script finds the market-like regions exactly as
prelocate.py does, and gives each page its IIIF image address, so readers can fetch zooms without the JSON lookup
too: the tar names pages only by lccn/date/edition/seq, so the image file comes from the batch's bag manifest (one more
request), matching the checksum of each ocr.xml to the batch's data/<lccn>/<reel>/<dateed>/<NNNN>.xml
(fix_bulk_iiif.assign). The ALTO <fileName> used before 2026-12-08 was usually a producer's internal path, not the file.

Output, per batch: market_local/bulk_regions/<batch>.jsonl.gz in the Hugging Face dataset captgouda24/newspaper-ads-data
(public domain OCR-derived data), one line per issue of our index:
  {"issue": "ML_<lccn>_<YYYYMMDD>e<ed>", "pages": [{"page_seq", "ocr", "candidates", "iiif_base", "ocr_words",
   "ocr_real_words", "ocr_clean", "ocr_digits", "ocr_q", "ocr_band", "ocr_langs"}], "regions": [...],
   "pages_without_ocr": [...]}
The ocr_* page fields (OCR quality, scripts/markets/ocr_quality.py, against the paper's language from
data/raw/ca_titles.csv) were added 2026-12-08; files made before then lack them.
Batches already uploaded are skipped. Progress: work/bulk/log.txt. The tar file is deleted after each batch.
"""
import argparse, collections, csv, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))   # for loc_rate; appended so scripts/queue.py cannot shadow the stdlib
import prelocate  # noqa: E402
import fix_bulk_iiif  # noqa: E402
import loc_rate  # noqa: E402

ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
URL = "https://chroniclingamerica.loc.gov/data/ocr/{}.tar.bz2"
UA = "newspaper-scans research (bulk OCR, one batch at a time; github.com/captgouda24/Newspaper-scans)"
WORK = ROOT / "work" / "bulk"


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(WORK / "log.txt", "a") as f:
        f.write(line + "\n")


def uploaded():
    from huggingface_hub import HfApi
    try:
        return {Path(f).name.removesuffix(".jsonl.gz") for f in HfApi().list_repo_files(REPO, repo_type="dataset")
                if f.startswith("market_local/bulk_regions/")}
    except Exception as e:
        log(f"could not list the HF dataset ({e}); assuming nothing uploaded")
        return set()


def want_by_batch(index, titles, states):
    T = json.load(open(titles)) if titles else {}
    out = collections.defaultdict(dict)       # batch -> {issue id: row}
    for r in csv.DictReader(gzip.open(index, "rt"), delimiter="\t"):
        if states and T.get(r["lccn"], {}).get("state") not in states:
            continue
        tid = f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
        out[r["batch"]][tid] = r
    return out


def awardee(batch):
    return batch.split("_")[0]


class LocBlocked(RuntimeError):
    """LoC answered 403 or 429 to repeated requests: this address is probably blocked; stop asking."""


def retry_after(headers_file):
    """Seconds from the last Retry-After header in a curl -D dump (0 if none or not a number)."""
    try:
        vals = [ln.split(":", 1)[1].strip() for ln in open(headers_file, errors="replace")
                if ln.lower().startswith("retry-after:")]
        return int(vals[-1]) if vals and vals[-1].isdigit() else 0
    except OSError:
        return 0


def download(url, dest, max_time=7200, tries=4):
    """curl one LoC file (paced by loc_rate, honest User-Agent). True when fetched. On HTTP 403/429 the whole machine
    pauses that service for max(Retry-After, 2 min); a second 403/429 raises LocBlocked."""
    hdr = WORK / "curl_headers.txt"
    blocks = 0
    for k in range(tries):
        loc_rate.wait(url)
        r = subprocess.run(["curl", "-sSL", "-A", UA, "--max-time", str(int(max(60, max_time))), "-D", str(hdr),
                            "-w", "%{http_code}", "-o", str(dest), url], capture_output=True, text=True)
        code = (r.stdout or "").strip()[-3:]
        if r.returncode == 0 and code == "200" and dest.exists():
            return True
        if code in ("403", "429"):
            pause = max(120, retry_after(hdr))
            loc_rate.backoff(url, pause)
            blocks += 1
            log(f"HTTP {code} from {url}; machine-wide pause {pause} s for that service")
            if dest.exists():
                dest.unlink()
            if blocks >= 2:
                raise LocBlocked(f"HTTP {code} twice from {url}")
            time.sleep(pause)
            continue
        log(f"download of {url} failed (curl exit {r.returncode}, HTTP {code or '?'}); retry {k + 1} of {tries}")
        time.sleep(60 * 2 ** k)
    return False


def on_hf(path):
    from huggingface_hub import HfApi
    try:
        return HfApi().file_exists(REPO, path, repo_type="dataset")
    except Exception as e:
        log(f"could not check {path} on HF ({e}); assuming absent")
        return False


def process(batch, issues, max_time=7200):
    """Pre-locate one batch; returns the number of our issues found in the bulk file, or None on failure.
    Raises LocBlocked when LoC refuses the download repeatedly. Never overwrites a file already on HF."""
    WORK.mkdir(parents=True, exist_ok=True)
    tf = WORK / f"{batch}.tar.bz2"
    t0 = time.time()
    # one request (it redirects to tile.loc.gov storage-services)
    if not download(URL.format(batch), tf, max_time):
        log(f"{batch}: download failed")
        return None
    mb = tf.stat().st_size / 1e6
    t_dl = time.time() - t0
    man = fix_bulk_iiif.manifest(batch)      # page -> image file (one request); None: addresses are resolved later
    hashes = {}
    pages = collections.defaultdict(dict)    # issue id -> {seq: (summary, regions)}
    tmp = WORK / "page.xml"
    with tarfile.open(tf, "r:bz2") as tar:
        for m in tar:
            mm = re.match(r"(\w+)/(\d{4})/(\d\d)/(\d\d)/ed-(\d+)/seq-(\d+)/ocr\.xml$", m.name)
            if not mm:
                continue
            lccn, y, mo, d, ed, seq = mm.groups()
            tid = f"ML_{lccn}_{y}{mo}{d}e{int(ed)}"
            if tid not in issues:
                continue
            raw = tar.extractfile(m).read()
            tmp.write_bytes(raw)
            seq = int(seq)
            if man:
                hashes[(tid, seq)] = hashlib.new(man[0], raw).hexdigest()
            p = {"page_id": f"{lccn}_{y}{mo}{d}_e{int(ed)}_s{seq:02d}", "page_seq": seq, "lccn": lccn}
            try:
                pg, rs = prelocate.page_regions(str(tmp), p)
            except Exception as e:
                pg, rs = {"page_seq": seq, "ocr": False, "note": f"OCR unreadable: {e}"}, []
            pages[tid][seq] = (pg, rs)
    tf.unlink()
    out = WORK / f"{batch}.jsonl.gz"
    n_reg = 0
    recs = []
    for tid, row in issues.items():
        got = pages.get(tid, {})
        n = int(row["n_pages"])
        pl, regs, no = [], [], []
        for s in range(1, n + 1):
            if s in got:
                pl.append(got[s][0]); regs += got[s][1]
                if not got[s][0].get("ocr"):
                    no.append(s)
            else:
                pl.append({"page_seq": s, "ocr": False, "note": "no OCR in the bulk file"}); no.append(s)
        n_reg += len(regs)
        recs.append({"issue": tid, "pages": pl, "regions": regs, "pages_without_ocr": no})
    if man:
        fixed, left, _ = fix_bulk_iiif.assign(batch, recs, hashes, man)
        log(f"{batch}: IIIF addresses for {fixed} pages, {left} without")
    with gzip.open(out, "wt") as f:
        for rec in recs:
            f.write(json.dumps(rec) + "\n")
    from huggingface_hub import HfApi
    dest = f"market_local/bulk_regions/{batch}.jsonl.gz"
    if on_hf(dest):      # another machine finished it while we worked: keep theirs (files are never overwritten)
        log(f"{batch}: {dest} appeared on HF while this run worked; not overwriting it")
        out.unlink()
        return sum(1 for t in issues if t in pages)
    for k in range(4):
        try:
            HfApi().upload_file(path_or_fileobj=str(out), path_in_repo=dest,
                                repo_id=REPO, repo_type="dataset", commit_message=f"bulk_regions: {batch}")
            repo_copy = Path(__file__).resolve().parents[2] / "data" / "markets" / "bulk_regions"
            repo_copy.mkdir(parents=True, exist_ok=True)     # the feeder reads this copy first: commit it to main
            shutil.copy(out, repo_copy / out.name)
            log(f"{batch}: also copied to data/markets/bulk_regions/ (commit and push it so collaborators need no HF CDN)")
            break
        except Exception as e:
            log(f"{batch}: upload failed ({e}); retrying")
            time.sleep(30 * 2 ** k)
    else:
        return None
    found = sum(1 for t in issues if t in pages)
    log(f"{batch}: {mb:.0f} MB in {t_dl:.0f} s; {found}/{len(issues)} issues in the bulk file; {n_reg} regions; "
        f"{time.time() - t0:.0f} s in all")
    out.unlink()
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", required=True)
    ap.add_argument("--titles", required=True)
    ap.add_argument("--states", nargs="*", default=None)
    ap.add_argument("--batches", nargs="*", default=None)
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    want = want_by_batch(a.index, a.titles, set(a.states) if a.states else None)
    done = uploaded()
    order = a.batches or sorted(want, key=lambda b: -len(want[b]))    # most issues first
    todo = [b for b in order if b in want and b not in done]
    log(f"{len(todo)} batches to do ({len(done)} already on HF), {sum(len(want[b]) for b in todo):,} issues")
    for b in todo:
        process(b, want[b])


if __name__ == "__main__":
    try:
        os.nice(19)   # background job: the reading run's queue commands are CPU-bound and must not starve (2026-12-08)
    except (AttributeError, OSError):
        pass
    main()
