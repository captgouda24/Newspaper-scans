"""Monthly-sample pilot from UNL's Nebraska Newspapers site (nebnewspapers.unl.edu, Open ONI) for titles that are NOT
in Chronicling America (Plattsmouth, Hemingford, ...). Output mirrors the CA market_local formats.

  python3 -I scripts/nebraska/unl_pilot.py --lccns sn84022825 sn94055309 [--max-issues N] [--pace 2.5] [--no-images]

Access basis (notes/nebraska_sources.md): the site publishes a IIIF Presentation API (newspapers.json, /lccn/<lccn>.json,
/lccn/<lccn>/<date>/ed-<n>.json), per-page ALTO (ocr.xml) and a IIIF Image API (level 2); robots.txt disallows only
/data/; no terms of use restrict reuse. Pages are public domain. We fetch politely: one request at a time, --pace
seconds apart, a generic research User-Agent, and we stop at the first 403/429 or CAPTCHA.

Per title (lccn):
 1. /lccn/<lccn>.json -> issue list; sample = first issue (lowest edition) of every calendar month, years <= 1922.
 2. per sampled issue: issue manifest -> pages (IIIF service, ocr.xml); per page: ALTO -> market-like regions with the
    project's own finder (scripts/markets/prelocate.page_regions, read-only import) + plain text.
 3. pages with a candidate region (else, if the issue has pages without OCR, those pages) -> JPEG via IIIF at 75% of
    full linear size (pct:75), as scripts/markets/bulk_images.py stores CA market pages.
Writes (resumable; done issues are skipped):
  work/nebraska/unl/<lccn>/regions.jsonl      one line per issue, bulk_regions schema (+ iiif_base per page)
  work/nebraska/unl/<lccn>/text.jsonl         one line per page: issue, page_seq, text (from ALTO)
  work/nebraska/unl/<lccn>/images/<file>.jpg  market pages; manifest.jsonl in bulk_images.py's schema
Packing and upload: --pack makes <lccn>.tar (manifest.jsonl + JPEGs), regions/text .jsonl.gz, for HF + git.
"""
import argparse, gzip, json, os, re, subprocess, sys, tarfile, time, urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
import prelocate  # noqa: E402  (read-only use of the project's region finder)

ROOT = Path(HERE).parents[1]
BASE = "https://nebnewspapers.unl.edu"
UA = "research-client/1.0 (historical newspaper price study; polite, one request at a time)"
WORK = ROOT / "work" / "nebraska" / "unl"
_last = [0.0]
CZECH = {"sn95069354", "sn96080292", "sn99067057"}   # Přítel lidu, Wilberské listy, Ozvěna západu
# Czech market words (accents folded): the project's finder (locate.py) knows only English commodity names
CZ_COMM = re.compile(r"\b(psenic\w*|zit\w*|kukuric\w*|oves|ovsa|jecmen\w*|mouk\w*|seno|sena|maslo|masla|vejce|"
                     r"vajec|brambor\w*|vepr\w*|prasat\w*|dobyt\w*|krav\w*|volu|tele\w*|drubez\w*|slepic\w*|kur(?:e|ata|at|ete|ata)\w*|kurat\w*|"
                     r"sadlo|sadla|vlna|vlny|len|lnu|jatecn\w*)\b", re.I)
CZ_HEAD = re.compile(r"\b(trh\w*|trzn\w*|ceny|cena|zpravy\s+trzni)\b", re.I)


def fold(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def czech_market_page(text):
    """(is_market, n_priced, has_heading): a Czech market report lists several commodities each followed by a price,
    usually per "libra"/"lb"/"bu.". Priced = commodity word with a number within the next 25 characters (distinct
    stems); units = price units ("libra", "100 lb", "bu", "bušl", "centu") on the page."""
    t = fold(text)
    priced = {m.group(1).lower()[:4] for m in CZ_COMM.finditer(t) if re.search(r"\d", t[m.end():m.end() + 25])}
    units = len(re.findall(r"\b(libr[auy]|lb|bu|busl\w*|centu)\b", t, re.I))
    head = bool(CZ_HEAD.search(t))
    ok = len(priced) >= 4 or (len(priced) >= 2 and (head or units >= 3))
    return ok, len(priced), head


class Blocked(Exception):
    pass


def get(url, pace, binary=False, tries=3):
    for k in range(tries):
        dt = pace - (time.time() - _last[0])
        if dt > 0:
            time.sleep(dt)
        _last[0] = time.time()
        r = subprocess.run(["curl", "-sL", "--max-time", "180", "-A", UA, "-w", "\n%{http_code}", url],
                           capture_output=True)
        body, _, code = r.stdout.rpartition(b"\n")
        if r.returncode == 0 and code == b"200" and body:
            if b"captcha" in body[:3000].lower() or b"challenge-platform" in body[:3000]:
                raise Blocked(f"challenge page at {url}")
            return body
        if code in (b"403", b"429"):
            raise Blocked(f"HTTP {code.decode()} at {url}")
        if code == b"404":
            return None
        time.sleep(10 * 2 ** k)
    return None


def alto_text(raw):
    root = ET.fromstring(raw)
    out = []
    for tl in root.iter():
        if tl.tag.endswith("TextLine"):
            out.append(" ".join(s.get("CONTENT", "") for s in tl if s.tag.endswith("String")))
    return "\n".join(out)


def sample(lccn, pace):
    t = json.loads(get(f"{BASE}/lccn/{lccn}.json", pace))
    by_month = {}
    for m in t.get("manifests", []):
        url = m["@id"]
        mm = re.search(r"/(\d{4})-(\d\d)-(\d\d)/ed-(\d+)\.json$", url)
        if not mm or int(mm.group(1)) > 1922:
            continue
        key = mm.group(1) + mm.group(2)
        cand = (mm.group(1) + mm.group(2) + mm.group(3), int(mm.group(4)), url)
        if key not in by_month or cand < by_month[key]:
            by_month[key] = cand
    return t.get("label", lccn), sorted(by_month.values())


def run_title(lccn, a):
    d = WORK / lccn
    (d / "images").mkdir(parents=True, exist_ok=True)
    done = set()
    if (d / "regions.jsonl").exists():
        done = {json.loads(l)["issue"] for l in open(d / "regions.jsonl")}
    label, issues = sample(lccn, a.pace)
    print(f"{lccn} {label}: {len(issues)} sample issues, {len(done)} done", flush=True)
    n_new = 0
    for ymd, ed, murl in issues:
        tid = f"ML_{lccn}_{ymd}e{ed}"
        if tid in done:
            continue
        if a.max_issues and n_new >= a.max_issues:
            break
        body = get(murl, a.pace)
        try:
            man = json.loads(body) if body else None
        except ValueError:
            man = None
        if not man or not man.get("sequences"):
            print(f"{tid}: issue manifest missing or unreadable; skipped", flush=True)
            with open(d / "skipped.txt", "a") as f:
                f.write(tid + "\n")
            continue
        canv = man["sequences"][0]["canvases"]
        pages, regs, no_ocr, texts = [], [], [], []
        iiif = {}
        for s, c in enumerate(canv, 1):
            if not c.get("images"):          # a page UNL lists without an image (missing from the film)
                pages.append({"page_seq": s, "ocr": False, "note": "no image on UNL"})
                continue
            svc = c["images"][0]["resource"]["service"]["@id"]
            iiif[s] = (svc, c.get("width"), c.get("height"))
            ocr_url = next((x["@id"] for x in c.get("seeAlso", []) + c["images"][0].get("seeAlso", []) if x["@id"].endswith("ocr.xml")), None)
            raw = get(ocr_url, a.pace) if ocr_url else None
            if not raw:
                pages.append({"page_seq": s, "ocr": False, "note": "no OCR on UNL", "iiif_base": svc}); no_ocr.append(s)
                continue
            tmp = d / "page.xml"
            tmp.write_bytes(raw)
            p = {"page_id": f"{lccn}_{ymd}_e{ed}_s{s:02d}", "page_seq": s, "lccn": lccn}
            try:
                pg, rs = prelocate.page_regions(str(tmp), p, langs=a.langs or ("cs" if lccn in CZECH else None))
                texts.append({"issue": tid, "page_seq": s, "text": alto_text(raw)})
                if lccn in CZECH:
                    ok, nc, hd = czech_market_page(texts[-1]["text"])
                    pg["cz_commodities"], pg["cz_heading"] = nc, hd
                    if ok and not rs:      # whole page as the region: the Czech screen has no boxes
                        rs = [dict(page_id=p["page_id"], page_seq=s, box=[0, 0, 1, 1],
                                   ocr_hint=f"czech screen: {nc} commodity words, heading={hd}", distant_hint=False,
                                   czech_screen=True)]
            except Exception as e:
                pg, rs = {"page_seq": s, "ocr": False, "note": f"OCR unreadable: {e}"}, []
                no_ocr.append(s)
            pg["iiif_base"] = svc
            pages.append(pg); regs += rs
        # market pages -> JPEG at 75% linear size (the CA store's scale)
        want = sorted({r["page_seq"] for r in regs}) or no_ocr
        img_pages = []
        if not a.no_images:
            for s in want:
                svc, w, h = iiif[s]
                src = f"{svc}/full/pct:75/0/default.jpg"
                body = get(src, a.pace, binary=True)
                if not body:
                    continue
                fn = f"{lccn}_{ymd}_e{ed}_s{s:02d}.jpg"
                (d / "images" / fn).write_bytes(body)
                img_pages.append({"page_seq": s, "file": fn,
                                  "width": round(w * 0.75) if w else None, "height": round(h * 0.75) if h else None,
                                  "bytes": len(body), "src_url": src, "src_bytes": None,
                                  "regions": [r["box"] for r in regs if r["page_seq"] == s]})
        rec = {"issue": tid, "pages": pages, "regions": regs, "pages_without_ocr": no_ocr}
        mrec = {"issue": tid, "rank": 0, "lccn": lccn, "date": f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}", "edition": ed,
                "n_pages": len(canv), "note": "" if regs else ("no candidate region; pages without OCR" if no_ocr else
                                                                "no candidate region"),
                "source": "nebnewspapers.unl.edu", "pages": img_pages}
        with open(d / "text.jsonl", "a") as f:
            for t in texts:
                f.write(json.dumps(t, ensure_ascii=False) + "\n")
        with open(d / "manifest.jsonl", "a") as f:
            f.write(json.dumps(mrec) + "\n")
        with open(d / "regions.jsonl", "a") as f:       # written last: marks the issue done
            f.write(json.dumps(rec) + "\n")
        n_new += 1
        print(f"{tid}: {len(canv)} pages, {len(regs)} regions, {len(img_pages)} images "
              f"{sum(p['bytes'] for p in img_pages) / 1e6:.1f} MB", flush=True)
    (d / "page.xml").unlink(missing_ok=True)


def pack(lccn):
    d = WORK / lccn
    out = WORK / "_packed"
    out.mkdir(exist_ok=True)
    for name in ("regions", "text", "manifest"):
        with open(d / f"{name}.jsonl", "rb") as f, gzip.open(out / f"{lccn}.{name}.jsonl.gz", "wb") as g:
            g.write(f.read())
    with tarfile.open(out / f"{lccn}.tar", "w") as t:
        t.add(d / "manifest.jsonl", arcname="manifest.jsonl")
        for l in open(d / "manifest.jsonl"):
            for p in json.loads(l)["pages"]:
                t.add(d / "images" / p["file"], arcname=p["file"])
    print("packed", lccn, (out / f"{lccn}.tar").stat().st_size / 1e6, "MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lccns", nargs="+", required=True)
    ap.add_argument("--max-issues", type=int, default=0)
    ap.add_argument("--pace", type=float, default=2.5)
    ap.add_argument("--langs", default=None)
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--pack", action="store_true")
    a = ap.parse_args()
    for lccn in a.lccns:
        if a.pack:
            pack(lccn)
            continue
        try:
            run_title(lccn, a)
        except Blocked as e:
            print(f"STOPPED: {e}", flush=True)
            sys.exit(75)


if __name__ == "__main__":
    main()
