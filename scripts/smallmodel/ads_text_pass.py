#!/usr/bin/env python3
"""Text-only price extraction from ads pages with a small model: the repo's earlier test (output/ads_text_pass_test,
Opus on a volunteer's RapidOCR text) redone with GLM-OCR page text and an open model behind an OpenAI-compatible endpoint.
Usage: ads_text_pass.py <glmocr output dir> <work dir> --model NAME --url http://host:port/v1 [--api-key K]
       [--card output/ads_text_pass_test/card.md] [--workers 6] [--max-tokens 30000] [--rounds 2] [--only PAGE,...]
<glmocr output dir>/<page_id>/<page_id>.json is the page parse (blocks in reading order).
Writes <work dir>/in/<page_id>.txt (line number<TAB>text), <work dir>/out/<page_id>.jsonl (one JSON line per ad) and
<work dir>/_usage.json. --rounds 2 runs the test's completeness check (its check.py logic) and asks once for the items
the first answer left out; in the Opus test the coordinating session had to do that step by hand.
Score with output/ads_text_pass_test/score.py (see scripts/smallmodel/ads_score.sh)."""
import argparse, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("work"); ap.add_argument("--model", required=True); ap.add_argument("--url", required=True)
ap.add_argument("--api-key"); ap.add_argument("--card", default=str(R / "output/ads_text_pass_test/card.md")); ap.add_argument("--workers", type=int, default=6)
ap.add_argument("--max-tokens", type=int, default=30000); ap.add_argument("--rounds", type=int, default=2); ap.add_argument("--only", default=""); ap.add_argument("--think", action="store_true")
a = ap.parse_args()
src, work = Path(a.src), Path(a.work); (work / "in").mkdir(parents=True, exist_ok=True); (work / "out").mkdir(exist_ok=True)
card = Path(a.card).read_text(encoding="utf-8")
card = card.split("**Completeness check (required).**")[0].rstrip()      # the check is run by this script, not by the model
HDR = {"Content-Type": "application/json"}
if a.api_key: HDR["Authorization"] = "Bearer " + a.api_key
only = set(x for x in a.only.split(",") if x)

def page_text(pid):
    d = json.load(open(src / pid / f"{pid}.json", encoding="utf-8")); blocks = d[0] if d and isinstance(d[0], list) else d
    lines = []
    for b in blocks:
        if b.get("label") in ("image", "chart", "seal"): continue
        for l in (b.get("content") or "").split("\n"):
            l = re.sub(r"<[^>]+>", " ", l); l = re.sub(r"\s+", " ", l).strip()
            l = re.sub(r"(?<=\d)[oO](?=[\doO.,]|c\b|\b)|(?<=[$.])[oO](?=\d)", "0", l)   # letter o for zero, as in the earlier test's input
            if l: lines.append(l)
    return "".join(f"{i}\t{l}\n" for i, l in enumerate(lines, 1))

def chat(messages):
    body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens, messages=messages, chat_template_kwargs={"enable_thinking": bool(a.think)})
    t = time.time(); err = None
    for k in range(3):
        try:
            x = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), HDR), timeout=3600)); break
        except Exception as e: err = e; time.sleep(5 * (k + 1))
    else: return "", dict(error=str(err))
    u = x.get("usage", {}); txt = re.sub(r"<think>.*?</think>", "", x["choices"][0]["message"].get("content") or "", flags=re.S)
    return txt, dict(sec=round(time.time() - t, 1), in_tok=u.get("prompt_tokens") or 0, out_tok=u.get("completion_tokens") or 0, finish=x["choices"][0].get("finish_reason"))

def ads_of(txt):
    out = []
    for l in txt.splitlines():
        l = l.strip().strip("`")
        if not l.startswith("{"): continue
        try: d = json.loads(l)
        except Exception: continue
        if isinstance(d, dict) and isinstance(d.get("items"), list) and isinstance(d.get("first_line"), int) and isinstance(d.get("last_line"), int):
            d["items"] = [x for x in d["items"] if isinstance(x, dict)]; out.append(d)
    return out

P = re.compile(r"\$\s?\d[\d.,]*|\b\d+(?:\s?\d?/\d)?\s?(?:c\b|C\b|cts|cents?\b|¢)|\b\d+\.\d\d\b")
def dg(s): return re.sub(r"\D", "", s or "")
def uncovered(text, ads):
    """check.py of the earlier test: lines inside the recorded ads whose price figures are in no item."""
    lines = {int(l.split("\t", 1)[0]): l.rstrip("\n").split("\t", 1)[1] for l in text.splitlines() if "\t" in l}
    inad = {}
    for i, ad in enumerate(ads):
        for n in range(ad["first_line"], min(ad["last_line"], ad["first_line"] + 400) + 1): inad[n] = i
    cov = {i: " ".join(dg(str(x.get("price_text") or "")) + " " + dg(str(x.get("regular_price_cents") or "")) for x in ad["items"]) for i, ad in enumerate(ads)}
    return [f"{n}\t{t}" for n, t in lines.items() if n in inad and any(dg(x) and dg(x) not in cov[inad[n]] for x in P.findall(t))]

def one(pid):
    text = page_text(pid); (work / "in" / f"{pid}.txt").write_text(text, encoding="utf-8")
    msgs = [{"role": "user", "content": card + "\n\nWrite the JSONL lines directly as your answer (no file, no commentary, no code fence).\n\nOCR text of the page:\n" + text}]
    ans, u = chat(msgs); ads = ads_of(ans); usage = [u]
    for _ in range(a.rounds - 1):
        miss = uncovered(text, ads)
        if not miss or "error" in u: break
        msgs2 = msgs + [{"role": "assistant", "content": "\n".join(json.dumps(x, ensure_ascii=False) for x in ads)},
                        {"role": "user", "content": "Completeness check. These lines are inside ads you recorded, but their price figures are in none of your items:\n" + "\n".join(miss[:150]) +
                         "\n\nFor each line that belongs to a paid non-classified ad, write the missing items now: JSONL again, one line per ad with the same keys "
                         "(first_line, last_line, advertiser, format, items), holding ONLY the items that were missing. Prices in regular/worth phrases go in "
                         "regular_price_cents of an item. Skip lines that are news, classifieds, or shared prices you already copied to each item. If nothing is missing, answer NONE."}]
        ans2, u2 = chat(msgs2); usage.append(u2); ads += ads_of(ans2)
    (work / "out" / f"{pid}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ads), encoding="utf-8")
    return pid, len(ads), sum(len(x["items"]) for x in ads), usage

pids = sorted(d.name for d in src.iterdir() if (d / f"{d.name}.json").exists() and (not only or d.name in only))
t0 = time.time(); U = {}
with ThreadPoolExecutor(a.workers) as ex:
    for pid, na, ni, usage in ex.map(one, pids):
        U[pid] = dict(ads=na, items=ni, calls=usage); print(pid, na, "ads", ni, "items", [(c.get("out_tok"), c.get("finish"), c.get("error")) for c in usage], flush=True)
tot = dict(pages=len(U), wall_sec=round(time.time() - t0, 1), in_tok=sum(c.get("in_tok", 0) for v in U.values() for c in v["calls"]),
           out_tok=sum(c.get("out_tok", 0) for v in U.values() for c in v["calls"]), model=a.model)
json.dump(dict(summary=tot, pages=U), open(work / "_usage.json", "w"), indent=1); print(json.dumps(tot))
