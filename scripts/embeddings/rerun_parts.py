"""Which part of a rerun ad changes: the price lines or the copy? (follow-up to rerun_ads.py; no new downloads)

python3 -I scripts/embeddings/rerun_parts.py SUBSET.jsonl ALTO_DIR HANDCHECK_PAIRS.csv HANDCHECK_JUDG.csv OUTDIR
For each NN ad in the 36 issues of rerun_ads.py, takes the ALTO text lines whose centre lies in the ad box and labels
each line price-bearing (a $ or cents figure, a number with a unit, a %, or a number range) or copy.
Rerun pairs use the rerun_ads.py rule (cos >= 0.9, or >= 0.7 with box size within 5%), for the previous week and
within 8 weeks. Lines are matched between the two printings with difflib; a line is unchanged if its best match has
ratio >= TAU and, for price lines, the same numbers. TAU is set on the hand-checked identical pairs (see output).
"""
import collections, csv, difflib, json, os, re, sys
import datetime as dt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xml.etree.ElementTree as ET  # noqa: E402

PRICE = re.compile(r"\$\s?\d|\d\s?(c|cts|cents|¢)\b|\d\s?%|\bper cent|\d+(\.\d+)?\s?(per|a|each|lb|lbs|doz|yd|yds|yard|bu|bushel|pair|ton|gal|qt|pt|can|box|week|month|year)\b|\d+\s?(to|-|@)\s?\$?\d", re.I)
NUM = re.compile(r"\d+")
PAPERS = ["sn85042354", "sn83016348", "sn85038292"]
START, WEEKS = dt.date(1910, 3, 2), 12


def alto_lines(path):
    root = ET.parse(path).getroot()
    ns = root.tag.split("}")[0].strip("{")
    page = root.find(f".//{{{ns}}}Page")
    W, H = float(page.get("WIDTH")), float(page.get("HEIGHT"))
    out = []
    for tl in root.iter(f"{{{ns}}}TextLine"):
        ws = [s.get("CONTENT", "") for s in tl.iter(f"{{{ns}}}String")]
        if not ws:
            continue
        x, y, w, h = (float(tl.get(k, 0)) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        out.append({"t": " ".join(ws), "cx": (x + w / 2) / W, "cy": (y + h / 2) / H, "a": (w / W) * (h / H)})
    return out


def main():
    src, altodir, hp, hj, out = sys.argv[1:6]
    os.makedirs(out, exist_ok=True)
    rows = [json.loads(l) for l in open(src)]
    by = collections.defaultdict(list)
    for r in rows:
        if r["lccn"] in PAPERS:
            by[(r["lccn"], r["pub_date"])].append(r)
    ads = []
    for l in PAPERS:
        dates = sorted({d for (x, d) in by if x == l})
        for w in range(WEEKS):
            t = START + dt.timedelta(weeks=w)
            near = [d for d in dates if abs((dt.date.fromisoformat(d) - t).days) <= 3]
            if near:
                d = min(near, key=lambda d: abs((dt.date.fromisoformat(d) - t).days))
                for r in by[(l, d)]:
                    r["week"] = w; ads.append(r)
    cache = {}
    for r in ads:
        parts = r["filepath"].split("/")
        lccn, dateed, seq = parts[2], parts[4], parts[5]
        p = os.path.join(altodir, f"{lccn}_{dateed}_{seq}.xml")
        if p not in cache:
            cache[p] = alto_lines(p) if os.path.exists(p) else None
        L = cache[p]
        x0, y0, x1, y1 = r["box"]
        r["lines"] = [] if L is None else [ln for ln in L if x0 <= ln["cx"] <= x1 and y0 <= ln["cy"] <= y1]
        r["has_alto"] = L is not None
        for ln in r["lines"]:
            ln["price"] = bool(PRICE.search(ln["t"]))
    have = [r for r in ads if r["has_alto"] and r["lines"]]
    # 1. share of copy vs price lines
    ch = collections.Counter(); ar = collections.Counter()
    for r in have:
        for ln in r["lines"]:
            k = "price" if ln["price"] else "copy"
            ch[k] += len(ln["t"]); ar[k] += ln["a"]
    priced_ads = [r for r in have if any(ln["price"] for ln in r["lines"])]
    chp = collections.Counter(); arp = collections.Counter()
    for r in priced_ads:
        for ln in r["lines"]:
            k = "price" if ln["price"] else "copy"
            chp[k] += len(ln["t"]); arp[k] += ln["a"]
    L = [f"ads with ALTO lines: {len(have)} of {len(ads)}; ads with at least one price line: {len(priced_ads)} ({len(priced_ads)/len(have):.0%})",
         f"all ads: copy lines are {ch['copy']/sum(ch.values()):.0%} of characters, {ar['copy']/sum(ar.values()):.0%} of line area",
         f"ads with prices: copy lines are {chp['copy']/sum(chp.values()):.0%} of characters, {arp['copy']/sum(arp.values()):.0%} of line area"]
    # 2. rerun pairs
    from sentence_transformers import SentenceTransformer
    import numpy as np
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    E = m.encode([" ".join(r["ocr"])[:2000] for r in ads], normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    for i, r in enumerate(ads):
        r["i"] = i

    def best(r, k):
        prev = [q for q in ads if q["lccn"] == r["lccn"] and r["week"] - k <= q["week"] < r["week"]]
        if not prev:
            return None
        s = E[[q["i"] for q in prev]] @ E[r["i"]]
        j = int(np.argmax(s)); q = prev[j]
        wa = (r["box"][2] - r["box"][0]) / max(1e-6, q["box"][2] - q["box"][0])
        ha = (r["box"][3] - r["box"][1]) / max(1e-6, q["box"][3] - q["box"][1])
        size = max(wa, 1 / wa, ha, 1 / ha)
        return q if (s[j] >= 0.9 or (s[j] >= 0.7 and size <= 1.05)) else None

    def compare(a, b, tau):
        """lines of b (later) vs a (earlier): returns sets of changed price / copy lines (both directions)."""
        res = {"price_changed": 0, "copy_changed": 0, "price_lines": 0, "copy_lines": 0, "copy_chars_unchanged": 0, "chars": 0}
        for X, Y in ((b["lines"], a["lines"]), (a["lines"], b["lines"])):
            for ln in X:
                cands = [difflib.SequenceMatcher(None, ln["t"], y["t"]).ratio() for y in Y] or [0]
                j = int(np.argmax(cands)); r_ = cands[j]
                same = r_ >= tau and (not ln["price"] or NUM.findall(ln["t"]) == NUM.findall(Y[j]["t"]))
                k = "price" if ln["price"] else "copy"
                if X is b["lines"]:
                    res[f"{k}_lines"] += 1; res["chars"] += len(ln["t"])
                    if same and k == "copy":
                        res["copy_chars_unchanged"] += len(ln["t"])
                if not same:
                    res[f"{k}_changed"] += 1
        return res

    # tolerance from hand-checked identical pairs
    J = {int(str(r["pair"]).lstrip("P")): r for r in csv.DictReader(open(hj))}
    url2ad = {r["iiif_region_url"]: r for r in ads}
    calib = []
    for p in csv.DictReader(open(hp)):
        j = J.get(int(p["pair"]))
        a, b = url2ad.get(p["earlier_url"]), url2ad.get(p["url"])
        if j and a and b and a["lines"] and b["lines"]:
            calib.append((j["content"], a, b))
    L.append(f"hand-checked pairs with ALTO lines: {len(calib)}")
    for tau in (0.6, 0.7, 0.8):
        ident = [compare(a, b, tau) for c, a, b in calib if c == "identical"]
        fp = sum(x["copy_changed"] for x in ident) / max(1, sum(x["copy_lines"] for x in ident))
        fpp = sum(x["price_changed"] for x in ident) / max(1, sum(x["price_lines"] for x in ident))
        cl = sum(1 for x in ident if x["copy_changed"] == 0 and x["price_changed"] == 0)
        L.append(f"  tau {tau}: on {len(ident)} identical pairs, copy lines falsely 'changed' {fp:.0%}, price lines {fpp:.0%}; pairs coming out fully identical {cl}/{len(ident)}")
    TAU = 0.7
    for k in (1, 8):
        cats = collections.Counter(); cu = ct = 0
        for r in have:
            if r["week"] < k:
                continue
            q = best(r, k)
            if not q or not q["lines"]:
                continue
            x = compare(q, r, TAU)
            if x["copy_changed"] == 0 and x["price_changed"] == 0:
                c = "identical"
            elif x["copy_changed"] == 0:
                c = "only price lines changed"
            elif x["price_changed"] == 0 and x["price_lines"] > 0:
                c = "only copy changed"
            else:
                c = "copy changed (and prices, or no price lines)"
            cats[c] += 1; cu += x["copy_chars_unchanged"]; ct += x["chars"]
        n = sum(cats.values())
        L.append(f"reruns within {k} week(s), tau {TAU}: {n} pairs: " + ", ".join(f"{c} {v} ({v/n:.0%})" for c, v in cats.most_common())
                 + f"; unchanged copy is {cu/max(1,ct):.0%} of the rerun ads' characters")
    open(os.path.join(out, "parts_summary.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
