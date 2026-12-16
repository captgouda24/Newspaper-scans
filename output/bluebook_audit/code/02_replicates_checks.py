"""Replicate agreement and validation checks over the assembled tables.

Usage (repo root): python3 output/bluebook_audit/code/02_replicates_checks.py QUEUE_FOLDER OUT_DIR
Agreement: each _R reading is scored against its first reading with bluebook_tasks.score in both directions
(first as reference -> recall; replicate as reference -> the other side). Neither reading is truth: the rates are
agreement, and recall(A as ref) = precision(B as ref) up to name-matching ties.
Checks per route: miles never decrease (unnoted), last place = printed total (complete routes), routes that restart
(a 'reset' note, or a drop to ~0 mid-route)."""
import csv, glob, gzip, json, os, re, sys, collections
sys.path.insert(0, "scripts/maps")
import bluebook_tasks as BT

Q, OUT = sys.argv[1], sys.argv[2]


def part_key(p):
    h, _, n = p.partition("-")
    return (h, int(n) if n.isdigit() else 0)


res = {}
for f in sorted(glob.glob(f"{Q}/archive/results/bluebook_routes/*.jsonl.gz"), key=lambda f: part_key(os.path.basename(f)[:-9])):
    for ln in gzip.decompress(open(f, "rb").read()).split(b"\n"):
        if ln:
            tab = ln.index(b"\t")
            rel = ln[:tab].decode()
            if rel.endswith("/routes.json"):
                res[rel.split("/")[2]] = json.loads(json.loads(ln[tab + 1:]))
for f in glob.glob(f"{Q}/results/bluebook_routes/*/routes.json"):
    res[f.split("/")[-2]] = json.load(open(f))

R = {r["task_id"]: r for r in csv.DictReader(open(f"{OUT}/readings.csv"))}


def era(y, series):
    y = int(float(y))
    if "Goodrich" in (series or ""):
        return "Goodrich"
    return "1908-1910" if y <= 1910 else ("1911-1920" if y <= 1920 else "1921-1923")


pairs = []
for tid in res:
    if re.search(r"_R\d*$", tid):
        b = re.sub(r"_R\d*$", "", tid)
        if b in res:
            pairs.append((b, tid))

rows = []
for b, rep in sorted(pairs):
    A, B = res[b], res[rep]
    s1 = BT.score(A, B)          # A as reference
    s2 = BT.score(B, A)
    # route-level detail for the disagreement ranking
    ka, kb = BT._keyed(A.get("routes")), BT._keyed(B.get("routes"))
    tot_dis = sum(1 for k in set(ka) & set(kb) if (ka[k].get("total_mi") or -1) != (kb[k].get("total_mi") or -1))
    m = R[b]
    rows.append(dict(base_id=b, rep_id=rep, year=m["year"], volume=m["volume"], series=m["series"], tier=m["tier"],
                     era=era(m["year"], m["series"]), archive_id=m["archive_id"],
                     ver_a=m["rules_version"], ver_b=R[rep]["rules_version"],
                     routes_a=len(ka), routes_b=len(kb), routes_both=len(set(ka) & set(kb)), totals_differ=tot_dis,
                     places_a=s1["places_gold"], places_b=s2["places_gold"],
                     matched_ab=s1["places_matched"], matched_ba=s2["places_matched"],
                     miles_ref_a=s1["miles_gold"], miles_ok_a=s1["miles_ok"]))
os.makedirs(OUT, exist_ok=True)
with open(f"{OUT}/replicate_pairs.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)


def summ(rs):
    ra = sum(r["routes_a"] for r in rs); rb = sum(r["routes_b"] for r in rs); both = sum(r["routes_both"] for r in rs)
    pa = sum(r["places_a"] for r in rs); pb = sum(r["places_b"] for r in rs)
    mab = sum(r["matched_ab"] for r in rs); mba = sum(r["matched_ba"] for r in rs)
    mr = sum(r["miles_ref_a"] for r in rs); mo = sum(r["miles_ok_a"] for r in rs)
    exact = sum(1 for r in rs if r["routes_a"] == r["routes_b"] == r["routes_both"] and r["matched_ab"] == r["places_a"]
                and r["matched_ba"] == r["places_b"] and r["miles_ok_a"] == r["miles_ref_a"] and r["totals_differ"] == 0)
    return dict(pairs=len(rs), routes_first=ra, routes_rep=rb, route_match=round(both / max(1, max(ra, rb)), 4),
                place_recall_rep_vs_first=round(mab / max(1, pa), 4), place_precision_rep_vs_first=round(mba / max(1, pb), 4),
                miles_agree=round(mo / max(1, mr), 4), totals_differ=sum(r["totals_differ"] for r in rs),
                pairs_identical=exact)


out = {"all": summ(rows)}
for key in ("era", "tier", "year"):
    for v in sorted({r[key] for r in rows}):
        out[f"{key}={v}"] = summ([r for r in rows if r[key] == v])

# ------------------------------------------------------------ validation checks over first readings and replicates
chk = collections.defaultdict(collections.Counter)
fails = []
for tid, d in res.items():
    m = R.get(tid)
    if not m:
        continue
    vol = f"{m['year']} v{m['volume']} {m['archive_id']}"
    for r in d.get("routes") or []:
        pl = r.get("places") or []
        c = chk[vol]
        c["routes"] += 1
        last, dec, unnoted_dec, drop0 = None, 0, 0, 0
        for p in pl:
            mi = p.get("mi")
            if isinstance(mi, (int, float)):
                if last is not None and mi < last - 0.05:
                    dec += 1
                    if not p.get("note"):
                        unnoted_dec += 1
                    if mi <= 0.5:
                        drop0 += 1
                last = mi
        notes = collections.Counter(p.get("note") for p in pl if p.get("note"))
        if dec:
            c["decrease_any"] += 1
        if unnoted_dec:
            c["decrease_unnoted"] += 1
            fails.append((tid, r.get("route"), "decrease_unnoted"))
        if notes.get("reset"):
            c["reset_noted"] += 1
        if drop0:
            c["restart_unhandled"] += 1
            fails.append((tid, r.get("route"), "restart_unhandled"))
        for k in notes:
            c[f"note_{k}"] += 1
        tot = r.get("total_mi")
        mis = [p.get("mi") for p in pl if isinstance(p.get("mi"), (int, float))]
        if r.get("complete") is True:
            c["complete"] += 1
            if isinstance(tot, (int, float)) and mis:
                c["complete_with_total"] += 1
                if abs(mis[-1] - tot) > 0.15:
                    c["end_ne_total"] += 1
                    fails.append((tid, r.get("route"), f"end {mis[-1]} vs total {tot}"))
                    if abs(mis[-1] - tot) > 0.15 and pl[-1].get("note"):
                        c["end_ne_total_noted"] += 1
            elif tot is None:
                c["complete_no_total"] += 1
        else:
            c["incomplete"] += 1
        if pl and isinstance(pl[0].get("mi"), (int, float)) and pl[0]["mi"] > 0.05:
            c["first_not_zero"] += 1
        if len(pl) <= 1:
            c["one_place_or_less"] += 1
        c["null_mi_places"] += sum(1 for p in pl if p.get("mi") is None)
        c["places"] += len(pl)

cols = ["routes", "places", "complete", "complete_with_total", "end_ne_total", "end_ne_total_noted", "incomplete",
        "decrease_any", "decrease_unnoted", "restart_unhandled", "reset_noted", "note_misprint", "note_rebuilt",
        "note_rebased", "note_start point", "first_not_zero", "one_place_or_less", "null_mi_places", "complete_no_total"]
with open(f"{OUT}/validation_by_volume.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["volume"] + cols)
    tot = collections.Counter()
    for v in sorted(chk):
        w.writerow([v] + [chk[v][c] for c in cols]); tot.update(chk[v])
    w.writerow(["ALL"] + [tot[c] for c in cols])
other = sorted(k for k in tot if k.startswith("note_") and k not in cols)
out["checks_all"] = {c: tot[c] for c in cols + other}
with open(f"{OUT}/validation_failures.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["task_id", "route", "failure"]); w.writerows(fails)
json.dump(out, open(f"{OUT}/replicate_summary.json", "w"), indent=1)
print(json.dumps({k: out[k] for k in out if not k.startswith("year=")}, indent=1))
