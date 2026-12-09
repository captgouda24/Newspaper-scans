"""The 13-issue market_local test under the ALL-MARKETS rules (market_local/v2, notes/all_markets.md).

Readers transcribe every market report with its market place, except wire reports of the big exchanges; zooms are
padded 0.10 above the pre-located region (prefetch_zooms.PAD_UP); compact_tsv.parse repairs a bbox written as four
fields, swapped corners or percentages before the format check. Scoring follows scripts/experiments/no_local_call.py
(adjudicated reference, label splits forgiven, an invalid file scores 0), with the rows of other places counted
separately.

  python3 scripts/experiments/all_markets_test.py prep                     zooms with the new padding -> work/cost_tests/allmk/kit
  python3 scripts/experiments/all_markets_test.py run sonnet_single REP [--par 4]
  python3 scripts/experiments/all_markets_test.py run opus_lean REP [--par 3]
  python3 scripts/experiments/all_markets_test.py score                    -> output/cost_tests/all_markets_results.json
  python3 scripts/experiments/all_markets_test.py prompt [ID]              the single-shot prompt text (no images)

Arms:
  sonnet_single  one `claude -p` call per issue, all pre-fetched images in one message, no tools (cheap_models.py's
                 `single` arm); the reply is checked as feeder.py finish would (after the repair) and, if invalid,
                 sent back once with the problems (no_local_call.py's retry)
  opus_lean      the production lane (scripts/lanes.py's claude flags, prefetch_zooms.reader_prompt with out="tsv");
                 it may fetch more zooms; its issue.tsv is repaired and checked, no retry (counted invalid)
Inputs: the 13 issues of work/model_tests/market_local/combined_prod (params, regions, ALTO), zooms fetched again with
the new padding. Reference: output/cost_tests/adjudicated_reference.json (exported from the adjudication, 225 local
rows + 22 Tama City lumber rows) and output/market_local_model_test_reference/ (report boxes and places).
Raw outputs: work/cost_tests/allmk/runs/ (gitignored); texts are kept in the results JSON.
"""
import argparse, base64, collections, concurrent.futures as cf, json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "experiments"), str(ROOT / "scripts" / "markets"), str(ROOT / "scripts" / "models")]
import cheap_models as cm  # noqa: E402
import compact_tsv  # noqa: E402
import market_place_lookup as mpl  # noqa: E402
import no_local_call as nl  # noqa: E402
import openweight_test as ow  # noqa: E402
import prefetch_zooms as pz  # noqa: E402

SRC = ROOT / "work" / "model_tests" / "market_local" / "combined_prod"
BASE = ROOT / "work" / "cost_tests" / "allmk"
KIT = BASE / "kit"
RUNS = BASE / "runs"
OUT = ROOT / "output" / "cost_tests" / "all_markets_results.json"
REFJ = ROOT / "output" / "cost_tests" / "adjudicated_reference.json"
IDS = nl.IDS

SPEC_REPLY = compact_tsv.SPEC.replace("OUTPUT: write issue.tsv (path below), plain text,",
                                      "OUTPUT: reply with ONLY these lines (no code fences, no commentary), plain text,")
TAIL = "Look at every image, then reply with the compact lines for this issue and nothing else."


# ---------------------------------------------------------------- inputs
def prep(a):
    """copy the kit's issues (params, regions, ALTO, seed issue.json) and fetch the zooms with the current padding"""
    src = Path(a.src) if a.src else SRC
    KIT.mkdir(parents=True, exist_ok=True)
    for tid in IDS:
        W = KIT / tid
        if not (W / "zooms.json").exists():
            if W.exists():
                shutil.rmtree(W)
            shutil.copytree(src / tid, W, ignore=shutil.ignore_patterns("zoom*.jpg", "overview.jpg", "zooms.json"))
        z = pz.prefetch(str(W / "params.json"), str(W))
        print(tid, None if z is None else [(x["page_seq"], x["box"]) for x in z], flush=True)


def zooms(tid, W=None):
    return json.load(open((W or KIT / tid) / "zooms.json"))


def single_parts(tid):
    W = KIT / tid
    head = (pz.RULES_BASE + "\n" + SPEC_REPLY + f"\n\nISSUE {tid}\n" +
            "".join(x + "\n" for x in pz.paper_lines(str(W / "params.json"))) +
            "IMAGES (attached below in this order; page_seq, page_id, page box shown):")
    lines, imgs = [head], []
    for k, z in enumerate(zooms(tid), 1):
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        lines.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}")
        imgs.append((f"image {k}: page {z['page_seq']}, box {z['box']}", z["path"]))
    return "\n".join(lines), imgs


def single_content(tid):
    head, imgs = single_parts(tid)
    c = [{"type": "text", "text": head}]
    for label, p in imgs:
        c += [{"type": "text", "text": label},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(open(p, "rb").read()).decode()}}]
    c.append({"type": "text", "text": TAIL})
    return c


# ---------------------------------------------------------------- format check (feeder.py finish: repair, then validate_local.py)
def raw_issues(text):
    """what the repair had to fix in the raw text (counted, not penalised)"""
    n4 = inv = 0
    for line in (text or "").splitlines():
        f = line.split("\t")
        if f[0].strip().upper() == "R" and len(f) > 6:
            if len(compact_tsv._nums(f[2])) == 1 and all(compact_tsv._NUM.match(x) for x in f[3:6]):
                n4 += 1
            else:
                v = compact_tsv._nums(f[2])
                if len(v) == 4 and (v[0] > v[2] or v[1] > v[3]):
                    inv += 1
    return dict(bbox_4_fields=n4, bbox_swapped=inv)


def check(text, tid):
    """([problems], parsed dict or None): the checks of validate_local.py on the converted reading"""
    t = cm.strip_conf(ow.clean(text or ""))[0]
    try:
        got = compact_tsv.parse(t, tid)
    except ValueError as e:
        return [str(e)], None
    compact_tsv.repair(got)
    seqs = {p["page_seq"] for p in json.load(open(KIT / tid / "params.json"))["pages"]}
    errs = []
    for i, r in enumerate(got["reports"]):
        w = f"R line {i + 1} ({r.get('market_place') or r.get('heading') or ''})"
        if r["page_seq"] not in seqs:
            errs.append(f"{w}: page_seq {r['page_seq']} is not a page of this issue")
        b = r["bbox"]
        if not (len(b) == 4 and all(0 <= v <= 1 for v in b) and b[0] < b[2] and b[1] < b[3]):
            errs.append(f"{w}: bbox must be x0 y0 x1 y1 page fractions with x0 < x1 and y0 < y1")
        if r["distant"] and r["rows"]:
            errs.append(f"{w}: a W (wire) report gets no rows")
        if not r["distant"] and not r["rows"]:
            errs.append(f"{w}: an M report needs at least one price row (leave out reports with no readable price)")
        for j, x in enumerate(r["rows"]):
            if not x.get("commodity_text") or not x.get("price_text"):
                errs.append(f"{w} row {j + 1}: commodity_text and price_text are required")
    return errs, got


# ---------------------------------------------------------------- running
def run_single(model, rep, tid):
    A = RUNS / f"{model}_single_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists() and json.load(open(out)).get("done"):
        return tid, "cached"
    c = single_content(tid)
    cmd, cwd = cm.single_cmd("local", model)
    rec = cm.claude(cmd, cwd, A / f"{tid}.jsonl", stdin=json.dumps(
        {"type": "user", "message": {"role": "user", "content": c}}) + "\n")
    rec["first_text"] = rec.get("text")
    errs, _ = check(rec.get("text"), tid)
    rec["first_errors"] = errs
    cost = rec.get("cost") or 0
    if errs:
        c2 = c + [{"type": "text", "text": "Your earlier reply:\n----\n" + (rec.get("text") or "").strip() + "\n----\n"
                   + nl.RETRY.format(errs="\n".join("- " + e for e in errs[:20]))}]
        rec2 = cm.claude(cmd, cwd, A / f"{tid}.retry.jsonl", stdin=json.dumps(
            {"type": "user", "message": {"role": "user", "content": c2}}) + "\n")
        rec.update(text=rec2.get("text"), retry_cost=rec2.get("cost") or 0, retry_errors=check(rec2.get("text"), tid)[0])
        cost += rec2.get("cost") or 0
    rec.update(model=model, rep=rep, id=tid, total_cost=cost, done=True, retried=bool(errs),
               invalid=bool(check(rec.get("text"), tid)[0]), repaired=raw_issues(rec.get("text")))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${cost:.4f} retried={bool(errs)} invalid={rec['invalid']} served={rec.get('served')}"


def run_lean(model, rep, tid):
    A = RUNS / f"{model}_lean_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists() and json.load(open(out)).get("done"):
        return tid, "cached"
    W = A / tid
    if W.exists():
        shutil.rmtree(W)
    shutil.copytree(KIT / tid, W)
    zs = [dict(z, path=z["path"].replace(str(KIT / tid), str(W))) for z in zooms(tid)]
    json.dump(zs, open(W / "zooms.json", "w"), indent=1)
    (W / "out").mkdir(exist_ok=True)
    seed = json.load(open(W / "out" / "issue.json")) if (W / "out" / "issue.json").exists() else {}
    json.dump({"schema": compact_tsv.SCHEMA, "issue": tid, "pages_checked": [], "reports": [],
               "screen": seed.get("screen"), "notes": None}, open(W / "out" / "issue.json", "w"))
    p = pz.reader_prompt(tid, str(W / "params.json"), str(W), zs, out="tsv")
    (A / f"{tid}.prompt.txt").write_text(p)
    c, cwd = cm.lean_cmd("local", model, p)
    rec = cm.claude(c, cwd, A / f"{tid}.jsonl")
    f = W / compact_tsv.TSV_NAME
    rec["text"] = f.read_text() if f.exists() else ""
    errs, _ = check(rec["text"], tid)
    rec.update(model=model, rep=rep, id=tid, total_cost=rec.get("cost") or 0, done=True, retried=False,
               first_errors=errs, invalid=bool(errs), repaired=raw_issues(rec["text"]),
               extra_zooms=len(list(W.glob("pages/*/zoom*.jpg"))) - len(zs))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${rec['total_cost']:.4f} invalid={rec['invalid']} extra_zooms={rec['extra_zooms']} turns={rec.get('turns')}"


def run(a):
    model, kind = a.arm.split("_")
    fn = run_single if kind == "single" else run_lean
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, s in ex.map(lambda t: fn(model, a.rep, t), a.only or IDS):
            print(a.arm, a.rep, tid, s, flush=True)


# ---------------------------------------------------------------- scoring
L = None


def table_column(r, reports):
    """a report sharing its box with a report of another place on the same page: a column of a comparison table"""
    return any(o is not r and o["page_seq"] == r["page_seq"] and len(o["bbox"]) == 4 and len(r["bbox"]) == 4 and
               nl.overlap(o["bbox"], r["bbox"]) >= 0.6 and nl.place(o.get("market_place")) != nl.place(r.get("market_place"))
               for o in reports)


def wire_name(mp):
    k = mpl.key(mpl.Lookup.split_state(mp or "")[0])
    for c in list(mpl.WIRE) + list(mpl.WIRE_FOREIGN):
        if k == mpl.key(c):
            return c
    return None


def canon(v):
    """digits, fractions and '?' only (scripts/experiments/two_readers.py on claude/adjudicate-cheap): 2.75 = 2 75;
    30@35 = 30 to 35 = 30-35; a [bracketed] best-reading digit counts as that digit"""
    return re.sub(r"[^0-9/?]", "", v or "")


def score_rows(target, rows):
    """no_local_call.score_rows (strict: same price text after norm, label splits forgiven), then a canonical pass:
    the same digits under another separator or spacing ('1 05@1 10' for '1 05 to 1 10') count as matched_canonical"""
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
    lab = pair(lambda t, m: t["val"] == m["val"] and nl.label_same(t["key"], m["key"]))
    can = pair(lambda t, m: canon(t["val"]) == canon(m["val"]) and nl.label_same(t["key"], m["key"]))
    dif = []
    for i, m in enumerate(M):
        if i in used_m:
            continue
        for j, t in enumerate(T):
            if j not in used_t and nl.label_same(t["key"], m["key"]):
                used_t.add(j); used_m.add(i); dif.append((t["key"], t["val"], m["val"]))
                break
    missed = [(T[j]["key"], T[j]["val"]) for j in range(len(T)) if j not in used_t]
    extra = [(M[i]["key"], M[i]["val"]) for i in range(len(M)) if i not in used_m]
    return dict(matched=exact + lab, matched_canonical=exact + lab + can, differ=len(dif), differ_rows=dif,
                missed=len(missed), extra=len(extra), missed_rows=missed, extra_rows=extra)


def score_issue(text, tid, lumber):
    target = nl.target_of(tid, lumber)
    errs, got = check(text, tid) if text else (["empty"], None)
    res = dict(target=len(target))
    if got is None or errs:
        return dict(res, matched=0, missed=len(target), invalid=True, errors=errs)
    reps = got["reports"]
    lccn = mpl.lccn_of(tid)
    rows = nl.reader_rows(reps, tid, lumber, "oracle")
    s = score_rows(target, rows)
    # target rows by the tier of their reference report's place (home vs other places)
    ref = json.load(open(nl.mlt.REF / f"{tid}.json"))["reports"]
    grp = collections.Counter()
    miss = collections.Counter([tuple(x) for x in s["missed_rows"]] + [(k, v) for k, v, _ in s["differ_rows"]])
    tgt_tier = {}
    for t in target:
        tr = "home" if t["rep"] == "lumber" else mpl.resolve(ref[t["rep"]].get("market_place"), lccn, L=L)["tier"]
        tgt_tier.setdefault(tr, []).append(t)
    for tr, ts in tgt_tier.items():
        n_miss = 0
        for t in ts:
            if miss[(t["key"], t["val"])] > 0:
                miss[(t["key"], t["val"])] -= 1
                n_miss += 1
        grp[tr] = (len(ts) - n_miss, len(ts))
    # rows outside the reference's local reports: by tier of their own report's place
    new = collections.Counter()
    places = collections.Counter()
    wire_leak = collections.Counter()
    k = 0
    for r in reps:
        n = len(r["rows"])
        rr = rows[k:k + n]
        k += n
        nonloc = sum(1 for w in rr if w["bucket"] == "nonlocal")
        if not nonloc:
            continue
        pl = mpl.resolve(r.get("market_place"), lccn, r.get("heading"), L)
        col = table_column(r, reps)
        cat = pl["tier"] + (" (table column)" if col else "")
        new[cat] += nonloc
        places[f"{r.get('market_place')} [{cat}, {pl.get('miles')} mi]"] += nonloc
        wn = wire_name(r.get("market_place"))
        if wn and pl["tier"] == "terminal" and not col:
            wire_leak[wn] += nonloc
    wire_noted = [r.get("market_place") or r.get("heading") for r in reps if r["distant"]]
    lost_local = []
    refs = nl.ref_reports(tid, lumber)
    for r in reps:
        if r["distant"]:
            m = nl.map_report(r, refs)
            if m and m["kind"] == "local":
                lost_local.append(r.get("market_place") or r.get("heading"))
    return dict(res, matched=s["matched"], matched_canonical=s["matched_canonical"], differ=s["differ"],
                missed=s["missed"], extra=s["extra"], missed_rows=s["missed_rows"], extra_rows=s["extra_rows"],
                differ_rows=s["differ_rows"], invalid=False,
                by_target_tier={k: list(v) for k, v in grp.items()}, other_rows=dict(new), other_places=dict(places),
                wire_rows_transcribed=dict(wire_leak), wire_reports_noted=wire_noted,
                reference_local_reports_flagged_wire=lost_local, reports=len(reps))


def tot(per):
    t = {k: sum(p.get(k, 0) for p in per.values()) for k in ("target", "matched", "matched_canonical", "differ", "missed", "extra")}
    t["invalid_files"] = sum(1 for p in per.values() if p.get("invalid"))
    bt = collections.defaultdict(lambda: [0, 0])
    oth, wl = collections.Counter(), collections.Counter()
    for p in per.values():
        for k, (m, n) in (p.get("by_target_tier") or {}).items():
            bt[k][0] += m
            bt[k][1] += n
        oth.update(p.get("other_rows") or {})
        wl.update(p.get("wire_rows_transcribed") or {})
    t.update(by_target_tier=dict(bt), other_rows=dict(oth), wire_rows_transcribed=dict(wl),
             wire_reports_noted=sum(len(p.get("wire_reports_noted") or []) for p in per.values()),
             reference_local_reports_flagged_wire=sum(len(p.get("reference_local_reports_flagged_wire") or [])
                                                      for p in per.values()))
    return t


def score(a):
    global L
    L = mpl.Lookup()
    R = json.load(open(REFJ))
    nl.ADJ, nl.LUMBER_BOX = R["targets"], R["lumber_box"]
    out = dict(meta=dict(rules_version=pz.RULES_VERSION, pad_up=pz.PAD_UP, pad_x=pz.PAD_X, pad_down=pz.PAD_Y,
                         single_prompt=single_parts(IDS[0])[0], ids=IDS), arms={})
    for A in sorted(RUNS.glob("*_r*")):
        recs = {t: json.load(open(A / f"{t}.json")) for t in IDS if (A / f"{t}.json").exists()}
        if len(recs) < len(IDS):
            print("incomplete:", A.name, len(recs))
            continue
        arm = dict(cost_per_issue=sum(r["total_cost"] for r in recs.values()) / len(IDS),
                   retries=sum(bool(r.get("retried")) for r in recs.values()),
                   repaired={k: sum(r["repaired"][k] for r in recs.values()) for k in ("bbox_4_fields", "bbox_swapped")},
                   extra_zooms=sum(r.get("extra_zooms") or 0 for r in recs.values()),
                   served=sorted({s for r in recs.values() for s in (r.get("served") or [])}),
                   texts={t: r["text"] for t, r in recs.items()},
                   first_errors={t: r["first_errors"] for t, r in recs.items() if r.get("first_errors")})
        for lumber in (False, True):
            per = {t: score_issue(r["text"], t, lumber) for t, r in recs.items()}
            arm["lumber_in" if lumber else "lumber_out"] = dict(totals=tot(per), per_issue=per)
        out["arms"][A.name] = arm
        t = arm["lumber_out"]["totals"]
        print(f"{A.name:22} strict {t['matched']} canonical {t['matched_canonical']}/{t['target']} (lumber in {arm['lumber_in']['totals']['matched']}/"
              f"{arm['lumber_in']['totals']['target']}) differ {t['differ']} missed {t['missed']} extra {t['extra']} "
              f"invalid {t['invalid_files']} by tier {t['by_target_tier']} other {t['other_rows']} "
              f"wire-rows {t['wire_rows_transcribed']} wire-noted {t['wire_reports_noted']} "
              f"ref-local-flagged-W {t['reference_local_reports_flagged_wire']} retries {arm['retries']} "
              f"repaired {arm['repaired']} extra_zooms {arm['extra_zooms']} ${arm['cost_per_issue']:.4f}")
    json.dump(out, open(OUT, "w"), indent=1, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prep"); p.add_argument("--src")
    r = sp.add_parser("run"); r.add_argument("arm", choices=["sonnet_single", "opus_lean", "opus_single", "sonnet_lean"])
    r.add_argument("rep", type=int); r.add_argument("--par", type=int, default=4); r.add_argument("--only", nargs="*")
    sp.add_parser("score")
    q = sp.add_parser("prompt"); q.add_argument("id", nargs="?", default=IDS[0])
    a = ap.parse_args()
    if a.cmd == "prep":
        prep(a)
    elif a.cmd == "run":
        run(a)
    elif a.cmd == "score":
        score(a)
    else:
        print(single_parts(a.id)[0] + "\n" + TAIL)


if __name__ == "__main__":
    main()
