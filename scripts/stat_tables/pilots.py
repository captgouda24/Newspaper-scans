#!/usr/bin/env python3
"""Convert the hand-made pilot transcriptions of the table sources into stat_table results folders (page.json +
cells.csv), so they go through the same validator and build as volunteer results (and serve as the gold set).

  python3 scripts/stat_tables/pilots.py <out dir>      # one folder per pilot page, named by its task id
  python3 scripts/stat_tables/pilots.py --gold work/gold/stat_table   # (re)write the calibration set

Pilots (copies in scripts/tests/fixtures/stat_tables/; originals on their source branches):
  shipments_pilot_iowa1869.csv    Census of Iowa 1869 leaf 150 (claude/shipments data/shipments/pilot.csv)
  surplus_pilot_missouri_1903.csv Missouri BLS 26th report leaves 25-26 (claude/entry-surplus)
  dealers_pilot_iowa_1903.csv     Iowa Official Directory of Regular Grain Dealers 1903 leaf 12 (claude/entry-surplus)
  crops_pilot_kansas_1879.csv     Kansas Board of Agriculture 1879 leaves 10-11 (claude/crop-stats)
"""
import csv, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import validate as V  # noqa: E402

FIX = HERE.parent / "tests" / "fixtures" / "stat_tables"


def task_id(archive_id, leaf):
    """ST_<archive id>_n<leaf, 4 digits>: the stat_table task id of one archive.org page (build_tasks.py)."""
    return f"ST_{archive_id}_n{int(leaf):04d}"


def _rows(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _cell(tid, table, row, group, label, col, heading, unit, value, total=False, flags=(), note=""):
    return {"task_id": tid, "table_id": table, "row": str(row), "row_group": group, "row_label": label,
            "col_id": col, "column": heading, "unit": unit, "value": value, "is_total": "1" if total else "0",
            "flags": ";".join(flags), "note": note}


def shipments_iowa1869(path=FIX / "shipments_pilot_iowa1869.csv"):
    rs = _rows(path)
    out = {}
    for leaf in sorted({r["leaf"] for r in rs}):
        L = [r for r in rs if r["leaf"] == leaf]
        tid = task_id(L[0]["archive_id"], leaf)
        cols = []
        for r in L:
            if (r["commodity"], r["unit"]) not in cols:
                cols.append((r["commodity"], r["unit"]))
        cid = {c: f"c{i + 1}" for i, c in enumerate(cols)}
        rowno, cells = {}, []
        for r in L:
            k = (r["subdivision"], r["station"])
            rowno.setdefault(k, len(rowno) + 1)
            fl = ["blank"] if r["printed_blank"] == "1" else []
            if r["is_total"] == "1" and r["note"]:
                fl.append("total_mismatch")
            cells.append(_cell(tid, "t1", rowno[k], r["subdivision"], r["station"], cid[(r["commodity"], r["unit"])],
                               r["commodity"], r["unit"], r["value"], r["is_total"] == "1", fl, r["note"]))
        page = {"task_id": tid, "leaf_read": int(leaf), "extra_leaves": [], "printed_page": L[0]["printed_page"],
                "rotation": 90, "is_table": True, "close_reason": "",
                "tables": [{"table_id": "t1", "title": "Statement of Agricultural Products carried eastward from the "
                            "several stations on the Iowa Division of the Illinois Central Railroad for the year "
                            "ending April 30th, 1869", "period": f"{L[0]['period_start']}/{L[0]['period_end']}",
                            "row_dim": "station", "group_dim": "railroad",
                            "columns": [{"col_id": cid[c], "heading": c[0], "unit": c[1], "kind": "num"} for c in cols]}],
                "notes": "pilot (claude/shipments data/shipments/pilot.csv)"}
        out[tid] = (page, cells)
    return out


def surplus_missouri1903(path=FIX / "surplus_pilot_missouri_1903.csv"):
    rs = _rows(path)
    out = {}
    for leaf in sorted({r["leaf"] for r in rs}, key=int):
        L = [r for r in rs if r["leaf"] == leaf]
        tid = task_id(L[0]["ia_id"], leaf)
        cells, n = [], 0
        for county in dict.fromkeys(r["county"] for r in L):
            C = [r for r in L if r["county"] == county]
            for r in C:
                n += 1
                fl = ["uncertain"] if "uncertain" in r["note"] else []
                cells.append(_cell(tid, "t1", n, county, r["commodity"], "c1", "quantity", r["unit"], r["quantity"],
                                   flags=fl, note=r["note"]))
            n += 1
            cells.append(_cell(tid, "t1", n, county, "Total value", "c1", "quantity", "dollars",
                               C[0]["county_total_value_usd"]))
        page = {"task_id": tid, "leaf_read": int(leaf), "extra_leaves": [], "printed_page": L[0]["printed_page"],
                "rotation": 0, "is_table": True, "close_reason": "",
                "tables": [{"table_id": "t1", "title": "Surplus products shipped in 1903", "period": "1903",
                            "row_dim": "commodity", "group_dim": "county",
                            "columns": [{"col_id": "c1", "heading": "quantity", "unit": "", "kind": "num"}]}],
                "notes": "pilot (claude/entry-surplus data/surplus/pilot_missouri_1903.csv)"}
        out[tid] = (page, cells)
    return out


def dealers_iowa1903(path=FIX / "dealers_pilot_iowa_1903.csv"):
    rs = _rows(path)
    out = {}
    for leaf in sorted({r["leaf"] for r in rs}, key=int):
        L = [r for r in rs if r["leaf"] == leaf]
        tid = task_id(L[0]["ia_id"], leaf)
        cells = []
        for i, r in enumerate(L, start=1):
            fl = [f for f, k in (("starred", "starred"), ("line_house", "line_house"), ("farmers_coop", "farmers_coop"))
                  if r[k] == "1"]
            if r["junction_with"]:
                fl.append("junction")
            cells.append(_cell(tid, "t1", i, r["railroad"], r["station"], "c1", "Names", "",
                               r["dealer_name_as_printed"], flags=fl,
                               note=f"junction with {r['junction_with']}" if r["junction_with"] else ""))
        page = {"task_id": tid, "leaf_read": int(leaf), "extra_leaves": [], "printed_page": L[0]["printed_page"],
                "rotation": 0, "is_table": True, "close_reason": "",
                "tables": [{"table_id": "t1", "title": f"Names of dealers on {L[0]['railroad']}", "period": "1903",
                            "row_dim": "station", "group_dim": "railroad",
                            "columns": [{"col_id": "c1", "heading": "Names", "unit": "", "kind": "text"}]}],
                "notes": "pilot (claude/entry-surplus data/entry/pilot_iowa_regular_dealers_1903.csv)"}
        out[tid] = (page, cells)
    return out


def crops_kansas1879(path=FIX / "crops_pilot_kansas_1879.csv"):
    # leaf 10 prints winter wheat and rye; the rye rows were added later (each column sums to the printed total,
    # value = 0.40 x bushels in every row), so a reader of the whole page matches the gold
    rs = _rows(path)
    out = {}
    for leaf in sorted({r["ia_leaf_n"] for r in rs}, key=int):
        L = [r for r in rs if r["ia_leaf_n"] == leaf]
        tid = task_id(L[0]["ia_identifier"], leaf)
        crops = list(dict.fromkeys(r["crop"] for r in L))
        cols = [(c, m) for c in crops for m in ("acres", "bushels", "value_usd")]
        cid = {c: f"c{i + 1}" for i, c in enumerate(cols)}
        counties = list(dict.fromkeys(r["county"] for r in L))
        cells = []
        for n, county in enumerate(counties, start=1):
            tot = county.upper().startswith("TOTAL")
            for r in (x for x in L if x["county"] == county):
                for m in ("acres", "bushels", "value_usd"):
                    v = r[m]
                    cells.append(_cell(tid, "t1", n, "", "Total" if tot else county, cid[(r["crop"], m)],
                                       f"{r['crop']} {m}", "dollars" if m == "value_usd" else m, v, tot,
                                       [] if v != "" else ["blank"]))
        page = {"task_id": tid, "leaf_read": int(leaf), "extra_leaves": [], "printed_page": L[0]["printed_page"],
                "rotation": 0, "is_table": True, "close_reason": "",
                "tables": [{"table_id": "t1", "title": "Kansas 1879 crops by county", "period": L[0]["crop_year"],
                            "row_dim": "county", "group_dim": "",
                            "columns": [{"col_id": cid[c], "heading": f"{c[0]} {c[1]}",
                                         "unit": "dollars" if c[1] == "value_usd" else c[1], "kind": "num"}
                                        for c in cols]}],
                "notes": "pilot (claude/crop-stats data/crops/kansas_pilot.csv; gold for calibration)"}
        out[tid] = (page, cells)
    return out


ALL = (shipments_iowa1869, surplus_missouri1903, dealers_iowa1903, crops_kansas1879)


def write_result(folder, page, cells):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page.json").write_text(json.dumps(page, indent=1), encoding="utf-8")
    with open(folder / "cells.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=V.CELL_COLUMNS)
        w.writeheader()
        w.writerows(cells)


def write_all(out):
    made = {}
    for f in ALL:
        for tid, (page, cells) in f().items():
            write_result(Path(out) / tid, page, cells)
            made[tid] = len(cells)
    return made


GOLD = {  # the calibration pages (work/gold/stat_table): a county crop table, a surplus block page, a sideways
    # station table; family and hint as the real tasks of those sources have them
    "ST_quarterlyreporto00unse_n0010": ("crop_county", "Kansas State Board of Agriculture, quarterly report 1879"),
    "ST_annualreportbur00inspgoog_n0025": ("surplus_mo_block", "Missouri BLS 26th Annual Report (1904)"),
    "ST_censusofiowaasre00iowa_0_n0150": ("stations_by_railroad", "Census of Iowa 1869"),
}


def write_gold(gold_dir):
    """work/gold/stat_table: params.json (the tasks to read) and answers/<task id>/ (the pilots' transcription)."""
    sys.path.insert(0, str(HERE))
    import build_tasks as B
    gold_dir = Path(gold_dir)
    have = {}
    for f in ALL:
        have.update(f())
    tasks = []
    for tid, (fam, title) in GOLD.items():
        page, cells = have[tid]
        write_result(gold_dir / "answers" / tid, page, cells)
        aid, leaf = tid[3:].rsplit("_n", 1)
        tasks.append({"task_id": tid, "type": "stat_table", "instructions_version": "v1", "source": "calibration",
                      "source_id": "gold", "family": fam, "state": "", "years": "", "title": title,
                      "archive_id": aid, "leaf": int(leaf), "image_url": B.IA_IMG.format(a=aid, n=int(leaf)),
                      "image_alt": "", "ocr_url": B.IA_OCR.format(a=aid, n=int(leaf)), "hint": B.HINTS[fam]})
    (gold_dir / "params.json").write_text(json.dumps(
        {"calibration_for": "stat_table", "tasks": tasks,
         "how": "Read each task as a real stat_table task (work/types/stat_table.md) into <results>/<task_id>/ "
                "(page.json + cells.csv), then run queue.py calibrate-score with --results <results>."},
        indent=1) + "\n", encoding="utf-8")
    (gold_dir / "score_cmd.txt").write_text(
        "python3 scripts/stat_tables/score_gold.py --gold {gold} --results {results}\n", encoding="utf-8")
    return [t["task_id"] for t in tasks]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--gold":
        print(write_gold(sys.argv[2]))
        sys.exit(0)
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for tid, n in write_all(sys.argv[1]).items():
        errs, warns, k = V.validate_stat_table(Path(sys.argv[1]) / tid)
        print(tid, n, "OK" if not errs else "FIX NEEDED: " + "; ".join(errs[:3]))
