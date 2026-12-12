"""Name the towns that scripts/dun_qa/town_align.py could only detect: segments where a new town evidently begins (a
firm-name reset with no accepted heading, rule `reset_unresolved`) and segments whose assigned town is implausible
(a small town given hundreds of firms). Data: HF captgouda24/r-g-dun (read-only), Jan 1913 and Jan 1920.

Idea (owner's direction, 2026-12-12): the book prints towns alphabetically within a state, so a segment's town must lie
between the nearest confidently read headings before and after it. Among the state's towns in that window, the right
one is usually obvious once we ask how big each town is (the other edition's row count for that town is strong
evidence), whether any heading fragment on the segment's pages spells it ("SAL", "EM", "ROANOK"), whether the page's
running head ("Sag—MASSACHUSETTS", "Win—NORTH CAROLINA", "SOMERVILLE, MASS.—Lar") points to it, and whether the
segment's alphabetical span says it continues a town from earlier pages (a run covering only P-Z is the end of a city).

Steps, per edition and state, segments in town_align's reading order:
 1. Gazetteer: every heading of the state in either edition (towns.parquet; the state is taken from the rows of the
    heading's page side), keyed by town_align.tkey (letters only; ST./SAINT, MT., FT. spelled out, hyphens and spaces
    dropped). Per key: spelling, county, median printed population, and the rows town_align assigns to it with a
    confident rule in each edition.
 2. Targets: `reset_unresolved` and `reset_pipeline_town` segments; and confident segments whose town is implausible:
    at least MIN_IMPL rows and a size term for its own name below IMPL_SIZE (far more rows than the town has in the
    other edition or its population implies).
 3. Candidates: gazetteer keys k with prev <= k <= next, prev/next = keys of the nearest confident, plausible headings
    before and after the segment in the state's order (across pages), plus the "open" town (the most recent named
    town with at least OPEN_MIN expected rows, within OPEN_GAP rows before the segment: the city a band belongs to).
 4. Score (log-odds units) = size + fragments + running heads + span + presence:
    size      lognormal: log(n+2) vs log(expected rows of the candidate within the segment's alphabetical span + 2),
              expected = other-edition rows x state growth (else population via a fit, else 3) minus rows already
              confidently assigned to it in this edition; sigma 0.7 when the segment is too big, 1.3 when too small;
    fragments best fuzzy match of a heading fragment on the segment's page sides (T| lines of the strip readings,
              including rejected and zero-firm headings, all-caps "firm" lines, unparsed lines, and joins of two
              fragments in adjacent columns) to the candidate's key (or its county, weaker), capped at FRAG_CAP;
    heads     running head of the segment's page sides (+-1): a city head naming the candidate (+6), a 3-letter
              town-range prefix equal to the candidate's (+1.5);
    span      a segment that starts past 'C' with at least 30 rows is the tail of a town: +2.5 for the open town,
              -2 for a town that would start there;
    presence  -2 for a key read in only one edition (invented headings such as ROANOKE in Massachusetts).
 5. Assign the best candidate when it beats the second by MARGIN and its size term is above MIN_SIZE; else flag the
    segment with its top candidates. Named segments become the open town for what follows; a flagged segment between
    two segments named the same town, with the alphabet continuing, takes that town (rule `name_merged`).

Usage: nice -n 19 python3 scripts/dun_qa/town_name.py <hf dir: data/dun_19xx.parquet, data/towns.parquet,
           results/dun_refbook_pages/> <town_align out dir> <out dir>
Writes <out>/town_name_{1913,1920}.parquet (row keys, pipeline town, town_align town and rule, named town, name rule,
candidates) and <out>/town_name_segments_{y}.csv (one line per target segment). Evaluation: town_name_eval.py.
"""
import sys, re, math, os, bisect
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from town_align import fkey, tkey, head_city, ratio

CONF_RULES = {'heading', 'heading_respelt', 'heading_out_of_order', 'reset_named_by_next_heading', 'running_head_city', 'start'}
TARGET_RULES = {'reset_unresolved'}
MIXED = 0.8      # a reset_pipeline_town segment is a target when fewer than this share of its rows had that town
MIN_IMPL, IMPL_SIZE = 60, -4.0
OPEN_MIN, OPEN_GAP = 150, 4000
SIG_BIG, SIG_SMALL = 1.0, 1.3
FRAG_CAP = 8.0
MARGIN, MIN_SIZE = 2.0, -3.0
NBIN, OVL, OVL_MIN = 100, 4.0, 50   # alphabet bins; penalty for a span the town already has; only towns >= 50 rows
NEW_MAX = 30.0     # expected rows at most for a town the other edition (covering it) does not have
OUT_WIN = -2.0     # candidate only in the widened (band page) window, not between the neighbouring headings
CITY_BONUS = 2.0
PASSES = 3
CITY_ROWS = 150   # a town with this many rows accepted under its heading in each edition is a city
PIPE_PRIOR = 1.5   # the pipeline's own town for the segment (right except on city edges, where size rules it out)   # segment the pipeline itself labelled "(city, heading not read)": city-sized candidates


def load_strips(root, T):
    """Heading fragments per page side 'loc|imgL' -> list of (column, segment, line, key, county key). The headings of
    towns.parquet are always included (a page side whose strip files are absent still has its T| lines)."""
    frag = defaultdict(list)
    for r in T.itertuples():
        if not isinstance(r.town, str) or r.town.startswith('(') or r.town == '?': continue
        lid = r.task_id[1:].rsplit('_', 1)[0]
        frag[f'{lid}|{int(r.image):04d}{r.side}'].append((int(r.column), int(r.segment), -1, tkey(r.town),
                                                          tkey(r.county) if isinstance(r.county, str) else ''))
    for f in Path(root).glob('*/*_s?.txt'):
        m = re.match(r'(.+?)_(\d{4})_([LR])_c(\d)_s(\d)\.txt$', f.name)
        if not m: continue
        ps = f'{m.group(1)}|{m.group(2)}{m.group(3)}'; col, seg = int(m.group(4)), int(m.group(5))
        for ln, line in enumerate(f.read_text(errors='replace').splitlines()):
            parts = line.split('|')
            if parts[0] == 'T' and len(parts) > 1:
                if parts[1] in ('?', '') : continue
                frag[ps].append((col, seg, ln, tkey(parts[1]), tkey(parts[2]) if len(parts) > 2 else ''))
            elif parts[0] == 'F' and len(parts) > 2:
                nm = parts[2].strip()
                if len(nm) >= 2 and nm.upper() == nm and re.search(r'[A-Z]{2}', nm) and not re.search(r'\d', nm):
                    frag[ps].append((col, seg, ln, tkey(nm), ''))
            elif line.startswith('X|unparsed model line:'):
                t = line.split(':', 1)[1].strip()
                if re.match(r'^[A-Z][A-Z .,\'-]{2,}$', t): frag[ps].append((col, seg, ln, tkey(t.split(',')[0]), ''))
    return frag


def head_prefix(rh):
    """Three-letter town-range prefix of a running head ('Sag—MASSACHUSETTS' -> 'SAG'), None if none."""
    if not isinstance(rh, str): return None
    for x in re.split(r'\s*[—–]+\s*|\s+--?\s*|\s+', rh.strip()):
        if re.fullmatch(r'[A-Z][a-zA-Z]{2}\.?', x) and not x.isupper(): return x[:3].upper()
    return None


class Gaz:
    """Towns of each state in both editions."""
    def __init__(s, A, T, D):
        s.rows = {}      # (y, st) -> Counter key -> rows town_align gives the town (all rules)
        s.tot = {}       # (y, st) -> rows
        s.acc_ed = Counter()     # (y, st, key) -> same, per edition
        s.accepted = Counter()   # (st, key) -> rows town_align accepted under a heading of that town, both editions
        ACC = ['heading', 'heading_respelt', 'heading_out_of_order', 'reset_named_by_next_heading', 'running_head_city']
        for y, a in A.items():
            g = a[a.rule.isin(ACC)]
            for (st, t), n in g.groupby(['state', 'town_new']).size().items():
                s.accepted[(st, tkey(t))] += n; s.acc_ed[(y, st, tkey(t))] += n
            for st, g in a.groupby('state'):
                s.rows[(y, st)] = Counter(g.town_new.map(tkey))
            for st, n in a.groupby('state').size().items(): s.tot[(y, st)] = n
        # heading names, counties, populations by state (state of the heading's page side, from the rows)
        info = defaultdict(lambda: dict(names=Counter(), county=Counter(), pops=[], eds=set()))
        for y, d in D.items():
            pst = d.groupby(['task_id', 'image', 'side']).state.agg(lambda x: x.mode()[0]).to_dict()
            Ty = T[T.edition.astype(str) == str(y)]
            # a population printed under two different headings of one page side was copied from a city heading
            # (slices such as ESSEX or MARICOPA carry the city's population): not used
            pk = Ty.dropna(subset=['population']).assign(k=Ty.town.map(tkey))
            dupop = {(a_, b_, c_, int(p_)) for (a_, b_, c_, p_), n in
                     pk.groupby(['task_id', 'image', 'side', 'population']).k.nunique().items() if n > 1}
            for r in Ty.itertuples():
                st = pst.get((r.task_id, int(r.image), r.side))
                if st is None or not isinstance(r.town, str) or r.town.startswith('(') or r.town == '?': continue
                if re.search(r'[a-z]{3}', r.town) or re.search(r'\b(CO|INC|CORP|RAILROAD|COMPANY|BROS)\b|&|\d', r.town): continue
                k = tkey(r.town)
                if len(k) < 2: continue
                i = info[(st, k)]; i['names'][r.town] += 1; i['eds'].add(y)
                if isinstance(r.county, str) and r.county: i['county'][tkey(r.county)] += 1
                if (r.population is not None and not pd.isna(r.population) and isinstance(r.county, str) and r.county
                        and (r.task_id, r.image, r.side, int(r.population)) not in dupop):
                    i['pops'].append((y, int(r.population)))
        s.info = info
        s.city_elsewhere = defaultdict(set)   # key -> states where it is a city (300+ accepted rows)
        for (st, k), n in s.accepted.items():
            if n >= 300: s.city_elsewhere[k].add(st)
        s.span = {}      # (y, st) -> (first, last) 3-letter town key the edition has for the state
        for (st, k), i in info.items():
            for y in i['eds']:
                lo, hi = s.span.get((y, st), (k[:3], k[:3])); s.span[(y, st)] = (min(lo, k[:3]), max(hi, k[:3]))
        s.by_state = defaultdict(list)
        for (st, k) in info: s.by_state[st].append(k)
        for st in s.by_state: s.by_state[st].sort()
        # rows ~ population fit (log-log, towns with both)
        xs, ys = [], []
        for (st, k), i in info.items():
            p = s.pop(st, k)
            for y in (1913, 1920):
                n = s.rows.get((y, st), {}).get(k, 0)
                if p and n >= 3 and p >= 100: xs.append(math.log(p)); ys.append(math.log(n))
        b, a = np.polyfit(xs, ys, 1) if len(xs) > 50 else (0.8, -2.5)
        s.fa, s.fb = a, b
        print(f'gazetteer: {len(info)} (state, town) keys; rows ~ exp({a:.2f}) * pop^{b:.2f} from {len(xs)} towns', flush=True)

    def pop(s, st, k):
        ps = [p for _, p in s.info[(st, k)]['pops']] if (st, k) in s.info else []
        if not ps: return None
        return float(np.median(ps))

    def name(s, st, k):
        i = s.info.get((st, k))
        return i['names'].most_common(1)[0][0] if i and i['names'] else k

    def covers(s, y, st, k):
        """Whether edition y's listing of state st covers key k (1913 starts in the middle of Iowa)."""
        r = s.span.get((y, st))
        return r is not None and r[0] <= k[:3] <= r[1] + 'Z'

    def expected(s, y, st, k):
        """Expected rows of town k in edition y: the other edition's rows x the state's growth; else (town not in the
        other edition, or the other edition lacks the state) the population fit; else the rows this edition gives the
        town (one-edition states only); else 3. Returns (rows, source)."""
        o = 1913 if y == 1920 else 1920
        p = s.pop(st, k)
        if s.covers(o, st, k):
            no = s.rows.get((o, st), {}).get(k, 0)
            if no >= 2:
                e = no * s.tot.get((y, st), 1) / s.tot[(o, st)]
                # the other edition's count can be deflated by its own town errors: half the population fit is a floor
                if p and p >= 20 and 0.5 * math.exp(s.fa + s.fb * math.log(p)) > e:
                    return 0.5 * math.exp(s.fa + s.fb * math.log(p)), 'population_floor'
                return e, 'other_edition'
            if p and p >= 20: return math.exp(s.fa + s.fb * math.log(p)), 'population'
            return 3.0, 'default'
        if p and p >= 20: return math.exp(s.fa + s.fb * math.log(p)), 'population'
        ns = s.rows.get((y, st), {}).get(k, 0)
        if ns >= 2: return float(ns), 'same_edition'
        return 3.0, 'default'

    def present_other(s, y, st, k):
        """Read in the other edition (if it covers the key) and accepted as a heading somewhere in either edition. A
        heading never accepted (ROANOKE in Montana, read only as out-of-order slices) is an invention."""
        if s.accepted.get((st, k), 0) == 0 and s.city_elsewhere.get(k, set()) - {st}: return False
        o = 1913 if y == 1920 else 1920
        if not s.covers(o, st, k): return True
        return s.rows.get((o, st), {}).get(k, 0) > 0 or o in s.info.get((st, k), {}).get('eds', ())


def coverage_fn(keys):
    """Share of firm names alphabetically between two keys (empirical CDF on 3-letter prefixes)."""
    ks = np.sort(np.array([k[:3] for k in keys if k]))
    def F(k): return np.searchsorted(ks, k[:3]) / len(ks)
    return F


def size_term(n, mu):
    z = math.log(n + 2) - math.log(mu + 2)
    return -0.5 * (z / (SIG_BIG if z > 0 else SIG_SMALL)) ** 2


def frag_score(K, county, frs):
    best = 0.0
    for f, kind in frs:
        if len(f) < 2: continue
        if f == K: sc = 7.0
        elif len(f) >= 3 and K.startswith(f): sc = 2.0 + 0.8 * min(len(f) - 3, 5)
        elif len(f) >= 4 and f in K: sc = 1.5 + 0.6 * min(len(f) - 4, 5)
        elif len(f) >= 4 and f[0] == K[0] and abs(len(f) - len(K)) <= 3 and ratio(f, K) >= 0.75: sc = 7.0 * (ratio(f, K) - 0.5) / 0.5
        elif len(f) == 2 and (K.endswith(f)) and kind == 'join': sc = 0.5
        else: sc = 0.0
        if county and f == county and len(f) >= 4: sc = max(sc, 1.0)
        best = max(best, sc)
    return min(best, FRAG_CAP)


def name_edition(y, a, gaz, frag, F):
    a = a.sort_values(['state', 'pos']).reset_index(drop=True)
    a['tk'] = a.town_new.map(tkey); a['ptk'] = a.town.map(tkey)
    a['fk'] = a.firm_name.map(fkey)
    a['ps'] = a.loc_id + '|' + a.image.astype(str).str.zfill(4) + a.side
    ps_list = list(pd.unique(a.sort_values(['loc_id', 'image', 'side']).ps))
    ps_ix = {p: i for i, p in enumerate(ps_list)}
    head_cities = {head_city(h) for h in a.running_head.dropna().unique()} - {None}
    heads = a.groupby('ps').running_head.agg(lambda x: x.dropna().mode().iat[0] if x.notna().any() else None).to_dict()
    out_town = a.town_new.values.copy(); out_rule = np.array(['kept'] * len(a), dtype=object)
    out_cands = np.array([''] * len(a), dtype=object)
    segrows = []
    for st, g in a.groupby('state', sort=False):
        idx = g.index.values
        # segments in order
        segs = []
        # segments of town_align
        sid = g.seg.values; start = 0
        for i in range(1, len(idx) + 1):
            if i == len(idx) or sid[i] != sid[i - 1]:
                ix = idx[start:i]
                rules = Counter(a.rule.values[ix])
                rule = next((r for r, _ in rules.most_common() if r != 'running_head_city'), 'running_head_city')
                ks = [k for k in a.fk.values[ix] if k]
                k0 = sorted(ks[:3])[len(ks[:3]) // 2] if ks else ''
                k1 = sorted(ks[-3:])[len(ks[-3:]) // 2] if ks else ''
                tk = Counter(a.tk.values[ix]).most_common(1)[0][0]
                ptk_ = Counter(a.ptk.values[ix]).most_common(1)[0][0]
                mixed = float(np.mean(a.ptk.values[ix] == (tk if rule == 'reset_pipeline_town' else ptk_)))
                nocity = float(np.mean(a.town.values[ix] == '(city, heading not read)'))
                ptk = Counter(a.ptk.values[ix]).most_common(1)[0][0]
                segs.append(dict(ix=ix, rule=rule, tk=tk, ptk=ptk, n=len(ix), k0=k0, k1=k1, mixed=mixed, nocity=nocity,
                                 pss=sorted(set(a.ps.values[ix]), key=lambda p: ps_ix[p])))
                start = i
        # implausible confident segments
        def sz_own(sg):
            E, src = gaz.expected(y, st, sg['tk'])
            if src == 'same_edition' or sg['tk'] in head_cities: return 0.0, E   # no outside evidence
            f = max(0.05, min(1.0, F(sg['k1'] + 'ZZZ') - F(sg['k0']) + 0.02))
            return size_term(sg['n'], E * f), E
        st_heads = {head_city(h) for h in a.running_head.values[idx] if isinstance(h, str)} - {None}
        def is_city(k):
            """City: named by a running head of the state, or CITY_ROWS rows accepted under its heading in every edition
            that covers it (one edition alone can be an invented heading that swallowed a city, BAR HARBOR for Bangor)."""
            if len(k) < 3: return False
            if any(k == h or (len(h) >= 5 and (k.startswith(h) or h.startswith(k))) for h in st_heads): return True
            eds = [e for e in (1913, 1920) if gaz.covers(e, st, k)]
            return bool(eds) and all(gaz.acc_ed.get((e, st, k), 0) >= CITY_ROWS * gaz.tot.get((e, st), 0) / max(1, gaz.tot.get((y, st), 1)) for e in eds)
        for sg in segs:
            # the pipeline's "(city, heading not read)" label only adds the city-size bonus; it is not a target by itself
            # (scan check: on NC 1920 p2 154 R it marks Wilson rows that town_align had right)
            sg['city'] = sg['nocity'] >= 0.5 and sg['n'] >= 10
            sg['target'] = sg['rule'] in TARGET_RULES or (sg['rule'] == 'reset_pipeline_town' and sg['mixed'] < MIXED)
            sg['impl'] = False
            # the pipeline's own town is a city of this state: its rows are not renamed (a first draw of the sample
            # moved Brockton, Galveston, Bangor, Knoxville rows to other towns)
            # if town_align moved them away from the city, they go back to it (rule name_pipeline_city)
            if is_city(sg['ptk']):
                sg['target'] = False
                sg['revert'] = sg['tk'] != sg['ptk'] and sg['mixed'] >= 0.5 and not is_city(sg['tk']); continue
            if not sg['target'] and sg['rule'] != 'running_head_city' and sg['n'] >= MIN_IMPL:
                s_, E = sz_own(sg)
                if s_ < IMPL_SIZE: sg['target'] = True; sg['impl'] = True
        conf = [j for j, sg in enumerate(segs) if not sg['target'] and sg['rule'] in ('heading', 'heading_respelt')]
        acc_on = defaultdict(set)      # page side -> keys of accepted headings with rows there (window widening)
        for j in conf:
            for p in segs[j]['pss']: acc_on[p].add(segs[j]['tk'])
        city_on = Counter()            # (page side, key) -> confident rows
        for sg in segs:
            if not sg['target']:
                for p, n in Counter(a.ps.values[sg['ix']]).items(): city_on[(p, sg['tk'])] += n
        ps_first, ps_last = {}, {}     # page side -> first / last segment index with rows there
        for j, sg in enumerate(segs):
            for p in sg['pss']: ps_first.setdefault(p, j); ps_last[p] = j
        acc_all = defaultdict(set)     # same, including accepted headings of target segments (not evidence)
        for sg in segs:
            if sg['rule'] in ('heading', 'heading_respelt'):
                for p in sg['pss']: acc_all[p].add(sg['tk'])
        # pass 1: name targets in order
        named = {}       # segment index -> named key
        cum = np.cumsum([0] + [sg['n'] for sg in segs])
        assigned = Counter()
        cover = defaultdict(lambda: np.zeros(NBIN, int))    # rows each town already has, by alphabet bin
        def bins(sg): return np.minimum((np.array([F(k) for k in a.fk.values[sg['ix']]]) * NBIN).astype(int), NBIN - 1)
        def add_cover(K, sg): np.add.at(cover[K], bins(sg), 1)
        for sg in segs:
            if not sg['target']: assigned[sg['tk']] += sg['n']; add_cover(sg['tk'], sg)
        for it in range(PASSES):     # later passes see names given further on (open town, continuation)
            changed = False
            for j, sg in enumerate(segs):
                if not sg['target'] or j in named:
                    continue
                pj = max([c for c in conf if c < j], default=None); nj = min([c for c in conf if c > j], default=None)
                lo = segs[pj]['tk'] if pj is not None else 'A'; hi = segs[nj]['tk'] if nj is not None else 'ZZZZ'
                keys = gaz.by_state.get(st, [])
                cands = set(keys[bisect.bisect_left(keys, lo):bisect.bisect_right(keys, hi)])
                near = set()
                for p in sg['pss']:
                    i0 = ps_ix[p]; near.update(ps_list[max(0, i0 - 1):i0 + 2])
                banded = sg['city'] or a.bands.values[sg['ix'][0]] > 1
                if banded:   # band order is approximate: widen to the confident headings before and after its page sides
                    j0 = min(ps_first[p] for p in sg['pss']); j1 = max(ps_last[p] for p in sg['pss'])
                    q0 = max([c for c in conf if c < j0], default=None); q1 = min([c for c in conf if c > j1], default=None)
                    lo2 = segs[q0]['tk'] if q0 is not None else 'A'; hi2 = segs[q1]['tk'] if q1 is not None else 'ZZZZ'
                    cands |= set(keys[bisect.bisect_left(keys, min(lo, lo2)):bisect.bisect_right(keys, max(hi, hi2))])
                # open town: the latest named town with a city-sized expectation, within OPEN_GAP rows
                openk = None
                for q in range(j - 1, -1, -1):
                    if cum[j] - cum[q + 1] > OPEN_GAP: break
                    kq = named.get(q, segs[q]['tk'] if not segs[q]['target'] else None)
                    if kq and gaz.expected(y, st, kq)[0] >= OPEN_MIN: openk = kq; break
                if openk: cands.add(openk)
                # continuation: the town of the segment just before, when the firm names carry on from it
                prevk = (named.get(j - 1) if segs[j - 1]['target'] else segs[j - 1]['tk']) if j > 0 else None
                contk = prevk if prevk and segs[j - 1]['k1'][:2] <= sg['k0'][:2] else None
                # inside a city's own listing (the pipeline's town is a city with 50+ confident rows on these page sides)
                # a stray reset is not a new town: the city is a continuation candidate, exempt from the overlap test
                pcity = sg['ptk'] if sum(city_on[(p, sg['ptk'])] for p in sg['pss']) >= 50 else None
                if pcity: cands.add(pcity)
                if contk is None: contk = pcity
                if contk: cands.add(contk)
                sb = bins(sg)
                if sg['tk'] and (st, sg['tk']) in gaz.info: cands.add(sg['tk'])
                # evidence on the page sides of the segment
                pss = sg['pss']
                frs = []
                acc_near = set().union(*[acc_all.get(q, set()) for q in near])
                for p in pss:
                    # accepted headings belong to their own segments; the rest (rejected, zero-firm, slices) are evidence
                    L = [f for f in frag.get(p, []) if f[3] not in acc_near]
                    frs += [(f[3], 't') for f in L] + [(f[4], 'county') for f in L if f[4]]
                    byc = defaultdict(list)
                    for f in L: byc[f[0]].append(f)
                    for c in byc:     # joins of fragments in adjacent columns ("SAL" + "EM")
                        for f1 in byc[c]:
                            for f2 in byc.get(c + 1, []):
                                frs.append((f1[3] + f2[3], 'join'))
                frs = list(set(frs))
                hp = {head_prefix(heads.get(p)) for p in near} - {None}
                hc_own = {head_city(heads.get(p)) for p in pss} - {None}
                hc = {head_city(heads.get(p)) for p in near} - {None}
                f0, f1 = F(sg['k0']), F(sg['k1'] + 'ZZZ')
                fcov = max(0.05, min(1.0, f1 - f0 + 0.02))
                scored = []
                for K in cands:
                    E, src = gaz.expected(y, st, K)
                    if not gaz.present_other(y, st, K): E = min(E, NEW_MAX)   # read in one edition only: invented or new
                    done = assigned[K]
                    s_size = s_fit = size_term(sg['n'], E * fcov)
                    # a town's run covers the alphabet once: a candidate whose rows already cover this span loses
                    # share of the segment's rows in alphabet bins where the town already has 3+ rows
                    s_size += -OVL * float((cover[K][sb] >= 3).mean()) if (E >= OVL_MIN and K in cover and K != pcity) else 0.0
                    cty = gaz.info[(st, K)]['county'].most_common(1)[0][0] if (st, K) in gaz.info and gaz.info[(st, K)]['county'] else ''
                    # a heading that names a town already full elsewhere (Wise, with its 3 firms) is that town's own
                    # heading, not evidence that this segment is Wise
                    s_frag = frag_score(K, cty, frs if done < 0.5 * E else [x for x in frs if x[0] != K])
                    if not gaz.present_other(y, st, K): s_frag = min(s_frag, 2.0)   # invented headings (ROANOKE in N.C.)
                    s_city = CITY_BONUS if sg['city'] and E >= OPEN_MIN else 0.0
                    s_head = (6.0 if any(K.startswith(h) or h.startswith(K) for h in hc_own) else
                              2.0 if any(K.startswith(h) or h.startswith(K) for h in hc) else 0.0) + (1.5 if K[:3] in hp else 0.0)
                    s_span = 0.0
                    if sg['n'] >= 30 and f0 > 0.12:
                        s_span = 2.5 if K in (openk, contk) else -2.0
                    elif K == contk: s_span = 1.0
                    s_pres = 0.0 if gaz.present_other(y, st, K) else -2.0
                    s_pipe = PIPE_PRIOR if K == sg['ptk'] else 0.0
                    s_win = 0.0 if (lo <= K <= hi or K in (openk, contk)) else OUT_WIN
                    tot = s_size + s_frag + s_head + s_span + s_pres + s_city + s_pipe + s_win
                    scored.append((tot, K, s_size, s_fit, s_frag, s_head, s_span, s_pres, E, src))
                scored.sort(reverse=True)
                best = scored[0] if scored else None
                second = scored[1][0] if len(scored) > 1 else -1e9
                # assign only with positive evidence: a fragment, a running head, the alphabet continuing, or a size
                # that fits a count from the other edition
                ev = best is not None and (best[4] >= 2 or best[5] >= 2 or best[6] > 0 or (best[9] == 'other_edition' and best[3] >= -1))
                # inside a city section (its own page's running head names a city) only that city may be assigned
                inside = not hc_own or any(best[1].startswith(h) or h.startswith(best[1]) for h in hc_own) if best else True
                ok = best is not None and best[0] - second >= MARGIN and best[3] >= MIN_SIZE and ev and inside
                if ok:
                    named[j] = best[1]; assigned[best[1]] += sg['n']; add_cover(best[1], sg); changed = True
                sg.update(lo=lo, hi=hi, openk=openk, ok=ok, best=best, second=second, scored=scored[:4])
            if not changed: break
        # pass 2: merge — a flagged segment between two segments with the same town, alphabet continuing
        def key_of(q):
            if q < 0 or q >= len(segs): return None
            return named.get(q) if segs[q]['target'] else segs[q]['tk']
        for j, sg in enumerate(segs):
            if not sg['target'] or j in named: continue
            kp, kn = key_of(j - 1), key_of(j + 1)
            if kp and kp == kn and segs[j - 1]['k1'][:2] <= sg['k0'][:2] and sg['k1'][:2] <= segs[j + 1]['k0'][:2] + 'Z':
                named[j] = kp; sg['merged'] = True
        for j, sg in enumerate(segs):
            if sg.get('revert'):
                ix = sg['ix']; ga = (a.rule.values[ix] != 'running_head_city') & (a.ptk.values[ix] == sg['ptk'])
                out_town[ix[ga]] = a.town.values[ix[ga]]; out_rule[ix[ga]] = 'name_pipeline_city'
                continue
            if not sg['target']: continue
            cl = '; '.join(f"{gaz.name(st, c[1])} {c[0]:.1f} (size {c[2]:.1f} fit {c[3]:.1f} frag {c[4]:.1f} head {c[5]:.1f} span {c[6]:.1f} pres {c[7]:.1f} E {c[8]:.0f} {c[9]})" for c in sg['scored'])
            ix = sg['ix']
            kind = 'implausible' if sg['impl'] else sg['rule']
            ga = a.rule.values[ix] != 'running_head_city'     # the running-head guard's rows are left alone
            if j in named:
                nm = gaz.name(st, named[j])
                rule = 'name_merged' if sg.get('merged') else 'name_' + kind
                out_town[ix[ga]] = nm; out_rule[ix[ga]] = rule
            else:
                rule = 'flag_' + kind
                out_rule[ix[ga]] = rule
            out_cands[ix] = cl
            segrows.append(dict(edition=y, state=st, seg=int(a.seg.values[ix[0]]), rows=sg['n'], first_page=sg['pss'][0],
                                last_page=sg['pss'][-1], first_firm=a.firm_name.values[ix[0]], last_firm=a.firm_name.values[ix[-1]],
                                align_rule=sg['rule'], align_town=a.town_new.values[ix[0]],
                                pipeline_town=Counter(a.town.values[ix]).most_common(1)[0][0],
                                window=f"{sg.get('lo')}..{sg.get('hi')}", open_town=sg.get('openk'),
                                named=gaz.name(st, named[j]) if j in named else None, name_rule=rule,
                                margin=round(sg['best'][0] - sg['second'], 2) if sg.get('best') and sg['second'] > -1e8 else None,
                                candidates=cl))
    a['town_named'] = out_town; a['name_rule'] = out_rule; a['candidates'] = out_cands
    return a, pd.DataFrame(segrows)


def main():
    src, ta, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
    T = pd.read_parquet(src / 'data' / 'towns.parquet').astype(object)
    D = {y: pd.read_parquet(src / 'data' / f'dun_{y}.parquet', columns=['task_id', 'image', 'side', 'state']).astype(object) for y in (1913, 1920)}
    A = {y: pd.read_parquet(ta / f'town_align_{y}.parquet') for y in (1913, 1920)}
    for y in A:
        for c in A[y].columns:
            if 'str' in str(A[y][c].dtype) or str(A[y][c].dtype) == 'category': A[y][c] = A[y][c].astype(object)
    gaz = Gaz(A, T, D)
    frag = load_strips(src / 'results' / 'dun_refbook_pages', T)
    print(f'strip fragments on {len(frag)} page sides', flush=True)
    for y in (1913, 1920):
        F = coverage_fn(A[y].firm_name.map(fkey).tolist())
        a, segs = name_edition(y, A[y], gaz, frag, F)
        keep = ['rowid', 'loc_id', 'image', 'side', 'column', 'line', 'state', 'firm_name', 'town', 'town_new', 'rule', 'seg',
                'pos', 'town_named', 'name_rule', 'candidates']
        a[keep].to_parquet(out / f'town_name_{y}.parquet', index=False)
        segs.to_csv(out / f'town_name_segments_{y}.csv', index=False)
        tgt = a.name_rule != 'kept'
        print(f'{y}: target rows {tgt.sum()}; by name rule:\n' + a[tgt].name_rule.value_counts().to_string(), flush=True)


if __name__ == '__main__':
    main()
