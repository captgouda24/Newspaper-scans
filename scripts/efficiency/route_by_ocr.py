"""Routing test: does the OCR price count of an ad's box predict, or catch, items dropped at low effort?

python3 -I scripts/efficiency/route_by_ocr.py ADS.csv ALTO_DIR CONTESTED.json PILOT_REF_DIR PILOT_A_DIR
ADS.csv: page_id (= ad_id), x0..y1 box; ALTO_DIR/<ad_id>.xml. Counts price-like words (ALTO String) whose centre
is in the box. For the 17 contested effort-test ads: reference = majority across 7 runs (CONTESTED 'ref'), low = Opus
low. For the 6 pilot ads: reference = pilot record, comparison = arm A (current method) of section 15.
"""
import csv, json, os, re, sys
import xml.etree.ElementTree as ET

PRICE = re.compile(r"^\$?\d+[.,]\d{2}$|^\$\d+|^\d+(c|c\.|cts|ct|¢)$|^\d+-\d+c$|^\d+[½¼¾]c?$", re.I)


def price_words(path, box):
    root = ET.parse(path).getroot(); ns = root.tag.split("}")[0].strip("{")
    pg = root.find(f".//{{{ns}}}Page"); W, H = float(pg.get("WIDTH")), float(pg.get("HEIGHT"))
    n = words = 0
    for s in root.iter(f"{{{ns}}}String"):
        x = (float(s.get("HPOS")) + float(s.get("WIDTH")) / 2) / W; y = (float(s.get("VPOS")) + float(s.get("HEIGHT")) / 2) / H
        if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            words += 1
            n += bool(PRICE.match(s.get("CONTENT", "").strip(".,;:)(")))
    return n, words


ads_csv, altod, cont, pref, pa = sys.argv[1:6]
C = json.load(open(cont))
ref, low = {}, {}
for r in C:
    if r["field"] == "n_items":
        ref.setdefault(r["ad"], {})["items"] = r["ref"]; low.setdefault(r["ad"], {})["items"] = r["values"]["low"]
    if r["field"] == "prices":
        ref.setdefault(r["ad"], {})["prices"] = len(r["ref"] or []); low.setdefault(r["ad"], {})["prices"] = len(r["values"]["low"])
rows = []
seen = set()
for a in csv.DictReader(open(ads_csv)):
    if a["page_id"] in seen:
        continue
    seen.add(a["page_id"])
    p = os.path.join(altod, a["page_id"] + ".xml")
    if not os.path.exists(p):
        continue
    box = [float(a[k]) for k in ("x0", "y0", "x1", "y1")]
    n, words = price_words(p, box)
    area = (box[2] - box[0]) * (box[3] - box[1])
    if a["page_id"] in ref or a["page_id"].startswith(("sn8", "sn9")) and os.path.exists(os.path.join(pref, a["page_id"] + ".json")) is False:
        R, Lw = ref.get(a["page_id"], {}), low.get(a["page_id"], {})
        ri = R.get("items"); li = Lw.get("items", ri)
        rp = R.get("prices"); lp = Lw.get("prices", rp)
        src = "effort test"
    else:
        rr = json.load(open(os.path.join(pref, a["page_id"] + ".json"))); aa = json.load(open(os.path.join(pa, a["page_id"] + ".json")))
        ri, li = len(rr["items"]), len(aa["items"])
        rp = sum(1 for i in rr["items"] if i.get("priced")); lp = sum(1 for i in aa["items"] if i.get("priced"))
        src = "pilot (arm A)"
    rows.append(dict(ad=a["page_id"], src=src, area=round(area, 4), ocr_words=words, ocr_prices=n, ref_items=ri, low_items=li,
                     ref_prices=rp, low_prices=lp, dropped=(ri - li) if (ri is not None and li is not None and ri > li) else 0))
for r in sorted(rows, key=lambda r: -r["ocr_prices"]):
    print(f"{r['ad'][-28:]:28s} {r['src']:13s} area {r['area']:.3f} OCR prices {r['ocr_prices']:3d} | ref items {r['ref_items']} low {r['low_items']} "
          f"dropped {r['dropped']} | ref prices {r['ref_prices']} low prices {r['low_prices']}")
json.dump(rows, open(os.path.join(os.path.dirname(ads_csv), "route_rows.json"), "w"), indent=1)
