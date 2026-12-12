"""Admin CLI: python -m ndserver.admin {add-worker,list-workers,revoke,load-tasks,status}"""
import argparse
import sqlite3
import sys
import time

from . import config, db


def _t(x):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(x)) if x else "-"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m ndserver.admin")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("add-worker").add_argument("name")
    sub.add_parser("list-workers")
    sub.add_parser("revoke").add_argument("name")
    lt = sub.add_parser("load-tasks")
    lt.add_argument("tasks_csv")
    lt.add_argument("--editions", required=True, help="comma separated, e.g. 1905-01,1910-01")
    lt.add_argument("--stretch-tasks", type=int, default=config.stretch_tasks())
    sub.add_parser("status")
    a = ap.parse_args(argv)
    con = db.connect()

    if a.cmd == "add-worker":
        try:
            token = db.add_worker(con, a.name)
        except sqlite3.IntegrityError:
            sys.exit(f"a worker named {a.name!r} already exists")
        print(f"worker {a.name} added. Token (shown once):\n{token}")
    elif a.cmd == "list-workers":
        for w in con.execute("SELECT * FROM workers ORDER BY id"):
            print(f"{w['name']:20} {'revoked' if w['revoked_at'] else 'active':8} last seen {_t(w['last_seen'])}"
                  f"  {w['gpu'] or ''} {w['version'] or ''}")
    elif a.cmd == "revoke":
        if not db.revoke_worker(con, a.name):
            sys.exit(f"no active worker named {a.name!r}")
        print(f"revoked {a.name}")
    elif a.cmd == "load-tasks":
        eds = {e.strip() for e in a.editions.split(",") if e.strip()}
        r = db.load_tasks(con, a.tasks_csv, eds, a.stretch_tasks)
        print(f"loaded {r['chains']} chains, {r['tasks']} tasks, {r['stretches']} stretches"
              + (f"; skipped editions already loaded: {', '.join(r['skipped_editions'])}" if r["skipped_editions"] else ""))
    elif a.cmd == "status":
        for ed in con.execute("SELECT edition_date, COUNT(*) n, SUM(n_tasks) t, SUM(next_index) d, "
                              "SUM(next_index>=n_tasks) cd FROM chains GROUP BY 1 ORDER BY 1"):
            print(f"{ed['edition_date']}: tasks {ed['d']}/{ed['t']}, chains {ed['cd']}/{ed['n']}")
        now = time.time()
        for r in con.execute("SELECT kind, CASE WHEN status='leased' AND lease_until<? THEN 'expired' ELSE status END st,"
                             " COUNT(*) n FROM stretches GROUP BY 1, 2 ORDER BY 1, 2", (now,)):
            print(f"stretches {r['kind']:6} {r['st']:8} {r['n']}")
        print(f"workers: {con.execute('SELECT COUNT(*) FROM workers WHERE revoked_at IS NULL').fetchone()[0]} active")
    con.close()


if __name__ == "__main__":
    main()
