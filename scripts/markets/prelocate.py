"""Pre-locate local market reports in one issue from LoC's OCR, so the model opens only small zooms (market_local).

python3 -I scripts/markets/prelocate.py PARAMS.json WORKDIR

- Looks up the issue's page images on loc.gov (one request, cached), fetches each page's ALTO OCR from tile.loc.gov
  (about 1 request per second; cached in WORKDIR/alto/), finds market-like blocks (locate.py + screen.py), and merges
  them into padded regions in page fractions.
- Writes WORKDIR/regions.json and a starting WORKDIR/out/issue.json (empty reports, screen summary).
- Prints one line: regions found, pages without OCR. If there are no regions and every page had OCR, the issue is
  finished as it stands: validate and run `done`.
Tested on 29 rural issues: same local rows as reading every page, at 38% of the cost (output/market_local_test).
"""
import json, os, re, sys, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "ads"))
import locate, screen                      # noqa: E402
import ocr_quality                         # noqa: E402  OCR quality score (language from data/raw/ca_titles.csv)
from fetch_page_tiles import page_service  # noqa: E402  (loc.gov issue lookup, cached in OUTDIR/_issues.json)
sys.path.append(os.path.join(HERE, ".."))  # appended: scripts/queue.py must not shadow Python's queue
import loc_rate                            # noqa: E402  shared per-machine limiter (scripts/loc_rate.py)

DIST = re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|"
                  r"milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? joseph|denver|cleveland|"
                  r"indianapolis|louisville|london", re.I)
_last = [0.0]


def fetch(url):
    for k in range(4):
        loc_rate.wait(url)
        r = subprocess.run(["curl", "-sL", "--max-time", "180", "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = r.stdout.rpartition(b"\n")
        loc_rate.note(url, int(code) if code.isdigit() else 0)     # LoC health (loc_rate.loc_down)
        if r.returncode == 0 and code == b"200" and body:
            return body
        if code in (b"429", b"403") or b"captcha" in body[:2000].lower():
            loc_rate.backoff(url)
        elif code == b"404":
            return None
        time.sleep(5 * 2 ** k)
    return None


def merge(boxes):
    out = []
    for b in sorted(boxes, key=lambda b: (b[0], b[1])):
        for m in out:
            if b[0] < m[2] and m[0] < b[2] and b[1] < m[3] + 0.02 and m[1] < b[3] + 0.02:
                m[:] = [min(m[0], b[0]), min(m[1], b[1]), max(m[2], b[2]), max(m[3], b[3])]
                break
        else:
            out.append(list(b))
    return out


def page_regions(fp, p, langs=None):
    """Market-like regions on one page from its ALTO file: (page summary, regions). Used here and by bulk_prelocate.py.
    The summary carries the page's OCR quality (ocr_quality.summary_fields: ocr_words, ocr_real_words, ocr_clean,
    ocr_digits, ocr_q, ocr_band, ocr_langs), checked against langs, else the page's "language", else the paper's
    language in data/raw/ca_titles.csv (by the page's lccn), else English."""
    cs = [c for c in locate.candidates(locate.lines(fp)) if screen.market_like(c)]
    boxes = [[max(0, c["bbox"][0] - 0.01), max(0, c["bbox"][1] - 0.04), min(1, c["bbox"][2] + 0.01), min(1, c["bbox"][3] + 0.04)]
             for c in cs]
    regions = []
    for b in merge(boxes):
        txt = " ".join(c["text"][:200] for c in cs if c["bbox"][0] >= b[0] - 0.02 and c["bbox"][1] >= b[1] - 0.02
                       and c["bbox"][2] <= b[2] + 0.02 and c["bbox"][3] <= b[3] + 0.02)
        regions.append(dict(page_id=p["page_id"], page_seq=p["page_seq"], box=[round(v, 3) for v in b],
                            ocr_hint=txt[:160], distant_hint=bool(DIST.search(txt))))
    lccn = p.get("lccn") or str(p.get("page_id", "")).split("_")[0]
    langs = langs or p.get("language") or ocr_quality.title_language(lccn) or None
    try:
        qf = ocr_quality.summary_fields(open(fp, "rb").read(), langs)
    except Exception as e:             # the quality score must never cost us the regions
        qf = dict(ocr_band=None, ocr_note=f"quality score failed: {e}")
    return dict(page_seq=p["page_seq"], ocr=True, candidates=len(cs), **qf), regions


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    P = json.load(open(sys.argv[1])); W = sys.argv[2]
    os.makedirs(os.path.join(W, "alto"), exist_ok=True); os.makedirs(os.path.join(W, "out"), exist_ok=True)
    regions, pages, no_ocr = [], [], []
    for p in P["pages"]:
        base, note = page_service(p, W)
        fp = os.path.join(W, "alto", p["page_id"] + ".xml")
        if base and not os.path.exists(fp):
            x = fetch("https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/") + ".xml")
            if x:
                open(fp, "wb").write(x)
        if not os.path.exists(fp):
            no_ocr.append(p["page_seq"]); pages.append(dict(page_seq=p["page_seq"], ocr=False, note=note)); continue
        try:
            pg, rs = page_regions(fp, p)
        except Exception as e:
            no_ocr.append(p["page_seq"]); pages.append(dict(page_seq=p["page_seq"], ocr=False, note=f"OCR unreadable: {e}")); continue
        pages.append(pg)
        regions += rs
    iid = P["task_id"]
    json.dump(dict(issue=iid, pages=pages, regions=regions, pages_without_ocr=no_ocr), open(os.path.join(W, "regions.json"), "w"), indent=1)
    out = os.path.join(W, "out", "issue.json")
    if not os.path.exists(out):
        json.dump({"schema": "market_local/v2", "issue": iid, "pages_checked": [], "reports": [],
                   "screen": {"regions": len(regions), "pages_without_ocr": no_ocr}, "notes": None}, open(out, "w"), indent=1)
    print(f"{iid}: {len(regions)} regions on pages {sorted({r['page_seq'] for r in regions})}; pages without OCR: {no_ocr or 'none'}"
          + ("  -> nothing to read: validate and finish" if not regions and not no_ocr else ""))


if __name__ == "__main__":
    main()
