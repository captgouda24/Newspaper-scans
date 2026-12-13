"""Rule-based town assignment for the GPU-pipeline Dun release (HF captgouda24/r-g-dun), using the book's order.

The Reference Book lists towns alphabetically within a state and firms alphabetically within a town. So, in reading
order, a new town begins where the firm-name sequence resets (Z... -> A...), and a heading that breaks the alphabetical
sequence of towns is not a town (a slice of a full-width city heading, an invented heading, a firm line read as a
heading). This script re-assigns every firm row to a town under those two rules and writes the result next to the
pipeline's own town, so the two can be compared.

Steps (per edition; see notes/dun_town_align.md):
 1. Reading order. Rows are sorted by volume, image, side, column, line. Headings, including those with no firms, come
    from towns.parquet and are placed before the row they head. Page sides whose state is isolated (differs from the
    three sides before and after, a misread running head) take the neighbours' state when those agree.
 2. Bands. On city pages the city is printed in a band across all five columns, above or below the small towns, so
    column order interleaves two alphabetical streams. For each page side the script tries one or two horizontal split
    heights (snapped per column to a heading or a firm-name reset within a few lines) and reads the bands in turn
    (all column tops, then all column bottoms) when that removes enough firm-name resets that have no heading.
 3. Alignment. Per state, a weighted longest non-decreasing subsequence over the headings (alphabetical key: letters
    only, ST.->SAINT, MT.->MOUNT, FT.->FORT, compared on the first PREFIX letters) chooses the accepted towns. A heading's
    weight is its prior of being a real heading plus the log-likelihood ratio of a town boundary given the firm-name
    step at its position (big reset, small reset or none), with penalties for lower-case "headings", a population copied
    from another heading of the same page side, and no county. Each heading may also take the spelling of a town of the
    other edition or of another heading in the state (fuzzy match, penalised), which fixes misspellings and lets slices
    such as ROANOK continue ROANOKE. Rejected headings become band marks.
 4. Resets without a heading (a firm-name reset where no accepted heading is) start an unnamed segment, which takes the
    name of the next accepted heading when that heading sits at no reset (the heading was a slice printed after the
    city's first firms), else the pipeline's town if that fits the order, else the previous town (flagged).

Usage: nice -n 19 python3 scripts/dun_qa/town_align.py <dir with dun_1913.parquet, dun_1920.parquet, towns.parquet> <out dir>
Writes <out>/town_align_{1913,1920}.parquet (row keys, pipeline town, new town, rule, flags) and prints a summary.
Evaluation: scripts/dun_qa/town_align_eval.py. Needs pandas, pyarrow; rapidfuzz if present (difflib otherwise).
"""
import sys, re, math, bisect
from collections import defaultdict
from pathlib import Path
import os
import numpy as np, pandas as pd
DEBUG = os.environ.get('TA_DEBUG')

try:
    from rapidfuzz.fuzz import ratio as _ratio
    def ratio(a, b): return _ratio(a, b) / 100.0
except ImportError:
    import difflib
    def ratio(a, b): return difflib.SequenceMatcher(None, a, b).ratio()

# ---- model parameters (log-likelihood ratios; calibrated on the 1913/1920 rows, see the note) ----
PREFIX = 5             # town order is checked on the first PREFIX letters of the key (ties allowed)
LLR = {'big': 6.0, 'small': 2.0, 'asc': -1.9, None: 0.0}   # boundary vs no boundary, by firm-name step
H_BASE = 4.0           # prior log-odds that a read heading is a real town heading
U_PEN = 3.5            # log-odds against a town boundary with no heading read
PEN_LOWER, PEN_POPDUP, PEN_NOCOUNTY, PEN_SHORT = 6.0, 3.0, 1.0, 1.0
SAME_W = 0.5           # weight of a heading that repeats (continues) the current town
ALT_MIN = 0.80         # fuzzy threshold for alternative spellings
LAB_INV = 3.0         # band cost of the pipeline's town labels going backwards
BAND_W, BAND_PEN = 10, 8.0   # band split window (lines) and the cost a band reorder must save (per extra band)


def fkey(s):
    """Sort key of a firm name: letters only, THE dropped, Mc/M' -> MAC, St. -> SAINT."""
    s = s.upper().strip() if isinstance(s, str) else ''
    s = re.sub(r'^THE\s+', '', s); s = re.sub(r',?\s*THE\.?$', '', s)
    s = re.sub(r"^(MC|M')", 'MAC', s); s = re.sub(r'^ST\.?\s+', 'SAINT', s)
    return re.sub(r'[^A-Z]', '', s)


def tkey(s):
    """Alphabetical key of a town heading."""
    s = s.upper() if isinstance(s, str) else ''
    s = re.sub(r'\bST\.?\s', 'SAINT ', s); s = re.sub(r'\bSTE\.?\s', 'SAINTE ', s)
    s = re.sub(r'\bMT\.?\s', 'MOUNT ', s); s = re.sub(r'\bFT\.?\s', 'FORT ', s); s = re.sub(r'^PT\.?\s', 'POINT ', s)
    return re.sub(r'[^A-Z]', '', s)


def step(a, b):
    """Firm-name step from key a to key b: 'big' reset (first letter down by 3+), 'small' reset, or 'asc'."""
    if not a or not b: return 'asc'
    if b[:3] >= a[:3]: return 'asc'
    return 'big' if ord(a[0]) - ord(b[0]) >= 3 else 'small'


def head_city(rh):
    """City named by a running head ('SYRACUSE. N. Y.—Kau', 'Kos—AKRON, OHIO'), as a town key; None for state heads."""
    if not isinstance(rh, str): return None
    for x in re.split(r'\s*[—–]+\s*|\s+--?\s*', rh):
        x = x.strip()
        if x.startswith('NEW YORK CITY'): return 'NEWYORKCITY'
        if ',' in x: return tkey(x.split(',')[0]) or None
        m = re.match(r"^(.*?)\.?\s+((?:[A-Z][a-z]{0,4}\.\s*){1,2})$", x)
        if m and len(m.group(1)) > 2: return tkey(m.group(1))
    return None


def load(src, y):
    d = pd.read_parquet(src / f'dun_{y}.parquet')
    for c in d.columns:
        if 'str' in str(d[c].dtype): d[c] = d[c].astype(object).where(d[c].notna(), None)
    for c in ['image', 'column', 'segment', 'line']: d[c] = d[c].astype(int)
    d['rowid'] = np.arange(len(d))        # position in the released parquet
    d = d.sort_values(['loc_id', 'image', 'side', 'column', 'line'], kind='stable').reset_index(drop=True)
    return d


def heading_events(d, T):
    """Headings (incl. zero-firm ones) placed before a row: list per row index of (name, county, pop, line, col, ps)."""
    ev = defaultdict(list)
    gi = d.groupby('task_id', sort=False).indices
    for tid, g in T.groupby('task_id', sort=False):
        idx = np.sort(gi.get(tid, np.array([], int))); n = len(idx)
        ok = g.firms.sum() == n
        if ok:
            pos = 0
            for r in g.itertuples():
                if not str(r.town).startswith('(') and r.town != '?':
                    at = idx[pos] if pos < n else (idx[-1] + 1 if n else None)
                    if at is not None:
                        ev[at].append((r.town, r.county, r.population, int(r.column), int(r.segment)))
                pos += int(r.firms)
        else:   # fall back to the rows' own town changes
            prev = None
            for i in idx:
                t = d.town.iat[i]
                if t != prev and t and not t.startswith('(') and t != '?':
                    ev[i].append((t, d.county.iat[i], d.town_population_if_given.iat[i], int(d.column.iat[i]), int(d.segment.iat[i])))
                prev = t
    return ev


def smooth_states(d, ev):
    """Isolated page-side states (misread running heads): a side whose state differs from the three sides before and
    after, which agree with each other, takes the neighbours' state."""
    d['ps'] = (d.loc_id + '|' + d.image.astype(str).str.zfill(4) + d.side)
    ps = d.groupby('ps', sort=False).agg(st=('state', lambda s: s.mode()[0]), lo=('rowid', 'size')).reset_index()
    st = ps.st.tolist(); fixes = {}
    for i in range(len(ps)):
        p, q = st[max(0, i - 3):i], st[i + 1:i + 4]
        if p and q and st[i] not in p and st[i] not in q and p[-1] == q[0]:
            fixes[ps.ps[i]] = p[-1]
    if fixes:
        m = d.ps.isin(list(fixes))
        d.loc[m, 'state'] = d.loc[m, 'ps'].map(fixes)
    return fixes


def band_order(rows_by_col, ev_at, keys, ctx_prev, ctx_next, lab=None):
    """Choose the reading order of one page side: plain column order, two bands (all column tops, then all column
    bottoms) or three bands. A band split is a height h (in firm lines); in each column it snaps to the best break (a
    heading or a firm-name reset) within BAND_W lines of h. At least three columns must break there. The order with the
    fewest firm-name resets that have no heading wins, if it saves BAND_PEN per extra band.
    Returns (order, n_bands, split heights, rows that start a band part)."""
    cols = [c for c in rows_by_col if len(c)]
    plain = [i for c in cols for i in c]
    if len(cols) < 3: return plain, 1, (), set()
    def pc(a, b):                # cost of firm b following firm a with no heading between
        if a is None or b is None or b in ev_at: return 0.0
        s = step(keys[a], keys[b]); return 6.0 if s == 'big' else (2.0 if s == 'small' else 0.0)
    def li(a, b):                # the pipeline's town labels going backwards in the alphabet (rows a -> b)
        if lab is None or a is None or b is None: return 0.0
        x, y = lab[a], lab[b]
        return LAB_INV if x and y and x[:4] > y[:4] else 0.0
    inner = [[0.0] + [pc(c[k - 1], c[k]) + li(c[k - 1], c[k]) for k in range(1, len(c))] for c in cols]
    base_int = sum(map(sum, inner))
    C = len(cols)
    def cost(parts, nsplit_gain):
        tot, last = base_int - nsplit_gain, ctx_prev
        for c, a, b in parts:
            if a >= b: continue
            tot += pc(last, cols[c][a]) + li(last, cols[c][a]); last = cols[c][b - 1]
        return tot + (pc(last, ctx_next) + li(last, ctx_next) if ctx_next is not None else 0.0)
    c_plain = cost([(c, 0, len(cols[c])) for c in range(C)], 0.0)
    if c_plain < BAND_PEN: return plain, 1, (), set()
    L = [np.array([LINE[i] for i in c]) for c in cols]
    brk = [[k for k in range(1, len(c)) if c[k] in ev_at or inner[ci][k] > 0] for ci, c in enumerate(cols)]
    def opts(ci, h):
        """possible split indices in column ci for height h: breaks within BAND_W lines, or a column end past h."""
        lo, hi = bisect.bisect_left(L[ci], h - BAND_W), bisect.bisect_right(L[ci], h + BAND_W)
        o = [k for k in range(max(lo, 1), min(hi, len(cols[ci])))]
        if h <= L[ci][0] + BAND_W: o.append(0)
        if h >= L[ci][-1] - BAND_W: o.append(len(cols[ci]))
        return o
    def lk(ci0, a0, b0, ci1, a1, b1):
        if a0 >= b0 or a1 >= b1: return 0.0
        x, y = cols[ci0][b0 - 1], cols[ci1][a1]
        return pc(x, y) + li(x, y)
    brs = [set(b) for b in brk]
    def nb(ci, k):               # splitting a column where there is no break costs a little
        return 0.0 if (k in brs[ci] or k == 0 or k == len(cols[ci])) else 1.0
    hs = sorted({int(L[ci][k]) for ci in range(C) for k in brk[ci]})
    splits = {}
    for h in hs:
        O = [opts(ci, h) for ci in range(C)]
        if any(not o for o in O): continue
        if sum(1 for ci in range(C) if any(k in brs[ci] for k in O[ci])) < 3: continue
        dp = [{k: (-inner[0][k] + nb(0, k) if 0 < k < len(cols[0]) else 0.0, None) for k in O[0]}]
        for ci in range(1, C):
            n0, n1 = len(cols[ci - 1]), len(cols[ci])
            dp.append({k: min((v + lk(ci - 1, 0, k0, ci, 0, k) + lk(ci - 1, k0, n0, ci, k, n1)
                               - (inner[ci][k] if 0 < k < n1 else 0.0) + nb(ci, k), k0) for k0, (v, _) in dp[-1].items()) for k in O[ci]})
        k = min(dp[-1], key=lambda x: dp[-1][x][0]); S = [k]
        for ci in range(C - 1, 0, -1): k = dp[ci][k][1]; S.append(k)
        S = S[::-1]
        if sum(1 for ci in range(C) if S[ci] in brs[ci]) >= 3: splits[h] = S
    best = (c_plain, plain, 1, (), [])
    def gain(S): return sum(inner[ci][k] for ci, k in enumerate(S) if 0 < k < len(cols[ci]))
    for h, S in splits.items():
        parts = [(ci, 0, S[ci]) for ci in range(C)] + [(ci, S[ci], len(cols[ci])) for ci in range(C)]
        c = cost(parts, gain(S)) + BAND_PEN
        if DEBUG == 'band': print('  split', h, S, 'cost', c, 'gain', gain(S))
        if c < best[0]: best = (c, None, 2, (h,), parts)
    top = sorted(splits, key=lambda h: cost([(ci, 0, splits[h][ci]) for ci in range(C)] +
                                            [(ci, splits[h][ci], len(cols[ci])) for ci in range(C)], gain(splits[h])))[:10]
    for h1 in top:
        for h2 in top:
            if h2 <= h1 + BAND_W: continue
            S1, S2 = splits[h1], splits[h2]
            if any(b < a for a, b in zip(S1, S2)): continue
            parts = ([(ci, 0, S1[ci]) for ci in range(C)] + [(ci, S1[ci], S2[ci]) for ci in range(C)]
                     + [(ci, S2[ci], len(cols[ci])) for ci in range(C)])
            c = cost(parts, gain(S1) + gain(S2)) + 2 * BAND_PEN
            if c < best[0]: best = (c, None, 3, (h1, h2), parts)
    if DEBUG == 'band':
        print('BAND c_plain', c_plain, 'best', best[0], best[2], best[3], 'nsplits', len(splits))
        for h in sorted(splits)[:80]: print('  h', h, splits[h])
        print('  brk', [[(int(L[ci][k]), inner[ci][k], cols[ci][k] in ev_at) for k in brk[ci]] for ci in range(C)])
    if best[2] == 1: return plain, 1, (), set()
    order = [cols[c][k] for c, a, b in best[4] for k in range(a, b)]
    starts = set()
    for c, a, b in best[4]:     # first rows of each band part (where a sliced city heading would sit)
        starts.update(cols[c][k] for k in range(a, min(a + 3, b)))
    return order, best[2], best[3], starts


class Fenwick:
    def __init__(s, n): s.n = n; s.t = [(-1e18, -1)] * (n + 1)
    def upd(s, i, v):
        i += 1
        while i <= s.n:
            if v[0] > s.t[i][0]: s.t[i] = v
            i += i & -i
    def qry(s, i):            # max over ranks <= i
        i += 1; r = (-1e18, -1)
        while i > 0:
            if s.t[i][0] > r[0]: r = s.t[i]
            i -= i & -i
        return r


def align_state(order, keys, pipe_town, ev_at, vocab_other, vocab_state, pos_ps, band_starts):
    """order: row indices in reading order for one state. Returns (dict row -> (town, rule), rejected headings, n)."""
    N = len(order)
    stp = [None] + [step(keys[order[i - 1]], keys[order[i]]) for i in range(1, N)]
    llr = [LLR[s] for s in stp]
    # a heading's reset may sit a row or two late (a stray line under the heading)
    le = [max([llr[p] if p < N else 0.0] + [llr[q] - 0.5 * (q - p) for q in (p + 1, p + 2) if q < N]) for p in range(N + 1)]
    H = []
    page_pops = defaultdict(lambda: defaultdict(set))
    for p, r in enumerate(order):
        for (name, county, pop, col, seg) in ev_at.get(r, ()):
            if pop is not None and not pd.isna(pop): page_pops[pos_ps[r]][int(pop)].add(tkey(name))
    for p, r in enumerate(order):
        for (name, county, pop, col, seg) in ev_at.get(r, ()):
            k = tkey(name)
            if not k: continue
            w = H_BASE
            lower = re.search(r'[a-z]', name) and sum(ch.islower() for ch in name) > 2
            if lower: w -= PEN_LOWER
            if pop is not None and not pd.isna(pop) and int(pop) >= 2500 and len(page_pops[pos_ps[r]][int(pop)]) > 1: w -= PEN_POPDUP
            if not county: w -= PEN_NOCOUNTY
            if len(k) <= 4: w -= PEN_SHORT
            cands = [(k, name, 0.0 if k in vocab_other else 0.5)]
            for vk, vname in vocab_state.get(k[:1], ()):
                if vk == k or abs(len(vk) - len(k)) > 3 or vk not in vocab_other or k in vocab_other: continue
                rr = ratio(vk, k)
                if rr >= ALT_MIN: cands.append((vk, vname, 1.0 + 6 * (1 - rr) + (0.0 if vk in vocab_other else 0.5)))
            H.append(dict(p=p, row=r, name=name, w=w, cands=cands, lower=bool(lower), band=r in band_starts))
    # weighted longest non-decreasing chain of heading keys; an equal key continues the current town
    allk = sorted({c[0] for h in H for c in h['cands']})
    rank = {k: i for i, k in enumerate(allk)}
    fw = Fenwick(len(allk)); exact = {}
    node = []      # (score, prev node, h index, cand index, kind)
    for hi, h in enumerate(H):
        p = h['p']; l = le[p]
        u = max(0.0, l - U_PEN)          # the boundary would exist anyway (reset) if the heading were rejected
        upd = []
        for ci, (k, nm, pen) in enumerate(h['cands']):
            rk = rank[k]
            q = fw.qry(rk - 1); base = max(q[0], 0.0); prv = q[1] if q[0] > 0 else -1
            opts = [(base + h['w'] - pen + l - u, prv, 'new')]
            if k in exact:
                e = exact[k]; opts.append((e[0] + SAME_W - pen, e[1], 'same'))
            sc, pv, kind = max(opts)
            node.append((sc, pv, hi, ci, kind)); upd.append((k, (sc, len(node) - 1)))
            if DEBUG and DEBUG in str(pos_ps[h['row']]):
                print('DBG', pos_ps[h['row']], h['name'], 'cand', nm, 'w', round(h['w'], 1), 'pen', round(pen, 1), 'l', l, 'sc', round(sc, 1), kind,
                      'prev', H[node[pv][2]]['name'] if pv >= 0 else None)
        for k, v in upd:
            fw.upd(rank[k], v)
            if k not in exact or v[0] > exact[k][0]: exact[k] = v
    acc = {}       # h index -> (cand index, kind)
    if node:
        j = max(range(len(node)), key=lambda i: node[i][0])
        while j >= 0:
            sc, pv, hi, ci, kind = node[j]; acc[hi] = (ci, kind); j = pv
    # boundaries
    bnd = {}       # position -> dict(name, rule, own)
    for hi, h in enumerate(H):
        p = h['p']
        if hi in acc:
            ci, kind = acc[hi]
            if kind == 'new':
                k, nm, pen = h['cands'][ci]
                bnd[p] = dict(name=nm, rule='heading' if ci == 0 else 'heading_respelt', own=None)
        elif le[p] - U_PEN > 0 and not h['lower'] and p not in bnd:
            bnd[p] = dict(name=None, rule='reset', own=h)     # rejected heading at a reset: boundary, name decided below
    for p in range(1, N):
        if llr[p] - U_PEN > 0 and not any(q in bnd for q in (p, p - 1, p - 2)):
            bnd[p] = dict(name=None, rule='reset', own=None)
    if 0 not in bnd: bnd[0] = dict(name=None, rule='start', own=None)
    P = sorted(bnd); B = [bnd[p] for p in P]
    seg_end = P[1:] + [N]
    acc_names = [(i, B[i]['name']) for i in range(len(B)) if B[i]['name']]
    def window(s):
        prevn = next((B[t]['name'] for t in range(s - 1, -1, -1) if B[t]['name']), None)
        nextn = next((B[t]['name'] for t in range(s + 1, len(B)) if B[t]['rule'].startswith('heading')), None)
        return (tkey(prevn)[:2] if prevn else 'A'), (tkey(nextn)[:2] if nextn else 'ZZ'), prevn
    for s in range(len(B) - 1, -1, -1):
        b = B[s]
        if b['name'] is not None: continue
        lo, hi_, prevn = window(s)
        own = b['own']
        own_fits = own is not None and lo <= tkey(own['name'])[:2] <= hi_
        nx = B[s + 1] if s + 1 < len(B) else None
        if nx is not None and nx['rule'].startswith('heading') and le[P[s + 1]] <= 0 and (own is None or own['band'] or not own_fits):
            b['name'] = nx['name']; b['rule'] = 'reset_named_by_next_heading'; continue
        if own_fits:
            b['name'] = own['name']; b['rule'] = 'heading_out_of_order'; continue
        seg = [order[i] for i in range(P[s], seg_end[s])]
        vc = pd.Series([pipe_town[r] for r in seg]).value_counts()
        cand = vc.index[0] if len(vc) else None
        if cand and not cand.startswith('(') and lo <= tkey(cand)[:2] <= hi_:
            b['name'] = cand; b['rule'] = 'reset_pipeline_town'
        else: b['name'] = None; b['rule'] = 'reset_unresolved'   # a new town starts here, name unknown: keep the pipeline's
    out = {}
    for s in range(len(P)):
        for i in range(P[s], seg_end[s]):
            out[order[i]] = (B[s]['name'] if B[s]['name'] is not None else pipe_town[order[i]], B[s]['rule'], s, i)
    rejected = [h for hi, h in enumerate(H) if hi not in acc]
    return out, rejected, len(H)


def run(src, y, T, vocab_by_ed):
    global LINE
    d = load(src, y)
    LINE = d.line.values
    Ty = T[T.edition.astype(str) == str(y)]
    ev = heading_events(d, Ty)
    fixes = smooth_states(d, ev)
    keys = [fkey(x) for x in d.firm_name.values]
    pipe = d.town.values
    # band reorder per page side
    order_all, bands, band_starts = [], {}, set()
    lab = [None if (t is None or t.startswith('(')) else tkey(t) for t in pipe]
    ps_rows = d.groupby('ps', sort=False).indices
    ps_list = list(ps_rows)
    for i, ps in enumerate(ps_list):
        idx = np.sort(ps_rows[ps])
        cols = [idx[d.column.values[idx] == c] for c in sorted(set(d.column.values[idx]))]
        prev_last = order_all[-1] if order_all else None
        nxt = np.sort(ps_rows[ps_list[i + 1]])[0] if i + 1 < len(ps_list) else None
        o, nb, hs, st_ = band_order(cols, ev, keys, prev_last, nxt, lab)
        bands[ps] = (nb, hs); order_all.extend(o); band_starts.update(st_)
    order_all = np.array(order_all)
    state_of = d.state.values; pos_ps = d.ps.values
    other = 1913 if y == 1920 else 1920
    res_town = np.empty(len(d), dtype=object); res_rule = np.empty(len(d), dtype=object)
    res_seg = np.full(len(d), -1, dtype=np.int64); res_pos = np.full(len(d), -1, dtype=np.int64)
    rej_rows = []; nh = 0
    for st in pd.unique(state_of[order_all]):
        if os.environ.get('TA_STATE') and st != os.environ['TA_STATE']: continue
        o = order_all[state_of[order_all] == st]
        vo = vocab_by_ed[other].get(st, {})
        vs = defaultdict(list)
        for k, nm in {**vocab_by_ed[y].get(st, {}), **vo}.items(): vs[k[:1]].append((k, nm))
        out, rej, n = align_state(o, keys, pipe, ev, set(vo), vs, pos_ps, band_starts)
        nh += n
        for r, (t, ru, sg, ps_) in out.items(): res_town[r] = t; res_rule[r] = ru; res_seg[r] = sg; res_pos[r] = ps_
        for h in rej: rej_rows.append(dict(edition=y, state=st, ps=pos_ps[h['row']], heading=h['name'], firm_after=d.firm_name.iat[h['row']]))
    # city pages: the running head names the city ("SYRACUSE, N. Y.—Kau"); rows the pipeline gave that city keep it
    # (a city's band on a page whose own head names a small town is protected by the heads of the two sides before/after)
    ps_head = {}
    for ps, ix in d.groupby('ps', sort=False).indices.items():
        hs_ = [head_city(x) for x in d.running_head.values[ix]]
        ps_head[ps] = next((h for h in hs_ if h), None)
    near = {}
    for i, ps in enumerate(ps_list):
        vol = ps.split('|')[0]
        near[ps] = {ps_head[q][:6] for q in ps_list[max(0, i - 2):i + 3] if q.split('|')[0] == vol and ps_head.get(q)}
    for i in range(len(d)):
        cs = near[pos_ps[i]]
        if cs and pipe[i] and tkey(pipe[i])[:6] in cs and tkey(res_town[i] or '') != tkey(pipe[i]):
            res_town[i] = pipe[i]; res_rule[i] = 'running_head_city'
    d['town_new'] = res_town; d['rule'] = res_rule
    d['seg'] = res_seg; d['pos'] = res_pos      # segment number and reading-order position within the state
    d['bands'] = d.ps.map(lambda p: bands[p][0])
    d['state_new'] = d.state
    print(f'{y}: rows {len(d)}, headings {nh}, rejected {len(rej_rows)}, state fixes {len(fixes)} page sides, '
          f'band pages {sum(1 for v in bands.values() if v[0] > 1)}', flush=True)
    return d, pd.DataFrame(rej_rows), fixes


def norm_town(t): return tkey(t)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    T = pd.read_parquet(src / 'towns.parquet')
    for c in T.columns:
        if 'str' in str(T[c].dtype): T[c] = T[c].astype(object).where(T[c].notna(), None)
    T['firms'] = T.firms.fillna(0).astype(int)
    # vocabulary per edition and state: heading names with their firm counts (state from the rows)
    vocab_by_ed = {}
    for y in (1913, 1920):
        d = pd.read_parquet(src / f'dun_{y}.parquet', columns=['state', 'town'])
        vc = d.astype(object).value_counts().reset_index()
        v = defaultdict(dict)
        for st, t, n in vc.itertuples(index=False):
            if t and not str(t).startswith('(') and n >= 2 and not re.search(r'[a-z]{3}', t):
                v[st].setdefault(tkey(t), t)
        vocab_by_ed[y] = v
    years = [int(a) for a in sys.argv[3:]] or [1913, 1920]
    for y in years:
        d, rej, fixes = run(src, y, T, vocab_by_ed)
        keep = ['rowid', 'task_id', 'loc_id', 'image', 'side', 'column', 'segment', 'line', 'state', 'firm_name', 'town',
                'town_new', 'rule', 'bands', 'seg', 'pos', 'running_head']
        d[keep].to_parquet(out / f'town_align_{y}.parquet', index=False)
        rej.to_csv(out / f'town_align_rejected_{y}.csv', index=False)
        ch = (d.town.map(norm_town) != d.town_new.map(norm_town))
        print(f'{y}: rows changing town {ch.sum()} ({ch.mean():.2%}); by rule:')
        print(d[ch].rule.value_counts().to_string(), flush=True)


if __name__ == '__main__':
    main()
