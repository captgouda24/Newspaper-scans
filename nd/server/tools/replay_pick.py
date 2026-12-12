#!/usr/bin/env python3
"""Apply the reader-picking rules of dun_merge.by_rule to results that were stored before the rules existed.
Usage: replay_pick.py <results dir> [--apply] [--db nd.sqlite3]
A stored task has rows.csv (the reading that was kept) and review.csv (for each line the readers differed on, the other
reading). Where a rule says the other reading should have been kept, the row takes its symbol, name, trade, ratings and
notes, the ratings are decoded again, the review line now records the reading that was dropped, and check_report.txt
loses the errors of the dropped reading. Nothing else in a row changes (town, line number, position).
Without --apply nothing is written and only counts are printed. With --db the stored error counts are corrected too."""
import collections, csv, difflib, re, sqlite3, sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(R / "scripts/smallmodel"))
import dun_merge as M  # noqa: E402

KEYS = list(csv.DictReader(open(R / "data/dun/keys_ratings.csv")))
GR = ["high", "good", "fair", "limited"]
NOTE = "the two readers differ; other reading: "
UNVERIFIED = ("1911", "1915", "1921", "1922", "1923", "1924")


def decode(edition, cap, cred):
    """As scripts/dun/build_rows.py decode(), for a given edition."""
    ks = [r for r in KEYS if r["editions_from"] <= edition[:7] <= r["editions_to"]] or [r for r in KEYS if r["key_id"] == "k1910"]
    key = {r["capital_code"]: r for r in ks}
    if cap:
        k = key.get(cap)
        if not k: return "", "", "", "unknown_capital_code"
        g = [x for x in GR if cred and k["credit_" + x] == cred]
        return k["worth_low_usd"], k["worth_high_usd"], (g[0] if g else ""), ("" if (not cred or g) else "credit_not_allowed_for_capital")
    if cred:
        k = key["(credit only)"]; g = [x for x in GR if k["credit_" + x] == cred]
        if not g and cred in ("1", "1½", "2", "3", "4"): g = [{"1": "high", "1½": "high", "2": "good", "3": "fair", "4": "limited"}[cred]]
        return "", "", (g[0] if g else ""), ("" if g else "credit_only_not_valid")
    return "", "", "", ""


def replay(d: Path, apply: bool, T: collections.Counter) -> int:
    """Returns the change in the task's number of hard errors and of review lines."""
    rows = list(csv.DictReader(open(d / "rows.csv", newline="")))
    if not rows or not (d / "review.csv").exists(): return 0, 0
    review = list(csv.DictReader(open(d / "review.csv", newline="")))
    rep = (d / "check_report.txt").read_text().split("\n") if (d / "check_report.txt").exists() else []
    cols = collections.defaultdict(list)
    for r in rows: cols[(int(r["image"]), r["side"], int(r["column"]))].append(r)
    drop_review, delta, changed = set(), 0, 0
    for v in review:
        if not v["reason"].startswith(NOTE + "F/"): continue
        T["differ"] += 1
        m = re.search(r"_(\d{4})_([LR])_c(\d)_s(\d)\.txt$", v["file"]); o = v["reason"][len(NOTE):].split("/")
        if not m or len(o) not in (6, 7): T["skipped: other reading has a slash in it"] += 1; continue
        o = [x.strip() for x in o] + [""] * (7 - len(o))
        best, row = 0.0, None
        for r in cols[(int(m.group(1)), m.group(2), int(m.group(3)))]:
            sm = difflib.SequenceMatcher(None, o[2].lower(), r["firm_name"].lower())
            q = sm.ratio() if sm.real_quick_ratio() > best and sm.quick_ratio() > best else 0.0
            if q > best: best, row = q, r
        if best < 0.75 or len(o[2]) < 4: T["skipped: row not found"] += 1; continue
        old = ["F", row["margin_trade_symbol"], row["firm_name"], row["line_of_trade"], row["capital_rating_code"], row["credit_rating_code"],
               (("(d) " if row["divided_liability_d"] == "1" else "") + row["notes"]).strip()]
        rule = M.by_rule("|".join(old), "|".join(o))
        T["rule: " + {None: "none, confidence stands", "a": "kept reading confirmed", "b": "other reading takes its place"}[rule]] += 1
        if rule != "b": continue
        changed += 1
        lo, hi, grade, flag = decode(row["edition_date"], o[4], o[5])
        was = row["check_flag"]
        row.update(margin_trade_symbol=o[1], firm_name=o[2], line_of_trade=o[3], capital_rating_code=o[4], credit_rating_code=o[5],
                   divided_liability_d=str(int("(d)" in o[6])), worth_low_usd=lo, worth_high_usd=hi, credit_grade=grade,
                   notes=o[6].replace("(d)", "").strip(" ;"), check_flag=";".join(x for x in (flag, "overlap_disagree" if "overlap_disagree" in was else "") if x))
        old_note = v["reason"]; v["reason"] = NOTE + "/".join(old)
        rep = [l.replace(old_note, v["reason"]) if l.startswith(v["file"] + ":") else l for l in rep]
        # errors and review lines that belonged to the dropped reading
        tail = f"{old[2]} | {old[4]} {old[5]}"
        hard = [i for i, l in enumerate(rep) if l.startswith(v["file"] + ":") and l.endswith(tail) and "WARNING" not in l and NOTE not in l]
        if hard: del rep[hard[0]]; delta -= 1; T["hard errors gone"] += 1
        if flag and not (flag == "credit_not_allowed_for_capital" and row["edition_date"][:4] in UNVERIFIED):
            i = next((i for i, l in enumerate(rep) if l.startswith("segments with <20 rows")), len(rep))
            rep.insert(i, f"{v['file']}:?: {flag}: {o[2]} | {o[4]} {o[5]}"); delta += 1; T["hard errors new"] += 1
        for j, w in enumerate(review):
            if w["file"] == v["file"] and w["line"].startswith("F|") and w["reason"] != "low model confidence":
                p = [x.strip() for x in w["line"].split("|")] + [""] * 7
                if (p[2], p[4], p[5]) == (old[2], old[4], old[5]) and not flag: drop_review.add(j)
    T["tasks"] += 1; T["tasks changed"] += changed > 0; T["review lines gone"] += len(drop_review)
    if changed and apply:
        rep = [re.sub(r"^HARD ERRORS \((\d+)\):", lambda x: f"HARD ERRORS ({int(x.group(1)) + delta}):", l) for l in rep]
        with open(d / "rows.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        with open(d / "review.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "line", "reason", "min_p"]); w.writeheader()
            w.writerows(x for j, x in enumerate(review) if j not in drop_review)
        if rep: (d / "check_report.txt").write_text("\n".join(rep))
    return (delta, -len(drop_review)) if changed else (0, 0)


def main():
    root = Path(sys.argv[1]); apply = "--apply" in sys.argv
    db = sqlite3.connect(sys.argv[sys.argv.index("--db") + 1]) if "--db" in sys.argv else None
    T = collections.Counter()
    for f in sorted(root.rglob("rows.csv")):
        d = f.parent; dh, dr = replay(d, apply, T)
        if apply and db is not None and (dh or dr):
            sub = db.execute("SELECT id FROM submissions WHERE path=?", (root.name + "/" + str(d.parent.relative_to(root)),)).fetchone()
            if not sub: T["tasks not found in the database"] += 1; continue
            db.execute("UPDATE task_results SET hard_errors=max(0, hard_errors+?), review_lines=max(0, review_lines+?) WHERE submission_id=? AND task_id=?", (dh, dr, sub[0], d.name))
            db.execute("UPDATE submissions SET hard_errors=max(0, hard_errors+?), review_lines=max(0, review_lines+?) WHERE id=?", (dh, dr, sub[0]))
    if db is not None: db.commit()
    for k, v in sorted(T.items()): print(f"{v:8d}  {k}")
    print("written" if apply else "dry run: nothing written")


if __name__ == "__main__":
    main()
