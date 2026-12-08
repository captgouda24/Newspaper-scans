#!/usr/bin/env python3
"""Link Dun firms across two editions, town by town: continuing firms (with rating changes), entries and exits, and
counts of the agricultural buyers the IO design needs (grain dealers and elevators, produce, poultry, egg and butter
buyers, creameries, live stock dealers).

Matching, within the same state and town: (1) the same normalised name (case, punctuation, "(not inc.)", "& Co."
spacing); (2) otherwise the best remaining name with difflib ratio >= 0.88 and a compatible trade (same buyer class,
or trade similarity >= 0.6); (3) "base_name": the same name once '& Son', '& Co.', '(Mrs. ...)' and abbreviations
are set aside; "surname": the same leading surname, unique among the town's unmatched firms, with a non-empty compatible
trade (a partner added or dropped, a son or widow taking over; a hand-check of 30 found about 9 in 10 the same business);
(4) "other_town": the exact name, unique state-wide among unmatched firms, under another town (a line put under the next
heading, a moved firm, a renamed town). Everything else is an entry (only in the later edition) or an exit (only in the earlier).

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


GENERIC = {"the", "first", "farmers", "citizens", "state", "national", "peoples", "people", "home", "city", "union",
           "american", "western", "kansas", "nebraska", "iowa", "central", "co", "bank", "merchants", "security", "exchange"}
ABBR = [(r"\btel\.?\b", "telephone"), (r"\bmfg\.?\b", "manufacturing"), (r"\blbr\.?\b", "lumber"), (r"\bimpl\.?\b", "implement")]


def base_name(s):
    """Name without the parts that change when a firm adds or drops a partner or a son: '& Son(s)', '& Co.',
    '(Mrs. ...)', '(near)', partners after '&'; abbreviations expanded."""
    s = (s or "").lower()
    for rx, rep in ABBR:
        s = re.sub(rx, rep, s)
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"&\s*(sons?|co\.?|bro\.?|bros\.?)\b", "", s)
    return s


def surname(s):
    w = re.findall(r"[a-z]+", base_name(s))
    return w[0] if w and len(w[0]) >= 3 and w[0] not in GENERIC else ""


def trade_ok(a, b, cut=0.6):
    ta, tb = re.sub(r"[^a-z& ]", "", (a or "").lower()).strip(), re.sub(r"[^a-z& ]", "", (b or "").lower()).strip()
    if not ta or not tb:
        return False
    return bclass(ta) == bclass(tb) and (bclass(ta) or difflib.SequenceMatcher(None, ta, tb).ratio() >= cut)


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
    left_e, left_l = [], []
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
        # 3) successor: same base name (partner/son/Mrs. changes, abbreviations), or the same leading surname that is
        #    unique among the town's unmatched firms in both editions, with a compatible trade
        rest_e3 = []
        for r in rest_e2:
            free = [j for j in range(len(l)) if j not in used_l]
            bn = nname(base_name(r["firm_name"]))
            js = [j for j in free if nname(base_name(l[j]["firm_name"])) == bn and bn]
            how = "base_name"
            if not js:
                sn = surname(r["firm_name"])
                if sn and sn == ntown(k[1]).lower():      # "Dearing Drug Co." in Dearing: not a surname
                    sn = ""
                js = [j for j in free if sn and surname(l[j]["firm_name"]) == sn
                      and trade_ok(r["line_of_trade"], l[j]["line_of_trade"])]
                if len(js) != 1 or sum(surname(x["firm_name"]) == sn for x in rest_e2) != 1:
                    js = []
                how = "surname"
            if len(js) >= 1:
                used_l.add(js[0]); pairs.append((r, l[js[0]], how))
            else:
                rest_e3.append(r)
        rest_e2 = rest_e3
        for r, s, how in pairs:
            ce = (r["capital_rating_code"], r["credit_rating_code"]); cl = (s["capital_rating_code"], s["credit_rating_code"])
            links.append(dict(state=k[0], town=s["town"], status="continuing", match=how,
                              name_early=r["firm_name"], name_late=s["firm_name"],
                              trade_early=r["line_of_trade"], trade_late=s["line_of_trade"],
                              rating_early=" ".join(ce).strip(), rating_late=" ".join(cl).strip(),
                              rating_changed=int(ce != cl), buyer_class=bclass(s["line_of_trade"]) or bclass(r["line_of_trade"])))
        left_e.extend((k, r) for r in rest_e2)
        left_l.extend((k, l[j]) for j in range(len(l)) if j not in used_l)
    # 4) another town in the same state: the exact name, unique among unmatched firms state-wide in both editions, and
    #    a compatible trade (a line put under the next town's heading, a moved firm, a renamed town)
    ce = Counter((k[0], nname(r["firm_name"])) for k, r in left_e)
    cl = Counter((k[0], nname(s["firm_name"])) for k, s in left_l)
    byname = {(k[0], nname(s["firm_name"])): i for i, (k, s) in enumerate(left_l)}
    used = set(); still_e = []
    for k, r in left_e:
        key = (k[0], nname(r["firm_name"]))
        i = byname.get(key)
        if (i is not None and len(key[1]) >= 8 and ce[key] == 1 and cl[key] == 1 and i not in used
                and trade_ok(r["line_of_trade"], left_l[i][1]["line_of_trade"])):
            used.add(i); s = left_l[i][1]
            c1 = (r["capital_rating_code"], r["credit_rating_code"]); c2 = (s["capital_rating_code"], s["credit_rating_code"])
            links.append(dict(state=k[0], town=s["town"], status="continuing", match=f"other_town {r['town']}",
                              name_early=r["firm_name"], name_late=s["firm_name"],
                              trade_early=r["line_of_trade"], trade_late=s["line_of_trade"],
                              rating_early=" ".join(c1).strip(), rating_late=" ".join(c2).strip(),
                              rating_changed=int(c1 != c2), buyer_class=bclass(s["line_of_trade"]) or bclass(r["line_of_trade"])))
        else:
            still_e.append((k, r))
    for k, r in still_e:
        links.append(dict(state=k[0], town=r["town"], status="exit", match="", name_early=r["firm_name"], name_late="",
                          trade_early=r["line_of_trade"], trade_late="",
                          rating_early=f"{r['capital_rating_code']} {r['credit_rating_code']}".strip(), rating_late="",
                          rating_changed="", buyer_class=bclass(r["line_of_trade"])))
    for i, (k, s) in enumerate(left_l):
        if i not in used:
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
    m["fuzzy"] += 0
    ch = sum(1 for x in links if x["rating_changed"] == 1)
    print(f"towns {len(set(E) | set(L))} | continuing {s['continuing']} (exact {m['exact']}, fuzzy {m['fuzzy']}, base name {m['base_name']}, surname {m['surname']}, other town {m['other_town']}; "
          f"rating changed {ch}) | entries {s['entry']} | exits {s['exit']}")
    bc = Counter((x["buyer_class"], x["status"]) for x in links if x["buyer_class"])
    for c, _ in CLASSES:
        print(f"  {c:22s} continuing {bc[(c, 'continuing')]:4d}  entries {bc[(c, 'entry')]:4d}  exits {bc[(c, 'exit')]:4d}")


if __name__ == "__main__":
    main()
