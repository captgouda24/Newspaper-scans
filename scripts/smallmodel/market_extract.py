#!/usr/bin/env python3
"""Read pre-located market regions with a vision model behind an OpenAI-compatible endpoint and write market_local/v1 issue files.
Usage: market_extract.py <regions root> <out root> --model NAME --titles ca_titles.json [--url http://127.0.0.1:8102/v1]
       [--prompt-file market_prompt.md] [--workers 8] [--think] [--max-tokens 6000] [--only ISSUE,...] [--extend 2]
--extend N: when the model says a report is cut off at the top or bottom of the clipping, fetch a taller clipping from the
Library of Congress and read it again, up to N times (needs network access to tile.loc.gov; run with python3, not -I).
<regions root>/<issue>/regions.json + r<k>.jpg come from market_fetch_regions.py. Writes <out root>/<issue>/issue.json and
<out root>/_usage.json (tokens, seconds). Standard library only."""
import argparse, base64, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--model", required=True); ap.add_argument("--titles", required=True)
ap.add_argument("--url", default="http://127.0.0.1:8102/v1"); ap.add_argument("--prompt-file", default=str(Path(__file__).with_name("market_prompt.md")))
ap.add_argument("--workers", type=int, default=8); ap.add_argument("--think", action="store_true"); ap.add_argument("--max-tokens", type=int, default=6000)
ap.add_argument("--only", default=""); ap.add_argument("--extend", type=int, default=0); ap.add_argument("--step", type=float, default=0.14)
a = ap.parse_args()
src, out = Path(a.src), Path(a.out); out.mkdir(parents=True, exist_ok=True)
titles = json.load(open(a.titles)); PROMPT = Path(a.prompt_file).read_text()
only = set(x for x in a.only.split(",") if x)
jobs = []
for d in sorted(src.iterdir()):
    if not (d / "regions.json").exists() or (only and d.name not in only): continue
    R = json.load(open(d / "regions.json"))
    for r in R["regions"]:
        if (d / r["file"]).exists(): jobs.append((d.name, r, d / r["file"]))
def parse_json(t):
    t = re.sub(r"<think>.*?</think>", "", t or "", flags=re.S).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try: return json.loads(t)
    except Exception:
        i, j = t.find("{"), t.rfind("}")
        try: return json.loads(t[i:j + 1])
        except Exception: return None
def call(issue, img):
    lccn = issue.split("_")[1]; dt = issue.split("_")[2][:8]; ti = titles.get(lccn, {})
    prompt = PROMPT.replace("{city}", (ti.get("city") or "an unknown town").title()).replace("{state}", ti.get("state") or "unknown state").replace("{date}", f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}")
    body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens,
                messages=[{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode()}},
                                                       {"type": "text", "text": prompt}]}],
                chat_template_kwargs={"enable_thinking": bool(a.think)})
    if not a.think: body["response_format"] = {"type": "json_object"}
    t = time.time(); err = None
    for k in range(3):
        try:
            x = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=1800)); break
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    else: return None, dict(error=str(err))
    u = x.get("usage", {}); txt = x["choices"][0]["message"].get("content") or ""; J = parse_json(txt)
    return J, dict(sec=round(time.time() - t, 1), in_tok=u.get("prompt_tokens"), out_tok=u.get("completion_tokens"), finish=x["choices"][0].get("finish_reason"), raw=None if J is not None else txt[:2000])
_F = [None]; _dims = {}; _lock = __import__("threading").Lock()
def refetch(r, box, path):
    """Fetch a taller clipping (one request at a time; fetch_page_tiles throttles to about one a second)."""
    with _lock:
        if _F[0] is None:
            import sys; sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ads")); import fetch_page_tiles; _F[0] = fetch_page_tiles
        F = _F[0]; svc = r.get("service")
        if not svc: return False
        if svc not in _dims: _dims[svc] = F.resolve_service(svc)[1]
        return bool(_dims[svc]) and F.fetch_region(svc, _dims[svc], box, str(path), label=False) is not None
def one(job):
    issue, r, img = job; r = dict(r); box = list(r["box"]); calls = []
    J, u = call(issue, img); calls.append(u)
    for n in range(a.extend):
        reps = (J or {}).get("reports") or []
        up = any(x.get("continues_above") for x in reps) and box[1] > 0.005; down = any(x.get("continues_below") for x in reps) and box[3] < 0.995
        if not (up or down): break
        box = [box[0], max(0, box[1] - a.step) if up else box[1], box[2], min(1, box[3] + a.step) if down else box[3]]
        path = img.with_name(f"{img.stem}_x{n + 1}.jpg")
        if not refetch(r, box, path): break
        J2, u2 = call(issue, path); calls.append(u2)
        if J2 is None: break
        J = J2; r["read_box"] = [round(v, 4) for v in box]
    tot = dict(sec=round(sum(c.get("sec", 0) for c in calls), 1), in_tok=sum(c.get("in_tok") or 0 for c in calls), out_tok=sum(c.get("out_tok") or 0 for c in calls),
               finish=calls[-1].get("finish"), raw=calls[-1].get("raw"), reads=len(calls))
    if "error" in calls[0]: tot = calls[0]
    return issue, r, J, tot
t0 = time.time(); per = {}; usage = []
with ThreadPoolExecutor(a.workers) as ex:
    for issue, r, J, u in ex.map(one, jobs):
        usage.append(dict(issue=issue, file=r["file"], **u)); per.setdefault(issue, []).append((r, J))
def key(rep): return (re.sub(r"[^a-z]", "", (rep.get("heading") or "").lower()), tuple((re.sub(r"[^a-z]", "", (x.get("commodity_text") or "").lower()), re.sub(r"\s", "", x.get("price_text") or "")) for x in (rep.get("rows") or [])[:6]))
for issue, L in per.items():
    reports, seen, notes = [], set(), []
    for r, J in L:
        if J is None: notes.append(f"{r['file']}: model output was not valid JSON"); continue
        for rep in J.get("reports") or []:
            kind = rep.get("kind"); rows = [x for x in (rep.get("rows") or []) if x.get("commodity_text") and x.get("price_text")]
            if kind not in ("local", "distant") or (kind == "local" and not rows): continue
            k = key(rep)
            if k in seen: continue          # overlapping regions show the same report twice
            seen.add(k)
            for x in rows:
                if x.get("side") not in ("buying", "selling", "unspecified"): x["side"] = "unspecified"
                x["legible"] = "?" not in (x.get("price_text") or "")
            reports.append(dict(page_seq=r["page_seq"], bbox=r.get("read_box") or r["region_box"], distant=kind == "distant", heading=rep.get("heading"), market_place=rep.get("market_place"),
                                date_text=rep.get("date_text"), source_text=rep.get("source_text"), note=rep.get("note"), rows=[] if kind == "distant" else rows))
    od = out / issue; od.mkdir(exist_ok=True)
    json.dump({"schema": "market_local/v1", "issue": issue, "pages_checked": sorted({r["page_seq"] for r, _ in L}), "reports": reports,
               "screen": {"regions": len(L)}, "notes": "; ".join(notes) or None}, open(od / "issue.json", "w"), indent=1, ensure_ascii=False)
ok = [u for u in usage if "sec" in u]
summ = dict(regions=len(usage), errors=len(usage) - len(ok), invalid_json=sum(1 for u in ok if u.get("raw")), wall_sec=round(time.time() - t0, 1),
            in_tok=sum(u["in_tok"] or 0 for u in ok), out_tok=sum(u["out_tok"] or 0 for u in ok), model=a.model, think=a.think)
json.dump(dict(summary=summ, calls=usage), open(out / "_usage.json", "w"), indent=1); print(json.dumps(summ))
