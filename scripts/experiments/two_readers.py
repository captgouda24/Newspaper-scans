"""Two cheap readers, Opus only where they disagree (owner's question, 2026-12-09).

For every pair of Sonnet single-shot no-local-call runs (no_local_call.py; local decided by market_place_lookup.py)
on the 13 test issues, and for the pair of Opus lean readings (earlier production run + re-run):
  (a) per adjudicated-reference row (lumber list out of scope, 225 rows): both right / both agree but WRONG
      (correlated error: same reading, or both left it out) / disagree; plus extras both readers share;
  (b) reader-vs-reader disagreements, before and after a canonicaliser (digits only: spaces, punctuation, decimal
      point, range separators @/to/-, c/cts/$, case and fractions ignored; labels compared without field split,
      per-unit words and one-letter typos). Only real disagreements (a digit/fraction difference, a row one reader
      lacks, a different commodity) go to arbitration: ONE Opus single-shot call per issue with that issue's images and
      the list of disputed rows (both readings), which answers the printed price of each;
  (c) final rows = canonically agreed rows + Opus's answers, scored against the adjudicated reference.

  python3 scripts/experiments/two_readers.py run      (arbitration calls, cached in work/cost_tests/two_readers/)
  python3 scripts/experiments/two_readers.py report   -> output/cost_tests/two_readers_results.json + table
"""
import argparse, collections, concurrent.futures as cf, itertools, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import no_local_call as nlc  # noqa: E402

cm, mlt, adj = nlc.cm, nlc.mlt, nlc.adj
W = ROOT / "work" / "cost_tests" / "two_readers"
OUT = ROOT / "output" / "cost_tests" / "two_readers_results.json"
IDS = nlc.IDS
LUMBER = False          # the 225-row target (lumber list out of scope), comparable with Opus lean's 219/225


def canon_price(v):
    """digits, fractions and '?' only: 2.75 = 2 75 = 275; 30@35 = 30 to 35 = 30-35; 25c = 25cts = $25"""
    return re.sub(r"[^0-9/?]", "", v or "")


def same_row(a, b):
    return canon_price(a["val"]) == canon_price(b["val"]) and nlc.label_same(a["key"], b["key"])


# ---------------------------------------------------------------- readers' local rows
def sonnet_rows(rep):
    """issue -> local rows (lookup decides local; lumber list out of scope; invalid file -> no rows), cost"""
    rows, cost = {}, {}
    for tid in IDS:
        r = json.load(open(nlc.RUNS / f"sonnet_r{rep}" / f"{tid}.json"))
        cost[tid] = r["total_cost"]
        reps = nlc.reports_of(r["text"], tid)
        if reps is None or nlc.validate(r["text"], tid)[0]:
            rows[tid] = []
            continue
        rows[tid] = [w for w in nlc.reader_rows(reps, tid, LUMBER, "lookup") if w["bucket"] == "local"]
    return rows, cost


def opus_lean_rows(which):
    rows, cost = {}, {}
    if which == "earlier":
        res = json.load(open(cm.RESULTS_JSON))["arms"]["local/prior_opus"]["items"]
        for tid in IDS:
            rr = nlc.rows_from_diffs(tid, res[tid], LUMBER)
            rows[tid] = [dict(w, raw=w["val"], label=w["key"].replace("|", ", ").strip(", ")) for w in rr or []
                         if w["bucket"] == "local"]
            cost[tid] = float(res[tid]["cost"])
    else:
        rr = json.load(open(ROOT / "output" / "cost_tests" / "adjudication_rerun.json"))["lean:opus"]
        for tid in IDS:
            reps = nlc.reports_of(rr[tid]["text"], tid) or []
            rows[tid] = [w for w in nlc.reader_rows(reps, tid, LUMBER, "oracle") if w["bucket"] == "local"
                         and w["flag"] == "L"]
            cost[tid] = rr[tid]["cost"]
    return rows, cost


# ---------------------------------------------------------------- comparisons
def align(A, B, eq):
    """greedy pairing of A and B rows under eq; returns pairs, A leftovers, B leftovers"""
    used, pairs, la = set(), [], []
    for a in A:
        j = next((j for j, b in enumerate(B) if j not in used and eq(a, b)), None)
        if j is None:
            la.append(a)
        else:
            used.add(j); pairs.append((a, B[j]))
    return pairs, la, [b for j, b in enumerate(B) if j not in used]


def disputes(A, B):
    """raw and canonical disagreements between two readers' rows of one issue"""
    raw_eq = lambda a, b: a["key"] == b["key"] and a["val"] == b["val"]
    p0, la0, lb0 = align(A, B, raw_eq)
    p1, la1, lb1 = align(la0, lb0, same_row)          # what the canonicaliser resolves
    # what is left: same label, different digits -> one dispute with two readings; else a row only one reader has
    p2, la2, lb2 = align(la1, lb1, lambda a, b: nlc.label_same(a["key"], b["key"]))
    raw_n = len(p1) + len(p2) + len(la2) + len(lb2)      # disputes before canonicalising (pairs count once)
    D = [dict(kind="digits", a=a, b=b) for a, b in p2] + [dict(kind="only_a", a=a, b=None) for a in la2] + \
        [dict(kind="only_b", a=None, b=b) for b in lb2]
    agreed = [a for a, _ in p0] + [a for a, _ in p1]
    return dict(raw=raw_n, resolved=len(p1), remaining=D, agreed=agreed)


def per_target(T, A, B):
    """(a): each target row -> agree_right / agree_wrong / disagree; plus shared and one-sided extras"""
    def reading(rows):
        pr, la, lt = align(rows, T, lambda a, t: a["key"] == t["key"] and a["val"] == t["val"])
        p2, la, lt = align(la, lt, lambda a, t: a["val"] == t["val"] and nlc.label_same(t["key"], a["key"]))
        p3, la, lt = align(la, lt, lambda a, t: nlc.label_same(t["key"], a["key"]))
        m = {id(t): ("right", a) for a, t in pr + p2}
        m.update({id(t): ("wrong", a) for a, t in p3})
        return m, la
    ma, ea = reading(A)
    mb, eb = reading(B)
    c = collections.Counter()
    for t in T:
        sa, ra = ma.get(id(t), ("missing", None))
        sb, rb = mb.get(id(t), ("missing", None))
        if sa == sb == "right":
            c["agree_right"] += 1
        elif sa == "missing" and sb == "missing":
            c["agree_wrong_both_missing"] += 1
        elif sa == sb == "wrong" and canon_price(ra["val"]) == canon_price(rb["val"]):
            c["agree_wrong_same_reading"] += 1
        else:
            c["disagree"] += 1
            if "right" in (sa, sb):
                c["disagree_one_right"] += 1
    sh, oa, ob = align(ea, eb, same_row)
    c["extras_shared"] += len(sh)
    c["extras_one_side"] += len(oa) + len(ob)
    return c


# ---------------------------------------------------------------- arbitration
ARB = """Two readers transcribed the local market reports in the newspaper images below and disagree on the rows \
listed under DISPUTES. For each disputed row, look at the images and give the price exactly as printed for that \
commodity in that market report.
Rules: transcribe exactly what is printed; an unclear character is ?; never infer. If a reading's row is not a printed \
price row of a market report (or the item is not in the report), answer NONE. If both readings are wrong, give the \
printed price.
Reply with one line per dispute and nothing else: <id><TAB><price as printed, or NONE>

DISPUTES"""


def describe(d, i):
    a, b = d["a"], d["b"]
    lab = (a or b)["label"] or (a or b)["key"]
    mk = (a or b).get("place") or ""
    ra = a["raw"] if a else "(reader A has no such row)"
    rb = b["raw"] if b else "(reader B has no such row)"
    if a and b and a["label"] != b["label"]:
        lab = f"{a['label']} / {b['label']}"
    return f"{i}\tmarket: {mk or '(as in the report)'}\tcommodity: {lab}\treader A: {ra}\treader B: {rb}"


def arbitrate(pair, tid, D):
    """one Opus single-shot call per issue with remaining disputes; cached"""
    if not D:
        return {}, 0.0
    W.mkdir(parents=True, exist_ok=True)
    f = W / f"{pair}__{tid}.json"
    if f.exists():
        r = json.load(open(f))
    else:
        head, imgs = nlc.parts(tid)
        imgs_txt = head.split("ISSUE ", 1)[1]
        text = ARB + "\n" + "\n".join(describe(d, i) for i, d in enumerate(D, 1)) + "\n\nISSUE " + imgs_txt
        import base64
        c = [{"type": "text", "text": text}]
        for label, p in imgs:
            c += [{"type": "text", "text": label},
                  {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                               "data": base64.b64encode(open(p, "rb").read()).decode()}}]
        c.append({"type": "text", "text": "Reply with the dispute lines only."})
        cmd, cwd = cm.single_cmd("local", "opus")
        msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
        r = cm.claude(cmd, cwd, W / f"{pair}__{tid}.jsonl", stdin=msg)
        r["prompt"] = text
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
    ans = {}
    for l in (r.get("text") or "").splitlines():
        m = re.match(r"^\s*(\d+)\t\s*(.*?)\s*$", l)
        if m:
            ans[int(m.group(1))] = m.group(2)
    return ans, r.get("cost") or 0.0


def final_rows(dd, ans):
    rows = list(dd["agreed"])
    for i, d in enumerate(dd["remaining"], 1):
        v = ans.get(i)
        if v is None or v.upper().startswith("NONE"):
            continue
        base = d["a"] or d["b"]
        # the label of the reading whose digits Opus confirmed, else reader A's
        pick = d["b"] if d["b"] and canon_price(mlt.norm(v)) == canon_price(d["b"]["val"]) else base
        rows.append(dict(pick, val=mlt.norm(v)))
    return rows


def pairs():
    S = {k: sonnet_rows(k) for k in (1, 2, 3)}
    out = [(f"sonnet_r{i}+r{j}", S[i], S[j]) for i, j in itertools.combinations((1, 2, 3), 2)]
    out.append(("opus_lean_earlier+rerun", opus_lean_rows("earlier"), opus_lean_rows("rerun")))
    return out


def run(a):
    jobs = []
    for name, (A, ca), (B, cb) in pairs():
        for tid in IDS:
            dd = disputes(A[tid], B[tid])
            jobs.append((name, tid, dd["remaining"]))
    with cf.ThreadPoolExecutor(4) as ex:
        for (name, tid, D), (ans, c) in zip(jobs, ex.map(lambda j: arbitrate(*j), jobs)):
            if D:
                print(name, tid, len(D), f"${c:.4f}", len(ans), flush=True)


def uncached_cost():
    """arbitration $ per issue without the prompt cache the test got across pairs (same images): the dearest call
    of that issue (a production arbitration call would not find Opus's cache warm)"""
    c = collections.defaultdict(float)
    for f in W.glob("*__*.json"):
        tid = f.stem.split("__")[1]
        c[tid] = max(c[tid], json.load(open(f)).get("cost") or 0)
    return c


def report(a):
    nlc.ADJ, _ = nlc.adjudicated()
    R = {}
    UC = uncached_cost()
    for name, (A, ca), (B, cb) in pairs():
        tot = collections.Counter()
        cost_arb, n_arb_calls = 0.0, 0
        per = {}
        for tid in IDS:
            T = nlc.target_of(tid, LUMBER)
            c = per_target(T, A[tid], B[tid])
            dd = disputes(A[tid], B[tid])
            ans, cst = arbitrate(name, tid, dd["remaining"]) if dd["remaining"] and \
                (W / f"{name}__{tid}.json").exists() else ({}, 0.0)
            cost_arb += UC[tid] if dd["remaining"] else 0.0
            n_arb_calls += bool(dd["remaining"])
            F = final_rows(dd, ans)
            s = nlc.score_rows(T, F)
            sA = nlc.score_rows(T, A[tid]); sB = nlc.score_rows(T, B[tid])
            kinds = collections.Counter(d["kind"] for d in dd["remaining"])
            per[tid] = dict(target=len(T), **c, raw_disputes=dd["raw"], canon_resolved=dd["resolved"],
                            remaining=len(dd["remaining"]), remaining_kinds=dict(kinds), final=s["matched"],
                            final_extra=s["extra"], final_differ=s["differ"], a=sA["matched"], b=sB["matched"],
                            arb_cost=cst, opus_answers=ans,
                            disputes=[describe(d, i) for i, d in enumerate(dd["remaining"], 1)])
            for k, v in per[tid].items():
                if isinstance(v, (int, float)):
                    tot[k] += v
        n = len(IDS)
        R[name] = dict(totals=dict(tot), per_issue=per, reader_cost_per_issue=(sum(ca.values()) + sum(cb.values())) / n,
                       arb_cost_per_issue=cost_arb / n, arb_calls=n_arb_calls,
                       total_cost_per_issue=(sum(ca.values()) + sum(cb.values()) + cost_arb) / n)
        t = tot
        print(f"{name:26} target {t['target']} | A {t['a']} B {t['b']} | agree right {t['agree_right']} agree WRONG "
              f"{t['agree_wrong_same_reading']}+{t['agree_wrong_both_missing']} (same reading + both missed) disagree "
              f"{t['disagree']} (one right {t['disagree_one_right']}) | extras shared {t['extras_shared']} one-side "
              f"{t['extras_one_side']} | disputes raw {t['raw_disputes']} canon-resolved {t['canon_resolved']} remain "
              f"{t['remaining']} | FINAL {t['final']} (+{t['final_extra']} extra, {t['final_differ']} differ) | "
              f"${R[name]['reader_cost_per_issue']:.4f} + arb ${R[name]['arb_cost_per_issue']:.4f} "
              f"({n_arb_calls} calls)")
    json.dump(R, open(OUT, "w"), indent=1, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report"])
    a = ap.parse_args()
    nlc.ADJ, _ = nlc.adjudicated()
    {"run": run, "report": report}[a.cmd](a)


if __name__ == "__main__":
    main()
