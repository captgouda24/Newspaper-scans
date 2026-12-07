"""Replay test of the distant-market region filter (scripts/markets/distant_filter.py) on finished market_local reads.

  python3 scripts/experiments/distant_filter_replay.py QUEUE_STATE_CHECKOUT

QUEUE_STATE_CHECKOUT: a read-only checkout of the queue-state branch (e.g. a `git worktree add --detach` of
origin/queue-state); the live ~/.newspaper-queue is not touched. No model calls, no loc.gov requests: full region
text comes from the ALTO cache work/cost_tests/ocr_ideas/alto/ (fill it with fetch_ocr.py beforehand).

Each read (results/market_local/<id>, base and _R) with regions is replayed. A region is labelled by the reader's
reports on its page that overlap its box (+0.01): local if any overlapping report is local (distant=false), distant if
it overlaps only distant reports, nothing if none. A local report (with rows) is lost when a dropped region overlapped
it and no kept region's zoom (box padded as prefetch_zooms.py does) overlaps it, or when the issue is left with
nothing to read. Output: output/cost_tests/distant_filter.json and the tables printed for distant_filter.md.
"""
import collections, itertools, json, os, re, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "markets"))
import distant_filter as DF  # noqa: E402

ALTO = os.path.join(ROOT, "work", "cost_tests", "ocr_ideas", "alto")
OUT = os.path.join(ROOT, "output", "cost_tests", "distant_filter.json")
PAD_X, PAD_Y = 0.01, 0.06          # prefetch_zooms.py
ZOOM_TOKENS = 1276                 # mean image tokens of a pre-fetched 75% zoom (work/cost_tests/combo, 26 zooms)
READ_TOKENS, READ_USD = 33061, 0.080   # COMBINED reader, 1 issue a call (output/cost_tests/reader_variants.md)
ZOOM_USD = ZOOM_TOKENS * 8e-6 + ZOOM_TOKENS * 3.77 * 0.2e-6   # one cache write + cache reads over ~3.8 turns


def ov(a, b, tol=0.0):
    return a[0] - tol < b[2] and b[0] - tol < a[2] and a[1] - tol < b[3] and b[1] - tol < a[3]


def pad(b):
    return [max(0, b[0] - PAD_X), max(0, b[1] - PAD_Y), min(1, b[2] + PAD_X), min(1, b[3] + PAD_Y)]


def full_blocks(iid, page_id, box):
    """The region's OCR blocks from the ALTO cache (distant_filter.region_blocks), or None."""
    f = os.path.join(ALTO, iid.removesuffix("_R"), page_id + ".xml")
    if not os.path.exists(f):
        f = os.path.join(ALTO, iid, page_id + ".xml")
    return DF.region_blocks(f, box)


def load(Q):
    R = os.path.join(Q, "results", "market_local")
    out = []
    for iid in sorted(os.listdir(R)):
        try:
            reg = json.load(open(os.path.join(R, iid, "regions.json")))
            iss = json.load(open(os.path.join(R, iid, "issue.json")))
            P = json.load(open(os.path.join(Q, "tasks", "params", iid + ".json")))
        except Exception:
            continue
        if not reg.get("regions"):
            continue
        p0 = P["pages"][0]
        try:
            tok = json.load(open(os.path.join(Q, "done", iid + ".json"))).get("tokens") or None
        except Exception:
            tok = None
        reps = []
        for k, r in enumerate(iss.get("reports") or []):
            if not r.get("bbox") or len(r["bbox"]) != 4:
                continue
            reps.append(dict(k=k, page_seq=r.get("page_seq"), bbox=r["bbox"], distant=bool(r.get("distant")),
                             rows=len(r.get("rows") or []), heading=r.get("heading"), place=r.get("market_place")))
        regs = []
        for r in reg["regions"]:
            on = [x for x in reps if x["page_seq"] == r["page_seq"] and ov(r["box"], x["bbox"], 0.01)]
            lab = "local" if any(not x["distant"] for x in on) else "distant" if on else "nothing"
            regs.append(dict(page_seq=r["page_seq"], page_id=r.get("page_id"), box=r["box"], hint=r.get("ocr_hint") or "",
                             label=lab, reps=[x["k"] for x in on],
                             full=full_blocks(iid, r.get("page_id") or "", r["box"]) if r.get("page_id") else None))
        out.append(dict(iid=iid, lccn=p0.get("lccn"), paper=p0.get("paper"), place=p0.get("place"), state=p0.get("state"),
                        date=p0.get("pub_date"), no_ocr=bool(reg.get("pages_without_ocr")), tokens=tok, reps=reps,
                        regs=regs))
    return out


def run(data, v, text="hint"):
    """Replay one variant. text: 'hint' (the 160-character ocr_hint production has) or 'full' (ALTO blocks; regions
    without cached ALTO fall back to the hint)."""
    s = collections.Counter()
    wrong, lost_list, drop_ex = [], [], []
    for it in data:
        drops = []
        for r in it["regs"]:
            t = r["full"] if text == "full" and r["full"] else r["hint"]
            d, cs = DF.is_distant(t, it["place"], it["state"], **v)
            drops.append(d)
            s["regions"] += 1; s["reg_" + r["label"]] += 1
            if d:
                s["dropped"] += 1; s["drop_" + r["label"]] += 1
                if r["label"] == "local":
                    wrong.append(dict(issue=it["iid"], paper=it["paper"], date=it["date"], page_seq=r["page_seq"],
                                      box=r["box"], cities=sorted(cs), hint=r["hint"],
                                      reports=[dict(heading=x["heading"], distant=x["distant"], rows=x["rows"])
                                               for x in it["reps"] if x["k"] in r["reps"]]))
                elif len(drop_ex) < 400:
                    drop_ex.append(dict(issue=it["iid"], label=r["label"], cities=sorted(cs), hint=r["hint"][:100]))
        kept = [r for r, d in zip(it["regs"], drops) if not d]
        empty = not kept and not it["no_ocr"]
        loc = [x for x in it["reps"] if not x["distant"] and x["rows"]]
        s["reads"] += 1
        has_local = bool(loc)
        s["reads_local"] += has_local
        s["reads_distant_only"] += (not has_local and any(x["distant"] for x in it["reps"]))
        if empty:
            s["empty"] += 1
            s["empty_with_local"] += has_local
            s["empty_distant_only"] += (not has_local and any(x["distant"] for x in it["reps"]))
            s["empty_nothing"] += not it["reps"]
        n_drop = sum(drops)
        s["zooms_saved"] += 0 if empty else n_drop
        lost_here = 0
        for x in loc:
            s["local_reports"] += 1; s["local_rows"] += x["rows"]
            hit = any(d and x["k"] in r["reps"] for r, d in zip(it["regs"], drops))
            covered = any(r["page_seq"] == x["page_seq"] and ov(pad(r["box"]), x["bbox"]) for r in kept)
            page_had = any(r["page_seq"] == x["page_seq"] for r in it["regs"])
            page_all_dropped = page_had and not any(r["page_seq"] == x["page_seq"] for r in kept)
            if empty or (hit and not covered) or (not hit and page_all_dropped and not covered):
                s["local_reports_lost"] += 1; s["local_rows_lost"] += x["rows"]; lost_here += 1
                lost_list.append(dict(issue=it["iid"], heading=x["heading"], rows=x["rows"]))
        s["issues_losing_local"] += bool(lost_here)
    s["tokens_saved"] = s["empty"] * READ_TOKENS + s["zooms_saved"] * ZOOM_TOKENS
    s["usd_saved"] = round(s["empty"] * READ_USD + s["zooms_saved"] * ZOOM_USD, 3)
    return s, wrong, lost_list, drop_ex


def main():
    Q = sys.argv[1]
    data = load(Q)
    head = subprocess.run(["git", "-C", Q, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    n_full = sum(1 for it in data for r in it["regs"] if r["full"])
    n_reg = sum(len(it["regs"]) for it in data)
    print(f"queue-state {head[:8]}: {len(data)} reads with regions, {n_reg} regions, {n_full} with cached ALTO text")
    tot = sum(it["tokens"] or 0 for it in data); nt = sum(1 for it in data if it["tokens"])
    print(f"reads with recorded tokens: {nt} (mean {tot / max(nt, 1):.0f})")
    res = []
    for text, blocks in (("hint", "joined"), ("full", "joined"), ("full", "all")):
        for scope, cue, named, fuzzy, cities in itertools.product(("any", "head"), (False, True), (False, True),
                                                                  (False, True), ("core", "extended")):
            if named and not cue:
                continue
            v = dict(scope=scope, cue=cue, named=named, fuzzy=fuzzy, cities=cities, blocks=blocks)
            s, wrong, lost, ex = run(data, v, text)
            rec = v["blocks"] == "joined" and all(v[k] == DF.DEFAULT[k] for k in DF.DEFAULT)
            res.append(dict(text=text, variant=v, stats=dict(s), wrong=wrong, lost=lost,
                            dropped_examples=ex if rec else None))     # examples only for the recommended variant
    for r in res:
        s = r["stats"]; v = r["variant"]
        name = (f"{r['text']:4} {v['blocks'][:3]} {v['scope']:4} cue={int(v['cue'])} named={int(v['named'])} "
                f"fuzzy={int(v['fuzzy'])} {v['cities']:8}")
        print(f"{name} drop {s['dropped']:4} dist {s.get('drop_distant', 0):4}/{s['reg_distant']} noth "
              f"{s.get('drop_nothing', 0):3} LOCAL {s.get('drop_local', 0):3} reps_lost {s.get('local_reports_lost', 0):3}/"
              f"{s['local_reports']} rows_lost {s.get('local_rows_lost', 0):4}/{s['local_rows']} empty {s.get('empty', 0):3} "
              f"(local {s.get('empty_with_local', 0)}) ${s['usd_saved']:.2f}")
    print("\n| text | blocks | scope | cue | named | fuzzy | cities | dropped | distant caught | nothing dropped | "
          "local regions dropped | local reports lost | rows lost | reads left empty (distant-only) | tokens saved | $ saved |")
    print("|" + "---|" * 16)
    for r in res:
        s = r["stats"]; v = r["variant"]
        print(f"| {r['text']} | {v['blocks']} | {v['scope']} | {int(v['cue'])} | {int(v['named'])} | {int(v['fuzzy'])} | "
              f"{v['cities']} | {s['dropped']} | {s.get('drop_distant', 0)}/{s['reg_distant']} | {s.get('drop_nothing', 0)} | "
              f"{s.get('drop_local', 0)} | {s.get('local_reports_lost', 0)}/{s['local_reports']} | "
              f"{s.get('local_rows_lost', 0)}/{s['local_rows']} | {s.get('empty', 0)} ({s.get('empty_distant_only', 0)}"
              f"/{s['reads_distant_only']}) | {s['tokens_saved'] / 1e6:.2f}M | {s['usd_saved']:.2f} |")
    json.dump(dict(queue_state=head, reads=len(data), regions=n_reg, regions_with_alto=n_full,
                   read_tokens=READ_TOKENS, read_usd=READ_USD, zoom_tokens=ZOOM_TOKENS, zoom_usd=round(ZOOM_USD, 4),
                   results=res), open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
