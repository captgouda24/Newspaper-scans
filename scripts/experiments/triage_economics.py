"""Score triage runs (scripts/experiments/triage_cheap_model.py) and work out the economics.
  python3 scripts/experiments/triage_economics.py
Policies: ISSUE = Opus reads an issue (all its zooms) if any zoom is flagged; ZOOM = Opus reads only flagged zooms.
For the 3-class runs: skip3 = skip only NONE zooms (DISTANT kept), skip2 = skip DISTANT and NONE.
A local report counts as found if Opus would see a zoom overlapping it, or (orphan reports Opus found by following
a column past the zoom edge) a kept zoom on the same page of that issue."""
import json, statistics, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage_cheap_model as T
from PIL import Image

PRICE = {"opus": dict(i=4.0, o=20.0, cr=0.20, cw=8.0), "sonnet": dict(i=2.0, o=10.0, cr=0.10, cw=4.0),
         "haiku": dict(i=0.10, o=0.50, cr=0.01, cw=0.20)}      # $/M; cw = 1h cache write (2x input), as claude -p bills
POP_LOCAL = 174 / 233   # share of issues WITH >=1 region that have a local report (all 340 finished readings)

def opus_baseline():
    rs = [json.load(open(p)) for p in (T.D / "opus").glob("*/result.json")]
    c = [r["result"]["total_cost_usd"] for r in rs]
    tok = [sum(r["result"]["usage"].get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
           "cache_read_input_tokens", "output_tokens")) for r in rs]
    return statistics.mean(c), statistics.mean(tok), len(rs)

def runs():
    out = {}
    for m, suf, pol in (("haiku", "", "yn"), ("sonnet", "", "yn"), ("haiku", "_3c", "skip3"), ("haiku", "_3c", "skip2")):
        name = f"{m}{suf}" + ("" if pol == "yn" else f":{pol}")
        data = []
        for t in T.issues():
            f = T.D / "issues" / t / f"triage_{m}{suf}.json"
            if not f.exists():
                continue
            tr = json.load(open(f))
            a = tr["answers"]
            if pol == "yn":
                keep = [True if x is None else x for x in a]
            elif pol == "skip3":
                keep = [x != "NONE" for x in a]
            else:
                keep = [x == "LOCAL" or x is None for x in a]
            data.append((t, tr, keep))
        if data:
            out[name] = (m, data)
    return out

def main():
    oc, otok, on = opus_baseline()
    # image tokens: regress haiku cache-write tokens on image pixels (API token ~ pixels/750 after resize)
    X, Y = [], []
    for t in T.issues():
        f = T.D / "issues" / t / "triage_haiku.json"
        if f.exists():
            tr = json.load(open(f)); z = json.load(open(T.D / "issues" / t / "zooms.json"))
            X.append([1, len(z)]); Y.append(tr["usage"]["cache_creation_input_tokens"] + tr["usage"]["input_tokens"])
    b = np.linalg.lstsq(np.array(X, float), np.array(Y, float), rcond=None)[0]
    fixed, per_img = b
    # Opus marginal cost of one image: written to cache once, then re-read on ~2 later turns
    img_opus = per_img * (PRICE["opus"]["cw"] + 2 * PRICE["opus"]["cr"]) / 1e6
    print(f"Opus compact read (claude -p, n={on}): ${oc:.3f}/issue, {otok:,.0f} tokens; image ~{per_img:.0f} tok "
          f"(triage fixed overhead {fixed:.0f} tok); Opus marginal cost of one image ~${img_opus:.4f}")
    res = {}
    for name, (m, data) in runs().items():
        S = dict(n=0, nl=0, nl_read=0, no=0, no_skip=0, z=0, z_skip=0, rep=0, rep_found=0, rows=0, rows_found=0,
                 cost=0.0, tok=0, z_skip_read=0, miss=[])
        for t, tr, keep in data:
            z, loc, zl, orphan = T.labels(t)
            read = any(keep)
            S["n"] += 1; S["cost"] += tr["cost_usd"] or 0
            u = tr["usage"]; S["tok"] += sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                                    "cache_read_input_tokens", "output_tokens"))
            if loc:
                S["nl"] += 1; S["nl_read"] += read
            else:
                S["no"] += 1; S["no_skip"] += not read
            S["z"] += len(z); S["z_skip"] += sum(not k for k in keep)
            if read:
                S["z_skip_read"] += sum(not k for k in keep)
            for r in loc:
                hit = [i for i, x in enumerate(z) if x["page_seq"] == r["page_seq"] and
                       (x["kind"] == "overview" or T.overlap(r["bbox"], x["box"]) >= 0.25)]
                if not hit:
                    hit = [i for i, x in enumerate(z) if x["page_seq"] == r["page_seq"]]
                nr = len(r.get("rows") or [])
                S["rep"] += 1; S["rows"] += nr
                if any(keep[i] for i in hit):
                    S["rep_found"] += 1; S["rows_found"] += nr
                else:
                    S["miss"].append(f"{t} p{r['page_seq']} {r.get('heading')} ({nr} rows)")
        # population-weighted, per issue that has >=1 region
        p_skip = POP_LOCAL * (1 - S["nl_read"] / S["nl"]) + (1 - POP_LOCAL) * S["no_skip"] / S["no"]
        triage = S["cost"] / S["n"]
        save_issue = p_skip * oc
        save_zoom = S["z_skip_read"] / S["n"] * img_opus
        S.update(p_skip_pop=p_skip, triage_per_issue=triage, save_issue_policy=save_issue,
                 save_zoom_policy=save_issue + save_zoom, net_issue=save_issue - triage,
                 net_zoom=save_issue + save_zoom - triage)
        res[name] = S
        print(f"\n{name}: {S['n']} issues, {S['z']} zooms; triage ${triage:.4f}/issue ({S['tok'] / S['n']:,.0f} tok)")
        print(f"  local issues read {S['nl_read']}/{S['nl']}; non-local issues skipped {S['no_skip']}/{S['no']}; "
              f"zooms skipped {S['z_skip']}/{S['z']} ({100 * S['z_skip'] / S['z']:.0f}%)")
        print(f"  local reports kept {S['rep_found']}/{S['rep']} ({100 * S['rep_found'] / S['rep']:.1f}%), rows "
              f"{S['rows_found']}/{S['rows']} ({100 * S['rows_found'] / S['rows']:.1f}%); missed: {S['miss']}")
        print(f"  population-weighted issue skip {100 * p_skip:.1f}%; Opus saved/issue: issue-policy ${save_issue:.4f}, "
              f"zoom-policy ${save_issue + save_zoom:.4f}; NET issue ${S['net_issue']:+.4f}, zoom ${S['net_zoom']:+.4f} "
              f"per issue ({100 * S['net_zoom'] / oc:+.1f}% of an Opus read)")
    json.dump(res, open(T.D / "economics.json", "w"), indent=1, default=str)

main()
