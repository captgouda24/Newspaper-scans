"""LoC OCR text of every zoom of the transcription eval set (the OCR-text-only alternative to sending images).

  python3 -I scripts/markets/local_llm/ocr_text.py [--force] [--ids ID,ID]

For each eval issue with zooms.json: fetch the ALTO OCR of each zoom's page from tile.loc.gov (shared rate limiter
scripts/loc_rate.py via prelocate.fetch; page IIIF bases come from the issue lookup the zoom fetch already cached in
work/local_llm/eval/<id>/pages/_issues.json, so no extra loc.gov JSON request), keep the words whose centre lies in
the zoom box, and rebuild printed lines:
  - words grouped by ALTO TextLine (fragments);
  - the page's printed columns found from its body-text TextBlocks (page_columns), each fragment assigned to the
    column holding its centre (so text of a neighbouring column caught at the zoom's edge is never interleaved);
  - fragments on the same printed row of the same column joined left to right (a table's price column is often a
    separate TextLine/TextBlock);
  - columns read left to right, each top to bottom (headlines wider than 1.5 columns before the column they top).
Writes data/markets/local_llm_eval/ocr_text/<id>.json:
  {"zooms": {"1": {"text", "page_seq", "page_id", "box", "n_words", "mean_wc", "q", "real_word_share",
                   "clean_token_share", "digit_token_share"}, ...},
   "issue": {"n_words", "mean_wc", "q", "band", "ref_price_hit", "ref_commodity_hit", "ref_rows"}}
OCR quality: mean_wc = mean ALTO word confidence; about 1/3 of these pages carry WC="1.0" on every word (no
information, see scripts/markets/ocr_quality.py), the rest real values from the batch's OCR vendor. q = ocr_quality's dictionary share (relative to the language ceiling) x clean-token share, WITHOUT the page
word-count scaling (a zoom has 50-500 words). band: good q>=0.6, fair 0.4-0.6, poor <0.4 (zoom-level thresholds,
lower than the page ones because price tables are full of numbers and abbreviations).
ref_price_hit / ref_commodity_hit (reference-aware, positive issues only): share of the reference local rows whose
normalised price_text / commodity_text appears in the normalised OCR text of the zooms on that row's page; an upper
bound on what a text-only reader could transcribe exactly.
ALTO files are cached in work/local_llm/alto/ (not committed; re-fetchable).
"""
import argparse, html, json, os, re, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "ads"))
sys.path.append(str(ROOT / "scripts"))
import prelocate                             # noqa: E402  fetch() with the shared LoC limiter
import ocr_quality                           # noqa: E402
from fetch_page_tiles import page_service    # noqa: E402

EVAL = ROOT / "data" / "markets" / "local_llm_eval"
ISSUES = EVAL / "issues"
OUT = EVAL / "ocr_text"
IMG = ROOT / "work" / "local_llm" / "eval"
ALTO = ROOT / "work" / "local_llm" / "alto"
GOOD_Q, FAIR_Q = 0.6, 0.4

_ATTR = re.compile(r'(\w+)="([^"]*)"')


def alto_path(p, tid):
    fp = ALTO / f"{p['page_id']}.xml"
    if fp.exists() and fp.stat().st_size > 0:
        return fp
    W = IMG / tid / "pages"
    W.mkdir(parents=True, exist_ok=True)
    base, note = page_service(p, str(W))
    if not base:
        return None
    x = prelocate.fetch("https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/") + ".xml")
    if not x:
        return None
    ALTO.mkdir(parents=True, exist_ok=True)
    fp.write_bytes(x)
    return fp


def parse_alto(fp):
    """Page TextLines: list of dict(words=[(x0,y0,x1,y1,text,wc)], bx0, bx1) in page fractions."""
    x = fp.read_text(encoding="utf-8", errors="replace")
    pg = dict(_ATTR.findall(re.search(r"<Page [^>]*>", x).group(0)))
    W, H = float(pg["WIDTH"]), float(pg["HEIGHT"])
    lines = []
    for blk in re.finditer(r"<TextBlock\b([^>]*)>(.*?)</TextBlock>", x, re.S):
        b = dict(_ATTR.findall(blk.group(1)))
        bx0 = float(b.get("HPOS", 0)) / W; bx1 = (float(b.get("HPOS", 0)) + float(b.get("WIDTH", 0))) / W
        bid = b.get("ID", str(len(lines)))
        for ln in re.finditer(r"<TextLine\b[^>]*>(.*?)</TextLine>", blk.group(2), re.S):
            ws = []
            for s in re.finditer(r"<String\b([^>]*)/?>", ln.group(1)):
                a = dict(_ATTR.findall(s.group(1)))
                t = html.unescape(a.get("CONTENT", "")).strip()
                if not t:
                    continue
                h, v = float(a.get("HPOS", 0)), float(a.get("VPOS", 0))
                w, hh = float(a.get("WIDTH", 0)), float(a.get("HEIGHT", 0))
                wc = float(a["WC"]) if a.get("WC") else None
                ws.append(((h) / W, v / H, (h + w) / W, (v + hh) / H, t, wc))
            if ws:
                lines.append(dict(words=ws, bx0=bx0, bx1=bx1, block=bid))
    return lines


def page_columns(lines):
    """The page's printed columns as x-intervals: TextBlocks of body text (5+ lines, 4-35% of the page wide),
    clustered by horizontal overlap; each cluster's interval is the median left / right edge of its blocks."""
    blocks = {}
    for L in lines:
        b = blocks.setdefault(L["block"], dict(x0=L["bx0"], x1=L["bx1"], n=0)); b["n"] += 1
    body = sorted((b for b in blocks.values() if b["n"] >= 5 and 0.04 <= b["x1"] - b["x0"] <= 0.35), key=lambda b: b["x0"])
    cl = []
    for b in body:
        for c in cl:
            m0, m1 = statistics.median(x["x0"] for x in c), statistics.median(x["x1"] for x in c)
            if min(m1, b["x1"]) - max(m0, b["x0"]) > 0.5 * min(m1 - m0, b["x1"] - b["x0"]):
                c.append(b); break
        else:
            cl.append([b])
    cols = sorted([statistics.median(x["x0"] for x in c), statistics.median(x["x1"] for x in c)] for c in cl)
    # overlapping clusters (a page whose layout changes down the page): keep both; assignment picks by centre
    return cols


def _col(cols, x0, x1):
    if not cols:
        return 0
    xc = (x0 + x1) / 2
    inside = [i for i, c in enumerate(cols) if c[0] - 0.003 <= xc <= c[1] + 0.003]
    if inside:          # the narrowest column holding the centre
        return min(inside, key=lambda i: cols[i][1] - cols[i][0])
    return min(range(len(cols)), key=lambda i: min(abs(xc - cols[i][0]), abs(xc - cols[i][1])))


def zoom_lines(lines, box, cols=None):
    """Words of the page inside box (by centre) rebuilt into reading-order text lines.
    cols: page_columns(lines). Each TextLine fragment is assigned to the page column holding its centre; fragments on
    the same printed row of the same column are joined left to right; columns are read left to right, each top to
    bottom (a fragment wider than 1.5 columns, e.g. a headline over two columns, is read before the columns it tops)."""
    X0, Y0, X1, Y1 = box
    cols = page_columns(lines) if cols is None else cols
    segs = []
    for L in lines:
        ws = [w for w in L["words"] if X0 <= (w[0] + w[2]) / 2 <= X1 and Y0 <= (w[1] + w[3]) / 2 <= Y1]
        if not ws:
            continue
        ws.sort(key=lambda w: w[0])
        x0, x1 = min(w[0] for w in ws), max(w[2] for w in ws)
        c = _col(cols, x0, x1)
        wide = bool(cols) and x1 - x0 > 1.5 * (cols[c][1] - cols[c][0])
        segs.append(dict(x0=x0, y0=min(w[1] for w in ws), x1=x1, y1=max(w[3] for w in ws), col=-1 if wide else c,
                         t=" ".join(w[4] for w in ws), words=ws))
    segs.sort(key=lambda s: s["x0"])
    rows = []
    for s in segs:
        yc = (s["y0"] + s["y1"]) / 2
        best = None
        for r in rows:
            if r["col"] == s["col"] and abs(yc - r["yc"]) < max(r["h"], 0.002) * 0.6 and s["x0"] >= r["x1"] - 0.01:
                best = r
                break
        if best:
            best["t"] += "  " + s["t"]; best["x1"] = max(best["x1"], s["x1"]); best["words"] += s["words"]
        else:
            rows.append(dict(s, yc=yc, h=s["y1"] - s["y0"], words=list(s["words"])))
    if not rows:
        return [], []
    wide = sorted([r for r in rows if r["col"] < 0], key=lambda r: r["y0"])
    rest = [r for r in rows if r["col"] >= 0]
    order = []
    for c in sorted({r["col"] for r in rest}, key=lambda c: cols[c][0] if cols else 0):
        cr = sorted([r for r in rest if r["col"] == c], key=lambda r: r["y0"])
        # wide rows above this column's first row and not yet placed go first
        top = cr[0]["y0"]
        while wide and wide[0]["y0"] <= top:
            order.append(wide.pop(0))
        order += cr
    order += wide
    words = [w for r in order for w in r["words"]]
    return [r["t"] for r in order], words


def nrm(x):
    x = (x or "").lower().replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4")
    return re.sub(r"[^a-z0-9/@]+", "", x)


def quality(words_text, lccn):
    langs = ocr_quality.title_language(lccn) or None
    r = ocr_quality.page_quality(" ".join(words_text), langs)
    q = round(r["real_word_share_rel"] * r["clean_token_share"], 3) if r["n_words"] else 0.0
    return dict(q=q, real_word_share=r["real_word_share"], clean_token_share=r["clean_token_share"],
                digit_token_share=r["digit_token_share"])


def band(q, n):
    return "no_ocr" if n < 5 else "good" if q >= GOOD_Q else "fair" if q >= FAIR_Q else "poor"


def one(tid, force=False):
    of = OUT / f"{tid}.json"
    if of.exists() and not force:
        return "cached"
    zooms = json.load(open(ISSUES / tid / "zooms.json"))
    prm = json.load(open(ISSUES / tid / "params.json"))
    pages = {p["page_id"]: p for p in prm["pages"]}
    parsed, cols, res, allw, missing = {}, {}, {}, [], []
    for k, z in enumerate(zooms, 1):
        pid = z["page_id"]
        if pid not in parsed:
            fp = alto_path(pages[pid], tid)
            parsed[pid] = parse_alto(fp) if fp else None
            cols[pid] = page_columns(parsed[pid]) if parsed[pid] else []
        if parsed[pid] is None:
            missing.append(k)
            res[str(k)] = dict(text="", page_seq=z["page_seq"], page_id=pid, box=z["box"], n_words=0, mean_wc=None,
                               q=0.0, note="no ALTO OCR for this page")
            continue
        lines, words = zoom_lines(parsed[pid], z["box"], cols[pid])
        wcs = [w[5] for w in words if w[5] is not None]
        allw += words
        res[str(k)] = dict(text="\n".join(lines), page_seq=z["page_seq"], page_id=pid, box=z["box"], n_words=len(words),
                           mean_wc=round(statistics.mean(wcs), 3) if wcs else None,
                           **quality([w[4] for w in words], pid.split("_")[0]))
    # issue level (dedupe words seen in overlapping zooms of the same page)
    uniq = list({(round(w[0], 4), round(w[1], 4), w[4]): w for w in allw}.values())
    wcs = [w[5] for w in uniq if w[5] is not None]
    iq = quality([w[4] for w in uniq], tid.split("_")[1]) if uniq else dict(q=0.0)
    ref = json.load(open(ISSUES / tid / "ref.json"))
    rr = [(r["page_seq"], w) for r in ref.get("reports") or [] if not r.get("distant") for w in r.get("rows") or []]
    by_seq = {}
    for v in res.values():
        by_seq[v["page_seq"]] = by_seq.get(v["page_seq"], "") + nrm(v["text"])
    ph = [bool(nrm(w.get("price_text"))) and nrm(w.get("price_text")) in by_seq.get(s, "") for s, w in rr]
    ch = [bool(nrm(w.get("commodity_text"))) and nrm(w.get("commodity_text")) in by_seq.get(s, "") for s, w in rr]
    issue = dict(n_words=len(uniq), mean_wc=round(statistics.mean(wcs), 3) if wcs else None, q=iq["q"],
                 band=band(iq["q"], len(uniq)), zooms_without_ocr=missing, ref_rows=len(rr),
                 ref_price_hit=round(sum(ph) / len(ph), 3) if ph else None,
                 ref_commodity_hit=round(sum(ch) / len(ch), 3) if ch else None)
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(dict(issue_id=tid, zooms=res, issue=issue), open(of, "w"), indent=1, ensure_ascii=False)
    return f"{len(zooms)} zooms, {len(uniq)} words, q={iq['q']} {issue['band']}, price hit {issue['ref_price_hit']}" + \
        (f", no OCR for zooms {missing}" if missing else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true"); ap.add_argument("--ids")
    a = ap.parse_args()
    ids = sorted(p.parent.name for p in ISSUES.glob("*/zooms.json"))
    if a.ids:
        want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
    for tid in ids:
        try:
            print(tid, one(tid, a.force), flush=True)
        except Exception as e:
            print(tid, "FAILED", type(e).__name__, e, flush=True)


if __name__ == "__main__":
    main()
