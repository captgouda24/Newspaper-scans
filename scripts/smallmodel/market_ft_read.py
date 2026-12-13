#!/usr/bin/env python3
"""Read market clippings with the fine-tuned small model and write market_local/v1 issue files.
Usage: market_ft_read.py <regions root> <out root> --model NAME --titles ca_titles.json [--url http://127.0.0.1:8106/v1]
       [--workers 16] [--max-h 2800] [--max-tokens 3000] [--only ISSUE,...]
<regions root>/<issue>/regions.json and r<k>.jpg come from market_fetch_local.py or market_fetch_regions.py. Each clipping
is scaled like the training images (market_make_ft_data.py) and sent with the same prompt, which names the paper's town.
The model answers in the training format (R| and P| lines, or NONE). Local or distant is the model's own L/D mark, except
where a rule is sure: the paper's own town is local and a big market city elsewhere is distant. When the model has marked
the paper's own town distant (it then writes no prices), the mark is corrected and the model is asked to continue from
that line (--no-fix-local turns this off).
Score the result with market_score.py."""
import argparse, base64, io, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument("regions"); ap.add_argument("out"); ap.add_argument("--model", required=True); ap.add_argument("--titles", required=True)
ap.add_argument("--url", default="http://127.0.0.1:8106/v1"); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--max-h", type=int, default=2800)
ap.add_argument("--max-tokens", type=int, default=3000); ap.add_argument("--only", default=""); ap.add_argument("--max-fixes", type=int, default=4); ap.add_argument("--no-fix-local", dest="fix_local", action="store_false")
a = ap.parse_args(); reg, out = Path(a.regions), Path(a.out); out.mkdir(parents=True, exist_ok=True)
titles = json.load(open(a.titles)); only = set(x for x in a.only.split(",") if x)
def prompt_for(issue):                                   # keep in step with market_make_ft_data.py
    t = titles.get(issue.split("_")[1], {}); city = (t.get("city") or "").title(); st = t.get("state") or ""
    return f"Market reports. Paper published in {city or 'an unknown town'}{', ' + st if st else ''}:"
jobs = []
for d in sorted(reg.iterdir()):
    if not (d / "regions.json").exists() or (only and d.name not in only): continue
    for r in json.load(open(d / "regions.json"))["regions"]:
        if (d / r["file"]).exists() and not r.get("failed"): jobs.append((d.name, r, d / r["file"]))
DIST = re.compile(r"chicago|kansas city|omaha|st\.? ?louis|new[- ]?york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|milwaukee|cincinnati|pittsburg|"
                  r"philadelphia|baltimore|boston|elgin|peoria|st\.? ?joseph|denver|cleveland|indianapolis|louisville|london|new orleans|san francisco|"
                  r"east liberty|albany|montreal|by telegraph", re.I)
def own_city(issue): return (titles.get(issue.split("_")[1], {}).get("city") or "").lower()
def rule(issue, place, heading):
    """'L', 'D' or None (no opinion): the paper's own town is local, a big market city elsewhere is distant."""
    own = own_city(issue); where = f"{place} {heading}".lower()
    if own and own in where: return "L"
    if DIST.search(where): return "D"
    return None
def call(content, prefix=None):
    msgs = [{"role": "user", "content": content}]; body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens, messages=msgs)
    if prefix: msgs.append({"role": "assistant", "content": prefix}); body.update(add_generation_prompt=False, continue_final_message=True)
    err = None
    for k in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=1800))
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    raise err
def one(job):
    issue, r, f = job
    im = Image.open(f).convert("RGB"); s = a.max_h / max(im.size)
    if s < 1: im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=90)
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}, {"type": "text", "text": prompt_for(issue)}]
    t = time.time(); in_tok = out_tok = 0; fixes = 0; finish = None
    try:
        x = call(content); ans = x["choices"][0]["message"].get("content") or ""
        while True:
            u = x.get("usage", {}); in_tok += u.get("prompt_tokens") or 0; out_tok += u.get("completion_tokens") or 0; finish = x["choices"][0].get("finish_reason")
            # The model writes prices only under a report it marks local. Where it marks the paper's own town distant,
            # the line is corrected and the model continues from there, so the prices get written.
            L = ans.split("\n"); bad = None
            for i, l in enumerate(L):
                p = [v.strip() for v in l.split("|")]
                if p[0] == "R" and len(p) >= 6 and p[5].upper() == "D" and rule(issue, p[1], p[2]) == "L": bad = i; break
            if bad is None or fixes >= a.max_fixes or not a.fix_local: break
            p = L[bad].split("|"); p[5] = "L"; prefix = "\n".join(L[:bad] + ["|".join(p)]) + "\n"; fixes += 1
            x = call(content, prefix); ans = prefix + (x["choices"][0]["message"].get("content") or "")
    except Exception as e: return issue, r, None, dict(error=str(e))
    return issue, r, ans, dict(sec=round(time.time() - t, 1), in_tok=in_tok, out_tok=out_tok, finish=finish, fixes=fixes)
t0 = time.time(); per = {}; usage = []
with ThreadPoolExecutor(a.workers) as ex:
    for issue, r, ans, u in ex.map(one, jobs):
        usage.append(dict(issue=issue, file=r["file"], **u)); per.setdefault(issue, []).append((r, ans))
for issue, L in per.items():
    reports, seen, notes = [], set(), []
    for r, ans in L:
        if ans is None: notes.append(f"{r['file']}: model call failed"); continue
        (out / issue).mkdir(exist_ok=True); (out / issue / (Path(r["file"]).stem + ".txt")).write_text(ans, encoding="utf-8")
        cur = None; reps = []
        for l in ans.splitlines():
            p = [x.strip() for x in l.strip().split("|")]
            if p[0] == "R" and len(p) >= 3:
                p += [""] * 6; ru = rule(issue, p[1], p[2]) if a.fix_local else None
                cur = dict(place=p[1], heading=p[2], date_text=p[3] or None, source_text=p[4] or None, distant=(ru == "D") if ru else p[5].upper() == "D", rows=[]); reps.append(cur)
            elif p[0] == "P" and len(p) >= 5 and cur is not None:
                p += [""] * 7
                if not p[2] or not p[4]: continue
                cur["rows"].append(dict(section=p[1] or None, commodity_text=p[2], grade_text=p[3] or None, price_text=p[4], per_text=p[5] or None,
                                        side=p[6] if p[6] in ("buying", "selling") else "unspecified", legible="?" not in p[4]))
        for c in reps:
            if not c["distant"] and not c["rows"]: continue
            place = None if c["place"] in ("?", "") else c["place"]
            k = (re.sub(r"[^a-z]", "", f"{place} {c['heading']}".lower()), tuple((re.sub(r"[^a-z]", "", x["commodity_text"].lower()), re.sub(r"\s+", "", x["price_text"])) for x in c["rows"][:6]))
            if k in seen: continue                        # the same report seen in two overlapping clippings
            seen.add(k)
            reports.append(dict(page_seq=r["page_seq"], bbox=r["region_box"], distant=c["distant"], heading=c["heading"] or None, market_place=place,
                                date_text=c["date_text"], source_text=c["source_text"], note=None, rows=[] if c["distant"] else c["rows"]))
    od = out / issue; od.mkdir(exist_ok=True)
    json.dump({"schema": "market_local/v1", "issue": issue, "pages_checked": sorted({r["page_seq"] for r, _ in L}), "reports": reports,
               "screen": {"regions": len(L)}, "notes": "; ".join(notes) or None}, open(od / "issue.json", "w"), indent=1, ensure_ascii=False)
ok = [u for u in usage if "sec" in u]
summ = dict(clippings=len(usage), errors=len(usage) - len(ok), wall_sec=round(time.time() - t0, 1), in_tok=sum(u["in_tok"] or 0 for u in ok), out_tok=sum(u["out_tok"] or 0 for u in ok),
            truncated=sum(1 for u in ok if u.get("finish") == "length"), model=a.model)
json.dump(dict(summary=summ, calls=usage), open(out / "_usage.json", "w"), indent=1); print(json.dumps(summ))
