#!/usr/bin/env python3
"""Merge per-source yearbook inventories into one table and summarise by state x decade.

Inputs : data/yearbooks/inventory/raw/*.csv  (common schema, one file per source)
Outputs: data/yearbooks/inventory/yearbooks_inventory.csv
         data/yearbooks/inventory/summary_state_decade.csv        (items, non-college, 1900-1959)
         data/yearbooks/inventory/summary_state_decade_pages.csv  (page totals, missing filled by median)
         data/yearbooks/inventory/summary.md

Cross-source duplicates (e.g. a DigitalNC book mirrored on Internet Archive) are flagged with
`dup_of` and left out of the summaries. Key = normalised title stem + year + state; a source's own
listing wins over the Internet Archive mirror.
Rerun: python3 scripts/yearbooks/inventory/build_inventory.py
"""
import csv
import glob
import os
import re
from collections import defaultdict
from statistics import median

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
INV = os.path.join(ROOT, "data", "yearbooks", "inventory")
COLS = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source",
        "state_source", "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
DECADES = list(range(1900, 1960, 10))
# Prefer libraries' own listings over IA mirrors when deduplicating.
SOURCE_RANK = {"digitalnc": 0, "texas_portal": 0, "kchistory": 0, "newark_pl": 0, "internet_archive": 1}

csv.field_size_limit(10**8)


def norm_title(t: str) -> str:
    t = (t or "").lower()
    t = re.sub(r"\b(18|19)\d\d\b", " ", t)
    t = re.sub(r"[^a-z ]+", " ", t)
    t = re.sub(r"\b(the|a|an|of|yearbook|annual|high|school|hs|vol|volume|no)\b", " ", t)
    return " ".join(t.split())[:60]


def to_int(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def main():
    rows = []
    for path in sorted(glob.glob(os.path.join(INV, "raw", "*.csv*"))):
        opener = __import__("gzip").open if path.endswith(".gz") else open
        with opener(path, "rt", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows.append({c: (r.get(c) or "").strip() for c in COLS})
    print(f"read {len(rows)} rows")

    # dedupe across sources
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        key = (norm_title(r["title"]), r["year"], r["state"].upper())
        if key[0] and key[1] and key[2]:
            groups[key].append(i)
    for r in rows:
        r["dup_of"] = ""
    for idx in groups.values():
        srcs = {rows[i]["source"] for i in idx}
        if len(srcs) < 2:
            continue  # same-source repeats can be different volumes/scans; keep them
        idx.sort(key=lambda i: SOURCE_RANK.get(rows[i]["source"], 1))
        keep = rows[idx[0]]
        for i in idx[1:]:
            if rows[i]["source"] != keep["source"]:
                rows[i]["dup_of"] = f'{keep["source"]}:{keep["id"]}'

    # Library listings that record an IA mirror (archive.org/details/<id> or "ia:<id>" in url/notes)
    # take precedence over the IA row with that identifier.
    ia_mirrors = {}
    for r in rows:
        if r["source"] == "internet_archive":
            continue
        for m in re.findall(r"(?:archive\.org/details/|\bia[:=]\s*)([A-Za-z0-9._-]+)", r["url"] + " " + r["notes"]):
            ia_mirrors.setdefault(m, f'{r["source"]}:{r["id"]}')
    for r in rows:
        if r["source"] == "internet_archive" and r["id"] in ia_mirrors:
            r["dup_of"] = ia_mirrors[r["id"]]

    out_cols = COLS + ["decade", "in_scope", "probable", "classmates", "dup_of"]
    for r in rows:
        y = to_int(r["year"])
        r["decade"] = str(y // 10 * 10) if y else ""
        base = (r["level"] != "college" and not r["dup_of"] and y and 1900 <= y <= 1959
                and "non_us?" not in r["notes"])
        r["in_scope"] = "1" if base and r["doc_type"] in ("", "yearbook") else "0"
        # doc_type yearbook_uncertain: counted separately, not in the main tables
        r["probable"] = "1" if base and r["doc_type"] == "yearbook_uncertain" else "0"
        # 2025 anonymous uploads of Classmates.com scans: real books, but fragile (could be taken down)
        r["classmates"] = "1" if r["id"].startswith("classmates-yearbook-") else "0"
    with open(os.path.join(INV, "yearbooks_inventory.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, out_cols)
        w.writeheader()
        w.writerows(rows)

    scope = [r for r in rows if r["in_scope"] == "1"]
    pages = [to_int(r["page_count"]) for r in scope if to_int(r["page_count"])]
    med = int(median(pages)) if pages else 100
    items = defaultdict(lambda: defaultdict(int))
    pg = defaultdict(lambda: defaultdict(int))
    for r in scope:
        st = r["state"].upper() or "??"
        d = int(r["decade"])
        items[st][d] += 1
        pg[st][d] += to_int(r["page_count"]) or med

    def write(name, table):
        states = sorted(table, key=lambda s: -sum(table[s].values()))
        with open(os.path.join(INV, name), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["state"] + [f"{d}s" for d in DECADES] + ["total"])
            for s in states:
                w.writerow([s] + [table[s].get(d, 0) for d in DECADES] + [sum(table[s].values())])
        return states

    states = write("summary_state_decade.csv", items)
    write("summary_state_decade_pages.csv", pg)

    lines = ["# Yearbook inventory summary", "",
             f"Rows read: {len(rows):,}. Cross-source duplicates: {sum(1 for r in rows if r['dup_of']):,}. "
             f"In scope (not college, not duplicate, yearbook, year 1900-1959): {len(scope):,}. "
             f"Pages in scope: {sum(sum(v.values()) for v in pg.values()):,} "
             f"(missing page counts filled with the median, {med:.0f}).", "",
             f"Of these, {sum(r['classmates'] == '1' for r in scope):,} are Classmates.com copies on IA (fragile). "
             f"A further {sum(r['probable'] == '1' for r in rows):,} probable yearbooks (doc_type yearbook_uncertain) "
             "are not in the tables.", "",
             "## By source", "", "| source | rows | in scope | college | junior high | elementary | no year | no state |",
             "|---|---|---|---|---|---|---|---|"]
    for s in sorted({r["source"] for r in rows}):
        rs = [r for r in rows if r["source"] == s]
        lines.append(f"| {s} | {len(rs):,} | {sum(r['in_scope'] == '1' for r in rs):,} | "
                     f"{sum(r['level'] == 'college' for r in rs):,} | {sum(r['level'] == 'junior_high' for r in rs):,} | "
                     f"{sum(r['level'] == 'elementary' for r in rs):,} | {sum(not r['year'] for r in rs):,} | "
                     f"{sum(not r['state'] for r in rs):,} |")
    lines += ["", "## Items by state x decade (in scope, top 25 states)", "",
              "| state | " + " | ".join(f"{d}s" for d in DECADES) + " | total | 1910-45 | of which Classmates | est. pages |",
              "|---|" + "---|" * (len(DECADES) + 4)]
    win = defaultdict(int)
    cm = defaultdict(int)
    for r in scope:
        if 1910 <= int(r["year"]) <= 1945:
            win[r["state"].upper() or "??"] += 1
            cm[r["state"].upper() or "??"] += r["classmates"] == "1"
    for s in states[:25]:
        lines.append(f"| {s} | " + " | ".join(f"{items[s].get(d, 0):,}" for d in DECADES)
                     + f" | {sum(items[s].values()):,} | {win[s]:,} | {cm[s]:,} | {sum(pg[s].values()):,} |")
    tot = {d: sum(items[s].get(d, 0) for s in items) for d in DECADES}
    lines.append("| **all** | " + " | ".join(f"{tot[d]:,}" for d in DECADES) + f" | {sum(tot.values()):,} | {sum(win.values()):,} | {sum(cm.values()):,} | |")
    with open(os.path.join(INV, "summary.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
