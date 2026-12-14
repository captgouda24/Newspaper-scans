#!/usr/bin/env python3
"""Dead decades: how often the paper-decade screen's "no local market" verdict is wrong, measured on the issues the
read-all focus states (owner 2026-12-11) and the screen audits have read since. Read only; writes a CSV + JSON.

  QUEUE_WORKTREE=~/.newspaper-queue nice -n 19 python3 scripts/markets/dead_decades.py \
      [--cache /tmp/dd.pkl] [--md /tmp/tables.md] [--definition own|policy|reader] [--sample 25]

Steps (notes/dead_decades.md):
 1. SCREEN VERDICT of every paper-decade (era = lccn:decade) of Kansas, Iowa, Michigan, Ohio, Nebraska, rebuilt from its
    screen issues only (first readings of the sample run, index screen=1, and of the extension runs queue.extension_ids
    picks), with queue.py's own rule (EXTRA_RUNS / EXTRA_RUNS_DISTANT, HAIKU_CLOSE_MIN, HAIKU_EXTRA_RUNS):
      open      a screen issue has a local market report with rows (sample_open / ext_open)
      closed    sample + extension runs read, none local, >= HAIKU_CLOSE_MIN screened on every page
      stuck     every allowed run read, none local, too few Haiku-screened (deprioritised like closed)
      incomplete a sample or extension issue not read (yet)
 2. Every other first reading of those eras ("non-screen" issues: read-all/focus rows, audits, prepared skip-screen,
    fall-backs) and the second readings (<id>_R) separately: hit = a local report with rows, lines = its price rows.
    "Local" (--definition): own (default) = the report's place is the paper's town or a non-terminal place within 50
    miles (market_place_lookup cls own/local/nearby); policy = market_place_lookup.is_local; reader = any report the
    reader did not mark distant (queue._facts_of, what era_status uses; a third of those finds in dead decades are
    terminal-market lists).
 3. Cost from the done records (tokens; $ from the "cost=$" / screen "$" notes, imputed by $/token where absent).
 4. --sample N prints N random local finds in screen-closed eras for a hand check.
"""
import argparse, collections, csv, datetime as dt, importlib.util, json, os, pickle, random, re, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATES = ("Kansas", "Iowa", "Michigan", "Ohio", "Nebraska")
READ_ALL_START = "2026-12-11"      # focus.read_all switched on (owner, 2026-12-11)
MONEY = re.compile(r"\$([0-9]+(?:\.[0-9]+)?)")


def load_queue():
    spec = importlib.util.spec_from_file_location("ns_queue_dead", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    # the queue's own definition as it was when this analysis was made (any report the reader did not mark distant);
    # since 2026-12-13 queue.py place-checks finds itself (PLACE_CHECK), which is this script's "own" definition
    if hasattr(q, "PLACE_CHECK"):
        q.PLACE_CHECK = False
    return q


def money(notes):
    """($ in the notes, True if the reader's own cost is stated)."""
    n = notes or ""
    return sum(float(x) for x in MONEY.findall(n)), "cost=$" in n


def ext_runs(q, src, sample):
    """{era: {n: extension issue ids when n extra runs are needed}} for every sampled era (queue.extension_ids)."""
    q._month_plan(src)
    ext = {}
    for e, s in sample.items():
        q._ERA_SAMPLE[e] = [d for _, d in s]
    for e in sample:
        ext[e] = {}
        for n in range(q.EXTRA_RUNS, q.EXTRA_RUNS_DISTANT + q.HAIKU_EXTRA_RUNS + 1):
            q._EXT_NEED[e] = n
            ext[e][n] = sorted(q.extension_ids(src, e))
    return ext


def extract(q):
    """Everything the analysis needs, from the queue folder (slow: reads every finished issue of the five states)."""
    src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
    titles = q.titles_of(src)
    st_of = {k: (v or {}).get("state", "") for k, v in titles.items()}
    want = {k for k, v in st_of.items() if v in STATES}
    pfx = src.get("id_prefix", "ML")
    # index: read order (position), layer, month rank of every row of the five states
    idx = {}
    for i, r in enumerate(q._source_rows(src)):
        if r["lccn"] in want:
            idx[q._source_tid(r, 1, src)] = (i, r.get("layer", ""), r.get("month_rank", ""), r["era"].removeprefix("m:"),
                                             r.get("screen", ""))
    print(f"index rows of the five states: {len(idx)}", file=sys.stderr)
    # sample issues per era (screen index)
    sample = collections.defaultdict(list)
    for r in q._screen_rows(src):
        if r["lccn"] in want:
            sample[r["era"]].append((q._source_tid(r, 1, src), r["date"]))
    # done records
    recs = {}
    for p in (q.WT / "done").glob(pfx + "_*.json"):
        if p.stem.split("_")[1] not in want:
            continue
        try:
            d = json.loads(p.read_text())
        except (ValueError, OSError):
            continue
        usd, stated = money(d.get("notes"))
        recs[p.stem] = dict(done_at=d.get("done_at") or "", who=d.get("who") or "", tokens=int(d.get("tokens") or 0),
                            items=int(d.get("items") or 0), usd=usd, stated=stated,
                            nothing="nothing to read" in (d.get("notes") or ""))
    print(f"done records: {len(recs)}", file=sys.stderr)
    facts = q.issue_facts(src["type"], list(recs))
    print("facts read", file=sys.stderr)
    # extension runs per era (for the eras whose sample is read without a local report), up to the most ever needed
    ext = ext_runs(q, src, sample)
    screen_ids = {t for s in sample.values() for t, _ in s} | {t for v in ext.values() for ids in v.values() for t in ids}
    hk = q.haiku_many(src["type"], [t for t in screen_ids if t in recs])
    prepared = {t: q.prepared_ok(src, t) for t in recs if not t.endswith("_R")}
    audit = {t: q.screen_audit(t) for t in recs}
    rescreen_full = q.rescreen_data()["full"]
    reopen = set(q.rescreen_data()["reopen"])
    return dict(st_of=st_of, idx=idx, sample=dict(sample), recs=recs, facts=facts, ext=ext, hk=hk, prepared=prepared,
                audit=audit, reopen=reopen, rescreen_full=rescreen_full,
                rules=dict(EXTRA_RUNS=q.EXTRA_RUNS, EXTRA_RUNS_DISTANT=q.EXTRA_RUNS_DISTANT,
                           HAIKU_CLOSE_MIN=q.HAIKU_CLOSE_MIN, HAIKU_EXTRA_RUNS=q.HAIKU_EXTRA_RUNS,
                           AUDIT_EVERY=q.AUDIT_EVERY))


OWN = ("own", "local", "nearby")     # the paper's own town or a non-terminal place near it


def place_facts(q, D):
    """{task id: (has local rows by the place policy, its rows, has own-town rows, their rows)}: the reader's "not
    distant" reports re-checked by the place they name (scripts/markets/market_place_lookup.py: place.cls in issue.json;
    is_local keeps own, local, nearby, terminal_near and unknown; OWN keeps only the town and non-terminal places
    near it). A reader's "local" Pittsburgh or Indianapolis quotation is a terminal market, not a local report."""
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import market_place_lookup as mpl
    tids = list(D["recs"])
    paths = [q.WT / "results" / "market_local" / t / "issue.json" for t in tids]
    out = {}
    for i, txt in q.QV.iter_texts(paths):
        try:
            d = json.loads(txt) if txt else {}
        except ValueError:
            d = {}
        pol = own = 0
        for r in (d if isinstance(d, dict) else {}).get("reports") or []:
            if r.get("distant") or r.get("report_type") == "securities":
                continue
            n = len(r.get("rows") or [])
            pl = r.get("place")
            if not isinstance(pl, dict) or "cls" not in pl:     # read before the place lookup (2026-12-09)
                pl = mpl.resolve(r.get("market_place"), tids[i].split("_")[1], r.get("heading"))
            cls = pl.get("cls") or "unknown"
            pol += n if mpl.is_local(cls) else 0
            own += n if cls in OWN else 0
        out[tids[i]] = (pol > 0, pol, own > 0, own)
    return out


def with_definition(D, how):
    """D with facts[0] / facts[3] (hit, lines) taken from the place-checked definition ("reader": as the queue does)."""
    if how == "reader":
        return D
    k = {"policy": 0, "own": 2}[how]
    pf = D["place"]
    facts = {t: ((pf[t][k], f[1], f[2], pf[t][k + 1]) if t in pf else f) for t, f in D["facts"].items()}
    return {**D, "facts": facts}


def verdicts(D):
    """{era: (verdict, detail, set of screen issue ids used, printed distant in the screen)} from the screen issues only,
    with era_status's rule."""
    R, recs, facts, hk = D["rules"], D["recs"], D["facts"], D["hk"]
    out = {}
    for e, s in D["sample"].items():
        sids = [t for t, _ in s]
        used = set(sids)
        if any(t in recs and facts[t][0] for t in sids):
            out[e] = ("open", "sample", used, False)
            continue
        if not all(t in recs for t in sids):
            out[e] = ("incomplete", "sample unread", used, False)
            continue
        v = None
        for k in range(R["HAIKU_EXTRA_RUNS"] + 1):
            read = [t for t in used if t in recs]
            distant = any(facts[t][1] for t in read)
            n = (R["EXTRA_RUNS_DISTANT"] if distant else R["EXTRA_RUNS"]) + k
            ids = set(D["ext"][e][n])
            used |= ids
            if any(t in recs and facts[t][0] for t in ids):
                v = ("open", "extension", used, distant)
                break
            if not ids <= set(recs):
                v = ("incomplete", "extension unread", used, distant)
                break
            nh = sum(bool(hk.get(t)) for t in used if t in recs)
            if nh >= R["HAIKU_CLOSE_MIN"]:
                v = ("closed", "closed", used, distant)
                break
        out[e] = v or ("closed", "stuck", used, distant)
    return out


def cost_rate(D):
    """$ per token of the readings whose own cost is stated (imputes the others: Codex runs state none)."""
    usd = sum(r["usd"] for r in D["recs"].values() if r["stated"])
    tok = sum(r["tokens"] for r in D["recs"].values() if r["stated"])
    return usd / tok if tok else 0.0


def issue_rows(D, V):
    """One dict per finished reading of the five states, with its era's verdict and the reading's kind."""
    rate = cost_rate(D)
    rows = []
    for t, r in D["recs"].items():
        root = t
        while root.endswith("_R"):
            root = root[:-2]
        lccn, ymd = root.split("_")[1], root.split("_")[2]
        e = f"{lccn}:{int(ymd[:4]) // 10 * 10}"
        v = V.get(e, ("none", "", set(), False))
        f = D["facts"].get(t, (False, False, False, 0))
        ix = D["idx"].get(root, (None, "", "", e, ""))
        if t != root:
            kind = "reread"
        elif t in v[2]:
            kind = "screen"
        elif D["audit"].get(t):
            kind = "audit"
        elif D["prepared"].get(t):
            kind = "prepared"
        elif r["done_at"] >= READ_ALL_START:
            kind = "readall"
        else:
            kind = "other_pre_readall"
        usd = r["usd"] if r["stated"] else r["usd"] + r["tokens"] * rate
        rows.append(dict(tid=t, root=root, era=e, state=D["st_of"].get(lccn, ""), decade=e.split(":")[1],
                         year=int(ymd[:4]), date=ymd[:8], verdict=v[0], vdetail=v[1], kind=kind,
                         done_at=r["done_at"], hit=bool(f[0]), distant=bool(f[1]), anyloc=bool(f[2]), lines=int(f[3]),
                         tokens=r["tokens"], usd=usd, nothing=r["nothing"], pos=ix[0], layer=ix[1], mrank=ix[2]))
    return rows


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "-"


def table(head, body):
    s = "| " + " | ".join(head) + " |\n|" + "|".join("---" for _ in head) + "|\n"
    return s + "".join("| " + " | ".join(str(x) for x in r) + " |\n" for r in body)


def summarise(rows, V, D, out_csv, out_json, nsample, seed, extra=None):
    res = {}
    by_era = collections.defaultdict(list)
    for r in rows:
        by_era[r["era"]].append(r)
    eras = [e for e in V if D["st_of"].get(e.split(":")[0]) in STATES]
    # 1. verdicts
    vc = collections.Counter((D["st_of"][e.split(":")[0]], V[e][0] if V[e][1] != "stuck" else "stuck") for e in eras)
    res["verdicts"] = {f"{s}|{v}": n for (s, v), n in sorted(vc.items())}
    # era-level after-screen evidence
    era_rows = []
    for e in eras:
        v = V[e]
        rs = by_era.get(e, [])
        ns = [r for r in rs if r["kind"] not in ("screen", "reread")]
        rr = [r for r in rs if r["kind"] == "reread"]
        scr = [r for r in rs if r["kind"] == "screen"]
        hits = sorted(r["date"] for r in ns if r["hit"])
        last_screen = max((r["date"] for r in scr), default="")
        era_rows.append(dict(
            era=e, state=D["st_of"][e.split(":")[0]], decade=e.split(":")[1],
            verdict=("stuck" if v[1] == "stuck" else v[0]), how=v[1], screen_distant=int(v[3]),
            screen_read=len(scr), screen_distant_any=int(any(r["distant"] for r in scr)),
            nonscreen_read=len(ns), nonscreen_hits=len(hits), nonscreen_lines=sum(r["lines"] for r in ns),
            nonscreen_usd=round(sum(r["usd"] for r in ns), 4), nonscreen_tokens=sum(r["tokens"] for r in ns),
            nonscreen_distant=sum(r["distant"] for r in ns),
            reread_read=len(rr), reread_hits=sum(r["hit"] for r in rr), reread_lines=sum(r["lines"] for r in rr),
            first_hit=hits[0] if hits else "", last_hit=hits[-1] if hits else "", last_screen=last_screen,
            reopened_by_rescreen=int(e in D["reopen"])))
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(era_rows[0]) + list(next(iter((extra or {"": {}}).values()))))
        w.writeheader()
        w.writerows(sorted(({**e, **(extra or {}).get(e["era"], {})} for e in era_rows),
                           key=lambda x: (x["state"], x["era"])))
    res["era_rows"] = era_rows
    # time pattern of closed eras with finds
    pat = collections.Counter()
    pats = []
    for er in era_rows:
        if er["verdict"] not in ("closed", "stuck") or not er["nonscreen_hits"]:
            continue
        rs = sorted((r for r in by_era[er["era"]] if r["kind"] not in ("screen", "reread")), key=lambda r: r["date"])
        first = next(i for i, r in enumerate(rs) if r["hit"])
        after = rs[first:]
        rate_after = sum(r["hit"] for r in after) / len(after)
        years = sorted({r["year"] for r in rs if r["hit"]})
        dec = int(er["decade"])
        rate = er["nonscreen_hits"] / len(rs)
        flags = [r["hit"] for r in rs]               # date order
        in_runs, i = 0, 0
        while i < len(flags):                        # hits in runs of >= 3 consecutive reads with a find
            j = i
            while j < len(flags) and flags[j]:
                j += 1
            in_runs += (j - i) if j - i >= 3 else 0
            i = max(j, i + 1)
        if er["nonscreen_hits"] == 1:
            p = "single"                 # one issue in the decade
        elif rate >= 0.4:
            p = "regular"                # a regular feature the screen's issues missed
        elif in_runs >= 0.5 * er["nonscreen_hits"]:
            p = "blocks"                 # printed for a stretch (months to a few years), not otherwise
        else:
            p = "scattered"              # now and then
        pat[p] += 1
        sy = {r["year"] for r in by_era[er["era"]] if r["kind"] == "screen"}
        ins = [r for r in rs if r["year"] in sy]
        outs = [r for r in rs if r["year"] not in sy]
        pats.append(dict(rate_screen_years=round(sum(r["hit"] for r in ins) / len(ins), 3) if ins else None,
                         rate_other_years=round(sum(r["hit"] for r in outs) / len(outs), 3) if outs else None,
                         n_screen_years=len(ins), n_other_years=len(outs),
                         hits_by_year={y: [sum(r["hit"] for r in rs if r["year"] == y),
                                           sum(1 for r in rs if r["year"] == y)] for y in sorted({r["year"] for r in rs})},era=er["era"], pattern=p, hits=er["nonscreen_hits"], read=er["nonscreen_read"],
                         rate_after_first=round(rate_after, 2), first_hit=er["first_hit"], years=years,
                         share_before_first=round(first / len(rs), 2)))
    res["time_pattern"] = dict(pat)
    res["time_pattern_eras"] = pats
    with open(out_json, "w") as fh:
        json.dump({k: v for k, v in res.items() if k != "era_rows"}, fh, indent=1, default=str)
    # hand-check sample
    if nsample:
        cand = [r for r in rows if r["verdict"] in ("closed",) and r["kind"] not in ("screen", "reread") and r["hit"]]
        cand += [r for r in rows if r["vdetail"] == "stuck" and r["kind"] not in ("screen", "reread") and r["hit"]]
        random.Random(seed).shuffle(cand)
        print("\n".join(r["tid"] for r in cand[:nsample]))
    return res


DEAD = ("closed", "stuck")


def agg(rs):
    n = len(rs)
    h = sum(r["hit"] for r in rs)
    ln = sum(r["lines"] for r in rs)
    usd = sum(r["usd"] for r in rs)
    tok = sum(r["tokens"] for r in rs)
    return dict(n=n, hits=h, rate=pct(h, n), lines=ln, usd=usd, tok=tok,
                lpk=f"{1000 * ln / n:.0f}" if n else "-", usd_line=f"{usd / ln:.3f}" if ln else "-")


def simulate(eras_rows, rule, n=None):
    """(issues read, lines kept, $ spent) over screen-dead eras under a rule, from the non-screen first readings in read
    order (index position). A local find reopens the era (queue.era_status), after which everything is read."""
    read = kept = usd = 0
    for rs in eras_rows:
        rs = sorted(rs, key=lambda r: (r["pos"] is None, r["pos"] or 0, r["date"]))
        if rule == "keep":
            take, reopen = rs, True
        elif rule == "stop":
            take, reopen = [], False
        elif rule == "first_n":          # read the next n issues in order; a find in them reopens the decade
            take = rs[:n]
        elif rule == "monthly":          # read layers 1-3 (one issue per paper-month and coarser); a find reopens
            take = [r for r in rs if r["layer"] in ("0", "1", "2", "3")]
        if rule in ("first_n", "monthly"):
            reopen = any(r["hit"] for r in take)
        got = rs if reopen else take
        read += len(got)
        kept += sum(r["lines"] for r in got) if reopen else 0
        usd += sum(r["usd"] for r in got)
    return read, kept, usd


def report(rows, V, D, res):
    out = []
    W = lambda *x: out.append(" ".join(str(y) for y in x))
    groups = {"KS+IA+MI+OH": ("Kansas", "Iowa", "Michigan", "Ohio"), "Nebraska": ("Nebraska",)}
    for st in STATES:
        groups[st] = (st,)
    era_rows = res["era_rows"]
    # 1. verdicts
    W("## Screen verdicts (screen issues only)\n")
    body = []
    for st in STATES:
        c = collections.Counter(e["verdict"] for e in era_rows if e["state"] == st)
        how = collections.Counter(e["how"] for e in era_rows if e["state"] == st and e["verdict"] == "open")
        body.append([st, sum(c.values()), c["open"], f"{how['sample']}/{how['extension']}", c["closed"], c["stuck"],
                     c["incomplete"]])
    W(table(["state", "eras", "open", "(sample/ext)", "closed", "stuck", "incomplete"], body))
    # 2. after-screen evidence, per group
    W("## Non-screen first readings, by screen verdict\n")
    body = []
    for g, sts in groups.items():
        for vv in ("dead", "open"):
            ers = [e for e in era_rows if e["state"] in sts and ((e["verdict"] in DEAD) if vv == "dead" else
                                                                e["verdict"] == "open")]
            withread = [e for e in ers if e["nonscreen_read"]]
            withhit = [e for e in withread if e["nonscreen_hits"]]
            # issue rows carry verdict "closed" for stuck eras too (vdetail "stuck")
            rs = [r for r in rows if r["state"] in sts and r["kind"] not in ("screen", "reread") and
                  r["verdict"] == ("closed" if vv == "dead" else "open")]
            a = agg(rs)
            body.append([g, vv, len(ers), len(withread), f"{len(withhit)} ({pct(len(withhit), len(withread))})",
                         a["n"], a["hits"], a["rate"], a["lines"], a["lpk"], f"{a['usd']:.0f}", a["usd_line"]])
    W(table(["states", "screen verdict", "eras", "eras with reads", "eras now with a find", "issues read", "issues with local",
             "hit rate", "local lines", "lines / 1k issues", "$ spent", "$ / line"], body))
    # by kind (dead eras, focus four and NE)
    W("## Dead eras: by kind of reading\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        for k in ("readall", "audit", "prepared", "other_pre_readall", "reread"):
            rs = [r for r in rows if r["state"] in groups[g] and r["verdict"] == "closed" and r["kind"] == k]
            a = agg(rs)
            body.append([g, k, a["n"], a["hits"], a["rate"], a["lines"], a["lpk"]])
    W(table(["states", "kind", "issues", "with local", "hit rate", "lines", "lines / 1k"], body))
    # by decade
    W("## Dead vs open eras by decade (KS+IA+MI+OH; Nebraska)\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        for dec in sorted({r["decade"] for r in rows}):
            ers = [e for e in era_rows if e["state"] in groups[g] and e["decade"] == dec and e["verdict"] in DEAD]
            wr = [e for e in ers if e["nonscreen_read"]]
            wh = [e for e in wr if e["nonscreen_hits"]]
            d = agg([r for r in rows if r["state"] in groups[g] and r["decade"] == dec and r["verdict"] == "closed"
                     and r["kind"] not in ("screen", "reread")])
            o = agg([r for r in rows if r["state"] in groups[g] and r["decade"] == dec and r["verdict"] == "open"
                     and r["kind"] not in ("screen", "reread")])
            body.append([g, dec, len(ers), f"{len(wh)}/{len(wr)}", d["n"], d["rate"], d["lpk"], o["n"], o["rate"], o["lpk"]])
    W(table(["states", "decade", "dead eras", "with find / with reads", "dead: issues", "dead: hit rate",
             "dead: lines/1k", "open: issues", "open: hit rate", "open: lines/1k"], body))
    # distant
    W("## Dead eras by whether the paper printed distant markets\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        for dist in (1, 0):
            ers = [e for e in era_rows if e["state"] in groups[g] and e["verdict"] in DEAD and
                   int(bool(e["screen_distant_any"] or e["nonscreen_distant"])) == dist]
            names = {e["era"] for e in ers}
            wr = [e for e in ers if e["nonscreen_read"]]
            wh = [e for e in wr if e["nonscreen_hits"]]
            a = agg([r for r in rows if r["era"] in names and r["kind"] not in ("screen", "reread")])
            body.append([g, "yes" if dist else "no", len(ers), f"{len(wh)}/{len(wr)} ({pct(len(wh), len(wr))})",
                         a["n"], a["rate"], a["lines"], a["lpk"]])
    W(table(["states", "printed distant markets", "dead eras", "with find / with reads", "issues", "hit rate",
             "lines", "lines/1k"], body))
    # how many finds per dead era
    W("## Dead eras with finds: how many issues found local\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        ers = [e for e in era_rows if e["state"] in groups[g] and e["verdict"] in DEAD and e["nonscreen_hits"]]
        c = collections.Counter(min(e["nonscreen_hits"], 10) for e in ers)
        lines = sorted((e["nonscreen_lines"] for e in ers), reverse=True)
        tot = sum(lines)
        top = sum(lines[:max(1, len(lines) // 10)])
        body.append([g, len(ers), c[1], c[2] + c[3], sum(c[k] for k in range(4, 10)), c[10], tot,
                     pct(top, tot)])
    W(table(["states", "dead eras with a find", "1 find", "2-3", "4-9", "10+", "lines", "share of lines in top 10% eras"],
            body))
    W("## Time pattern of finds in dead eras\n")
    pat = collections.Counter()
    for p in res["time_pattern_eras"]:
        st = D["st_of"].get(p["era"].split(":")[0])
        pat[("KS+IA+MI+OH" if st != "Nebraska" else "Nebraska", p["pattern"])] += 1
    for g in ("KS+IA+MI+OH", "Nebraska"):
        ps = [p for p in res["time_pattern_eras"] if (D["st_of"].get(p["era"].split(":")[0]) == "Nebraska") == (g == "Nebraska")]
        ins_h = ins_n = out_h = out_n = 0
        for p in ps:
            ins_n += p["n_screen_years"]; out_n += p["n_other_years"]
            ins_h += round((p["rate_screen_years"] or 0) * p["n_screen_years"])
            out_h += round((p["rate_other_years"] or 0) * p["n_other_years"])
        W(f"- {g}: in dead eras with a find, hit rate in the years the screen sampled {pct(ins_h, ins_n)} "
          f"({ins_h}/{ins_n}) vs other years {pct(out_h, out_n)} ({out_h}/{out_n})")
        yrs = collections.Counter()
        for p in ps:
            for y, (h, n) in p["hits_by_year"].items():
                yrs[("h", y % 10)] += h; yrs[("n", y % 10)] += n
        W(f"- {g}: hit rate by year of the decade (0-9): " +
          ", ".join(pct(yrs[("h", k)], yrs[("n", k)]) for k in range(10)))
    W("")
    lines_of = {e["era"]: e["nonscreen_lines"] for e in era_rows}
    for p in res["time_pattern_eras"]:
        g = "Nebraska" if D["st_of"].get(p["era"].split(":")[0]) == "Nebraska" else "KS+IA+MI+OH"
        pat[(g, p["pattern"] + "_lines")] += lines_of[p["era"]]
    KINDS = ("single", "scattered", "blocks", "regular")
    W(table(["states"] + [f"{k}: eras (lines)" for k in KINDS],
            [[g] + [f"{pat[(g, k)]} ({pat[(g, k + '_lines')]})" for k in KINDS]
             for g in ("KS+IA+MI+OH", "Nebraska")]))
    # screen-time distant flag (known when the screen closes the decade: usable as a rule)
    W("## Dead eras by whether the SCREEN issues printed distant markets (known at closing time)\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        for dist in (1, 0):
            ers = [e for e in era_rows if e["state"] in groups[g] and e["verdict"] in DEAD and
                   e["screen_distant_any"] == dist]
            names = {e["era"] for e in ers}
            wr = [e for e in ers if e["nonscreen_read"]]
            wh = [e for e in wr if e["nonscreen_hits"]]
            a = agg([r for r in rows if r["era"] in names and r["kind"] not in ("screen", "reread")])
            body.append([g, "yes" if dist else "no", len(ers), f"{len(wh)}/{len(wr)} ({pct(len(wh), len(wr))})",
                         a["n"], a["rate"], a["lines"], a["lpk"], f"{a['usd']:.0f}"])
    W(table(["states", "screen issues printed distant markets", "dead eras", "with find / with reads", "issues",
             "hit rate", "lines", "lines/1k", "$"], body))
    # by index layer
    W("## Dead eras: non-screen first readings by index layer\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        for lay in ("1", "2", "3", "4", "5", "6", "7", ""):
            a = agg([r for r in rows if r["state"] in groups[g] and r["verdict"] == "closed" and
                     r["kind"] not in ("screen", "reread") and r["layer"] == lay])
            if a["n"]:
                body.append([g, lay or "(not in index)", a["n"], a["rate"], a["lines"], a["lpk"]])
    W(table(["states", "layer", "issues", "hit rate", "lines", "lines/1k"], body))
    # what is left to read in dead eras
    W("## Dead eras: index rows not read yet (read-all scope) and what they would yield at the observed rate\n")
    done_roots = {r["root"] for r in rows}
    left = collections.Counter()
    deadset = {e["era"] for e in era_rows if e["verdict"] in DEAD}
    found = {e["era"] for e in era_rows if e["nonscreen_hits"]}
    left_f = collections.Counter()
    for tid, (pos, lay, mrank, era, scr) in D["idx"].items():
        st = D["st_of"].get(tid.split("_")[1], "")
        if era not in deadset or tid in done_roots or scr == "1":
            continue
        if lay in ("1", "2", "3", "4", "5") or (st == "Nebraska" and lay in ("6", "7")):
            left[("Nebraska" if st == "Nebraska" else "KS+IA+MI+OH", lay)] += 1
            left_f[("Nebraska" if st == "Nebraska" else "KS+IA+MI+OH", era in found)] += 1
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        rd = [r for r in rows if r["state"] in groups[g] and r["verdict"] == "closed" and r["kind"] == "readall"]
        a = agg(rd)
        usd_i = a["usd"] / a["n"] if a["n"] else 0
        lpi = a["lines"] / a["n"] if a["n"] else 0
        n = sum(v for (gg, _), v in left.items() if gg == g)
        body.append([g, ", ".join(f"L{l}: {left[(g, l)]}" for l in "1234567" if left[(g, l)]), n,
                     f"{left_f[(g, True)]} / {left_f[(g, False)]}",
                     f"{n * lpi:.0f}", f"{n * usd_i:.0f}"])
    W(table(["states", "unread rows by layer", "total", "in eras with a find / without", "expected lines (read-all rate)", "expected $"], body))
    # rules
    W("## Rules for dead eras (observed reads replayed in index order)\n")
    body = []
    for g in ("KS+IA+MI+OH", "Nebraska"):
        er = collections.defaultdict(list)
        for r in rows:
            if r["state"] in groups[g] and r["verdict"] == "closed" and r["kind"] not in ("screen", "reread"):
                er[r["era"]].append(r)
        base_n, base_l, base_u = simulate(er.values(), "keep")
        for name, rule, n in (("keep read-all", "keep", None), ("stop", "stop", None), ("monthly layers only", "monthly", None),
                              ("next 4 then stop", "first_n", 4), ("next 8 then stop", "first_n", 8),
                              ("next 12 then stop", "first_n", 12), ("next 20 then stop", "first_n", 20)):
            n_, l_, u_ = simulate(er.values(), rule, n)
            body.append([g, name, n_, f"{base_n - n_} ({pct(base_n - n_, base_n)})", f"{base_u - u_:.0f}", l_,
                         f"{base_l - l_} ({pct(base_l - l_, base_l)})",
                         f"{(base_u - u_) / (base_l - l_):.3f}" if base_l > l_ else "-"])
    W(table(["states", "rule", "issues read", "issues saved", "$ saved", "lines kept", "lines lost",
             "$ saved per line lost"], body))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", default=str(ROOT / "work" / "dead_decades.pkl"), help="scratch: do not commit")
    ap.add_argument("--refresh", action="store_true", help="re-read the queue folder even if the cache exists")
    ap.add_argument("--out", default=str(ROOT / "data" / "markets" / "dead_decades_eras.csv"))
    ap.add_argument("--json", default=str(ROOT / "work" / "dead_decades.json"))
    ap.add_argument("--issues", default=str(ROOT / "work" / "dead_decades_issues.pkl"))
    ap.add_argument("--definition", choices=("reader", "policy", "own"), default="own",
                    help="what counts as a local find: the reader's not-distant reports (as queue.py), those whose "
                         "place passes market_place_lookup.is_local, or only own-town / nearby non-terminal places")
    ap.add_argument("--md", default="", help="write the markdown tables here")
    ap.add_argument("--sample", type=int, default=0, help="print this many random local finds in screen-closed eras")
    ap.add_argument("--seed", type=int, default=20261213)
    a = ap.parse_args()
    cache = Path(a.cache)
    if cache.exists() and not a.refresh:
        D = pickle.loads(cache.read_bytes())
    else:
        D = extract(load_queue())
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(pickle.dumps(D))
    if any(e not in D["ext"] for e in D["sample"]):        # caches from before every era's runs were kept
        q = load_queue()
        src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
        D["ext"] = ext_runs(q, src, D["sample"])
        ids = {t for v in D["ext"].values() for x in v.values() for t in x if t in D["recs"]} - set(D["hk"])
        D["hk"].update(q.haiku_many(src["type"], list(ids)))
        cache.write_bytes(pickle.dumps(D))
    if D.get("place_v") != 2:
        D["place"] = place_facts(load_queue(), D)
        D["place_v"] = 2
        cache.write_bytes(pickle.dumps(D))
    extra = {}
    if a.definition != "reader":       # the CSV also carries the queue's own (reader) verdict and counts
        Dr = with_definition(D, "reader")
        Vr = verdicts(Dr)
        for r in issue_rows(Dr, Vr):
            x = extra.setdefault(r["era"], {"reader_verdict": "", "reader_nonscreen_hits": 0, "reader_nonscreen_lines": 0})
            if r["kind"] not in ("screen", "reread"):
                x["reader_nonscreen_hits"] += r["hit"]
                x["reader_nonscreen_lines"] += r["lines"]
        for e, v in Vr.items():
            extra.setdefault(e, {"reader_verdict": "", "reader_nonscreen_hits": 0, "reader_nonscreen_lines": 0})[
                "reader_verdict"] = "stuck" if v[1] == "stuck" else v[0]
    D = with_definition(D, a.definition)
    V = verdicts(D)
    rows = issue_rows(D, V)
    Path(a.issues).write_bytes(pickle.dumps(rows))
    res = summarise(rows, V, D, a.out, a.json, a.sample, a.seed, extra)
    if a.md:
        Path(a.md).write_text(report(rows, V, D, res))


if __name__ == "__main__":
    main()
