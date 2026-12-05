#!/usr/bin/env python3
"""Evaluate local Tesseract OCR (free, no API) + rule parsing against the hand-checked rows.
Usage: python3 05_tesseract_eval.py <dir with B_top_c*{u,l}.jpg and B_dav_c1_*.jpg full-res crops>
Fetch crops with IIIF: https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:jan1910v167p1:0300/{x},{y},{w},{h}/full/0/default.jpg
(regions listed in output/dun/handcheck/README.md)."""
import csv, re, subprocess, sys, difflib
from pathlib import Path
R = Path(__file__).resolve().parents[2]; D = Path(sys.argv[1])
key = {r["capital_code"]: r for r in csv.DictReader(open(R / "data/dun/key_ratings_1910.csv"))}
CAPS = ["AA", "A+", "A", "B+", "B", "C+", "C", "D+", "D", "E", "F", "G", "H", "J", "K", "L", "M"]
def allowed(cap): k = key[cap]; return {k["credit_" + g] for g in ("high", "good", "fair", "limited") if k["credit_" + g]}
segs = {"top": [f"B_top_c{i}{h}.jpg" for i in range(1, 6) for h in "ul"], "dav1": [f"B_dav_c1_{s}.jpg" for s in range(4)]}
def norm_cred(s):
    s = s.replace("½", "½").replace("%", "½").replace("}", "½").replace("¥", "½")
    s = re.sub(r"^3[Bb4]e?$|^Be$|^8½$|^3\s?½$|^34$", "3½", s); s = re.sub(r"^2[Bb4]$|^24$", "2½", s); s = re.sub(r"^1[Bb4]$|^14$", "1½", s)
    s = {"8": "3", "Al": "A1", "AI": "A1", "Ai": "A1"}.get(s, s)
    return s
def parse(line):
    line = line.strip()
    m = re.search(r"(?:\.{2,}|\s)([A-Z][+t]?|AA|A\s?A|AtA[1Il])\s*([A-Z]?[0-9%½}Bb¥]{1,3}e?)?\s*$", line)
    cap = cred = ""
    if m:
        c = m.group(1).replace(" ", "").replace("t", "+")
        if c.startswith("AtA"): c, cr = "A+", "A1"
        else: cr = norm_cred(m.group(2) or "")
        if c in CAPS: cap, cred = c, cr
        line = line[:m.start()]
    name = re.sub(r"^[^A-Za-z]*[^\sA-Za-z]?\s*", "", line).split("..")[0].strip(" .,")
    return name, cap, cred
ocr = []
for k, files in segs.items():
    for f in files:
        txt = subprocess.run(["tesseract", str(D / f), "-", "--psm", "6"], capture_output=True, text=True).stdout
        ocr += [parse(l) for l in txt.split("\n") if l.strip()]
truth = [r for r in csv.DictReader(open(R / "output/dun/handcheck/jan1910_iowa_p16_rows.csv")) if r["block"] == "small_towns" or (r["block"] == "davenport" and r["column"] == "1")]
names = [o[0] for o in ocr]
n = len(truth); nm = cap_ok = cred_ok = both_ok = 0; valid = 0
for t in truth:
    m = difflib.get_close_matches(t["firm_name"][:18], [x[:18] for x in names], n=1, cutoff=0.6)
    if not m: continue
    o = ocr[[x[:18] for x in names].index(m[0])]
    nm += difflib.SequenceMatcher(None, t["firm_name"][:18], o[0][:18]).ratio() >= 0.85
    c1 = o[1] == t["capital_rating_code"]; c2 = o[2] == t["credit_rating_code"]
    cap_ok += c1; cred_ok += c2; both_ok += c1 and c2
    if o[1] and o[2] and o[1] in key: valid += o[2] in allowed(o[1])
print(f"rows {n}; name ≥0.85 similar {nm/n:.0%}; capital code exact {cap_ok/n:.0%}; credit code exact {cred_ok/n:.0%}; both exact {both_ok/n:.0%}")
