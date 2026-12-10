"""Is a paper's market report a reprint of its previous issue's? A cheap pairwise check (no transcription).

WARNING (2026-12-08): NOT safe for skipping reads. On a synthetic test (two prices swapped between lines) Qwen4 called
29% of the changed reports identical; Opus 10%. See notes/repeat_check.md, "Synthetic test".

A third of local market reports are reprinted unchanged from the week before (output/cost_tests/repeat_reports.json),
so reading every issue mostly re-reads the same prices. This tool shows a vision model the two printings side by
side and asks only whether every price is identical, and if not, which changed. Tested 2026-12-08 on 11 report
pairs checked by eye (6 reprints, 5 with 1-9 changed prices): 11/11 right, every changed price named correctly, about
$0.0005 a pair with Qwen4-35B-A3B on OpenRouter (notes/repeat_check.md). A pixel comparison (registration + word
matching) was tried first and is not reliable enough: one-digit changes in small type (5 -> 4, 38c -> 26c) pass.

  python3 -I scripts/markets/repeat_check.py QUEUE_WORKTREE ID_A ID_B [--out FILE]
      compare the local reports of two finished issues of the same paper (ID_A earlier)
  python3 -I scripts/markets/repeat_check.py QUEUE_WORKTREE --pairs [--max-gap 14] [--limit N] [--out FILE]
      every pair of consecutive finished issues of a paper, at most --max-gap days apart, both with a local report

Needs OPENROUTER_API_KEY (or MARKET_REPEAT_MODEL / MARKET_REPEAT_URL for another OpenAI-compatible endpoint).
Reads the queue worktree only (sparse or full; archived tasks too, scripts/queue_view.py); writes FILE (JSON lines: one per report pair) and nothing else.
"""
import argparse, base64, datetime as dt, glob, importlib.util, io, json, os, re, sys, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
URL = os.environ.get("MARKET_REPEAT_URL", "https://openrouter.ai/api/v1/chat/completions")
MODEL = os.environ.get("MARKET_REPEAT_MODEL", "qwen/qwen4-35b-a3b")
PAD = 0.01
QUESTION = ("Two printings of the same newspaper market report, one or two weeks apart: IMAGE A (earlier) and IMAGE B "
            "(later). Compare every price, figure by figure. Ignore the date line, the heading and anything outside the "
            "report. Reply with ONE JSON line: {\"identical_prices\": true|false, \"changed\": [\"<item>: <A price> -> "
            "<B price>\", ...]}")


def _fpt():
    spec = importlib.util.spec_from_file_location("fpt", os.path.join(ROOT, "scripts", "ads", "fetch_page_tiles.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


F = None
_QV = None
_LOCAL = {}       # task id -> local reports (read in one batch by pairs())


def qroot(qs):
    """The queue folder as a QPath (scripts/queue_view.py): sparse folders and archived tasks read through git."""
    global _QV
    if _QV is None:
        spec = importlib.util.spec_from_file_location("newspaper_queue_view", os.path.join(ROOT, "scripts", "queue_view.py"))
        _QV = importlib.util.module_from_spec(spec); sys.modules["newspaper_queue_view"] = _QV; spec.loader.exec_module(_QV)
    return _QV.view_path(qs)


def crop(qs, tid, page, box, cache):
    """The report's block from LoC at native size (one IIIF request), as a JPEG data URL (long side <= 1600 px)."""
    global F
    F = F or _fpt()
    prm = json.loads((qroot(qs) / "tasks" / "params" / f"{tid}.json").read_text(encoding="utf-8"))
    pg = next(p for p in prm["pages"] if p["page_seq"] == page)
    os.makedirs(cache, exist_ok=True)
    base, _ = F.page_service(pg, cache)
    if not base:
        return None
    x0, y0, x1, y1 = max(0, box[0] - PAD), max(0, box[1] - PAD), min(1, box[2] + PAD), min(1, box[3] + PAD)
    b = F.get(f"{base}/pct:{100*x0:.2f},{100*y0:.2f},{100*(x1-x0):.2f},{100*(y1-y0):.2f}/full/0/gray.jpg", tries=4)
    if not b:
        return None
    from PIL import Image
    im = Image.open(io.BytesIO(b)).convert("L")
    f = min(1.0, 1600 / max(im.size))
    im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))))
    out = io.BytesIO(); im.save(out, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def ask(img_a, img_b, timeout=600):
    content = [{"type": "text", "text": "IMAGE A (earlier):"}, {"type": "image_url", "image_url": {"url": img_a}},
               {"type": "text", "text": "IMAGE B (later):"}, {"type": "image_url", "image_url": {"url": img_b}},
               {"type": "text", "text": QUESTION}]
    body = {"model": MODEL, "messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": 12000}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("OPENROUTER_API_KEY", "")})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        x = json.loads(r.read())
    text = ((x.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    v = None
    for c in reversed(re.findall(r"\{[^{}]*(?:\[[^\]]*\][^{}]*)?\}", text)):
        try:
            v = json.loads(c)
        except ValueError:
            continue
        if isinstance(v, dict) and isinstance(v.get("identical_prices"), bool):
            break
        v = None
    return v, (x.get("usage") or {}).get("cost") or 0.0


def _local_of(d):
    return [r for r in d.get("reports") or [] if not r.get("distant") and r.get("rows") and r.get("bbox")]


def local_reports(qs, tid):
    if tid in _LOCAL:
        return _LOCAL[tid]
    return _local_of(json.loads((qroot(qs) / "results" / "market_local" / tid / "issue.json").read_text(encoding="utf-8")))


def _key(r):
    return {re.sub(r"[^a-z]", "", (w.get("commodity_text") or "").lower()) for w in r["rows"]}


def match(ra, rb):
    """Pairs of reports (one per issue) that are the same market: most commodity names shared."""
    out = []
    for a in ra:
        best = max(rb, key=lambda b: len(_key(a) & _key(b)), default=None)
        if best and len(_key(a) & _key(best)) >= 0.6 * min(len(_key(a)), len(_key(best))) and min(len(_key(a)), len(_key(best))) >= 3:
            out.append((a, best))
    return out


def check(qs, ida, idb, cache):
    res = []
    for a, b in match(local_reports(qs, ida), local_reports(qs, idb)):
        ia, ib = crop(qs, ida, a["page_seq"], a["bbox"], cache), crop(qs, idb, b["page_seq"], b["bbox"], cache)
        rec = {"a": ida, "b": idb, "page_a": a["page_seq"], "page_b": b["page_seq"], "box_a": a["bbox"], "box_b": b["bbox"],
               "heading": b.get("heading"), "model": MODEL}
        if not (ia and ib):
            rec["error"] = "image fetch failed"
        else:
            try:
                v, cost = ask(ia, ib)
                rec.update(verdict=v, cost=round(cost, 5), identical=(v or {}).get("identical_prices"))
            except Exception as e:
                rec["error"] = f"{type(e).__name__}: {e}"[:200]
        res.append(rec)
    return res


def pairs(qs, max_gap):
    by = {}
    fs = [f for f in (qroot(qs) / "results" / "market_local").glob("ML_*/issue.json") if not f.parent.name.endswith("_R")]
    for f, t in zip(fs, _QV.read_texts(fs, encoding="utf-8")):      # one batch: archive files are read once each
        try:
            _LOCAL[f.parent.name] = _local_of(json.loads(t))
        except (TypeError, ValueError):
            continue
    for f in fs:
        tid = f.parent.name
        if tid not in _LOCAL:
            continue
        p = tid.split("_")
        by.setdefault(p[1], []).append((dt.date(int(p[2][:4]), int(p[2][4:6]), int(p[2][6:8])), tid))
    for v in by.values():
        v.sort()
        for (da, a), (db, b) in zip(v, v[1:]):
            if 1 <= (db - da).days <= max_gap and local_reports(qs, a) and local_reports(qs, b):
                yield a, b


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("qs"); ap.add_argument("ids", nargs="*"); ap.add_argument("--pairs", action="store_true")
    ap.add_argument("--max-gap", type=int, default=14); ap.add_argument("--limit", type=int); ap.add_argument("--out")
    a = ap.parse_args()
    cache = os.path.join(ROOT, "work", "repeat_check")
    todo = list(pairs(a.qs, a.max_gap)) if a.pairs else [tuple(a.ids[:2])]
    todo = todo[:a.limit] if a.limit else todo
    fo = open(a.out, "a") if a.out else None
    for ida, idb in todo:
        for rec in check(a.qs, ida, idb, cache):
            line = json.dumps(rec, ensure_ascii=False)
            print(line, flush=True)
            if fo:
                fo.write(line + "\n"); fo.flush()


if __name__ == "__main__":
    main()
