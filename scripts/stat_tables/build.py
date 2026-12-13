#!/usr/bin/env python3
"""Build the printed-table data from the queue's finished stat_table and news_items tasks.

  python3 scripts/stat_tables/build.py [--queue ~/.newspaper-queue] [--out data/stat_tables] [--pilots]

Reads done/<id>.json of the two types and their results/<type>/<id>/ (a sparse queue folder works: files are read
from git), checks each with scripts/stat_tables/validate.py, and writes:
  <out>/cells.csv       one row per transcribed cell (long format) of every valid stat_table result, with its source,
                        page and reader; value_num is the printed value as a number (fractions resolved)
  <out>/pages.csv       one row per finished stat_table task: table or closed (why), tables, cells, totals check,
                        valid or the first problem
  <out>/news_items.csv  one row per dateline item of every valid news_items result
  <out>/news_pages.csv  one row per finished news_items task
Replicates (<id>_R, a second reading) are kept with reading=replicate, so the two readings can be compared; the
first reading is reading=first. --pilots adds the pilot transcriptions (scripts/stat_tables/pilots.py) as
reading=pilot. Invalid results are listed in pages.csv and left out of cells.csv.
"""
import argparse, csv, importlib.util, json, os, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import validate as V  # noqa: E402

PAGE_COLS = ["task_id", "reading", "source_id", "family", "archive_id", "leaf", "leaf_read", "is_table",
             "close_reason", "n_tables", "n_cells", "totals_flagged", "valid", "problem", "who", "done_at", "notes"]
CELL_OUT = ["source_id", "family", "archive_id", "leaf_read", "printed_page", "reading", "who", "table_title",
            "period"] + V.CELL_COLUMNS + ["value_num"]
NEWS_PAGE_COLS = ["task_id", "reading", "archive_id", "leaf", "leaf_read", "issue_date", "is_news_page",
                  "close_reason", "n_items", "valid", "problem", "who", "done_at"]
NEWS_OUT = ["archive_id", "leaf_read", "issue_date", "reading", "who"] + V.ITEM_COLUMNS


def _qv():
    spec = importlib.util.spec_from_file_location("newspaper_queue_view_b", ROOT / "scripts" / "queue_view.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _csv(p):
    return list(csv.DictReader(p.read_text(encoding="utf-8-sig").splitlines()))


def _json(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def task_index(path=ROOT / "data" / "stat_tables" / "tasks.csv"):
    if not Path(path).exists():
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["task_id"]: r for r in csv.DictReader(fh)}


def num(v):
    x = V._num(v)
    return "" if x is None else (str(int(x)) if x.denominator == 1 else repr(float(x)))


def one_table(folder, tid, params, meta, reading, pages, cells):
    errs, warns, n = V.validate_stat_table(folder, params)
    page = _json(folder / "page.json") or {}
    flagged = sum(1 for w in warns if w.endswith("(flagged)"))
    base = params or meta or {}
    pages.append({"task_id": tid, "reading": reading, "source_id": base.get("source_id", ""),
                  "family": base.get("family", ""), "archive_id": base.get("archive_id", ""),
                  "leaf": base.get("leaf", ""), "leaf_read": page.get("leaf_read", ""),
                  "is_table": page.get("is_table", ""), "close_reason": page.get("close_reason", ""),
                  "n_tables": len(page.get("tables") or []), "n_cells": n, "totals_flagged": flagged,
                  "valid": int(not errs), "problem": errs[0] if errs else "", "who": (meta or {}).get("who", ""),
                  "done_at": (meta or {}).get("done_at", ""), "notes": page.get("notes", "")})
    if errs or not page.get("is_table"):
        return
    tinfo = {t.get("table_id"): t for t in page.get("tables") or []}
    for r in _csv(folder / "cells.csv"):
        t = tinfo.get(r["table_id"], {})
        cells.append({"source_id": base.get("source_id", ""), "family": base.get("family", ""),
                      "archive_id": base.get("archive_id", ""), "leaf_read": page.get("leaf_read", ""),
                      "printed_page": page.get("printed_page", ""), "reading": reading,
                      "who": (meta or {}).get("who", ""), "table_title": t.get("title", ""),
                      "period": t.get("period", ""), **{c: r.get(c, "") for c in V.CELL_COLUMNS},
                      "value_num": num(r["value"])})


def one_news(folder, tid, params, meta, reading, pages, items):
    errs, _, n = V.validate_news_items(folder, params)
    page = _json(folder / "page.json") or {}
    base = params or meta or {}
    pages.append({"task_id": tid, "reading": reading, "archive_id": base.get("archive_id", ""),
                  "leaf": base.get("leaf", ""), "leaf_read": page.get("leaf_read", ""),
                  "issue_date": page.get("issue_date", ""), "is_news_page": page.get("is_news_page", ""),
                  "close_reason": page.get("close_reason", ""), "n_items": n, "valid": int(not errs),
                  "problem": errs[0] if errs else "", "who": (meta or {}).get("who", ""),
                  "done_at": (meta or {}).get("done_at", "")})
    if errs or not page.get("is_news_page"):
        return
    for r in _csv(folder / "items.csv"):
        items.append({"archive_id": base.get("archive_id", ""), "leaf_read": page.get("leaf_read", ""),
                      "issue_date": page.get("issue_date", ""), "reading": reading,
                      "who": (meta or {}).get("who", ""), **{c: r.get(c, "") for c in V.ITEM_COLUMNS}})


def collect(queue_dir, pilots=False):
    """(pages, cells, news_pages, items) from a queue folder (or None) and, with pilots, the pilot transcriptions."""
    pages, cells, npages, items = [], [], [], []
    idx = task_index()
    if queue_dir:
        QV = _qv()
        q = QV.view_path(Path(queue_dir))
        done = sorted((q / "done").glob("*.json"), key=lambda p: p.name)
        for p, txt in zip(done, QV.read_texts(done)):
            try:
                d = json.loads(txt) if txt else None
            except ValueError:
                d = None
            if not d or d.get("type") not in V.VALIDATORS:
                continue
            tid = d["task_id"]
            params = _json(q / "tasks" / "params" / f"{tid}.json")
            if params is None:
                r = idx.get(tid[:-2] if tid.endswith("_R") else tid)
                params = {"task_id": tid, **{k: r[k] for k in ("source_id", "family", "archive_id")},
                          "leaf": int(r["leaf"])} if r else {"task_id": tid}
            folder = q / "results" / d["type"] / tid
            reading = "replicate" if tid.endswith("_R") else "first"
            if d["type"] == "stat_table":
                one_table(folder, tid, params, d, reading, pages, cells)
            else:
                one_news(folder, tid, params, d, reading, npages, items)
    if pilots:
        import pilots as PI
        tmp = Path(tempfile.mkdtemp(prefix="stat_pilots_"))
        PI.write_all(tmp)
        for f in sorted(tmp.iterdir()):
            tid = f.name
            r = idx.get(tid, {})
            meta = {"who": "pilot", "source_id": r.get("source_id", "pilot"), "family": r.get("family", ""),
                    "archive_id": tid[3:].rsplit("_n", 1)[0], "leaf": int(tid.rsplit("_n", 1)[1])}
            one_table(f, tid, {"task_id": tid, **meta}, meta, "pilot", pages, cells)
    return pages, cells, npages, items


def write(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--queue", default=os.environ.get("QUEUE_WORKTREE") or str(Path.home() / ".newspaper-queue"),
                    help="queue folder (a checkout of queue-state); 'none' to skip")
    ap.add_argument("--out", default=str(ROOT / "data" / "stat_tables"))
    ap.add_argument("--pilots", action="store_true")
    a = ap.parse_args(argv)
    qd = None if a.queue == "none" or not (Path(a.queue) / ".git").exists() else a.queue
    if qd is None and a.queue != "none":
        print(f"(no queue folder at {a.queue}; building from the pilots only)" if a.pilots else
              f"no queue folder at {a.queue}", file=sys.stderr)
    pages, cells, npages, items = collect(qd, a.pilots)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write(out / "pages.csv", PAGE_COLS, pages)
    write(out / "cells.csv", CELL_OUT, cells)
    write(out / "news_pages.csv", NEWS_PAGE_COLS, npages)
    write(out / "news_items.csv", NEWS_OUT, items)
    bad = sum(1 for p in pages + npages if not p["valid"])
    print(f"stat_table: {len(pages)} pages ({sum(1 for p in pages if p['is_table'] is True)} tables), {len(cells)} "
          f"cells; news_items: {len(npages)} pages, {len(items)} items; {bad} invalid results -> {out}")


if __name__ == "__main__":
    main()
