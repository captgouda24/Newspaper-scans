"""Parse OPR Bulletin 41 (1909 road mileage) Table 69, Pennsylvania, from the PDF text layer
(pdftotext -layout of https://archive.org/download/mileagecostofpub41penn/mileagecostofpub41penn.pdf).
County names are often missing in the OCR; rows are in alphabetical order (Philadelphia has no rural
roads and no row), so names are assigned by position and checked against names that did survive and
against the per-county shares quoted in the text (Lebanon 12.99, Blair 20.38, Berks 23.13, Montgomery
23.48, Allegheny 25.33, Delaware 42.84).
Columns kept: total miles, improved miles (total), percent improved; the macadam/brick/gravel split is
too misaligned in the OCR to trust and is left out.
Usage: python scripts/maps/13_opr_b41_pa.py data/raw/maps/opr/opr_bulletin41_1909_layout.txt data/maps/opr1909_pa_county.csv"""
import sys, re, pandas as pd
C = ("Adams Allegheny Armstrong Beaver Bedford Berks Blair Bradford Bucks Butler Cambria Cameron Carbon Centre "
     "Chester Clarion Clearfield Clinton Columbia Crawford Cumberland Dauphin Delaware Elk Erie Fayette Forest "
     "Franklin Fulton Greene Huntingdon Indiana Jefferson Juniata Lackawanna Lancaster Lawrence Lebanon Lehigh "
     "Luzerne Lycoming McKean Mercer Mifflin Monroe Montgomery Montour Northampton Northumberland Perry Pike "
     "Potter Schuylkill Snyder Somerset Sullivan Susquehanna Tioga Union Venango Warren Washington Wayne "
     "Westmoreland Wyoming York").split()
L = open(sys.argv[1]).read().split("\n")
i0 = next(i for i, l in enumerate(L) if "Table 69." in l and "Mileage of public roads, 1909." in l and "Continued" not in l)
i1 = next(i for i in range(i0, len(L)) if L[i].strip().startswith("Total") and "87" in L[i])
def num(s):
    t = re.sub(r"[^0-9.]", "", s.replace(" ", ""))
    if t.count(".") > 1: t = t[:t.rfind(".")].replace(".", "") + t[t.rfind("."):]   # OCR '1.723.14' = 1,723.14
    try: return float(t)
    except ValueError: return float("nan")
rows = []
for l in L[i0:i1]:
    cells = [c.strip() for c in re.split(r"\s{2,}", l.strip()) if c.strip()]
    if not cells or "Table" in l or "APPENDIX" in l: continue
    name = cells[0] if re.match(r"^[A-Za-z][A-Za-z .]*$", cells[0]) else ""
    nums = cells[1:] if name else cells
    nums = [c for c in nums if re.search(r"\d", c)]
    if not nums or "." not in nums[0]: continue
    tot = num(nums[0])
    if not (100 < tot < 4000): continue
    pct = num(nums[-1]) if len(nums) >= 2 else float("nan")
    imp = num(re.sub(r"^\d\s+(?=\d)", "", nums[-2])) if len(nums) >= 3 else float("nan")  # drop footnote digit
    rows.append(dict(ocr_name=name.strip(" ."), total_mi=tot, improved_mi=imp, pct_improved=pct))
D = pd.DataFrame(rows)
print(D[["ocr_name","total_mi","improved_mi","pct_improved"]].to_string()) if len(D) != len(C) else None
assert len(D) == len(C), (len(D), len(C))
D.insert(0, "county", C)
# manual corrections read from the layout text (OCR errors), documented in `fix`
FIX = {"Cambria": (10.21, 0.83, "pct OCR '.S3'"), "Clinton": (7.45, 1.30, "OCR '7.4.5'"),
       "Cumberland": (16.0, 1.30, "total column '16' misplaced by OCR"), "Delaware": (220.15, 42.84, "OCR '22(\\ 15'"),
       "Fulton": (0.0, 0.0, "no improved roads"), "Juniata": (0.0, 0.0, "no improved roads"),
       "Warren": (13.4, None, "pct missing in OCR; computed"), "Washington": (143.23, 6.54, "footnote mark '1' fused to 143.23")}
D["fix"] = ""
D.loc[D.county == "Clearfield", ["total_mi", "fix"]] = [1699.89, "OCR 1,099.89; 1,699.89 matches printed 0.72% and the state total"]
for c, (imp, pct, why) in FIX.items():
    k = D.county == c; D.loc[k, "improved_mi"] = imp; D.loc[k, "pct_improved"] = pct if pct is not None else round(100 * imp / D.loc[k, "total_mi"].iloc[0], 2); D.loc[k, "fix"] = why
D["name_check"] = [("" if not o else ("ok" if o[:4].lower() == c[:4].lower() else "MISMATCH")) for o, c in zip(D.ocr_name, D.county)]
D["pct_check"] = (100 * D.improved_mi / D.total_mi).round(2)
D["flag"] = ((D.pct_check - D.pct_improved).abs() > 0.3) | D.improved_mi.isna()
D.to_csv(sys.argv[2], index=False)
print(D[["county", "ocr_name", "total_mi", "improved_mi", "pct_improved", "pct_check", "name_check", "flag"]].to_string())
print("name mismatches:", (D.name_check == "MISMATCH").sum(), "; flagged rows:", int(D.flag.sum()))
