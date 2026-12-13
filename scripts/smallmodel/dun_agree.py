#!/usr/bin/env python3
"""Agreement between two rows.csv files of the same Dun task (e.g. a collaborator's finished task and the small-model run).
Usage: dun_agree.py <reference rows.csv> <candidate rows.csv> [--show N] [--images 300,301]
Rows are aligned within each printed column (image, side, column), in order, on the normalised firm name (exact first,
then close matches), the same idea as scripts/dun/score_gold.py but for whole tasks. Prints one JSON line:
shares are of reference rows; `extra` counts candidate rows with no reference partner."""
import collections, csv, difflib, json, re, sys

def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
def nt(s): return re.sub(r"[^a-z]", "", (s or "").lower())

def load(p, images):
    cols = collections.defaultdict(list)
    for r in csv.DictReader(open(p, encoding="utf-8")):
        if images and str(int(r["image"])) not in images: continue
        cols[(int(r["image"]), r["side"], int(r["column"]))].append(r)
    return cols

def align(G, R):
    """Order-preserving alignment of two row lists on firm name. Returns [(g_index, r_index)]."""
    a, b = [norm(x["firm_name"]) for x in G], [norm(x["firm_name"]) for x in R]
    pairs = []; sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal": pairs += [(i1 + k, j1 + k) for k in range(i2 - i1)]
        elif tag == "replace":              # unequal runs: pair up close names in order
            j = j1
            for i in range(i1, i2):
                best, bj = 0.0, None
                for jj in range(j, min(j2, j + 4)):
                    s = difflib.SequenceMatcher(None, a[i], b[jj]).ratio()
                    if s > best: best, bj = s, jj
                if bj is not None and best >= 0.75: pairs.append((i, bj)); j = bj + 1
    return pairs

def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
    images = set(sys.argv[sys.argv.index("--images") + 1].split(",")) if "--images" in sys.argv else None
    G, R = load(args[0], images), load(args[1], images)
    T = collections.Counter(); shown = 0
    for key in sorted(set(G) | set(R)):
        g, r = G.get(key, []), R.get(key, []); pairs = align(g, r)
        T["ref_rows"] += len(g); T["cand_rows"] += len(r); T["matched"] += len(pairs); T["extra"] += len(r) - len(pairs)
        used = {i for i, _ in pairs}
        if show:
            for i, x in enumerate(g):
                if i not in used and shown < show: print(f"MISSING {key}: {x['firm_name']} | {x['line_of_trade']} | {x['capital_rating_code']} {x['credit_rating_code']}"); shown += 1
        for i, j in pairs:
            x, y = g[i], r[j]
            ok = dict(name=norm(x["firm_name"]) == norm(y["firm_name"]), trade=nt(x["line_of_trade"]) == nt(y["line_of_trade"]),
                      cap=x["capital_rating_code"] == y["capital_rating_code"], cred=x["credit_rating_code"] == y["credit_rating_code"],
                      symbol=x["margin_trade_symbol"] == y["margin_trade_symbol"], town=norm(x["town"]) == norm(y["town"]),
                      d=str(x["divided_liability_d"]) == str(y["divided_liability_d"]), notes=nt(x["notes"]) == nt(y["notes"]))
            for k, v in ok.items(): T[k] += v
            T["all_core"] += ok["name"] and ok["cap"] and ok["cred"]
            if show and shown < show and not (ok["name"] and ok["cap"] and ok["cred"]):
                bad = "+".join(k for k in ("name", "cap", "cred") if not ok[k])
                print(f"{bad:13} {key} ref: {x['firm_name']} | {x['line_of_trade']} | {x['capital_rating_code']} {x['credit_rating_code']}   got: {y['firm_name']} | {y['line_of_trade']} | {y['capital_rating_code']} {y['credit_rating_code']}"); shown += 1
    n = max(1, T["ref_rows"])
    out = dict(ref_rows=T["ref_rows"], cand_rows=T["cand_rows"], extra=T["extra"])
    for k in ("matched", "name", "trade", "cap", "cred", "all_core", "symbol", "town", "d", "notes"): out[k] = round(T[k] / n, 4)
    print(json.dumps(out))

if __name__ == "__main__":
    main()
