"""Catalogue finished market_local issues on the queue-state branch (read-only) for the local-LLM evaluation.

  python3 -I scripts/markets/local_llm/catalog.py QUEUE_WORKTREE OUT.csv

QUEUE_WORKTREE is a checkout of origin/queue-state (e.g. `git worktree add --detach /tmp/qs origin/queue-state`).
One line per issue with results/market_local/<id>/issue.json: reader family (claude / codex / other, from
done/<id>.json "who"), state, year, page count, local reports, local rows, distant reports, regions.
"""
import csv, json, os, sys

qs, out = sys.argv[1], sys.argv[2]
R = os.path.join(qs, "results", "market_local")
rows = []
for tid in sorted(os.listdir(R)):
    f = os.path.join(R, tid, "issue.json")
    if not os.path.exists(f):
        continue
    try:
        iss = json.load(open(f, encoding="utf-8"))
        reg = json.load(open(os.path.join(R, tid, "regions.json"), encoding="utf-8")) if os.path.exists(os.path.join(R, tid, "regions.json")) else {}
        prm = json.load(open(os.path.join(qs, "tasks", "params", tid + ".json"), encoding="utf-8"))
    except Exception:
        continue
    try:
        who = json.load(open(os.path.join(qs, "done", tid + ".json"), encoding="utf-8")).get("who", "")
    except Exception:
        who = ""
    w = who.lower()
    fam = "claude" if any(k in w for k in ("claude", "opus", "sonnet", "haiku")) else ("codex" if any(k in w for k in ("gpt", "codex")) else "other")
    loc = [r for r in iss.get("reports") or [] if not r.get("distant")]
    pg = prm["pages"][0]
    rows.append({"task_id": tid, "reader": fam, "who": who, "state": pg.get("state"), "lccn": pg.get("lccn"),
                 "year": pg.get("pub_date", "")[:4], "n_pages": len(prm["pages"]),
                 "local_reports": len(loc), "local_rows": sum(len(r.get("rows") or []) for r in loc),
                 "distant_reports": sum(1 for r in iss.get("reports") or [] if r.get("distant")),
                 "regions": len(reg.get("regions") or []), "pages_without_ocr": len(reg.get("pages_without_ocr") or []),
                 "haiku_screen": int(bool(reg.get("haiku_screen")))})
with open(out, "w", newline="") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
    wr.writeheader(); wr.writerows(rows)
print(len(rows), "issues")
