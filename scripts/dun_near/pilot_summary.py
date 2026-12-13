#!/usr/bin/env python3
"""Step 3 summary: per pilot task, rows, towns, target towns (paper town or GNIS place within 30 miles, from
town_pages.csv) and cost per page side, per town, per target town and per 1,000 firm rows.

  python3 scripts/dun_near/pilot_summary.py --town-pages data/dun_near/town_pages.csv output/dun_near/pilot/<task> ...
Writes a markdown table to stdout.
"""
import argparse, csv, json, re
from pathlib import Path


def nm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks", nargs="+"); ap.add_argument("--town-pages", required=True)
    a = ap.parse_args()
    tp = {}
    for r in csv.DictReader(open(a.town_pages)):
        k = (r["vol"], nm(r["state"]), nm(r["dun_town"]))
        if r["band"] != "":
            tp[k] = min(int(r["band"]), tp.get(k, 99))
        else:
            tp.setdefault(k, 99)
    print("| task | page sides | rows | towns | target towns (paper / ≤15 mi / ≤30 mi) | rows in target towns | USD | USD/side | USD/target town | USD/1k rows |")
    print("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|")
    for t in a.tasks:
        t = Path(t); rj = json.load(open(t / "reader.json")); rows = list(csv.DictReader(open(t / "rows.csv")))
        vol = rj["loc_id"]; sides = len(rj["per_side"]); usd = rj["cost_usd"]
        towns = {}
        for r in rows:
            if r["firm_name"]:
                k = (vol, nm(r["state"]), nm(r["town"]))
                towns.setdefault(k, 0); towns[k] += 1
        band = {k: tp.get(k, 99) for k in towns}
        tgt = [k for k in towns if band[k] <= 30]
        b = [sum(band[k] == x for k in tgt) for x in (0, 15, 30)]
        nt = sum(towns[k] for k in tgt)
        print(f"| {t.name} | {sides} | {len(rows)} | {len(towns)} | {len(tgt)} ({b[0]} / {b[1]} / {b[2]}) | {nt} | "
              f"{usd:.2f} | {usd / sides:.2f} | {usd / max(len(tgt), 1):.3f} | {1000 * usd / max(len(rows), 1):.2f} |")


if __name__ == "__main__":
    main()
