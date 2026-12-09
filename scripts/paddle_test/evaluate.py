"""Score Paddle vs LoC OCR against the readers' rows (Paddle test, notes/paddle_ocr_test.md).

python3 scripts/paddle_test/evaluate.py WORK_DIR RESULTS_DIR OUT_DIR
WORK_DIR holds sample.json, paddle_crops.jsonl, loc_text.jsonl, parsed_paddle.jsonl, parsed_loc.jsonl (and, if present,
paddle_pages.jsonl, parsed_paddle_pages.jsonl, parsed_loc_pages.jsonl).
Price keys: a price string -> tuple of numbers ("3 55@3 75" -> (3.55, 3.75); "12½c" -> (12.5,); "$1.25" -> (1.25,)),
so "60@65" and "60 @ 65" match, but a misread digit does not. Rows match as multisets within an issue.
"""
import collections, json, os, re, sys

FR = {"½": .5, "¼": .25, "¾": .75, "⅛": .125, "⅜": .375, "⅝": .625, "⅞": .875, "⅓": 1 / 3, "⅔": 2 / 3}
COMM = re.compile(r"skins?|pelts|tallow|wheat|corn|oats|rye|barley|flour|meal|bran|shorts|middlings|hay|straw|butter|eggs?|"
                  r"lard|hogs?|cattle|steers|cows|sheep|lambs|calves|veal|chickens?|hens|turkeys|ducks|geese|poultry|potatoes|"
                  r"beans|onions|apples|hides?|wool|beef|pork|hams?|shoulders|sides|bacon|cheese|honey|timothy|clover|flax|"
                  r"seed|millet|coal|wood|salt|sugar|coffee|springs|roosters|cream|tea|rice|molasses|feathers|tallow", re.I)


def norm_text(s):
    s = (s or "").lower()
    s = re.sub(r"\\frac\{(\d)\}\{(\d)\}", r" \1/\2", s).replace("$", " ").replace("\\", "")
    s = s.replace("[", "").replace("]", "").replace(",", "")
    for k, v in FR.items():
        s = re.sub(r"(\d)\s*" + k, lambda m, v=v: m.group(1) + f"+{v}", s)
        s = s.replace(k, f"0+{v}")
    s = re.sub(r"(\d+)[ -]+([1357])[/-]([248])(?!\d)", lambda m: f"{m.group(1)}+{int(m.group(2)) / int(m.group(3))}", s)
    s = re.sub(r"(?<![\d/])([1357])/([248])(?!\d)", lambda m: f"0+{int(m.group(1)) / int(m.group(2))}", s)
    return s


def nums(s, spaced_decimal=True):
    """Numbers in a price string, in order. '1 00' -> 1.00 (spaced cents, as printed in price lists)."""
    s = norm_text(s)
    if spaced_decimal:
        s = re.sub(r"\b(\d{1,2})\s+(\d{2})\b", r"\1.\2", s)
    out = []
    for m in re.finditer(r"(\d*\.\d+|\d+)(\+\d+(?:\.\d+)?)?", s):
        try:
            v = float(m.group(1)) + (float(m.group(2)[1:]) if m.group(2) else 0)
        except ValueError:
            continue
        out.append(round(v, 3))
    return out


def pkey(p):
    return tuple(nums(p))


def ckey(c):
    m = COMM.search(c or "")
    w = m.group(0).lower() if m else (re.findall(r"[a-z]{3,}", (c or "").lower()) or ["?"])[0]
    return w.rstrip("s")


def text_values(t):
    """Every number the OCR text could be read as (both '3 55' -> 3.55 and 3, 55), as a set."""
    return set(nums(t, True)) | set(nums(t, False))


def ov(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def reader_rows(d, crops, only_in_crops=True):
    out = []
    for r in d.get("reports") or []:
        if r.get("distant"):
            continue
        if only_in_crops and r.get("bbox") and not any(c["page_seq"] == r["page_seq"] and ov(c["box"], r["bbox"]) > 0 for c in crops):
            continue
        for w in r.get("rows") or []:
            out.append(dict(c=ckey((w.get("commodity_text") or "") + " " + (w.get("grade_text") or "")), p=pkey(w.get("price_text")),
                            raw=w.get("price_text"), comm=w.get("commodity_text")))
    return [x for x in out if x["p"]]


def match(ref, got):
    a = collections.Counter(x["p"] for x in ref); b = collections.Counter(x["p"] for x in got)
    pc = sum((a & b).values())
    a2 = collections.Counter((x["c"], x["p"]) for x in ref); b2 = collections.Counter((x["c"], x["p"]) for x in got)
    cc = sum((a2 & b2).values())
    return pc, cc


PRICE = re.compile(r"^[\s$.,@\d½¼¾⅛⅜⅝⅞/\-a-z]*\d[\s$.,@\d½¼¾⅛⅜⅝⅞/\-]*(c|cts?|cents)?\.?$", re.I)


def rows_from_raw(raw):
    """Haiku's tab-separated lines -> rows, tolerating a dropped field (it sometimes leaves out grade or unit):
    the last field is L/D, the price is the first middle field that looks like a price."""
    out = []
    for ln in (raw or "").splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if len(f) < 3 or f[-1][:1].upper() not in "LD":
            continue
        mid = f[1:-1]
        pr = next((x for x in (mid[1:2] + mid) if x and PRICE.match(x) and not re.fullmatch(r"(per\s.*|-)", x)), None)
        if pr:
            out.append(dict(commodity=f[0], grade=mid[0] if len(mid) > 2 else None, price=pr, local=f[-1][:1].upper() == "L"))
    return out


def load_jsonl(p):
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def main():
    W, R, O = sys.argv[1:4]
    os.makedirs(O, exist_ok=True)
    S = json.load(open(os.path.join(W, "sample.json")))
    PT = {os.path.relpath(d["img"], "data") if not d["img"].startswith("data") else d["img"]: d for d in load_jsonl(os.path.join(W, "paddle_crops.jsonl"))}
    PT = {d["img"]: d for d in load_jsonl(os.path.join(W, "paddle_crops.jsonl"))}
    LT = {d["img"]: d for d in load_jsonl(os.path.join(W, "loc_text.jsonl"))}
    PP = {d["issue"]: d for d in load_jsonl(os.path.join(W, "parsed_paddle.jsonl"))}
    PL = {d["issue"]: d for d in load_jsonl(os.path.join(W, "parsed_loc.jsonl"))}
    per = []
    for s in S:
        iid = s["issue"]
        imgs = [f"data/{iid}/{c['tag']}.jpg" for c in s["crops"]]
        if not all(i in PT for i in imgs):
            continue
        rec = dict(issue=iid, kind=s["kind"], decade=s["decade"], ocr_q=s.get("ocr_q"))
        A = json.load(open(os.path.join(R, iid, "issue.json")))
        B = json.load(open(os.path.join(R, iid + "_R", "issue.json"))) if os.path.exists(os.path.join(R, iid + "_R", "issue.json")) else None
        crops = s["crops"]
        if s["kind"] == "miss":    # reference = the reading that found the report; crops include its box ('truth')
            ref = reader_rows(A, crops) or (reader_rows(B, crops) if B else [])
        elif s["kind"] == "mixed" and iid == "ML_sn84020107_19140316e1":
            ref = []
        else:
            ref = reader_rows(A, crops)
        other = reader_rows(B, crops) if (B and s["kind"] == "gold") else None
        rec["ref_rows"] = len(ref)
        ptxt = "\n".join(PT[i]["text"] for i in imgs); ltxt = "\n".join(LT.get(i, {}).get("text", "") for i in imgs)
        rec["paddle_secs"] = sum(PT[i]["secs"] for i in imgs)
        # (b) are the reader's price numbers present in the OCR text at all?
        pv, lv = text_values(ptxt), text_values(ltxt)
        vals = [v for x in ref for v in x["p"]]
        rec["vals"] = len(vals); rec["vals_in_paddle"] = sum(v in pv for v in vals); rec["vals_in_loc"] = sum(v in lv for v in vals)
        rec["prices_all_in_paddle"] = sum(all(v in pv for v in x["p"]) for x in ref)
        rec["prices_all_in_loc"] = sum(all(v in lv for v in x["p"]) for x in ref)
        # (a) parsed rows
        for tag, P in (("paddle", PP), ("loc", PL)):
            if iid not in P:
                continue
            got = [dict(c=ckey((r["commodity"] or "") + " " + (r.get("grade") or "")), p=pkey(r["price"]), raw=r["price"], comm=r["commodity"])
                   for r in rows_from_raw(P[iid].get("raw")) if r["local"]]
            got = [g for g in got if g["p"]]
            pc, cc = match(ref, got)
            rec[f"{tag}_rows"] = len(got); rec[f"{tag}_match_price"] = pc; rec[f"{tag}_match_comm_price"] = cc
            rec[f"{tag}_extra"] = len(got) - pc
            rec[f"{tag}_parse_cost"] = P[iid].get("cost_usd")
        if other is not None:
            pc, cc = match(ref, other)
            rec["readerB_rows"] = len(other); rec["readerB_match_price"] = pc; rec["readerB_match_comm_price"] = cc
        per.append(rec)
    json.dump(per, open(os.path.join(O, "per_issue.json"), "w"), indent=1)

    def agg(rs, k):
        return sum(r.get(k) or 0 for r in rs)
    lines = []
    for kind in ("gold", "miss", "empty", "mixed"):
        rs = [r for r in per if r["kind"] == kind]
        if not rs:
            continue
        ref = agg(rs, "ref_rows")
        line = dict(kind=kind, issues=len(rs), ref_rows=ref)
        for tag in ("paddle", "loc", "readerB"):
            if any(f"{tag}_rows" in r for r in rs):
                line[f"{tag}_rows"] = agg(rs, f"{tag}_rows")
                line[f"{tag}_recall_price"] = round(agg(rs, f"{tag}_match_price") / ref, 3) if ref else None
                line[f"{tag}_recall_comm_price"] = round(agg(rs, f"{tag}_match_comm_price") / ref, 3) if ref else None
                line[f"{tag}_extra"] = agg(rs, f"{tag}_rows") - agg(rs, f"{tag}_match_price")
                line[f"{tag}_issues_with_local_rows"] = sum((r.get(f"{tag}_rows") or 0) > 0 for r in rs)
        v = agg(rs, "vals")
        if v:
            line["vals_in_paddle_text"] = round(agg(rs, "vals_in_paddle") / v, 3)
            line["vals_in_loc_text"] = round(agg(rs, "vals_in_loc") / v, 3)
            line["prices_whole_in_paddle_text"] = round(agg(rs, "prices_all_in_paddle") / ref, 3)
            line["prices_whole_in_loc_text"] = round(agg(rs, "prices_all_in_loc") / ref, 3)
        line["paddle_secs_per_issue"] = round(agg(rs, "paddle_secs") / len(rs), 1)
        lines.append(line)
    # by decade, gold
    for de in range(1870, 1920, 10):
        rs = [r for r in per if r["kind"] == "gold" and r["decade"] == de]
        ref = agg(rs, "ref_rows")
        if ref:
            lines.append(dict(kind=f"gold {de}s", issues=len(rs), ref_rows=ref,
                              paddle_recall_price=round(agg(rs, "paddle_match_price") / ref, 3),
                              loc_recall_price=round(agg(rs, "loc_match_price") / ref, 3),
                              readerB_recall_price=round(agg(rs, "readerB_match_price") / ref, 3),
                              vals_in_paddle_text=round(agg(rs, "vals_in_paddle") / max(1, agg(rs, "vals")), 3),
                              vals_in_loc_text=round(agg(rs, "vals_in_loc") / max(1, agg(rs, "vals")), 3)))
    json.dump(lines, open(os.path.join(O, "summary.json"), "w"), indent=1)
    for l in lines:
        print(json.dumps(l))


if __name__ == "__main__":
    main()
