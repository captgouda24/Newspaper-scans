#!/usr/bin/env python3
"""Compare the earlier and the latest reading of every task that was read again.
Usage: compare_attempts.py <coordinator data dir> [--refs DIR] [--json OUT]
For each main stretch with more than one stored submission, the first and the latest submission are compared task by
task: rows, hard errors, lines on the review list by reason, how many rows are identical between the two readings, and,
with --refs (a folder of <task>/rows.csv transcribed by a collaborator), agreement of each reading with the reference.
Prints totals; --json also writes the per-task numbers."""
import collections, csv, io, json, re, sqlite3, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]
AGREE = R / "scripts/smallmodel/dun_agree.py"


def agree(a, b):
    r = subprocess.run([sys.executable, str(AGREE), str(a), str(b)], capture_output=True, text=True)
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): return None


def reasons(d):
    c = collections.Counter(); p = d / "review.csv"
    if not p.is_file(): return c
    for r in csv.DictReader(open(p, newline="", encoding="utf-8")):
        x = r.get("reason", "")
        c["readers differ" if x.startswith("the two readers differ") else "read by one reader only" if x.startswith("line read only")
          else "low confidence" if x == "low model confidence" else "invalid rating" if x == "rating not a valid code"
          else "reader looped" if "looped" in x else "failed a row check" if re.match(r"^[a-z_]+: ", x) else "other"] += 1
    return c


def hard(d):
    p = d / "check_report.txt"
    m = re.search(r"HARD ERRORS \((\d+)\)", p.read_text(encoding="utf-8")) if p.is_file() else None
    return int(m.group(1)) if m else 0


def nrows(p): return max(0, sum(1 for _ in csv.reader(open(p, newline="", encoding="utf-8"))) - 1) if p.is_file() else 0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
    refs, out = opt("--refs"), opt("--json")
    for v in (refs, out):
        if v in args: args.remove(v)
    data = Path(args[0]).expanduser(); con = sqlite3.connect(f"file:{data / 'nd.sqlite3'}?mode=ro", uri=True)
    q = """SELECT s.id, MIN(sub.id), MAX(sub.id) FROM stretches s JOIN submissions sub ON sub.stretch_id = s.id
           WHERE s.kind = 'main' AND s.status = 'done' GROUP BY s.id HAVING COUNT(*) > 1 ORDER BY s.id"""
    T = collections.Counter(); R_old, R_new = collections.Counter(), collections.Counter(); per = []
    ref_old, ref_new = collections.Counter(), collections.Counter(); same = collections.Counter(); ver = collections.Counter()
    for sid, first, last in con.execute(q).fetchall():
        (p0, s0), (p1, s1) = [con.execute("SELECT path, summary FROM submissions WHERE id=?", (i,)).fetchone() for i in (first, last)]
        v0, v1 = [(json.loads(s or "{}") or {}) for s in (s0, s1)]
        ver[(v0.get("worker_version"), v1.get("worker_version"))] += 1
        for (task,) in con.execute("SELECT task_id FROM task_results WHERE submission_id=?", (last,)).fetchall():
            a, b = data / p0 / task, data / p1 / task
            if not (a / "rows.csv").is_file() or not (b / "rows.csv").is_file(): continue
            ra, rb = reasons(a), reasons(b); R_old.update(ra); R_new.update(rb)
            row = dict(task=task, stretch=sid, rows_old=nrows(a / "rows.csv"), rows_new=nrows(b / "rows.csv"), hard_old=hard(a), hard_new=hard(b),
                       review_old=sum(ra.values()), review_new=sum(rb.values()))
            T["tasks"] += 1
            for k in ("rows_old", "rows_new", "hard_old", "hard_new", "review_old", "review_new"): T[k] += row[k]
            if row["rows_old"] and row["rows_new"]:
                g = agree(a / "rows.csv", b / "rows.csv")
                if g:
                    for k in ("name", "trade", "cap", "cred", "all_core", "symbol", "town"): same[k] += round(g[k] * g["ref_rows"])
                    same["rows"] += g["ref_rows"]; row["same_all_core"] = g["all_core"]
            ref = Path(refs) / task / "rows.csv" if refs else None
            if ref and ref.is_file():
                for name, d, acc in (("old", a, ref_old), ("new", b, ref_new)):
                    g = agree(ref, d / "rows.csv")
                    if g:
                        for k in ("name", "trade", "cap", "cred", "all_core", "symbol", "town"): acc[k] += round(g[k] * g["ref_rows"])
                        acc["rows"] += g["ref_rows"]; acc["extra"] += g["extra"]; acc["tasks"] += 1; row[f"ref_{name}"] = g
            per.append(row)
    pct = lambda c, k: f"{100 * c[k] / max(1, c['rows']):.2f}%"
    print(f"tasks read twice: {T['tasks']}   worker versions (earlier, latest): {dict(ver)}")
    print(f"{'':28}{'earlier':>12}{'latest':>12}")
    for label, a, b in (("rows", T["rows_old"], T["rows_new"]), ("hard errors", T["hard_old"], T["hard_new"]),
                        ("lines on the review list", T["review_old"], T["review_new"])):
        print(f"{label:28}{a:>12,}{b:>12,}")
    for k in sorted(set(R_old) | set(R_new), key=lambda k: -R_old[k]): print(f"{'  ' + k:28}{R_old[k]:>12,}{R_new[k]:>12,}")
    if same["rows"]:
        print(f"rows of the earlier reading that the latest reading has identically ({same['rows']:,} rows):")
        print("  " + "  ".join(f"{k} {pct(same, k)}" for k in ("name", "trade", "cap", "cred", "all_core", "symbol", "town")))
    if ref_old["rows"]:
        print(f"against the collaborator's rows ({ref_old['tasks']} tasks, {ref_old['rows']:,} rows):")
        for name, c in (("earlier", ref_old), ("latest", ref_new)):
            print(f"  {name:8}" + "  ".join(f"{k} {pct(c, k)}" for k in ("name", "trade", "cap", "cred", "all_core", "symbol", "town")) + f"  extra rows {c['extra']}")
    if out: json.dump(dict(totals=dict(T), reasons_old=dict(R_old), reasons_new=dict(R_new), same=dict(same), ref_old=dict(ref_old),
                           ref_new=dict(ref_new), tasks=per), open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
