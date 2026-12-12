#!/usr/bin/env python3
"""Turn OCR text of market clippings into market_local/v1 issue files with a text model (OpenAI-compatible endpoint).
Usage: market_structure.py <regions root> <ocr root> <out root> --model NAME --titles ca_titles.json [--url ...] [--workers 8]
       [--prompt-file market_text_prompt.md] [--max-tokens 5000] [--only ISSUE,...]
<regions root>/<issue>/regions.json lists the clippings; <ocr root>/<issue>/r<k>.txt is each clipping's OCR text.
Local or distant is decided here by rule, not by the model: a report is distant when its place (or heading) names a big
market city that is not the paper's own town. A price that does not occur in the OCR text is dropped and counted."""
import argparse, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("regions"); ap.add_argument("ocr"); ap.add_argument("out"); ap.add_argument("--model", required=True)
ap.add_argument("--titles", required=True); ap.add_argument("--url", default="http://127.0.0.1:8102/v1")
ap.add_argument("--prompt-file", default=str(Path(__file__).with_name("market_text_prompt.md"))); ap.add_argument("--workers", type=int, default=8)
ap.add_argument("--max-tokens", type=int, default=5000); ap.add_argument("--only", default=""); ap.add_argument("--keep-unverified", action="store_true")
a = ap.parse_args()
reg, ocr, out = Path(a.regions), Path(a.ocr), Path(a.out); out.mkdir(parents=True, exist_ok=True)
titles = json.load(open(a.titles)); PROMPT = Path(a.prompt_file).read_text(); only = set(x for x in a.only.split(",") if x)
DIST = re.compile(r"chicago|kansas city|omaha|st\.? ?louis|new[- ]?york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|milwaukee|cincinnati|pittsburg|"
                  r"philadelphia|baltimore|boston|elgin|peoria|st\.? ?joseph|denver|cleveland|indianapolis|louisville|london|new orleans|san francisco|"
                  r"east liberty|albany|montreal|by telegraph", re.I)   # the feeder's list (scripts/markets/prelocate.py) plus a few
def sq(s): return re.sub(r"\s+", "", s or "")
jobs = []
for d in sorted(reg.iterdir()):
    if not (d / "regions.json").exists() or (only and d.name not in only): continue
    for r in json.load(open(d / "regions.json"))["regions"]:
        t = ocr / d.name / (Path(r["file"]).stem + ".txt")
        if t.exists(): jobs.append((d.name, r, t.read_text(encoding="utf-8")))
def one(job):
    issue, r, text = job
    if not re.search(r"\d", text): return issue, r, text, "NONE", dict(sec=0, in_tok=0, out_tok=0)
    lccn = issue.split("_")[1]; dt = issue.split("_")[2][:8]; ti = titles.get(lccn, {})
    prompt = (PROMPT.replace("{city}", (ti.get("city") or "an unknown town").title()).replace("{state}", ti.get("state") or "unknown state")
              .replace("{date}", f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}").replace("{text}", text))
    body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens, messages=[{"role": "user", "content": prompt}], chat_template_kwargs={"enable_thinking": False})
    t = time.time(); err = None
    for k in range(3):
        try:
            x = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=1800)); break
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    else: return issue, r, text, None, dict(error=str(err))
    u = x.get("usage", {})
    return issue, r, text, re.sub(r"<think>.*?</think>", "", x["choices"][0]["message"].get("content") or "", flags=re.S), dict(sec=round(time.time() - t, 1), in_tok=u.get("prompt_tokens"), out_tok=u.get("completion_tokens"))
t0 = time.time(); per = {}; usage = []
with ThreadPoolExecutor(a.workers) as ex:
    for issue, r, text, ans, u in ex.map(one, jobs):
        usage.append(dict(issue=issue, file=r["file"], **u)); per.setdefault(issue, []).append((r, text, ans))
drop = kept = 0
for issue, L in per.items():
    own = (titles.get(issue.split("_")[1], {}).get("city") or "").lower()
    reports, seen, notes = [], set(), []
    for r, text, ans in L:
        if ans is None: notes.append(f"{r['file']}: model call failed"); continue
        T = sq(text); cur = None; reps = []
        for l in ans.splitlines():
            p = [x.strip() for x in l.strip().split("|")]
            if p[0] == "R" and len(p) >= 3:
                p += [""] * 5; cur = dict(place=p[1], heading=p[2], date_text=p[3] or None, source_text=p[4] or None, rows=[]); reps.append(cur)
            elif p[0] == "P" and len(p) >= 5 and cur is not None:
                p += [""] * 7
                if not p[2] or not p[4]: continue
                if sq(p[4]) not in T and not a.keep_unverified: drop += 1; continue
                kept += 1
                cur["rows"].append(dict(section=p[1] or None, commodity_text=p[2], grade_text=p[3] or None, price_text=p[4], per_text=p[5] or None,
                                        side=p[6] if p[6] in ("buying", "selling") else "unspecified", legible="?" not in p[4]))
        for c in reps:
            place = None if c["place"] in ("?", "") else c["place"]
            where = f"{place or ''} {c['heading']}"
            distant = bool(DIST.search(where)) and not (own and own in where.lower())
            if not distant and not c["rows"]: continue
            k = (re.sub(r"[^a-z]", "", where.lower()), tuple((re.sub(r"[^a-z]", "", x["commodity_text"].lower()), sq(x["price_text"])) for x in c["rows"][:6]))
            if k in seen: continue
            seen.add(k)
            reports.append(dict(page_seq=r["page_seq"], bbox=r["region_box"], distant=distant, heading=c["heading"] or None, market_place=place or (own.title() if not distant and own else None),
                                date_text=c["date_text"], source_text=c["source_text"], note=None, rows=[] if distant else c["rows"]))
    od = out / issue; od.mkdir(exist_ok=True)
    json.dump({"schema": "market_local/v1", "issue": issue, "pages_checked": sorted({r["page_seq"] for r, _, _ in L}), "reports": reports,
               "screen": {"regions": len(L)}, "notes": "; ".join(notes) or None}, open(od / "issue.json", "w"), indent=1, ensure_ascii=False)
ok = [u for u in usage if "sec" in u]
summ = dict(clippings=len(usage), errors=len(usage) - len(ok), wall_sec=round(time.time() - t0, 1), in_tok=sum(u["in_tok"] or 0 for u in ok), out_tok=sum(u["out_tok"] or 0 for u in ok),
            prices_kept=kept, prices_dropped_not_in_ocr=drop, model=a.model)
json.dump(dict(summary=summ, calls=usage), open(out / "_usage.json", "w"), indent=1); print(json.dumps(summ))
