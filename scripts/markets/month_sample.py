"""Monthly sampling for local market prices (market_local): read ONE issue per paper per month, not every issue.

Rewrites the queue's market_local index (on the queue-state branch) in place:
  month_rank  0 for the month's issue: the paper-decade screen's sample issue if the month has one, else the first
              issue dated on or after the 15th (edition 1 first), else the month's last issue before the 15th;
              1 and 2 for the next two candidates in that order (read only if every earlier one was read and had no
              local market report); empty for every other issue (never read).
  era         unchanged for rank 0 and sample issues; "m:<era>" for every other issue, so that a queue.py from before
              this change (which only reads issues of an open era) skips them too.
  era_rest    (both indexes) the era's rank-0 issues outside the screen sample: what the screen opens.
and sets n_tasks / sample fields in tasks/sources/markets_local.json.

  python3 scripts/markets/month_sample.py [--wt ~/.newspaper-queue]       (idempotent: run again after rebuilding the index)
Then run scope_order.py and rail_window.py apply again (they set layer, rail and the order from month_rank).
"""
import argparse, collections, gzip, json, os
from pathlib import Path

KEEP = 3   # rank 0 plus two fall-backs


def order_key(r):
    day = int(r["dateed"][6:8])
    return (r["screen"] != "1", day < 15, day if day >= 15 else -day, int(r["edition"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", default=str(Path.home() / ".newspaper-queue"))
    a = ap.parse_args()
    wt = Path(a.wt)
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    idx, sidx = wt / src["index"], wt / src["screen_index"]

    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in fh]
    for r in rows:   # idempotent: undo a previous run
        if r["era"].startswith("m:"):
            r["era"] = r["era"][2:]
    months = collections.defaultdict(list)
    for i, r in enumerate(rows):
        months[(r["lccn"], r["dateed"][:6])].append(i)
    for m in months.values():
        m.sort(key=lambda i: order_key(rows[i]))
        for k, i in enumerate(m):
            rows[i]["month_rank"] = str(k) if k < KEEP else ""
    rest = collections.Counter()
    for r in rows:
        if r["screen"] != "1" and r["month_rank"] != "0":
            r["era"] = "m:" + r["era"]
        elif r["screen"] != "1":
            rest[r["era"]] += 1
    for r in rows:
        r["era_rest"] = str(rest[r["era"].removeprefix("m:")])
    cols = [h for h in hdr if h != "month_rank"] + ["month_rank"]
    tmp = idx.with_suffix(".tmp.gz")
    with gzip.open(tmp, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(r.get(c, "") for c in cols) + "\n")
    os.replace(tmp, idx)

    with gzip.open(sidx, "rt") as fh:
        shdr = fh.readline().rstrip("\n").split("\t")
        srows = [dict(zip(shdr, l.rstrip("\n").split("\t"))) for l in fh]
    with gzip.open(sidx, "wt") as fh:
        fh.write("\t".join(shdr) + "\n")
        for r in srows:
            r["era_rest"] = str(rest[r["era"]])
            fh.write("\t".join(r.get(c, "") for c in shdr) + "\n")

    n_sample = sum(r["screen"] == "1" for r in rows)
    n_months = len(months)
    n_scope = sum(1 for r in rows if r["screen"] == "1" or r["month_rank"] == "0")
    src.update({"n_tasks": n_scope, "n_issues_all": len(rows), "n_paper_months": n_months,
                "sampling": "one issue per paper per month (month_rank 0: the screen sample issue of that month, else "
                            "the first issue on or after the 15th); up to 2 fall-back issues of the month are read only "
                            "if the earlier ones had no local market report; all other issues are never read",
                "description": src["description"].split(" Monthly sample:")[0] +
                               " Monthly sample: one issue per paper per month (scripts/markets/month_sample.py)."})
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(f"{len(rows):,} issues, {n_months:,} paper-months; scope now {n_scope:,} issues "
          f"({n_sample:,} screen sample + rank-0 picks); era_rest total {sum(rest.values()):,}")


if __name__ == "__main__":
    main()
