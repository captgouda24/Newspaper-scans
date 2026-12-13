#!/usr/bin/env python3
"""Every town heading of a Dun task, with its map grid, for tasks read before the worker kept the readers' own text.
Usage: town_headings.py <rows.csv> <town_index.csv> <out towns.csv>
       town_headings.py --all <coordinator data dir> <town index dir>      (writes <town index dir>/<task>.towns.csv)

The firm rows already carry each town's name, county, population and banking note, but not the map grid ("6 D",
the square of the state map the town is in), and towns with no firm under them produce no row at all.
scripts/dun/town_index.py (no model: the Library of Congress OCR plus tesseract) reads every heading of the scans.
Here the two are joined:
  - each town of the rows is matched by name to a heading of the index on the same scan, else anywhere in the task
    (close spellings count: the two were read separately), and takes its grid;
  - an index heading that matches no town of the rows, and that the index trusts (it sits in alphabetical order with
    its neighbours), is added as a town with no firms.
Output, one row per town in reading order: image, side, column, town, county, grid, population, banking_note, firms,
source (rows+index, rows only, index only), match (how close the two names were), index_text (the OCR line)."""
import csv, difflib, json, os, re, sqlite3, sys
from pathlib import Path

FIELDS = ["image", "side", "column", "town", "county", "grid", "population", "banking_note", "firms", "source", "match", "index_text"]
norm = lambda s: re.sub(r"[^A-Z]", "", (s or "").upper())


def towns_of_rows(rows):
    """The towns of the rows in reading order: (image, side, column) of their first firm, and the firm count."""
    out, seen = [], {}
    for r in rows:
        t = (r.get("town") or "").strip()
        if not t or t.startswith("("): continue                 # "(continued from previous task)"
        k = (t, r.get("county", ""), r.get("state", ""))
        if k in seen: seen[k]["firms"] += 1; continue
        seen[k] = dict(image=int(r["image"]), side=r["side"], column=int(r["column"]), town=t, county=r.get("county", ""),
                       population=r.get("town_population_if_given", ""), banking_note=r.get("banking_note", ""), firms=1)
        out.append(seen[k])
    return out


def build(rows_csv, index_csv):
    rows = list(csv.DictReader(open(rows_csv, newline="", encoding="utf-8"))) if os.path.getsize(rows_csv) else []
    imgs = {int(r["image"]) for r in rows}
    idx = [h for h in csv.DictReader(open(index_csv, newline="", encoding="utf-8")) if h["kind"] in ("town", "wide") and norm(h["town"])
           and (not imgs or min(imgs) <= int(h["image"]) <= max(imgs))]          # the index may also cover the scan before
    towns = towns_of_rows(rows); used = set()
    for t in towns:
        best, bi = 0.0, None
        for i, h in enumerate(idx):
            if i in used: continue
            q = difflib.SequenceMatcher(None, norm(t["town"]), norm(h["town"])).ratio() + (0.05 if int(h["image"]) == t["image"] else 0)
            if q > best: best, bi = q, i
        if bi is not None and best >= 0.85:
            h = idx[bi]; used.add(bi)
            t.update(grid=h["grid"], source="rows+index", match=round(min(best, 1.0), 2), index_text=h.get("ocr", ""),
                     population=t["population"] or h.get("population", ""))
        else: t.update(grid="", source="rows only", match="", index_text="")
    for i, h in enumerate(idx):
        if i in used or h.get("alpha_ok") != "1": continue
        towns.append(dict(image=int(h["image"]), side=h["side"], column=int(h["column"] or 0), town=h["town"], county=h["county"],
                          grid=h["grid"], population=h.get("population", ""), banking_note="", firms=0, source="index only",
                          match="", index_text=h.get("ocr", ""), _y=float(h.get("y") or 0)))
    order = {(t["image"], t["side"], t["column"]): k for k, t in enumerate(towns) if t["source"] != "index only"}
    towns.sort(key=lambda t: (t["image"], t["side"], t["column"], order.get((t["image"], t["side"], t["column"]), 0), t.get("_y", 0)))
    return towns


def write(towns, out):
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(towns)


def main():
    if sys.argv[1:2] == ["--all"]:
        data, tdir = Path(sys.argv[2]).expanduser(), Path(sys.argv[3]).expanduser()
        con = sqlite3.connect(f"file:{data / 'nd.sqlite3'}?mode=ro", uri=True)
        q = """SELECT tr.task_id, sub.path FROM stretches s JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
               JOIN task_results tr ON tr.submission_id = sub.id WHERE s.kind = 'main' AND s.status = 'done'"""
        n = dict(tasks=0, towns=0, matched=0, rows_only=0, index_only=0, with_grid=0)
        for task, path in con.execute(q):
            ix, rc = tdir / f"{task}.csv", data / path / task / "rows.csv"
            if not ix.is_file() or not rc.is_file(): continue
            t = build(rc, ix); write(t, tdir / f"{task}.towns.csv"); n["tasks"] += 1; n["towns"] += len(t)
            n["matched"] += sum(1 for x in t if x["source"] == "rows+index"); n["rows_only"] += sum(1 for x in t if x["source"] == "rows only")
            n["index_only"] += sum(1 for x in t if x["source"] == "index only"); n["with_grid"] += sum(1 for x in t if x["grid"])
        print(json.dumps(n))
    elif len(sys.argv) == 4: write(build(sys.argv[1], sys.argv[2]), sys.argv[3])
    else: sys.exit(__doc__)


if __name__ == "__main__":
    main()
