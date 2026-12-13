#!/usr/bin/env python3
"""Validator for the queue's printed-table task types (notes/table_queue.md, work/types/stat_table.md and
work/types/news_items.md). Standard library only: it runs on every volunteer machine inside `queue.py done`.

  python3 scripts/stat_tables/validate.py <results folder> [--params params.json]

Prints `OK <n> rows` (exit 0) or `FIX NEEDED` and one line per problem (exit 1). Warnings never block.

stat_table results folder:
  page.json   {"task_id", "leaf_read", "extra_leaves", "printed_page", "rotation", "is_table", "close_reason",
               "tables": [{"table_id", "title", "period", "row_dim", "columns": [{"col_id", "heading", "unit",
               "kind"}]}], "notes"}
  cells.csv   CELL_COLUMNS, one row per printed row x column (long format)
news_items results folder:
  page.json   {"task_id", "leaf_read", "is_news_page", "close_reason", "issue_date", "notes"}
  items.csv   ITEM_COLUMNS, one row per dateline item
"""
import argparse, csv, io, json, re, sys
from fractions import Fraction
from pathlib import Path

CELL_COLUMNS = ["task_id", "table_id", "row", "row_group", "row_label", "col_id", "column", "unit", "value",
                "is_total", "flags", "note"]
ITEM_COLUMNS = ["task_id", "item", "state", "town", "firms", "events", "capacity_bu", "snippet", "flags", "note"]
FLAGS = {
    "blank",            # the cell is printed empty, or with dots or a dash: value stays empty
    "illegible",        # one or more digits cannot be read: they are written `?` in value
    "uncertain",        # read, but not sure (write the alternative in note)
    "printed_error",    # read as printed and known to be wrong (e.g. the column does not add to the printed total)
    "total_mismatch",   # on a total cell: the rows do not add up to it after a re-read (note says by how much)
    "not_a_sum",        # on a total-like row that is not a column sum (average, per cent ...): not checked
    "carried_label",    # the row label (or group) was carried down from a line above ("do.", ditto marks)
    "continued",        # the row continues a table from another leaf
    "starred",          # directories: the name is printed with an asterisk
    "line_house",       # directories: the name is printed in parentheses (line house)
    "farmers_coop",     # directories: a farmers' (co-operative) company
    "junction",         # directories: the station is a junction (junction road in note)
}
CLOSE_REASONS = {"not_a_table", "not_target_table", "image_unreadable", "duplicate"}
NEWS_CLOSE = {"not_a_news_page", "image_unreadable", "duplicate"}
KINDS = {"num", "text"}
ROW_DIMS = {"county", "station", "railroad", "town", "state", "market", "month", "week", "day", "year", "commodity",
            "dealer", "township", "other"}
EVENTS = {"built", "building", "bought", "sold", "leased", "burned", "closed", "opened", "coop_organized",
          "capacity_change", "remodeled", "other"}
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
             "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DK IT OT".split())
NUM_RE = re.compile(r"^-?(?:[\d?]+(?:\.[\d?]+)?|\.[\d?]+|[\d?]+ \d+/\d+|\d+/\d+)$")   # 1234, 12.50, .5, 87 1/2, 3/4


def _read_csv(p):
    txt = p.read_text(encoding="utf-8-sig")
    rd = csv.DictReader(io.StringIO(txt))
    return rd.fieldnames or [], list(rd)


def _flags(s):
    return [f for f in (x.strip() for x in (s or "").split(";")) if f]


def _num(v):
    """The value as a Fraction (exact: 87 1/2 -> 175/2), or None (empty, `?`, not a number)."""
    v = (v or "").strip()
    if not v or "?" in v or not NUM_RE.match(v):
        return None
    neg = v.startswith("-")
    v = v.lstrip("-")
    try:
        whole, _, frac = v.partition(" ")
        x = Fraction(whole) + (Fraction(frac) if frac else 0)
    except (ValueError, ZeroDivisionError):
        return None
    return -x if neg else x


def check_totals(rows, cols_kind):
    """[(table_id, col_id, group, printed, summed, flagged)] for every total cell whose column does not add up.
    A total row with a row_group is checked against that group's rows; one without, against all rows of its table.
    Skipped: columns of kind text, cells flagged not_a_sum, and sums over a value with an illegible digit."""
    bad = []
    by_tc = {}
    for r in rows:
        by_tc.setdefault((r["table_id"], r["col_id"]), []).append(r)
    for (tid, cid), rs in by_tc.items():
        if cols_kind.get((tid, cid), "num") != "num":
            continue
        body = [r for r in rs if r["is_total"] != "1"]
        for t in (r for r in rs if r["is_total"] == "1"):
            fl = _flags(t["flags"])
            tv = _num(t["value"])
            if "not_a_sum" in fl or tv is None:
                continue
            part = [r for r in body if not t["row_group"] or r["row_group"] == t["row_group"]]
            vals = [r["value"] for r in part if r["value"] != ""]
            if not vals or any(_num(v) is None for v in vals):
                continue
            s = sum(_num(v) for v in vals)
            if s != tv:
                s = float(s) if s.denominator != 1 else int(s)
                tv = float(tv) if tv.denominator != 1 else int(tv)
                bad.append((tid, cid, t["row_group"], tv, s, "total_mismatch" in fl or "printed_error" in fl))
    return bad


def validate_stat_table(folder, params=None):
    """(errors, warnings, n_rows) for a stat_table results folder."""
    folder = Path(folder)
    errs, warns = [], []
    pj = folder / "page.json"
    if not pj.exists():
        return ["page.json is missing"], warns, 0
    try:
        page = json.loads(pj.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"page.json is not valid JSON: {e}"], warns, 0
    tid = (params or {}).get("task_id") or page.get("task_id", "")
    if params and page.get("task_id") not in (params.get("task_id"), (params.get("task_id") or "")[:-2]):
        errs.append(f"page.json task_id {page.get('task_id')!r} is not this task ({params.get('task_id')})")
    leaf = (params or {}).get("leaf")
    lr = page.get("leaf_read")
    if not isinstance(lr, int):
        errs.append("page.json leaf_read must be the archive.org leaf number (n) you read, an integer")
    elif leaf is not None and abs(lr - int(leaf)) > 1:
        errs.append(f"leaf_read {lr} is more than one leaf from the task's leaf {leaf}: read the task's own page")
    for x in page.get("extra_leaves") or []:
        if not isinstance(x, int):
            errs.append("extra_leaves must be a list of integer leaves")
    if page.get("rotation", 0) not in (0, 90, 180, 270):
        errs.append("rotation must be 0, 90, 180 or 270")
    cells = folder / "cells.csv"
    if page.get("is_table") is False:
        if page.get("close_reason") not in CLOSE_REASONS:
            errs.append(f"is_table is false: close_reason must be one of {sorted(CLOSE_REASONS)}")
        if cells.exists() and _read_csv(cells)[1]:
            errs.append("is_table is false but cells.csv has rows: remove them (or set is_table true)")
        if not (page.get("notes") or "").strip():
            warns.append("closed without notes: say in one line what the page shows instead")
        return errs, warns, 0
    if page.get("is_table") is not True:
        errs.append("page.json is_table must be true or false")
        return errs, warns, 0
    tables = page.get("tables")
    if not isinstance(tables, list) or not tables:
        return errs + ["page.json tables must list at least one table"], warns, 0
    cols_kind, tids = {}, set()
    for t in tables:
        t_id = str(t.get("table_id") or "")
        if not t_id:
            errs.append("every table needs a table_id (t1, t2, ...)")
            continue
        if t_id in tids:
            errs.append(f"table_id {t_id} is used twice")
        tids.add(t_id)
        if not (t.get("title") or "").strip():
            warns.append(f"table {t_id} has no title: copy the printed title (or the running head)")
        if t.get("row_dim") and t["row_dim"] not in ROW_DIMS:
            errs.append(f"table {t_id} row_dim {t['row_dim']!r} is not one of {sorted(ROW_DIMS)}")
        cols = t.get("columns") or []
        if not cols:
            errs.append(f"table {t_id} lists no columns")
        for c in cols:
            cid = str(c.get("col_id") or "")
            if not cid:
                errs.append(f"table {t_id}: a column has no col_id")
                continue
            if (t_id, cid) in cols_kind:
                errs.append(f"table {t_id}: col_id {cid} is used twice")
            k = c.get("kind", "num")
            if k not in KINDS:
                errs.append(f"table {t_id} column {cid}: kind must be num or text")
            cols_kind[(t_id, cid)] = k
            if not (c.get("heading") or "").strip():
                errs.append(f"table {t_id} column {cid}: copy the printed heading into heading")
    if not cells.exists():
        return errs + ["cells.csv is missing"], warns, 0
    hdr, rows = _read_csv(cells)
    miss = [c for c in CELL_COLUMNS if c not in hdr]
    if miss:
        return errs + [f"cells.csv lacks columns {miss} (header must be: {','.join(CELL_COLUMNS)})"], warns, 0
    if not rows:
        errs.append("cells.csv has no rows (if the page holds no table, set is_table false with a close_reason)")
    seen = set()
    for i, r in enumerate(rows, start=2):
        where = f"cells.csv line {i}"
        if tid and r["task_id"] not in (tid, tid[:-2] if tid.endswith("_R") else tid):
            errs.append(f"{where}: task_id {r['task_id']!r} is not {tid}")
        if (r["table_id"], r["col_id"]) not in cols_kind:
            errs.append(f"{where}: table {r['table_id']!r} column {r['col_id']!r} is not in page.json")
            continue
        if not re.fullmatch(r"\d+", r["row"] or ""):
            errs.append(f"{where}: row must be the row's number (1, 2, ...) in printed order")
        if r["is_total"] not in ("0", "1"):
            errs.append(f"{where}: is_total must be 0 or 1")
        if not (r["row_label"] or "").strip():
            errs.append(f"{where}: row_label is empty: copy the printed row label (county, station, month ...)")
        key = (r["table_id"], r["row"], r["col_id"])
        if key in seen:
            errs.append(f"{where}: table {key[0]} row {key[1]} column {key[2]} appears twice")
        seen.add(key)
        fl = _flags(r["flags"])
        unk = [f for f in fl if f not in FLAGS]
        if unk:
            errs.append(f"{where}: unknown flags {unk} (allowed: {', '.join(sorted(FLAGS))})")
        v = (r["value"] or "").strip()
        if v != r["value"]:
            errs.append(f"{where}: value has spaces around it")
        if v == "":
            if "blank" not in fl and "illegible" not in fl:
                errs.append(f"{where}: empty value needs the flag blank (printed empty, dots or dash) or illegible")
            continue
        if "blank" in fl:
            errs.append(f"{where}: flag blank but value {v!r}: a blank cell has an empty value")
        if cols_kind[(r["table_id"], r["col_id"])] == "num":
            if "," in v or "$" in v:
                errs.append(f"{where}: value {v!r}: write numbers without commas or $ (1234.50)")
            elif not NUM_RE.match(v):
                errs.append(f"{where}: value {v!r} is not a number as printed (digits, one decimal point, a fraction "
                            "as `87 1/2`, `?` for an illegible digit)")
            elif "?" in v and "illegible" not in fl:
                errs.append(f"{where}: value {v!r} has `?`: add the flag illegible")
    for tid_, cid, grp, printed, summed, flagged in check_totals(rows, cols_kind):
        msg = (f"table {tid_} column {cid}{' group ' + repr(grp) if grp else ''}: rows add to {summed}, printed "
               f"total is {printed}")
        if flagged:
            warns.append(msg + " (flagged)")
        else:
            errs.append(msg + ". Re-read the column at full size; if it is as printed, flag the total cell "
                              "total_mismatch and say the difference in note")
    return errs, warns, len(rows)


def validate_news_items(folder, params=None):
    folder = Path(folder)
    errs, warns = [], []
    pj = folder / "page.json"
    if not pj.exists():
        return ["page.json is missing"], warns, 0
    try:
        page = json.loads(pj.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"page.json is not valid JSON: {e}"], warns, 0
    tid = (params or {}).get("task_id") or page.get("task_id", "")
    lr, leaf = page.get("leaf_read"), (params or {}).get("leaf")
    if not isinstance(lr, int):
        errs.append("page.json leaf_read must be the archive.org leaf number you read, an integer")
    elif leaf is not None and abs(lr - int(leaf)) > 1:
        errs.append(f"leaf_read {lr} is more than one leaf from the task's leaf {leaf}")
    items = folder / "items.csv"
    if page.get("is_news_page") is False:
        if page.get("close_reason") not in NEWS_CLOSE:
            errs.append(f"is_news_page is false: close_reason must be one of {sorted(NEWS_CLOSE)}")
        if items.exists() and _read_csv(items)[1]:
            errs.append("is_news_page is false but items.csv has rows")
        return errs, warns, 0
    if page.get("is_news_page") is not True:
        return errs + ["page.json is_news_page must be true or false"], warns, 0
    if not items.exists():
        return errs + ["items.csv is missing (an empty file with the header if the page has no item of the "
                       "task's states)"], warns, 0
    hdr, rows = _read_csv(items)
    miss = [c for c in ITEM_COLUMNS if c not in hdr]
    if miss:
        return errs + [f"items.csv lacks columns {miss} (header: {','.join(ITEM_COLUMNS)})"], warns, 0
    want = set((params or {}).get("states") or [])
    seen = set()
    for i, r in enumerate(rows, start=2):
        where = f"items.csv line {i}"
        if tid and r["task_id"] not in (tid, tid[:-2] if tid.endswith("_R") else tid):
            errs.append(f"{where}: task_id {r['task_id']!r} is not {tid}")
        if not re.fullmatch(r"\d+", r["item"] or "") or r["item"] in seen:
            errs.append(f"{where}: item must be a unique number (1, 2, ...) in printed order")
        seen.add(r["item"])
        if r["state"] not in STATES:
            errs.append(f"{where}: state {r['state']!r} must be a two-letter code (IA, KS, NE ...)")
        elif want and r["state"] not in want:
            errs.append(f"{where}: state {r['state']} is not one of this task's states {sorted(want)}")
        if not (r["town"] or "").strip():
            errs.append(f"{where}: town is empty: copy the dateline town as printed")
        ev = _flags(r["events"])
        bad = [e for e in ev if e not in EVENTS]
        if bad:
            errs.append(f"{where}: unknown events {bad} (allowed: {', '.join(sorted(EVENTS))})")
        cap = (r["capacity_bu"] or "").strip()
        if cap and not re.fullmatch(r"\d+", cap):
            errs.append(f"{where}: capacity_bu {cap!r} must be whole bushels without commas (25000), or empty")
        if not (r["snippet"] or "").strip():
            errs.append(f"{where}: snippet is empty: copy the item's text as printed")
        unk = [f for f in _flags(r["flags"]) if f not in FLAGS]
        if unk:
            errs.append(f"{where}: unknown flags {unk}")
    return errs, warns, len(rows)


VALIDATORS = {"stat_table": validate_stat_table, "news_items": validate_news_items}


def validate(ttype, folder, params=None):
    """(errors, warnings, n_rows) for a results folder of task type ttype."""
    return VALIDATORS[ttype](folder, params)


def guess_type(folder, params=None):
    if (params or {}).get("type") in VALIDATORS:
        return params["type"]
    return "news_items" if (Path(folder) / "items.csv").exists() else "stat_table"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("--params", help="the task's params.json (checks task id, leaf and states)")
    ap.add_argument("--type", choices=sorted(VALIDATORS))
    a = ap.parse_args(argv)
    params = json.loads(Path(a.params).read_text(encoding="utf-8")) if a.params else None
    ttype = a.type or guess_type(a.results, params)
    errs, warns, n = validate(ttype, a.results, params)
    for w in warns:
        print("warning:", w)
    if errs:
        print("FIX NEEDED")
        for e in errs[:60]:
            print(" -", e)
        if len(errs) > 60:
            print(f" ... and {len(errs) - 60} more")
        return 1
    print(f"OK {n} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
