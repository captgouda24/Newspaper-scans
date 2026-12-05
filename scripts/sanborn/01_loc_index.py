"""Harvest the loc.gov Sanborn Maps collection records that are online (fa=online-format:image)
-> data/sanborn/loc_online_editions.csv : one row per LoC item (normally one town-edition, sometimes one volume).
Fields: item_id, title, date, year, state, county, city, files (image files = sheets incl. index/covers),
sheets_note (the "N sheet(s)" catalog note), resource_url, iiif_example.
Usage: python3 scripts/sanborn/01_loc_index.py [--all]   (--all also harvests not-online records)"""
import sys, csv, re, json, os
sys.path.insert(0, os.path.dirname(__file__)); from locget import get
online = "--all" not in sys.argv
base = "https://www.loc.gov/collections/sanborn-maps/?fo=json&c=150&at=results,pagination" + ("&fa=online-format:image" if online else "")
out = "data/sanborn/loc_online_editions.csv" if online else "data/sanborn/loc_all_records.csv"
os.makedirs("data/sanborn", exist_ok=True)
ck = out + ".ckpt.jsonl"; done = {}
if os.path.exists(ck):
    for l in open(ck): j = json.loads(l); done[j["sp"]] = j["rows"]
def first(x):
    return (x[0] if isinstance(x, list) and x else x) or ""
sp = 1
while True:
    if sp not in done:
        d = get(f"{base}&sp={sp}")
        rows = []
        for r in d.get("results", []):
            res = (r.get("resources") or [{}])[0]
            notes = (r.get("item") or {}).get("notes") or []
            sn = next((n for n in notes if re.search(r"\bsheets?\b", str(n), re.I)), "")
            img = [u for u in r.get("image_url", []) if "iiif" in u]
            rows.append(dict(item_id=r.get("id", "").rstrip("/").split("/")[-1], title=r.get("title", ""),
                date=r.get("date", ""), year=(r.get("date") or "")[:4], state=first(r.get("location_state")),
                county=first(r.get("location_county")), city=first(r.get("location_city")),
                files=res.get("files", ""), sheets_note=sn, online=int("image" in (r.get("online_format") or [])),
                resource_url=res.get("url", ""), iiif_example=img[0].split("/full/")[0] if img else ""))
        done[sp] = rows
        with open(ck, "a") as f: f.write(json.dumps({"sp": sp, "rows": rows}) + "\n")
        print(sp, d["pagination"]["of"], len(rows), flush=True)
        if not d["pagination"].get("next"): break
    elif not done[sp]: break
    sp += 1
    if sp in done and sp + 1 not in done and len(done[sp]) < 150: break
allrows = [x for k in sorted(done) for x in done[k]]
seen = set(); uniq = [r for r in allrows if not (r["item_id"] in seen or seen.add(r["item_id"]))]
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(uniq[0])); w.writeheader(); w.writerows(uniq)
print("wrote", out, len(uniq))
