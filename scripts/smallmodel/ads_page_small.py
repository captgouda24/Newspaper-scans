#!/usr/bin/env python3
"""ads_page with small models, first attempt: page layout blocks (GLM-OCR toolkit) -> an open model groups the blocks into
ads and writes the items -> ads_page-style records. Usage:
  ads_page_small.py <glmocr output dir> <out dir> --params work/model_tests/ads_page/params.json --model NAME --url URL
                    [--api-key K] [--workers 4] [--think] [--max-tokens 40000]
<glmocr output dir>/<page_id>/<page_id>.json holds the blocks (text and box, reading order). Writes
<out dir>/<page_id>/aNNN.json and page.json, readable by scripts/models/compare_ads_page.py. The box of an ad is the
union of its blocks' boxes; full_text is their text. Fields the test does not score (columns, ad_kind, address) are
left minimal: this is a feasibility test, not a full ads_page worker."""
import argparse, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--params", required=True); ap.add_argument("--model", required=True)
ap.add_argument("--url", required=True); ap.add_argument("--api-key"); ap.add_argument("--workers", type=int, default=4); ap.add_argument("--think", action="store_true")
ap.add_argument("--max-tokens", type=int, default=40000)
a = ap.parse_args(); src, out = Path(a.src), Path(a.out); out.mkdir(parents=True, exist_ok=True)
HDR = {"Content-Type": "application/json"}
if a.api_key: HDR["Authorization"] = "Bearer " + a.api_key
PROMPT = """Below are the text blocks of one newspaper page ({paper}, {date}), from OCR, in reading order (column by column). Each row is:
block number<TAB>left,top,right,bottom of the block as page fractions<TAB>text (line breaks shown as " / ")
The OCR has errors and a block can hold part of an ad, a whole ad, or several small ads.

Task: find every paid advertisement on the page and record it. Paid ads are display ads, business and professional cards, classified ads (each small ad under WANTED, FOR SALE, FOR RENT, LOST and the like is its own ad), legal notices, and paid reading notices set like news. News, editorials, fiction, market reports and the paper's own masthead are not ads.

Write one JSON object per ad, one per line (JSONL), nothing else:
{{"blocks": [block numbers that make up the ad], "format": "display|card|classified|legal|reading_notice", "advertiser": "name or null",
  "items": [{{"text": "the product or service as printed, short", "priced": true, "price_text": "verbatim", "price_cents": number or null,
             "price_high_cents": number or null, "is_range": false, "qty_for_price": 1, "unit": "each|pair|yd|lb|doz|...|other", "regular_price_cents": number or null}}]}}

Rules:
- An ad that spans several blocks lists all of them; a block that holds several small ads may appear in several ads.
- One item per product or service the ad names. Unpriced products get "priced": false and null price fields.
- A price printed once for a list of products ("29c" over a list of kettles) is written on every product of that list: one item each.
- Several prices for one product (sizes, grades): one item per price. A range ("$10 to $25") is one item with is_range true, the low end in price_cents and the high end in price_high_cents.
- price_cents is the price in cents as a number: "$1.19" -> 119, "3 for 25c" -> 25 with qty_for_price 3, "12 1/2c" -> 12.5. "Regular", "worth" and "was" prices go in regular_price_cents, not price_cents.
- Never guess a figure the OCR garbled: copy it into price_text and leave price_cents null.

Blocks:
{blocks}
"""
params = {p["page_id"]: p for p in json.load(open(a.params))["pages"]}

def blocks_of(pid):
    d = json.load(open(src / pid / f"{pid}.json", encoding="utf-8")); B = d[0] if d and isinstance(d[0], list) else d
    out_ = []
    for b in B:
        t = re.sub(r"<[^>]+>", " ", b.get("content") or ""); t = re.sub(r"[ \t]+", " ", t).strip()
        if b.get("label") in ("image", "chart", "seal") or not t: continue
        x0, y0, x1, y1 = [v / 1000 for v in b["bbox_2d"]]
        out_.append(dict(i=len(out_) + 1, box=[x0, y0, x1, y1], text=t))
    return out_

def chat(prompt):
    body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens, messages=[{"role": "user", "content": prompt}], chat_template_kwargs={"enable_thinking": bool(a.think)})
    t = time.time(); err = None
    for k in range(3):
        try:
            x = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), HDR), timeout=3600)); break
        except Exception as e: err = e; time.sleep(5 * (k + 1))
    else: return "", dict(error=str(err))
    u = x.get("usage", {}); txt = re.sub(r"<think>.*?</think>", "", x["choices"][0]["message"].get("content") or "", flags=re.S)
    return txt, dict(sec=round(time.time() - t, 1), in_tok=u.get("prompt_tokens") or 0, out_tok=u.get("completion_tokens") or 0, finish=x["choices"][0].get("finish_reason"))

def one(pid):
    p = params[pid]; B = blocks_of(pid); byi = {b["i"]: b for b in B}
    rows = "\n".join(f"{b['i']}\t{b['box'][0]:.3f},{b['box'][1]:.3f},{b['box'][2]:.3f},{b['box'][3]:.3f}\t{b['text'].replace(chr(10), ' / ')}" for b in B)
    ans, u = chat(PROMPT.format(paper=p.get("paper", "").replace(" [volume]", ""), date=p.get("pub_date", ""), blocks=rows))
    od = out / pid; od.mkdir(exist_ok=True); n = 0
    for old in od.glob("a*.json"): old.unlink()
    for l in ans.splitlines():
        l = l.strip().strip("`")
        if not l.startswith("{"): continue
        try: d = json.loads(l)
        except Exception: continue
        bl = [byi[i] for i in d.get("blocks") or [] if isinstance(i, int) and i in byi]
        if not bl: continue
        n += 1; box = [min(b["box"][0] for b in bl), min(b["box"][1] for b in bl), max(b["box"][2] for b in bl), max(b["box"][3] for b in bl)]
        items = []
        for it in d.get("items") or []:
            if not isinstance(it, dict): continue
            pc = it.get("price_cents"); pc = pc if isinstance(pc, (int, float)) else None
            items.append(dict(text=str(it.get("text") or ""), product=str(it.get("text") or ""), brand=None, branded=False, priced=bool(it.get("priced")) or pc is not None,
                              price_text=it.get("price_text"), price_cents=pc, price_high_cents=it.get("price_high_cents") if isinstance(it.get("price_high_cents"), (int, float)) else None,
                              is_range=bool(it.get("is_range")), qty_for_price=it.get("qty_for_price") or 1, unit=it.get("unit") or "other", size_text=None,
                              regular_price_cents=it.get("regular_price_cents") if isinstance(it.get("regular_price_cents"), (int, float)) else None, discount_text=None, legible="yes"))
        rec = dict(schema="ads_page/v2", page_id=pid, ad_id=f"{pid}_a{n:03d}", lccn=p.get("lccn"), pub_date=p.get("pub_date"), page_seq=p.get("page_seq"),
                   bbox=[round(v, 3) for v in box], columns=None, format=d.get("format") if d.get("format") in ("display", "card", "classified", "legal", "reading_notice") else "display",
                   section_heading=None, full_text="\n".join(b["text"] for b in bl), found_in="layout", legible="yes", cut_off=False, ad_kind="other", contains_market_table=False,
                   has_prices=any(i["priced"] for i in items), advertiser=dict(name=d.get("advertiser"), address_text=None, town=None, state=None, branch_or_chain=False, phone_text=None),
                   sale_dates_text=None, items=items, rates=[], notes=None, transcriber=dict(who="small-model test", model_note=f"GLM-OCR blocks + {a.model}"))
        json.dump(rec, open(od / f"a{n:03d}.json", "w"), indent=1, ensure_ascii=False)
    json.dump(dict(schema="ads_page/v2", page_id=pid, lccn=p.get("lccn"), pub_date=p.get("pub_date"), page_seq=p.get("page_seq"), fetch_failed=False, n_ads=n,
                   page_notes="small-model feasibility test", transcriber=dict(who="small-model test")), open(od / "page.json", "w"), indent=1)
    return pid, n, len(B), u

pids = [pid for pid in params if (src / pid / f"{pid}.json").exists()]
U = {}; t0 = time.time()
with ThreadPoolExecutor(a.workers) as ex:
    for pid, n, nb, u in ex.map(one, pids):
        U[pid] = dict(ads=n, blocks=nb, **u); print(pid, n, "ads from", nb, "blocks", u, flush=True)
json.dump(dict(wall_sec=round(time.time() - t0, 1), pages=U), open(out / "_usage.json", "w"), indent=1)
