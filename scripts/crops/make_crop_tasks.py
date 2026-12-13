#!/usr/bin/env python3
"""Turn the selected county crop-table pages (data/crops/ia_table_pages.csv) into PROPOSED queue tasks of type
`crop_table_transcribe` (one task = one printed page image). Writes data/crops/crop_table_tasks.csv in the
queue's tasks.csv shape (task_id,type,status,priority,est_minutes,params) with status `held`: nothing is added to the
live queue (`queue-state` branch) until the owner approves; then append the rows to tasks/tasks.csv there.

Priorities follow the coordinator's order: OH Secretary of State, IA Year Book, MI farm statistics, IL, MN, IA/MI
state censuses, then the rest; Kansas is excluded while ICPSR 7594 (Kansas 1874-1936 annual panel) is pending.

Usage: make_crop_tasks.py [--pages data/crops/ia_table_pages.csv] [--out data/crops/crop_table_tasks.csv]
"""
import argparse, csv, json

PRI = {"OH_SoS": 1, "IA_yearbook": 1, "MI_SoS_farms": 2, "IL_DeptAg": 2, "MN_stats": 2, "IA_census": 3, "MI_census": 3,
       "NE": 3, "MO_labor": 3, "OH_BoA": 4, "IN_BoA": 4, "MO_BoA": 4, "WI": 5, "DK": 5, "MI_BoA": 5}
HF = "https://huggingface.co/datasets/captgouda24/newspaper-ads-data/resolve/main/crop_stats/ia_pages"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="data/crops/ia_table_pages.csv")
    ap.add_argument("--out", default="data/crops/crop_table_tasks.csv")
    a = ap.parse_args()
    rows = []
    for r in csv.DictReader(open(a.pages)):
        if r["series"] == "KS_BoA":
            continue
        leaf = int(r["leaf"])
        params = {"ia_identifier": r["identifier"], "leaf": leaf, "state": r["state"], "series": r["series"],
                  "image_ia": f"https://archive.org/download/{r['identifier']}/page/n{leaf}.jpg",
                  "image_hf": f"{HF}/{r['state']}/{r['series']}/{r['identifier']}/n{leaf:04d}.jpg",
                  "ocr_hf": f"{HF}/{r['state']}/{r['series']}/{r['identifier']}/n{leaf:04d}.txt",
                  "page_kind": r["kind"], "years_hint": r["years_on_page"]}
        est = 60 if r["kind"] == "rotated_near_heading" else 45
        rows.append([f"CROP{len(rows)+1:05d}", "crop_table_transcribe", "held", PRI.get(r["series"], 5), est,
                     json.dumps(params, separators=(",", ":"))])
    rows.sort(key=lambda x: (x[3], x[0]))
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["task_id", "type", "status", "priority", "est_minutes", "params"]); w.writerows(rows)
    print(len(rows), "tasks")


if __name__ == "__main__":
    main()
