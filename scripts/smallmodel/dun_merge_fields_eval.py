#!/usr/bin/env python3
"""Offline evaluation of whole-line vs field-by-field merging of the two Dun readers (research; see dun_merge_fields.py).
Usage: dun_merge_fields_eval.py map                       map the 246 check items onto the readers' raw lines
       dun_merge_fields_eval.py items MODE [--prior F] [--half dev|test|all] [--show N]
       dun_merge_fields_eval.py rebuild MODE [--prior F] [--tasks 30|0197|all]   merge, run dun_pipeline.py --skip-ocr,
                                                           count hard errors, score task 0197 with dun_agree.py
       dun_merge_fields_eval.py changes MODE [--prior F]     lines changed against mode line over the 30 tasks
       dun_merge_fields_eval.py learn                       per-field reader priors and margins from the dev half
Split (fixed before any outcome was looked at): items with an odd number (d001, d003, ...) are the development half,
even numbers the test half. Scratch output under /tmp/sm/fieldmerge/."""
import collections, csv, glob, json, os, re, sqlite3, subprocess, sys, time
from pathlib import Path
S = Path(__file__).resolve().parent; R = S.parents[1]
sys.path.insert(0, str(S))
import dun_merge as dm, dun_merge_fields as dmf  # noqa: E402

PY = sys.executable
W = Path("/tmp/sm/fieldmerge")
CHK = Path(os.path.expanduser("~/src/docker/nd/data/pages/check"))
DB = os.path.expanduser("~/src/docker/nd/data/nd.sqlite3")
TASKS30 = sorted(Path(p) for p in glob.glob("/tmp/sm/chk2/run/D*/D*") if os.path.isdir(p))
T0197 = Path("/tmp/sm/rules/run/1905-01/Djan1905v147p1_0197")
REF0197 = "/tmp/qs/results/dun_refbook_pages/Djan1905v147p1_0197/rows.csv"
F4 = ("name", "trade", "cap", "cred")


def nn(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
def nt(s): return re.sub(r"[^a-z]", "", (s or "").lower())
NORM = dict(name=nn, trade=nt, cap=lambda s: (s or "").strip(), cred=lambda s: (s or "").strip())
def same(f, x, y): return NORM[f](x) == NORM[f](y)
def f4(line):
    p = dmf.split7(line); return dict(name=p[2], trade=p[3], cap=p[4], cred=p[5])
def half(iid): return "dev" if int(iid[1:]) % 2 else "test"


def args_prior():
    if "--prior" in sys.argv: return json.load(open(sys.argv[sys.argv.index("--prior") + 1]))
    return dmf.PRIOR


def trace(mode, prior, tasks):
    """{(task, strip, ia, jb): (la, pa, lb, pb, out)} for every paired, differing firm line, plus the merged strips."""
    out, strips = {}, {}
    for d in tasks:
        dmf.TRACE = []
        _, res = dmf.merge_dirs(d / "raw_a", d / "raw_b", None, mode, prior, write=False)
        for st, ia, jb, la, pa, lb, pb, keep in dmf.TRACE: out[(d.name, st, ia, jb)] = (la, pa, lb, pb, keep)
        strips[d.name] = res
    dmf.TRACE = None
    return out, strips


def cmd_map():
    """For each check item, the paired raw lines (A, B) it came from, and whether r1 is reader A's reading."""
    import difflib
    items = json.load(open(CHK / "items.json")); key = json.load(open(CHK / "key.json"))
    tr, _ = trace("line", dmf.PRIOR, TASKS30)
    by_strip = collections.defaultdict(list)
    for k, v in tr.items(): by_strip[k[1]].append((k, v))
    M = {}; poor = 0
    for it in items:
        loc, img, side, col, seg = key[it["id"]]["where"]
        stem = f"{loc}_{img:04d}_{side}_c{col}_s{seg}"
        best = (-1, None, None)
        for k, (la, pa, lb, pb, keep) in by_strip.get(stem, []):
            A, B = f4(la), f4(lb)
            for r1a in (True, False):
                x, y = (A, B) if r1a else (B, A)
                s = sum(difflib.SequenceMatcher(None, x[f], it["r1"][f]).ratio() + difflib.SequenceMatcher(None, y[f], it["r2"][f]).ratio() for f in F4) / 8
                if s > best[0]: best = (s, k, r1a)
        if best[1] is None: print("no pair for", it["id"], stem); continue
        poor += best[0] < 0.9
        M[it["id"]] = dict(key=list(best[1]), r1_is_a=best[2], score=round(best[0], 3))
    json.dump(M, open(W / "itemmap.json", "w"), indent=0)
    # check against key.json: does mode line keep the reading the check set says the pipeline keeps?
    agree = sum(1 for iid, m in M.items() if (lambda v: (f4(v[4]) == f4(v[0])) == m["r1_is_a"])(tr[tuple(m["key"])]) == (key[iid]["kept"] == 1))
    print(f"mapped {len(M)}/{len(items)} items, {poor} with match score < 0.9; line mode keeps the reading key.json says is kept "
          f"for {agree}/{len(M)}")
    sc = collections.Counter(round(m["score"], 1) for m in M.values()); print("match scores:", sorted(sc.items()))


def truths():
    """{id: dict(people=fields or None, opus=fields)} with the people's answer resolved: a typed correction, else the reading
    (as shown in items.json) the person picked; "cant", "neither" without correction, and reviewers who disagree are skipped."""
    items = {it["id"]: it for it in json.load(open(CHK / "items.json"))}; key = json.load(open(CHK / "key.json"))
    M = json.load(open(W / "itemmap.json"))
    tr, _ = trace("line", dmf.PRIOR, TASKS30)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    ans = collections.defaultdict(list)
    for item, rev, a, corr in con.execute("select item, reviewer, answer, correction from checks"): ans[item].append((a, corr))
    T = {}; stats = collections.Counter()
    for iid, m in M.items():
        la, pa, lb, pb, _ = tr[tuple(m["key"])]
        raw = {"1": items[iid]["r1"], "2": items[iid]["r2"]}               # what the person saw and chose
        if m["score"] < 0.7: stats["unmapped"] += 1; continue               # the item is not about the paired raw lines
        people = None; a = ans.get(iid, [])
        typed = [json.loads(c) for x, c in a if x == "typed" and c]
        picks = {x for x, _ in a if x in ("1", "2")}
        if typed: people = {f: typed[0].get(f, "") for f in F4}; stats["typed"] += 1
        elif len(picks) == 1 and not any(x == "neither" for x, _ in a): people = raw[picks.pop()]; stats["picked"] += 1
        elif a: stats["skipped:" + "/".join(sorted(x for x, _ in a))] += 1
        ob = key[iid]["opus_blind"]
        T[iid] = dict(people=people, opus={f: ob.get(f, "") or "" for f in F4}, A=f4(la), B=f4(lb), pa=pa, pb=pb,
                      rule=dm.by_rule(la, lb), key=m["key"])
    return T, stats


def score(mode, prior, which="all", show=0):
    T, stats = truths()
    tr, _ = trace(mode, prior, TASKS30)
    res = {}
    for src in ("people", "opus"):
        for h in ("dev", "test", "all"):
            if which != "all" and h != which: continue
            c = collections.Counter()
            for iid, t in T.items():
                if h != "all" and half(iid) != h: continue
                truth = t[src]
                if truth is None: continue
                o = f4(tr[tuple(t["key"])][4]); c["n"] += 1
                ok = {f: same(f, o[f], truth[f]) for f in F4}
                for f in F4: c[f] += ok[f]
                c["all4"] += all(ok.values())
                grp = "rule" if t["rule"] else "norule"; c[grp + "_n"] += 1; c[grp + "_all4"] += all(ok.values())
            res[f"{src}/{h}"] = dict(c)
    if show:
        shown = 0; base, _ = trace("line", dmf.PRIOR, TASKS30)
        for iid, t in sorted(T.items()):
            if which != "all" and half(iid) != which: continue
            o = tr[tuple(t["key"])][4]; o0 = base[tuple(t["key"])][4]
            if o == o0: continue
            truth = t["people"] or t["opus"]; src = "people" if t["people"] else "opus"
            def fmt(d): return " | ".join(d[f] for f in F4)
            ok0 = all(same(f, f4(o0)[f], truth[f]) for f in F4); ok1 = all(same(f, f4(o)[f], truth[f]) for f in F4)
            print(f"{iid} {'FIX ' if ok1 and not ok0 else 'BRK ' if ok0 and not ok1 else 'same' if ok0 == ok1 else ''} rule={t['rule']} pa={t['pa']:.2f} pb={t['pb']:.2f}\n"
                  f"   A: {fmt(t['A'])}\n   B: {fmt(t['B'])}\n   old:{fmt(f4(o0))}\n   new:{fmt(f4(o))}\n   {src}: {fmt(truth)}")
            shown += 1
            if shown >= show: break
    return res, stats


def rebuild(mode, prior, tasks, tag):
    out = {}
    for d in tasks:
        o = W / "runs" / tag / d.name
        if o.exists(): subprocess.run(["rm", "-rf", str(o)])
        o.mkdir(parents=True)
        for sub in ("raw_a", "raw_b", "crops"): (o / sub).symlink_to(d / sub)
        dmf.merge_dirs(d / "raw_a", d / "raw_b", o / "raw", mode, prior)
        ed, loc = ("1905-01" if "1905" in d.name else "1910-01"), re.match(r"D(.*)_\d{4}$", d.name).group(1)
        cmd = [PY, str(S / "dun_pipeline.py"), "--crops", str(o / "crops"), "--out", str(o), "--model", "dun", "--second-model", "dunb",
               "--edition", ed, "--loc-id", loc, "--skip-ocr", "--city-headings", str(d.parent / "city_headings.json")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        rep = (o / "check_report.txt").read_text()
        hard = int(re.search(r"HARD ERRORS \((\d+)\)", rep).group(1))
        rows = sum(1 for _ in csv.DictReader(open(o / "rows.csv")))
        out[d.name] = dict(hard=hard, rows=rows, rc=r.returncode)
        if d.name == T0197.name:
            a = subprocess.run([PY, str(S / "dun_agree.py"), REF0197, str(o / "rows.csv")], capture_output=True, text=True)
            out[d.name]["agree"] = json.loads(a.stdout.strip().splitlines()[-1])
            out[d.name]["agree_counts"] = agree_counts(REF0197, str(o / "rows.csv"))
    return out


def agree_counts(ref, cand):
    """dun_agree's numbers as counts (it prints shares)."""
    import dun_agree as da
    G, Rr = da.load(ref, None), da.load(cand, None); c = collections.Counter()
    for k in sorted(set(G) | set(Rr)):
        g, r = G.get(k, []), Rr.get(k, []); pairs = da.align(g, r)
        c["ref_rows"] += len(g); c["matched"] += len(pairs)
        for i, j in pairs:
            x, y = g[i], r[j]
            ok = dict(name=da.norm(x["firm_name"]) == da.norm(y["firm_name"]), trade=da.nt(x["line_of_trade"]) == da.nt(y["line_of_trade"]),
                      cap=x["capital_rating_code"] == y["capital_rating_code"], cred=x["credit_rating_code"] == y["credit_rating_code"],
                      symbol=x["margin_trade_symbol"] == y["margin_trade_symbol"], notes=da.nt(x["notes"]) == da.nt(y["notes"]))
            for kk, v in ok.items(): c[kk] += v
            c["all_core"] += ok["name"] and ok["cap"] and ok["cred"]
            c["all4"] += ok["name"] and ok["trade"] and ok["cap"] and ok["cred"]
    return dict(c)


def changes(mode, prior, tasks):
    _, base = trace("line", dmf.PRIOR, tasks); tr, new = trace(mode, prior, tasks)
    c = collections.Counter()
    for (task, st, ia, jb), (la, pa, lb, pb, keep) in tr.items():
        c["differing_pairs"] += 1
    _, _ = None, None
    b2, _ = trace("line", dmf.PRIOR, tasks)
    for k, (la, pa, lb, pb, keep) in tr.items():
        old = b2[k][4]
        if keep != old:
            c["changed"] += 1; c["new_combination"] += keep not in (la, lb)
            for f, i in dmf.IDX.items(): c["changed_" + f] += dmf.split7(keep)[i] != dmf.split7(old)[i]
    return dict(c)


def timing(mode, prior, tasks, reps=1):
    t0 = time.perf_counter()
    for _ in range(reps):
        for d in tasks: dmf.merge_dirs(d / "raw_a", d / "raw_b", W / "timing" / mode / d.name, mode, prior)
    return (time.perf_counter() - t0) / reps / len(tasks)


if __name__ == "__main__":
    W.mkdir(parents=True, exist_ok=True)
    cmd = sys.argv[1]
    if cmd == "map": cmd_map()
    elif cmd == "items":
        h = sys.argv[sys.argv.index("--half") + 1] if "--half" in sys.argv else "all"
        show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
        r, st = score(sys.argv[2], args_prior(), h, show); print(json.dumps(dict(st))); print(json.dumps(r, indent=0))
    elif cmd == "rebuild":
        which = sys.argv[sys.argv.index("--tasks") + 1] if "--tasks" in sys.argv else "all"
        tasks = (TASKS30 if which in ("30", "all") else []) + ([T0197] if which in ("0197", "all") else [])
        r = rebuild(sys.argv[2], args_prior(), tasks, sys.argv[2] + (Path(sys.argv[sys.argv.index("--prior") + 1]).stem if "--prior" in sys.argv else ""))
        json.dump(r, open(W / f"rebuild_{sys.argv[2]}_{which}.json", "w"), indent=0)
        print("hard errors (30 tasks):", sum(v["hard"] for k, v in r.items() if k != T0197.name), " rows:", sum(v["rows"] for k, v in r.items() if k != T0197.name))
        if T0197.name in r: print("0197:", r[T0197.name]["hard"], json.dumps(r[T0197.name]["agree"]), json.dumps(r[T0197.name]["agree_counts"]))
    elif cmd == "learn":
        # per field, on DEV no-rule lines where the readers' field differs: how often A / B / the more confident is right.
        # People's answers decide; ties go to "conf" (what the current merge does). Opus counts are printed alongside.
        T, _ = truths(); P = {}
        for f in F4:
            c = collections.Counter()
            for iid, t in T.items():
                if half(iid) != "dev" or t["rule"] or same(f, t["A"][f], t["B"][f]): continue
                for src in ("people", "opus"):
                    tr = t[src]
                    if tr is None: continue
                    a, b = same(f, t["A"][f], tr[f]), same(f, t["B"][f], tr[f]); cf = a if t["pa"] >= t["pb"] else b
                    c[src, "n"] += 1; c[src, "a"] += a; c[src, "b"] += b; c[src, "conf"] += cf
                    for k, v in (("a", a), ("b", b)): c[src, k + ">conf"] += v and not cf; c[src, "conf>" + k] += cf and not v
            # leave "conf" (the current behaviour) only if a fixed reader wins a one-sided sign test at p < 0.1 on the lines
            # where it and "conf" disagree (decided after seeing that a 2-to-1 trade count picked reader A, which is noise)
            best = "conf"
            from math import comb
            for k in ("a", "b"):
                win = c["people", k + ">conf"]; lose = c["people", "conf>" + k]; n = win + lose
                pval = sum(comb(n, i) for i in range(win, n + 1)) / 2 ** n if n else 1.0
                if win > lose and pval < 0.1: best = k
            print("  sign test:", {k: (c["people", k + ">conf"], c["people", "conf>" + k]) for k in ("a", "b")})
            P[f] = best; print(f, dict(c), "->", best)
        json.dump(P, open(W / "prior_learned.json", "w")); print(P)
    elif cmd == "changes": print(json.dumps(changes(sys.argv[2], args_prior(), TASKS30)))
