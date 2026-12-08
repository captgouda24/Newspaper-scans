"""Give every page of the bulk_regions files its exact IIIF image address, matched through the batch's BagIt manifest.

  python3 -I scripts/markets/fix_bulk_iiif.py                    # every data/markets/bulk_regions/*.jsonl.gz
  python3 -I scripts/markets/fix_bulk_iiif.py --batches khi_douglas_ver01 --upload   # also re-upload to HF
  python3 -I scripts/markets/fix_bulk_iiif.py --check 20         # fetch info.json of 20 random pages

Why: bulk_prelocate.py (before 2026-12-08) built each page's `iiif_base` from the ALTO <fileName>, which in most
batches is a producer's internal path (":mnt:...:ocr:0605", ":tmp:tmp7v5qqsg9:0139", often from another batch) or
missing, so the address 404s and feeder.py falls back to the slow loc.gov JSON lookup per issue.

How: the bulk OCR tar (chroniclingamerica.loc.gov/data/ocr/<batch>.tar.bz2) names pages only lccn/date/ed-N/seq-N,
not by image file. But each of its ocr.xml files is byte-identical to the batch's data/<lccn>/<reel>/<dateed>/<NNNN>.xml,
and the batch's bag manifest (manifest-md5.txt: one request) lists that file's checksum. So the checksum of the tar's
seq-N/ocr.xml names the exact page file, and the jp2 of the same name is the page image. (Sorting the issue folder's
file names is NOT enough: in about 4% of issues the METS page order differs from the file-name order.) Pages with no
OCR in the tar are taken from the issue METS (one storage-services request per such issue), or, when exactly one
file of the issue folder is left over, that file. Every LoC request goes through scripts/loc_rate.py.

Cost per batch with bad addresses: one manifest request plus one bulk OCR download (streamed, not stored), as in
bulk_prelocate.py. bulk_prelocate.py now calls assign() itself, so new batches come out right.

Idempotent: files whose pages all have well-formed addresses are skipped without any request, so simply rerun it when
batch files made by old bulk_prelocate processes arrive. Manifests are cached in work/bulk/manifests/.
"""
import argparse, collections, gzip, hashlib, json, os, random, re, subprocess, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))   # for loc_rate; appended so scripts/queue.py cannot shadow the stdlib
import loc_rate  # noqa: E402

ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
LOCAL = ROOT / "data" / "markets" / "bulk_regions"
CACHE = ROOT / "work" / "bulk" / "manifests"
OCR_URL = "https://chroniclingamerica.loc.gov/data/ocr/{}.tar.bz2"
TILE = "https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{f}"
CA = "https://chroniclingamerica.loc.gov/data/batches/{b}/{f}"
UA = "newspaper-scans research (IIIF address repair, one batch at a time; github.com/captgouda24/Newspaper-scans)"
IIIF = "https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{b}:{path}"
GOOD_IIIF = re.compile(r"service:ndnp:[a-z]+:batch_[a-z0-9_]+:data:[a-z0-9]+:[0-9a-z]+:\d{10}:\d{4}$", re.I)
SEQ = re.compile(r"(\w+)/(\d{4})/(\d\d)/(\d\d)/ed-(\d+)/seq-(\d+)/ocr\.xml$")


def good(url):
    return bool(GOOD_IIIF.search(url or ""))


def tid_of(lccn, y, mo, d, ed):
    return f"ML_{lccn}_{y}{mo}{d}e{int(ed)}"


def _get_text(url):
    import requests
    for k in range(5):
        loc_rate.wait(url)
        try:
            r = requests.get(url, timeout=(30, 300), headers={"User-Agent": UA})
            if r.status_code == 404:
                return None
            if r.status_code == 429 or "text/html" in r.headers.get("content-type", ""):
                loc_rate.backoff(url, 120 * 2 ** k)
                continue
            r.raise_for_status()
            return r.text
        except Exception as e:
            print(f"  {url}: {e}; retrying", flush=True)
            time.sleep(10 * 2 ** k)
    return None


def manifest(batch):
    """(hash algorithm, {checksum: 'data/lccn/reel/dateed/NNNN.xml'}, {'data/lccn/reel/dateed': sorted jp2 names})
    from the batch's bag manifest (cached in work/bulk/manifests/), or None."""
    aw = batch.split("_")[0]
    cf = CACHE / f"{batch}.manifest.gz"
    txt = algo = None
    if cf.exists():
        algo, txt = gzip.open(cf, "rt").read().split("\n", 1)
    else:
        for algo in ("md5", "sha1", "sha256", "sha512"):
            f = f"manifest-{algo}.txt"
            txt = _get_text(TILE.format(aw=aw, b=batch, f=f)) or _get_text(CA.format(b=batch, f=f))
            if txt and ".jp2" in txt:      # some batches' md5 manifest lists only the METS files
                CACHE.mkdir(parents=True, exist_ok=True)
                with gzip.open(cf, "wt") as g:
                    g.write(algo + "\n" + txt)
                break
        else:
            return None
    xml, jp2 = {}, collections.defaultdict(list)
    for line in txt.splitlines():
        m = re.match(r"([0-9a-f]+)\s+\*?(data/[^/\s]+/[^/\s]+/\d{10})/([^/\s]+)$", line.strip())
        if not m:
            continue
        h, d, name = m.groups()
        if name.endswith(".jp2"):
            jp2[d].append(name)
        elif re.fullmatch(r"\d{4}\.xml", name):
            xml[h] = f"{d}/{name}"
    return algo, xml, {d: sorted(v) for d, v in jp2.items()}


def ocr_hashes(batch, want, algo):
    """{(issue id, seq): checksum of the bulk tar's ocr.xml} for issues in `want`, streaming the bulk OCR download."""
    url = OCR_URL.format(batch)
    for k in range(4):
        out = {}
        loc_rate.wait(url)
        # bzip2 -dc, not Python's "r|bz2": these files are multi-stream (parallel bzip2), and Python's streaming
        # decompressor stops after the first stream
        c = subprocess.Popen(["curl", "-sfL", "-A", UA, "--max-time", "7200", url], stdout=subprocess.PIPE)
        p = subprocess.Popen(["bzip2", "-dc"], stdin=c.stdout, stdout=subprocess.PIPE)
        c.stdout.close()
        try:
            with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
                for m in tar:
                    mm = SEQ.match(m.name)
                    if not mm or not m.isfile():
                        continue
                    lccn, y, mo, d, ed, seq = mm.groups()
                    tid = tid_of(lccn, y, mo, d, ed)
                    if tid in want:
                        out[(tid, int(seq))] = hashlib.new(algo, tar.extractfile(m).read()).hexdigest()
            if p.wait() == 0 and c.wait() == 0:
                return out
            print(f"  {batch}: bulk OCR download failed (curl {c.returncode}, bzip2 {p.returncode})", flush=True)
        except Exception as e:
            print(f"  {batch}: bulk OCR read failed ({e})", flush=True)
        p.kill(); c.kill()
        time.sleep(60 * 2 ** k)
    return None


def mets_order(batch, d):
    """jp2 names in page order from the issue METS (data/lccn/reel/dateed/dateed.xml), or None."""
    import xml.etree.ElementTree as ET
    x = _get_text(TILE.format(aw=batch.split("_")[0], b=batch, f=f"{d}/{d.rsplit('/', 1)[1]}.xml"))
    time.sleep(0.5)            # gentle: a live run shares the storage-services limit
    if not x:
        return None
    try:
        root = ET.fromstring(x.encode())
    except ET.ParseError:
        return None
    M, X = "{http://www.loc.gov/METS/}", "{http://www.w3.org/1999/xlink}"
    href = {f.get("ID"): (f.find(M + "FLocat").get(X + "href") or "").rsplit("/", 1)[-1]
            for f in root.iter(M + "file") if f.find(M + "FLocat") is not None}
    order = []
    for div in root.iter(M + "div"):
        if (div.get("TYPE") or "").endswith("page"):
            jp = [href.get(p.get("FILEID"), "") for p in div.findall(M + "fptr")]
            jp = [h for h in jp if h.lower().endswith(".jp2")]
            order.append(jp[0] if jp else None)
    return order or None


def assign(batch, recs, hashes, man):
    """Set iiif_base on the pages of `recs` (bulk_regions records, changed in place) from the bulk tar's ocr.xml
    checksums `hashes` ({(issue, seq): checksum}) and the bag manifest `man`. A checksum match is authoritative; a page
    without one keeps a well-formed address it has, else gets the issue folder's one left-over file, else its file from
    the issue METS. Returns (pages set, pages left without a good address, well-formed addresses that were wrong)."""
    algo, xml, jp2 = man
    aw = batch.split("_")[0]
    url = lambda d, name: IIIF.format(aw=aw, b=batch, path=f"{d}/{name}".replace("/", ":")).removesuffix(".jp2")
    done = left = wrong = 0
    for r in recs:
        todo, used, dirs = [], set(), set()
        for p in r["pages"]:
            path = xml.get(hashes.get((r["issue"], p["page_seq"]), ""))
            name = path.rsplit("/", 1)[1].replace(".xml", ".jp2") if path else ""
            if path and name in jp2.get(path.rsplit("/", 1)[0], ()):
                d = path.rsplit("/", 1)[0]
                dirs.add(d)
                used.add(name)
                u = url(d, name)
                if p.get("iiif_base") != u:
                    wrong += good(p.get("iiif_base"))
                    p["iiif_base"] = u
                    done += 1
            elif good(p.get("iiif_base")):
                used.add(p["iiif_base"].rsplit(":", 1)[1] + ".jp2")
            else:
                todo.append(p)
        if not todo:
            continue
        if not dirs:            # no page matched: find the folder from the issue id
            lccn, ymd, ed = re.fullmatch(r"ML_(\w+?)_(\d{8})e(\d+)", r["issue"].removesuffix("_R")).groups()
            dirs = {d for d in jp2 if d.split("/")[1] == lccn and d.endswith(f"/{ymd}{int(ed):02d}")}
        if len(dirs) != 1:
            left += len(todo)
            continue
        d = dirs.pop()
        rest = [n for n in jp2.get(d, []) if n not in used]
        if len(todo) == 1 and len(rest) == 1:
            todo[0]["iiif_base"] = url(d, rest[0])
            done += 1
            continue
        order = mets_order(batch, d)
        for p in todo:
            s = p["page_seq"]
            if order and s <= len(order) and order[s - 1]:
                p["iiif_base"] = url(d, order[s - 1])
                done += 1
            else:
                left += 1
    return done, left, wrong


def fix_file(path):
    batch = path.name.removesuffix(".jsonl.gz")
    recs = [json.loads(l) for l in gzip.open(path, "rt", encoding="utf-8")]
    pages = sum(len(r["pages"]) for r in recs)
    bad = [r for r in recs if any(not good(p.get("iiif_base")) for p in r["pages"])]
    if not bad:
        return 0, 0, pages
    man = manifest(batch)
    hashes = ocr_hashes(batch, {r["issue"] for r in bad}, man[0]) if man else None
    if not hashes:
        print(f"{batch}: no manifest or bulk OCR; left as it is", flush=True)
        return 0, sum(1 for r in bad for p in r["pages"] if not good(p.get("iiif_base"))), pages
    done, left, wrong = assign(batch, bad, hashes, man)
    if wrong:
        print(f"{batch}: {wrong} well-formed addresses pointed at the wrong file (corrected)", flush=True)
    if done:
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r) + "\n")
        tmp.replace(path)
    return done, left, pages


def check(n, seed=1):
    """Fetch info.json for n random pages across the local files; print the status of each."""
    import requests
    rnd = random.Random(seed)
    files = sorted(LOCAL.glob("*.jsonl.gz"))
    ok = 0
    for k in range(n):
        f = files[rnd.randrange(len(files))]
        recs = [json.loads(l) for l in gzip.open(f, "rt", encoding="utf-8")]
        r = rnd.choice(recs)
        p = rnd.choice(r["pages"])
        url = (p.get("iiif_base") or "") + "/info.json"
        loc_rate.wait(url)
        try:
            st = requests.get(url, timeout=60, headers={"User-Agent": UA}).status_code
        except Exception as e:
            st = str(e)[:40]
        ok += st == 200
        print(st, r["issue"], p["page_seq"], p.get("iiif_base"), flush=True)
    print(f"{ok}/{n} info.json requests returned 200")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batches", nargs="*", default=None)
    ap.add_argument("--upload", action="store_true", help="re-upload repaired files to HF (same paths)")
    ap.add_argument("--check", type=int, default=0, help="only fetch info.json of N random pages")
    a = ap.parse_args()
    if a.check:
        return check(a.check)
    files = [LOCAL / f"{b}.jsonl.gz" for b in a.batches] if a.batches else sorted(LOCAL.glob("*.jsonl.gz"))
    tf = tl = tp = 0
    for p in files:
        t0 = time.time()
        fixed, left, pages = fix_file(p)
        tf, tl, tp = tf + fixed, tl + left, tp + pages
        print(f"{p.name}: {pages} pages, {fixed} repaired, {left} still without an address "
              f"({time.time() - t0:.0f} s)", flush=True)
        if fixed and a.upload:
            from huggingface_hub import HfApi
            for k in range(4):
                try:
                    HfApi().upload_file(path_or_fileobj=str(p), path_in_repo=f"market_local/bulk_regions/{p.name}",
                                        repo_id=REPO, repo_type="dataset",
                                        commit_message=f"bulk_regions: {p.name}: exact IIIF addresses (bag manifest)")
                    break
                except Exception as e:
                    print(f"upload failed ({e}); retrying", flush=True)
                    time.sleep(30 * 2 ** k)
    print(f"total: {tp} pages, {tf} repaired, {tl} still without an address")


if __name__ == "__main__":
    main()
