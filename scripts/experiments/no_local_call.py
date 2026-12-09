"""Readers transcribe EVERY market report with its market town as printed; a lookup decides local afterwards.

Owner's point (2026-12-08): local vs distant should not be the reader's job. In the re-run of
`adjudicate_cheap.py`, Sonnet single-shot fell from 196 to 156/225 mainly by calling whole local reports distant
(St. Joseph for White Cloud KS, Toledo IOWA for Tama City). This script
  1. re-scores the stored readings (earlier runs' row diffs in cheap_models_results.json; the re-run texts in
     adjudication_rerun.json) against the ADJUDICATED reference (adjudication.md), with the readers' local/distant
     flag ignored and label splits counted right; lumber list in and out of scope;
  2. runs a no-local-call prompt variant (single-shot, same images/flags as cheap_models.py's `single` arm), with a
     format validator and one automatic retry on invalid output;
  3. scores everything the same way and writes output/cost_tests/no_local_call_results.json.

  python3 scripts/experiments/no_local_call.py run MODEL REP [--par 4]     MODEL opus|sonnet|haiku, REP 1,2,...
  python3 scripts/experiments/no_local_call.py score                        -> no_local_call_results.json
  python3 scripts/experiments/no_local_call.py prompt [ID]                  print the prompt text (no images)

Scoring (per issue):
  - The target is the adjudicated reference's LOCAL rows: the reference rows with the 4 prices the adjudicator gave
    to the readers, plus (lumber in) the 22 Tama City lumber rows.
  - Each reader report (or a table column, via its section) is mapped to a reference report on the same page by box
    overlap and market name. Rows in reports that map to a reference DISTANT report, or to no report at all, are
    "non-local rows": counted, not penalised (the lookup would drop them).
  - Rows in reports mapped to a local report are matched to the target: exact (commodity|grade, price); then the same
    price under a label split differently (adjudicate_cheap.label_split) counts as matched; then same label, other
    price = differ. What is left: missed (target) and extra (reader).
Raw outputs: work/cost_tests/nolocal/ (gitignored); texts are also kept in the results JSON.
"""
import argparse, base64, collections, concurrent.futures as cf, json, re, sys, tempfile, os, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "models"))
import cheap_models as cm  # noqa: E402
import compact_tsv  # noqa: E402
import market_local_test as mlt  # noqa: E402
import openweight_test as ow  # noqa: E402
import adjudicate_cheap as adj  # noqa: E402
import market_place_lookup as mpl  # noqa: E402

KIT = ROOT / "work" / "model_tests" / "market_local" / "combined_prod"
RUNS = ROOT / "work" / "cost_tests" / "nolocal"
OUT = ROOT / "output" / "cost_tests" / "no_local_call_results.json"
IDS = cm.LOCAL_IDS
norm = mlt.norm
LUMBER_ISSUE = adj.LUMBER_ISSUE

# ---------------------------------------------------------------- prompt
# The rules of the commit that wrote cheap_models.md (fe8234a6ab, prefetch_zooms.RULES_BASE: '?' for unclear digits),
# so the only change against the earlier single arm is the local/distant decision.
RULES_NOLOCAL = """Transcribe EVERY market report in one newspaper issue from images that are already fetched.
RULES
- MARKET REPORTS (transcribe ALL of them, from whatever town): prices for farm produce, live stock, grain, hay, wood, \
hides, wool, poultry, dairy and the like, from ANY market: the paper's own town, nearby towns, or big cities \
(Chicago, New York, St. Louis, Liverpool...). "Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly \
by...", "Prices paid for produce", a dealer's buying list set as a table, a stock-yard report, a city market \
telegram, a short item like "Butter sold Saturday at 20 cents".
- Do NOT decide whether a market is local or distant: a later step does that from the place name. Write M in the \
third field of every R line.
- market_place: the market town exactly as printed for that report (in its heading, dateline or text), with any \
state printed beside it ("St. Joseph", "Toledo", "Chicago", "Cedar Rapids, Iowa"); empty if the report names no town. \
A table with one price column per town is one R line per column (same bbox), each with its own town and rows.
- NOT market reports (skip; mention in N only if close): most images. Store retail ads, articles, tax valuation \
lists, prize lists, crop yields, crop statistics, feed-value tables.
- Transcribe exactly what is printed; NEVER infer. An unclear character is ? in price_text (legible 0 if the row is \
mostly unreadable). A wrong number is worse than a missing one.
- One row per printed price. "Wheat ... 60@65" is one row with a range; buying and selling columns are two rows \
(side b / s; u if not said). Repeat the commodity on every grade line ("Hogs", grade "heavy"; "Hogs", grade "light").
- bbox: page fractions (0-1, origin top left) read from the image's edge ticks to about 0.01, x0 < x1 and y0 < y1; it \
encloses the heading and every line. Images are labelled with their page box; an overview shows the whole page."""

SPEC_NOLOCAL = """OUTPUT: reply with ONLY these lines (no code fences, no commentary), plain text, one record per \
line, fields separated by a TAB, an empty field = not printed. Lines:
P<TAB><page_seq of every image, space separated>
R<TAB>page_seq<TAB>x0 y0 x1 y1<TAB>M<TAB>heading<TAB>market_place<TAB>date_text<TAB>source_text<TAB>note
then, under EVERY R line, one line per price row (a report with no readable price gets no R line):
<TAB>section<TAB>commodity_text<TAB>grade_text<TAB>price_text<TAB>per_text<TAB>side b/s/u (buying/selling/unspecified)<TAB>legible 1/0
N<TAB>notes (anything odd; omit the line if none)
Example:
P\t3 6
R\t3\t0.06 0.70 0.18 0.84\tM\tOSKALOOSA MARKETS.\tOskaloosa\tCorrected Wednesday\t\t
\t\tWheat\tNo. 2\t60@65\tper bu\tb\t1
R\t6\t0.5 0.1 0.7 0.3\tM\tCHICAGO GRAIN\tChicago\t\t\t
\t\tWheat\tNo. 2 spring\t79½@80\t\tu\t1
An issue with no market report: only the P line (and N if useful)."""

TAIL = "Look at every image, then reply with the compact lines for this issue and nothing else."
RETRY = ("Your reply above failed the format check:\n{errs}\nReply again with the COMPLETE corrected lines for this "
         "issue, in the same format, and nothing else.")


def parts(tid):
    zs = json.load(open(KIT / tid / "zooms.json"))
    head = RULES_NOLOCAL + "\n" + SPEC_NOLOCAL + \
        f"\n\nISSUE {tid}\nIMAGES (attached below in this order; page_seq, page_id, page box shown):"
    lines, imgs = [head], []
    for k, z in enumerate(zs, 1):
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        lines.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}")
        imgs.append((f"image {k}: page {z['page_seq']}, box {z['box']}", z["path"]))
    return "\n".join(lines), imgs


def content(tid):
    head, imgs = parts(tid)
    c = [{"type": "text", "text": head}]
    for label, p in imgs:
        c += [{"type": "text", "text": label},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(open(p, "rb").read()).decode()}}]
    c.append({"type": "text", "text": TAIL})
    return c


# ---------------------------------------------------------------- validator (validate_local.py's checks, in process)
def validate(text, tid):
    """[] if the reply is a valid file, else the list of problems (as feeder.py finish would send back)."""
    t = cm.strip_conf(ow.clean(text or ""))[0]
    try:
        got = compact_tsv.parse(t, tid)
    except ValueError as e:
        return [str(e)], None
    P = json.load(open(KIT / tid / "params.json"))
    seqs = {p["page_seq"] for p in P["pages"]}
    errs = []
    for i, r in enumerate(got["reports"]):
        w = f"R line {i + 1} ({r.get('market_place') or r.get('heading') or ''})"
        if r["page_seq"] not in seqs:
            errs.append(f"{w}: page_seq {r['page_seq']} is not a page of this issue")
        b = r["bbox"]
        if not (len(b) == 4 and all(0 <= v <= 1 for v in b) and b[0] < b[2] and b[1] < b[3]):
            errs.append(f"{w}: bbox must be x0 y0 x1 y1 page fractions with x0 < x1 and y0 < y1")
        if not r["rows"] and not r["distant"]:     # (old-format replies: distant reports carry no rows)
            errs.append(f"{w}: a report needs at least one price row (leave out reports with no readable price)")
        for j, x in enumerate(r["rows"]):
            if not x.get("commodity_text") or not x.get("price_text"):
                errs.append(f"{w} row {j + 1}: commodity_text and price_text are required")
    return errs, got


# ---------------------------------------------------------------- running
def run_one(model, rep, tid):
    A = RUNS / f"{model}_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists() and json.load(open(out)).get("done"):
        return tid, "cached"
    c = content(tid)
    cmd, cwd = cm.single_cmd("local", model)
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
    rec = cm.claude(cmd, cwd, A / f"{tid}.jsonl", stdin=msg)
    rec["first_text"] = rec.get("text")
    errs, _ = validate(rec.get("text"), tid)
    rec["first_errors"] = errs
    cost = rec.get("cost") or 0
    if errs:    # one automatic retry: images + the invalid reply + the problems
        c2 = c + [{"type": "text", "text": "Your earlier reply:\n----\n" + (rec.get("text") or "").strip() + "\n----\n"
                   + RETRY.format(errs="\n".join("- " + e for e in errs[:20]))}]
        msg2 = json.dumps({"type": "user", "message": {"role": "user", "content": c2}}) + "\n"
        rec2 = cm.claude(cmd, cwd, A / f"{tid}.retry.jsonl", stdin=msg2)
        errs2, _ = validate(rec2.get("text"), tid)
        rec.update(retry_cost=rec2.get("cost") or 0, text=rec2.get("text"), retry_errors=errs2,
                   retry_served=rec2.get("served"))
        cost += rec2.get("cost") or 0
    rec.update(model=model, rep=rep, id=tid, total_cost=cost, done=True, retried=bool(errs),
               invalid=bool(validate(rec.get("text"), tid)[0]))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${cost:.4f} retried={bool(errs)} invalid={rec['invalid']} served={rec.get('served')}"


def run(a):
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, s in ex.map(lambda t: run_one(a.model, a.rep, t), a.only or IDS):
            print(a.model, a.rep, tid, s, flush=True)


# ---------------------------------------------------------------- adjudicated reference
def adjudicated():
    """issue -> list of target rows {key, val, rep} (rep = index of the reference report, or 'lumber')."""
    D = json.load(open(adj.W / "items.json"))
    A = adj.load_answers(D)
    T = {}
    for tid in IDS:
        ref = json.load(open(mlt.REF / f"{tid}.json"))
        T[tid] = [dict(key=norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")),
                       val=norm(w.get("price_text")), rep=ri)
                  for ri, r in enumerate(ref["reports"]) if not r.get("distant") for w in r["rows"]]
    changes = []
    for q in D["questions"]:
        a = A.get(q["qid"])
        if not a:
            continue
        who, v = adj.verdict(q, a)
        tid = q["issue"]
        if q["kind"] in ("differ", "missed", "label_differ"):
            if who == "alt" and q["kind"] == "differ":
                for w in T[tid]:
                    if w["key"] == q["key"] and w["val"] == q["ref_norm"]:
                        w["val"] = q["alt_norm"]
                        changes.append((tid, q["key"], q["ref_norm"], q["alt_norm"]))
                        break
        elif q["kind"] == "extra" and who == "alt":
            T[tid].append(dict(key=q["key"], val=q["alt_norm"], rep="lumber"))
    return T, changes


# ---------------------------------------------------------------- reader rows
def reports_of(text, tid):
    """parse a reply (strict: as written, code fences and the confidence line removed). None if unreadable."""
    t = cm.strip_conf(ow.clean(text or ""))[0]
    try:
        return compact_tsv.parse(t, tid)["reports"]
    except ValueError:
        return None


def place(s):
    s = (s or "").lower().replace("saint", "st")
    s = re.split(r"[,(]", s)[0]
    return re.sub(r"[^a-z]", "", s)


def overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    m = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return ix * iy / m if m > 0 else 0


LUMBER_BOX = None


def ref_reports(tid, lumber):
    ref = json.load(open(mlt.REF / f"{tid}.json"))
    out = [dict(i=i, page=r["page_seq"], bbox=r["bbox"], place=place(r.get("market_place")),
                kind="distant" if r.get("distant") else "local") for i, r in enumerate(ref["reports"])]
    if tid == LUMBER_ISSUE:
        out.append(dict(i="lumber", page=3, bbox=lumber_box(), place="tamacity", kind="local" if lumber else "out"))
    return out


def lumber_box():
    global LUMBER_BOX
    if LUMBER_BOX is None:
        LUMBER_BOX = [0.37, 0.12, 0.49, 0.40]   # fallback
        rr = json.load(open(ROOT / "output" / "cost_tests" / "adjudication_rerun.json"))["single:sonnet"][LUMBER_ISSUE]
        for r in reports_of(rr["text"], LUMBER_ISSUE) or []:
            if "tama" in place(r.get("market_place")) or "lumber" in (r.get("heading") or "").lower():
                LUMBER_BOX = r["bbox"]
    return LUMBER_BOX


def map_report(r, refs, section=None):
    """the reference report a reader report (or table column) is, or None. By name on the same page first (a
    wrong page_seq still finds its report by name anywhere in the issue), then by box overlap."""
    same = [x for x in refs if x["page"] == r["page_seq"]]
    cand = [x for x in same if len(r["bbox"]) == 4 and overlap(r["bbox"], x["bbox"]) >= 0.25]
    for nm in (place(section), place(r.get("market_place"))):
        if not nm:
            continue
        for pool in (cand, same, refs):
            hit = [x for x in pool if x["place"] and (x["place"].startswith(nm) or nm.startswith(x["place"]))]
            if hit:
                return max(hit, key=lambda x: overlap(r["bbox"], x["bbox"]) if len(r["bbox"]) == 4 and
                           x["page"] == r["page_seq"] else 0)
    if cand:
        return max(cand, key=lambda x: overlap(r["bbox"], x["bbox"]))
    return None


LOOKUP = None


def reader_rows(reports, tid, lumber, by="oracle"):
    """rows of a parsed reply -> list of {key, val, bucket: local|nonlocal|out, place}.
    by="oracle": local = the report maps to a reference local report (box/name); by="lookup": local = the market
    place lookup says so (market_place_lookup.is_local), the proposed pipeline. The lumber list is mapped either way."""
    global LOOKUP
    refs = ref_reports(tid, lumber)
    rows = []
    for r in reports:
        if by == "lookup":
            if LOOKUP is None:
                LOOKUP = mpl.Lookup()
            c = LOOKUP.classify(r.get("market_place"), mpl.lccn_of(tid), r.get("heading"))
        for w in r["rows"]:
            m = map_report(r, refs, w.get("section"))
            if by == "lookup" and not (m and m["i"] == "lumber"):
                b = "local" if mpl.is_local(c["cls"]) and not r.get("distant") else "nonlocal"
            else:
                b = "nonlocal" if m is None or m["kind"] == "distant" else m["kind"]
            rows.append(dict(key=norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")),
                             val=norm(w.get("price_text")), bucket=b, place=r.get("market_place"),
                             flag="D" if r.get("distant") else "L", raw=w.get("price_text"),
                             label=adj.label_of(w), page=r["page_seq"]))
    return rows


PER = re.compile(r"per(pound|lb|bushel|bu|gallon|gal|m|doz|dozen|barrel|bbl|100|hundred|cwt|ton|head|pair|keg|kg|box|"
                 r"sack|bag|cord|load|ft|foot|feet|yard|yd)\w*$")


def canon_label(k):
    """label without the field split and a trailing per-unit phrase put into the grade (`sugar|perpoundcuba`)"""
    c, _, g = k.partition("|")
    g = re.sub(r"^per(pound|lb|bushel|bu|gallon|gal|doz|dozen|barrel|bbl|100|cwt|ton|head)", "", g)
    return PER.sub("", c + g)


def label_same(a, b):
    """adjudicate_cheap.label_split, plus a label that only adds a leading word (the section put in commodity:
    `lumber|fencing` vs `fencing|`)"""
    if adj.label_split(a, b):
        return True
    x, y = canon_label(a), canon_label(b)
    if x == y or adj.label_split(x, y):
        return True
    return min(len(x), len(y)) >= 4 and (x.endswith(y) or y.endswith(x))


def score_rows(target, rows):
    T = [dict(t) for t in target]
    M = [dict(w) for w in rows if w["bucket"] == "local"]
    used_t, used_m = set(), set()

    def pair(cond):
        n = 0
        for i, m in enumerate(M):
            if i in used_m:
                continue
            for j, t in enumerate(T):
                if j not in used_t and cond(t, m):
                    used_t.add(j); used_m.add(i); n += 1
                    break
        return n
    exact = pair(lambda t, m: t["key"] == m["key"] and t["val"] == m["val"])
    lab = pair(lambda t, m: t["val"] == m["val"] and label_same(t["key"], m["key"]))
    differ = pair(lambda t, m: t["key"] == m["key"])
    missed = [T[j] for j in range(len(T)) if j not in used_t]
    extra = [M[i] for i in range(len(M)) if i not in used_m]
    non = [w for w in rows if w["bucket"] == "nonlocal"]
    # diagnostic: target rows left unmatched that a non-local row would match exactly (a mapping error)
    nonm = collections.Counter((w["key"], w["val"]) for w in non)
    rescue = sum(1 for t in missed if nonm[(t["key"], t["val"])] > 0)
    return dict(target=len(T), matched=exact + lab, exact=exact, label_split=lab, differ=differ,
                missed=len(missed), extra=len(extra), nonlocal_rows=len(non),
                out_of_scope_rows=sum(1 for w in rows if w["bucket"] == "out"),
                reader_flag_distant_rows=sum(1 for w in rows if w["flag"] == "D"), map_rescue=rescue,
                missed_rows=[(t["key"], t["val"]) for t in missed], extra_rows=[(m["key"], m["val"]) for m in extra])


def score_text(text, tid, target, lumber, by="oracle"):
    """an invalid file scores nothing (production would reject it); its rows are still scored as `if_valid`"""
    reps = reports_of(text, tid)
    errs = validate(text, tid)[0] if text else ["empty"]
    if reps is None:
        return dict(target=len(target), matched=0, missed=len(target), invalid=True, errors=errs)
    s = score_rows(target, reader_rows(reps, tid, lumber, by))
    s["reports"] = len(reps)
    if errs:
        s = dict(target=len(target), matched=0, missed=len(target), invalid=True, errors=errs,
                 if_valid={k: s[k] for k in ("matched", "differ", "missed", "extra", "nonlocal_rows")})
    else:
        s["invalid"] = False
    return s


# ---------------------------------------------------------------- earlier runs: only row diffs are stored
def rows_from_diffs(tid, item, lumber):
    """the reader's local rows rebuilt from the stored diffs: reference local rows - missed + extra (repaired text).
    Distant-flagged reports carried no rows under the old rules, so nothing more can be recovered."""
    rep = item["repaired"] if isinstance(item["repaired"], dict) else eval(item["repaired"])
    if rep.get("invalid"):
        return None
    diffs = item["diffs"] if isinstance(item["diffs"], list) else eval(item["diffs"])
    R = collections.Counter(mlt.rows_of(json.load(open(mlt.REF / f"{tid}.json"))))
    miss = collections.Counter((k, p) for k, p, q in diffs if p is not None)
    ext = collections.Counter((k, q) for k, p, q in diffs if q is not None)
    G = (R - miss) + ext
    lum = {(t["key"], t["val"]) for t in ADJ[tid] if t["rep"] == "lumber"} if tid == LUMBER_ISSUE else set()
    out = []
    for (k, v), n in G.items():
        for _ in range(n):
            b = "out" if (not lumber and (k, v) in lum) else "local"
            out.append(dict(key=k, val=v, bucket=b, place=None, flag="L"))
    return out


ADJ = None


def target_of(tid, lumber):
    return [t for t in ADJ[tid] if lumber or t["rep"] != "lumber"]


def tot(per):
    keys = ("target", "matched", "exact", "label_split", "differ", "missed", "extra", "nonlocal_rows",
            "out_of_scope_rows", "reader_flag_distant_rows", "map_rescue")
    t = {k: sum(p.get(k, 0) for p in per.values()) for k in keys}
    t["invalid_files"] = sum(1 for p in per.values() if p.get("invalid"))
    return t


def score(a):
    global ADJ
    ADJ, changes = adjudicated()
    res = json.load(open(cm.RESULTS_JSON))["arms"]
    rerun = json.load(open(ROOT / "output" / "cost_tests" / "adjudication_rerun.json"))
    R = dict(adjudicated_changes=changes, arms={})
    for lumber in (True, False):
        L = "lumber_in" if lumber else "lumber_out"
        # earlier runs (diffs)
        for name, arm in (("Sonnet single (earlier run)", "local/single_sonnet"),
                          ("Opus lean (earlier production run)", "local/prior_opus"),
                          ("Haiku single (earlier run)", "local/single_haiku"),
                          ("Opus single (earlier run)", "local/single_opus")):
            per, cost = {}, 0
            for tid in IDS:
                it = res[arm]["items"][tid]
                rows = rows_from_diffs(tid, it, lumber)
                tg = target_of(tid, lumber)
                per[tid] = dict(target=len(tg), matched=0, invalid=True) if rows is None else \
                    dict(score_rows(tg, rows), invalid=False)
                cost += float(it.get("cost") or 0)
            R["arms"].setdefault(name, {})[L] = dict(totals=tot(per), per_issue=per)
            R["arms"][name]["cost_per_issue"] = cost / len(IDS)
            R["arms"][name]["source"] = f"cheap_models_results.json {arm} (row diffs)"
        # re-runs (texts)
        for name, k in (("Sonnet single (re-run)", "single:sonnet"), ("Opus lean (re-run)", "lean:opus")):
            per, cost = {}, 0
            for tid in IDS:
                d = rerun[k][tid]
                per[tid] = score_text(d["text"], tid, target_of(tid, lumber), lumber)
                cost += d["cost"]
            R["arms"].setdefault(name, {})[L] = dict(totals=tot(per), per_issue=per)
            R["arms"][name]["cost_per_issue"] = cost / len(IDS)
            R["arms"][name]["source"] = f"adjudication_rerun.json {k} (texts)"
        # no-local-call runs
        for A in sorted(RUNS.glob("*_r*")):
            recs = {t: json.load(open(A / f"{t}.json")) for t in IDS if (A / f"{t}.json").exists()}
            if len(recs) < len(IDS):
                continue
            model, rep = A.name.split("_r")
            name = f"{model.capitalize()} single, no local call, run {rep}"
            per = {t: score_text(r["text"], t, target_of(t, lumber), lumber) for t, r in recs.items()}
            for t, r in recs.items():
                per[t]["retried"] = r["retried"]
                per[t]["first_errors"] = r["first_errors"]
            perl = {t: score_text(r["text"], t, target_of(t, lumber), lumber, "lookup") for t, r in recs.items()}
            R["arms"].setdefault(name, {})[L] = dict(totals=tot(per), per_issue=per)
            R["arms"][name][L + "_lookup"] = dict(totals=tot(perl), per_issue=perl)
            R["arms"][name].update(
                cost_per_issue=sum(r["total_cost"] for r in recs.values()) / len(IDS),
                retries=sum(r["retried"] for r in recs.values()), model=model, rep=int(rep),
                served=sorted({s for r in recs.values() for s in (r.get("served") or [])}),
                source=f"work/cost_tests/nolocal/{A.name}",
                texts={t: r["text"] for t, r in recs.items()},
                first_texts={t: r["first_text"] for t, r in recs.items() if r["retried"]})
    R["meta"] = dict(prompt=RULES_NOLOCAL + "\n" + SPEC_NOLOCAL, retry=RETRY, ids=IDS,
                     command=" ".join(cm.single_cmd("local", "<MODEL>")[0]))
    json.dump(R, open(OUT, "w"), indent=1, ensure_ascii=False)
    for name, v in R["arms"].items():
        for L in ("lumber_in", "lumber_out", "lumber_in_lookup", "lumber_out_lookup"):
            if L not in v:
                continue
            t = v[L]["totals"]
            print(f"{name:45} {L:17} {t['matched']}/{t['target']} differ {t['differ']} missed {t['missed']} "
                  f"extra {t['extra']} nonlocal {t['nonlocal_rows']} out {t['out_of_scope_rows']} "
                  f"inv {t['invalid_files']} rescue {t['map_rescue']} ${v['cost_per_issue']:.4f}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("model"); r.add_argument("rep", type=int)
    r.add_argument("--par", type=int, default=4); r.add_argument("--only", nargs="*")
    sp.add_parser("score")
    p = sp.add_parser("prompt"); p.add_argument("id", nargs="?", default=IDS[0])
    a = ap.parse_args()
    if a.cmd == "run":
        run(a)
    elif a.cmd == "score":
        score(a)
    else:
        print(parts(a.id)[0] + "\n" + TAIL)


if __name__ == "__main__":
    main()
