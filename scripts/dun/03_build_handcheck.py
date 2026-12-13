#!/usr/bin/env python3
"""Build the hand-check CSV for Dun Reference Book, Jan 1910 (Vol. 167 pt 1), image 0300, printed p.16 (Iowa).
Input: output/dun/handcheck/raw/passA_*.txt (pipe format; T = town header, F = firm row), with pass-B corrections applied in place.
Output: output/dun/handcheck/jan1910_iowa_p16_rows.csv plus a check report printed to stdout.
Decoding uses data/dun/key_ratings_1910.csv."""
import csv, re, json, difflib
from pathlib import Path
R = Path(__file__).resolve().parents[2]
RAW = R / "output/dun/handcheck/raw"
key = {r["capital_code"]: r for r in csv.DictReader(open(R / "data/dun/key_ratings_1910.csv"))}
GR = ["high", "good", "fair", "limited"]

def decode(cap, cred):
    lo = hi = grade = ""; flag = []
    if cap:
        k = key.get(cap)
        if not k: flag.append("unknown_capital_code"); return lo, hi, grade, flag
        lo, hi = k["worth_low_usd"], k["worth_high_usd"]
        if cred:
            m = [g for g in GR if k["credit_" + g] == cred]
            if m: grade = m[0]
            else: flag.append("credit_not_allowed_for_capital")
    elif cred:
        k = key["(credit only)"]
        m = [g for g in GR if k["credit_" + g] == cred]
        grade = m[0] if m else ""
        if not m: flag.append("credit_only_code_not_1_2_3_4")
    return lo, hi, grade, flag

order = ["top_c1", "top_c2", "top_c3", "top_c4", "top_c5", "dav_c1a", "dav_c1b", "dav_c2a", "dav_c2b", "dav_c3a", "dav_c3b", "dav_c4a", "dav_c4b", "dav_c5a", "dav_c5b"]
rows, town, county, pop, bank = [], "", "", "", ""
for seg in order:
    col = int(re.search(r"c(\d)", seg).group(1)); block = "small_towns" if seg.startswith("top") else "davenport"
    line = 0 if not seg.endswith("b") else line  # continue numbering in lower half of a column
    for raw in open(RAW / f"passA_{seg}.txt"):
        if raw.startswith("#") or not raw.strip(): continue
        p = raw.rstrip("\n").split("|")
        if p[0] == "T":
            name = p[1]
            if name.startswith("(") and "cont" in name:
                if "continued from p.15" in name: town, county, pop, bank = "(continued from p.15; town not on this page)", "", "", ""
                continue
            town, county, pop, bank = name, p[2], p[4], p[5]
            continue
        _, sym, firm, trade, cap, cred, note = (p + [""] * 7)[:7]
        line += 1
        lo, hi, grade, flag = decode(cap, cred)
        rows.append(dict(edition_date="1910-01", volume="167 pt 1", loc_image="jan1910v167p1:0300", page=16, block=block, column=col, line=line,
                         state="IA", town=town, county=county, town_population_if_given=pop, banking_note=bank,
                         margin_trade_symbol=sym, firm_name=firm, line_of_trade=trade,
                         capital_rating_code=cap, credit_rating_code=cred, divided_liability_d=("(d)" in note),
                         worth_low_usd=lo, worth_high_usd=hi, credit_grade=grade,
                         notes=note.replace("(d); ", "").replace("(d)", "").strip(), check_flags=";".join(flag)))
out = R / "output/dun/handcheck/jan1910_iowa_p16_rows.csv"
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), "rows ->", out)
print("rows with capital code:", sum(1 for r in rows if r["capital_rating_code"]), " with credit code:", sum(1 for r in rows if r["credit_rating_code"]),
      " unrated (neither):", sum(1 for r in rows if not r["capital_rating_code"] and not r["credit_rating_code"]))
print("key-consistency flags:", [(r["firm_name"], r["capital_rating_code"], r["credit_rating_code"], r["check_flags"]) for r in rows if r["check_flags"]])
# independent check: does each firm's first name token appear in LoC's own OCR of the page?
ocr = list(json.load(open(R / "data/dun/loc_ocr_jan1910v167p1_0300.json")).values())[0]["full_text"]
toks = set(re.findall(r"[A-Za-z][A-Za-z'’\-]{2,}", ocr))
miss = []
for r in rows:
    t = re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", r["firm_name"])
    if not t: continue
    if t[0] not in toks:
        close = difflib.get_close_matches(t[0], toks, n=1, cutoff=0.75)
        miss.append((r["firm_name"], close[0] if close else None))
print(f"first-token not found verbatim in LoC OCR: {len(miss)} of {len(rows)}; with a close OCR match: {sum(1 for m in miss if m[1])}")
for m in miss: 
    if not m[1]: print("   no OCR match:", m[0])

# OCR usability: share of rows where one LoC OCR line holds the firm's first token AND (if rated) its rating codes.
lines = [l for l in ocr.split("\n")]
def norm(s): return s.replace("½", "%").replace("1/2", "%")
ok_name = ok_full = 0
for r in rows:
    t = re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", r["firm_name"])
    if not t: continue
    cand = [l for l in lines if t[0] in l]
    if cand: ok_name += 1
    need = [x for x in (r["capital_rating_code"], r["credit_rating_code"]) if x]
    if cand and all(any(re.search(r"(?<![A-Za-z])" + re.escape(norm(x)) + r"(?![A-Za-z])", norm(l).replace("¥", "%")) for l in cand) for x in need):
        ok_full += 1
print(f"OCR usability: firm token on some OCR line {ok_name}/{len(rows)} = {ok_name/len(rows):.0%}; token AND all rating codes on the same OCR line {ok_full}/{len(rows)} = {ok_full/len(rows):.0%}")
