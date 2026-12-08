#!/usr/bin/env python3
"""Link Dun firms across two editions, town by town: continuing firms (with rating changes), entries and exits, and
counts of the agricultural buyers the IO design needs (grain dealers and elevators, produce, poultry, egg and butter
buyers, creameries, live stock dealers).

Matching, within the same state and town: (1) the same normalised name (case, punctuation, "(not inc.)", "& Co."
spacing); (2) otherwise the best remaining name with difflib ratio >= 0.88 and a compatible trade (same buyer class,
or trade similarity >= 0.6). Everything else is an entry (only in the later edition) or an exit (only in the earlier).

  python3 scripts/dun_near/link_firms.py EARLY_rows.csv LATE_rows.csv --out OUTDIR [--towns targets.csv ...]
Writes OUTDIR/links.csv (one row per firm: status, both readings, rating change, buyer class) and
OUTDIR/town_counts.csv (per town and class: firms early, late, continuing, entries, exits). Prints a summary.
"""
import argparse, csv, difflib, re
from collections import Counter, defaultdict
from pathlib import Path

CLASSES = [   # (class, regex on the line of trade, lower case); first match wins
    ("grain_elevator", r"grain|elevator|elev\b|elv\b|flax|seed.*grain|hay & grain|grain & hay"),
    ("live_stock", r"live ?stock|l\. ?s\.|stock (dealer|buyer|shipper)|cattle|hogs|horses? & mules|mules"),
    ("creamery_butter", r"cream|butter|dairy|cheese"),
    ("produce_poultry_eggs", r"produce|poultry|eggs?\b|hides|fur"),
]


def nname(s):
    s = (s or "").lower()
    s = re.sub(r"\((not inc\.?|inc\.?)\)", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def ntown(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def bclass(trade):
    t = (trade or "").lower()
    for c, rx in CLASSES:
        if re.search(rx, t):
            return c
    return ""


def load(f, towns=None):
    out = defaultdict(list)
    for r in csv.DictReader(open(f)):
        if not r["firm_name"]:
            continue
        k = (r["state"].upper(), ntown(r["town"]))
        if towns and k[1] not in towns:
            continue
        out[k].append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("early"); ap.add_argument("late"); ap.add_argument("--out", required=True)
    ap.add_argument("--towns", nargs="*", default=None, help="targets.csv files: only these towns")
    a = ap.parse_args()
    towns = None
    if a.towns:
        towns = {ntown(r["town"]) for f in a.towns for r in csv.DictReader(open(f))}
    E, L = load(a.early, towns), load(a.late, towns)
    links = []
    for k in sorted(set(E) | set(L)):
        e, l = list(E.get(k, [])), list(L.get(k, []))
        used_l = set()
        pairs = []
        # 1) exact normalised name
        idx = defaultdict(list)
        for j, r in enumerate(l):
            idx[nname(r["firm_name"])].append(j)
        rest_e = []
        for i, r in enumerate(e):
            js = [j for j in idx.get(nname(r["firm_name"]), []) if j not in used_l]
            if js:
                used_l.add(js[0]); pairs.append((r, l[js[0]], "exact"))
            else:
                rest_e.append(r)
        # 2) close name with a compatible trade
        rest_e2 = []
        for r in rest_e:
            best, bj = 0, None
            for j, s in enumerate(l):
                if j in used_l:
                    continue
                q = difflib.SequenceMatcher(None, nname(r["firm_name"]), nname(s["firm_name"])).ratio()
                tr = difflib.SequenceMatcher(None, (r["line_of_trade"] or "").lower(), (s["line_of_trade"] or "").lower()).ratio()
                if q >= 0.88 and (bclass(r["line_of_trade"]) == bclass(s["line_of_trade"]) or tr >= 0.6) and q > best:
                    best, bj = q, j
            if bj is not None:
                used_l.add(bj); pairs.append((r, l[bj], f"fuzzy {best:.2f}"))
            else:
                rest_e2.append(r)
        for r, s, how in pairs:
            ce = (r["capital_rating_code"], r["credit_rating_code"]); cl = (s["capital_rating_code"], s["credit_rating_code"])
            links.append(dict(state=k[0], town=s["town"], status="continuing", match=how,
                              name_early=r["firm_name"], name_late=s["firm_name"],
                              trade_early=r["line_of_trade"], trade_late=s["line_of_trade"],
                              rating_early=" ".join(ce).strip(), rating_late=" ".join(cl).strip(),
                              rating_changed=int(ce != cl), buyer_class=bclass(s["line_of_trade"]) or bclass(r["line_of_trade"])))
        for r in rest_e2:
            links.append(dict(state=k[0], town=r["town"], status="exit", match="", name_early=r["firm_name"], name_late="",
                              trade_early=r["line_of_trade"], trade_late="",
                              rating_early=f"{r['capital_rating_code']} {r['credit_rating_code']}".strip(), rating_late="",
                              rating_changed="", buyer_class=bclass(r["line_of_trade"])))
        for j, s in enumerate(l):
            if j not in used_l:
                links.append(dict(state=k[0], town=s["town"], status="entry", match="", name_early="", name_late=s["firm_name"],
                                  trade_early="", trade_late=s["line_of_trade"], rating_early="",
                                  rating_late=f"{s['capital_rating_code']} {s['credit_rating_code']}".strip(),
                                  rating_changed="", buyer_class=bclass(s["line_of_trade"])))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    with open(out / "links.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(links[0])); w.writeheader(); w.writerows(links)
    tc = defaultdict(Counter)
    for x in links:
        for c in ("all", x["buyer_class"] or None):
            if not c:
                continue
            g = tc[(x["state"], ntown(x["town"]), c)]
            g[x["status"]] += 1
    rows = []
    for (st, t, c), g in sorted(tc.items()):
        rows.append(dict(state=st, town=t, cls=c, early=g["continuing"] + g["exit"], late=g["continuing"] + g["entry"],
                         continuing=g["continuing"], entries=g["entry"], exits=g["exit"]))
    with open(out / "town_counts.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
    s = Counter(x["status"] for x in links); m = Counter(x["match"].split()[0] for x in links if x["match"])
    ch = sum(1 for x in links if x["rating_changed"] == 1)
    print(f"towns {len(set(E) | set(L))} | continuing {s['continuing']} (exact {m['exact']}, fuzzy {m['fuzzy']}; "
          f"rating changed {ch}) | entries {s['entry']} | exits {s['exit']}")
    bc = Counter((x["buyer_class"], x["status"]) for x in links if x["buyer_class"])
    for c, _ in CLASSES:
        print(f"  {c:22s} continuing {bc[(c, 'continuing')]:4d}  entries {bc[(c, 'entry')]:4d}  exits {bc[(c, 'exit')]:4d}")


if __name__ == "__main__":
    main()
