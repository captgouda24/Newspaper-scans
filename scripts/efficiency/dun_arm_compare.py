"""Compare ratings of two Dun transcription arms crop by crop, with a third reading as tie-breaker.
python3 -I dun_arm_compare.py ARM_A_DIR ARM_B_DIR[,ARM_B2_DIR] THIRD_DIR
Firm lines are aligned by firm name within each crop. For every line where A and B disagree on (capital, credit),
the third reading decides which arm is wrong (if it matches neither, the line is 'unresolved')."""
import sys, glob, os, re, difflib, collections
def F(path):
    out = []
    if not os.path.exists(path): return out
    for l in open(path, encoding='utf-8'):
        p = l.rstrip('\n').split('|')
        if p[0] == 'F' and len(p) >= 6: out.append((re.sub(r'[^a-z0-9]', '', p[2].lower()), p[4].strip(), p[5].strip(), p[2]))
    return out
def align(a, b):
    sm = difflib.SequenceMatcher(None, [x[0] for x in a], [x[0] for x in b], autojunk=False); m = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size): m[blk.a + k] = blk.b + k
    # fuzzy pass for unmatched neighbours
    for i in range(len(a)):
        if i in m: continue
        best = max(range(len(b)), key=lambda j: difflib.SequenceMatcher(None, a[i][0], b[j][0]).ratio(), default=None)
        if best is not None and best not in m.values() and difflib.SequenceMatcher(None, a[i][0], b[best][0]).ratio() > .8: m[i] = best
    return m
A, Bs, C = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
c = collections.Counter(); ex = []
for ta in sorted(glob.glob(os.path.join(A, '*_c?_s?.txt'))):
    n = os.path.basename(ta); tb = next((os.path.join(d, n) for d in Bs if os.path.exists(os.path.join(d, n))), None)
    a, b, t = F(ta), F(tb) if tb else [], F(os.path.join(C, n))
    c['lines_A'] += len(a); c['lines_B'] += len(b); c['lines_third'] += len(t)
    mab = align(a, b); mat = align(a, t); mbt = align(b, t)
    c['A_only_lines'] += len(a) - len(mab); c['B_only_lines'] += len(b) - len(mab)
    for i, j in mab.items():
        c['paired'] += 1
        ra, rb = a[i][1:3], b[j][1:3]
        if ra == rb: continue
        c['disagree'] += 1
        rt = t[mat[i]][1:3] if i in mat else None
        who = 'A wrong' if rt == rb else ('B wrong' if rt == ra else 'unresolved')
        c[who] += 1; ex.append((n, a[i][3], ra, rb, rt, who))
print(dict(c))
for e in ex: print('  ', e)
