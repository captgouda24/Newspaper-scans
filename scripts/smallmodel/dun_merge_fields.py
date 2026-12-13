#!/usr/bin/env python3
"""Research variant of dun_merge.py that may merge two readings of a firm line FIELD BY FIELD (offline experiment; the
pipeline does not call it). Same interface as dun_merge.py:
  dun_merge_fields.py <reader A raw dir> <reader B raw dir> <out raw dir> [--mode MODE] [--prior FILE.json]
Everything except the choice made for a paired firm line on which the readers differ is dun_merge.py's (it is imported):
pairing on firm names, headings and one-reader lines, loop handling, X| notes.
Modes:
  line      dun_merge.py exactly: one whole line, by rule, else the more confident reader.
  valid     where a rule decides, the winner supplies symbol, trade, capital, credit and notes; the firm name comes from
            reader A (the rules are about where the rating sits, not about the name).
  prior     where no rule decides, each of name / trade / capital / credit comes from the source the prior names for it:
            "a", "b" or "conf" (the more confident reader, as now). Trade, capital and credit move as one block when the
            two readings hold the same text cut into fields differently, and fall back to one reader's block if the mix is
            not a valid rating. Rule lines as in line mode.
  valid+prior  both.
  validconf as valid, but the name on rule lines from the more confident reader.
  alpha     where the two names differ, a name whose first word is out of alphabetical order with its neighbours' in the
            strip (same town) loses to one that is in order.
  overlap   a line read in two adjacent strips (up to four readings) takes each field by strict majority.
Flags combine with "+", e.g. prior+overlap, prior+alpha+overlap; "line" alone is the current merge.
--prior FILE.json: {"name": "conf", "trade": "a", "cap": "b", "cred": "b"} (default below: name a, trade a, ratings b,
the brief's starting guess; the development half decides the learned one)."""
import collections, difflib, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dun_merge as dm  # noqa: E402

RULES = "fields-1"
FIELDS = ("sym", "name", "trade", "cap", "cred", "notes")
IDX = dict(sym=1, name=2, trade=3, cap=4, cred=5, notes=6)
PRIOR = dict(name="a", trade="a", cap="b", cred="b")
TRACE = None                 # a list to collect (strip, ia, jb, la, pa, lb, pb, out) for evaluation, or None
STRIP = [""]                 # name of the strip being merged (for TRACE)


def split7(l):
    p = l.split("|") + [""] * 7
    return [x.strip() for x in p[:7]]


def join7(p):
    return "|".join(p)


def nletters(s): return re.sub(r"[^a-z]", "", (s or "").lower())


def surname(s):
    w = (s or "").split()
    return nletters(w[0]) if w else ""


def order_ok(prev, cand, nxt):
    """Does cand's first word (the surname or first word of a firm, by which the book sorts) sit in alphabetical order
    between its neighbours' first words? None when there is nothing to compare."""
    c = surname(cand)
    if not c: return None
    ok = True; seen = False
    if surname(prev): seen = True; ok &= surname(prev) <= c
    if surname(nxt): seen = True; ok &= c <= surname(nxt)
    return ok if seen else None


def pick(la, pa, lb, pb, mode, prior, ctx):
    """The line to keep for a paired firm line on which the readers differ (dun_merge.key differs)."""
    rule = dm.by_rule(la, lb)
    whole = la if rule == "a" or (rule is None and pa >= pb) else lb        # what dun_merge.py keeps
    flags = set(mode.split("+")) - {"line"}
    if not flags: return whole
    A, B = split7(la), split7(lb); W = split7(whole); out = W[:]
    if rule is not None:
        if "valid" in flags: out[2] = A[2]
        elif "validconf" in flags: out[2] = (A if pa >= pb else B)[2]
    elif "prior" in flags:
        def src(f):
            r = prior.get(f, "conf")
            if r == "conf": r = "a" if pa >= pb else "b"
            return A if r == "a" else B
        out[2] = src("name")[2]
        st, sc, sd = src("trade"), src("cap"), src("cred")
        if dm.norm("".join(A[3:6])) == dm.norm("".join(B[3:6])): st = sd = sc   # same text, cut differently: one block
        out[3], out[4], out[5] = st[3], sc[4], sd[5]
        if not dm.valid(join7(out)): out[3], out[4], out[5] = sc[3], sc[4], sc[5]
        if not dm.valid(join7(out)): out[3], out[4], out[5] = W[3], W[4], W[5]
    if "alpha" in flags and dm.norm(A[2]) != dm.norm(B[2]) and ctx:
        prev, nxt = ctx.get("prev"), ctx.get("next")
        oa, ob = order_ok(prev, A[2], nxt), order_ok(prev, B[2], nxt)
        if oa is True and ob is False: out[2] = A[2]
        elif ob is True and oa is False: out[2] = B[2]
    if "overlap" in flags and ctx and ctx.get("extra"):
        reads = [A, B] + [split7(x) for x in ctx["extra"]]
        before = out[:]
        for f in ("name", "trade", "cap", "cred", "sym", "notes"):
            i = IDX[f]
            kf = dm.norm if f in ("name", "trade", "notes") else (lambda s: s)
            (v1, n1), *_ = collections.Counter(kf(r[i]) for r in reads).most_common()
            if n1 * 2 > len(reads) and kf(out[i]) != v1:
                out[i] = next(r[i] for r in reads if kf(r[i]) == v1)
        # a name and trade that no reading wrote together (text moved between the two fields) is not trusted
        if dm.norm(out[2] + out[3]) not in {dm.norm(r[2] + r[3]) for r in reads}: out[2], out[3] = before[2], before[3]
        if not dm.valid(join7(out)): out = before
    if out == A: return la                                                   # keep the reader's own text where it is one
    if out == B: return lb
    return join7(out)


def merge(A, B, T, mode="line", prior=PRIOR, extra=None):
    """dun_merge.merge with the choice for differing pairs made by pick(). extra: {A index: [lines from the overlapping
    strip that are the same printed line]} for mode overlap."""
    fa = [i for i, (l, _) in enumerate(A) if l.startswith("F|")]; fb = [i for i, (l, _) in enumerate(B) if l.startswith("F|")]
    na = [dm.key(A[i][0])[0] for i in fa]; nb = [dm.key(B[i][0])[0] for i in fb]
    pairs = {}
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1): pairs[fa[i1 + k]] = fb[j1 + k]
        elif tag == "replace":
            j = j1
            for i in range(i1, i2):
                best, bj = 0.0, None
                for jj in range(j, min(j2, j + 4)):
                    r = difflib.SequenceMatcher(None, na[i], nb[jj]).ratio()
                    if r > best: best, bj = r, jj
                if bj is not None and best >= 0.75: pairs[fa[i]] = fb[bj]; j = bj + 1
    used_b = set(pairs.values()); out = []
    after = {}
    inv = {v: k for k, v in pairs.items()}; last_a = -1
    a_heads = {dm.norm(dm.real_heading(l) or "") for l, _ in A}
    for j, (l, p) in enumerate(B):
        if j in inv: last_a = inv[j]; continue
        h = dm.real_heading(l)
        if h and dm.norm(h) not in a_heads:
            after.setdefault(last_a, []).append((l, p)); T["headings_from_B"] += 1
        elif l.startswith("F|") and j not in used_b and p >= 0.5 and dm.key(l)[0]:
            after.setdefault(last_a, []).append((l, p)); after[last_a].append((f"X|line read only by the second reader: {dm.key(l)[0]}", 1.0)); T["F_only_B"] += 1
    def flush(idx):
        adds = after.get(idx, [])
        if adds: out.extend(adds)
    lead = 0 if (A and A[0][0].startswith("T|")) else -1
    if lead == 0 and -1 in after: after.setdefault(0, []); after[0] = after.pop(-1) + after[0]
    flush(-1)
    # neighbours for the alphabetical check: the firm names before and after in A, within one town
    def neighbour(i, step):
        k = i + step
        while 0 <= k < len(A):
            l = A[k][0]
            if l.startswith("T|"): return None
            if l.startswith("F|"): return split7(l)[2]
            k += step
        return None
    for i, (l, p) in enumerate(A):
        if l.startswith("F|"):
            T["F"] += 1
            if i in pairs:
                lb, pb = B[pairs[i]]
                if dm.key(l) == dm.key(lb): T["agree"] += 1; out.append((l, max(p, pb)))
                else:
                    T["differ"] += 1
                    rule = dm.by_rule(l, lb); T["differ_by_rule"] += rule is not None
                    ctx = dict(prev=neighbour(i, -1), next=neighbour(i, 1), extra=(extra or {}).get(i))
                    keep = pick(l, p, lb, pb, mode, prior, ctx)
                    if keep == l: other = lb
                    elif keep == lb: other = l; T["differ_took_B"] += 1
                    else: other = None; T["differ_combined"] += 1
                    if TRACE is not None: TRACE.append((STRIP[0], i, pairs[i], l, p, lb, pb, keep))
                    out.append((keep, min(p, pb)))
                    if other is not None: out.append(("X|the two readers differ; other reading: " + other.replace("|", "/"), 1.0))
                    else: out.append(("X|the two readers differ; fields combined; first reader: " + l.replace("|", "/") + " ; second reader: " + lb.replace("|", "/"), 1.0))
            else:
                T["F_only_A"] += 1
                if p >= 0.5 or not B: out.append((l, p)); out.append(("X|line read only by the first reader", 1.0))
                else: T["F_only_A_dropped"] += 1
        else:
            out.append((l, p))
        if i in after: flush(i)
    return out


_PAT = re.compile(r"^(.*)_c(\d)_s(\d)$")


def prepare(a, b, T):
    """dun_merge.main's handling of looping and "no listings" readings. Returns (a, b)."""
    la, lb = dm.looping(a), dm.looping(b)
    if la and b and not lb:
        a, b = b + [("X|the first reader looped on this crop; second reader's text used alone", 1.0)], []; T["A_looped_used_B"] += 1
    elif lb and not la: b = []; T["B_looped_used_A"] += 1
    elif la and (lb or not b):
        a, b = [("T|(no listings)|||||cont", 1.0), ("X|both readers looped on this crop; nothing kept", 1.0)], []; T["both_looped"] += 1
    elif b and not any(l.startswith("F|") for l, _ in b) and any("no listing" in l.lower() for l, _ in b) and not any(l.startswith("F|") for l, _ in a):
        a, b = b, []; T["no_listings_from_B"] += 1
    return a, b


def overlap_extra(S):
    """S: {strip stem: (a, b)} after prepare(). For adjacent strips of one column, find the firm lines of the lower strip's
    start that repeat the upper strip's end (A's names, as build_rows.py joins overlap rows) and return
    {stem: {A index: [the other strip's A and B readings of that line]}}."""
    ex = collections.defaultdict(dict)
    def kn(l): return split7(l)[2].lower().replace(" ", "").replace(".", "")
    def flines(r): return [(i, l) for i, (l, _) in enumerate(r) if l.startswith("F|")]
    def bmatch(b, la):
        n = dm.key(la)[0]; best, bl = 0.0, None
        for l, _ in b:
            if l.startswith("F|"):
                q = difflib.SequenceMatcher(None, n, dm.key(l)[0]).ratio()
                if q > best: best, bl = q, l
        return bl if best >= 0.75 else None
    stems = sorted(S)
    for s in stems:
        m = _PAT.match(s)
        if not m: continue
        nxt = f"{m.group(1)}_c{m.group(2)}_s{int(m.group(3)) + 1}"
        if nxt not in S: continue
        (ua, ub), (da, db) = S[s], S[nxt]
        U, D = flines(ua), flines(da)
        best = 0
        for k in range(1, min(len(U), len(D), 15) + 1):
            if all(difflib.SequenceMatcher(None, kn(x), kn(y)).ratio() >= 0.85 for (_, x), (_, y) in zip(U[-k:], D[:k])): best = k
        for (iu, xu), (idn, xd) in zip(U[len(U) - best:], D[:best]):
            ex[s][iu] = [xd] + ([bmatch(db, xd)] if bmatch(db, xd) else [])
            ex[nxt][idn] = [xu] + ([bmatch(ub, xu)] if bmatch(ub, xu) else [])
    return ex


def merge_dirs(Adir, Bdir, Odir, mode="line", prior=PRIOR, write=True):
    Adir, Bdir, Odir = Path(Adir), Path(Bdir), Path(Odir or ".")
    if write: Odir.mkdir(parents=True, exist_ok=True)
    T = collections.Counter(); fb = {f.name: f for f in Bdir.rglob("*_c?_s?.txt")}
    S = {}
    for f in sorted(Adir.rglob("*_c?_s?.txt")):
        a = dm.load(f); b = dm.load(fb[f.name]) if f.name in fb else []
        if not b: T["crops_without_B"] += 1
        S[f.stem] = prepare(a, b, T)
    ex = overlap_extra(S) if "overlap" in mode.split("+") else {}
    res = {}
    for stem, (a, b) in S.items():
        STRIP[0] = stem
        m = merge(a, b, T, mode, prior, ex.get(stem)) if b else a
        def unnamed(x): return x.startswith("T|?|") and x.endswith("|cont")
        cl = []
        for l, p in m:
            if dm.real_heading(l) and cl and unnamed(cl[-1][0]): cl.pop()
            if unnamed(l) and cl and dm.real_heading(cl[-1][0]): continue
            cl.append((l, p))
        res[stem] = cl
        if write:
            (Odir / f"{stem}.txt").write_text("\n".join(l for l, _ in cl) + "\n", encoding="utf-8")
            (Odir / f"{stem}.conf.json").write_text(json.dumps([dict(min_p=round(p, 4)) for _, p in cl]))
        T["crops"] += 1
    return T, res


def main():
    args = [x for x in sys.argv[1:]]
    mode = "line"; prior = PRIOR
    if "--mode" in args: i = args.index("--mode"); mode = args[i + 1]; del args[i:i + 2]
    if "--prior" in args: i = args.index("--prior"); prior = json.load(open(args[i + 1])); del args[i:i + 2]
    T, _ = merge_dirs(args[0], args[1], args[2], mode, prior)
    print(json.dumps(dict(T)))


if __name__ == "__main__":
    main()
