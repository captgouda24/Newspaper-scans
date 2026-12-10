#!/usr/bin/env python3
"""Sum up a feeder's preparation profile (MARKET_PREP_PROFILE=1 -> work/market-feed/<name>/prep_stats.jsonl).

  python3 scripts/markets/prep_profile.py work/market-feed/<name>/prep_stats.jsonl [--since MIN] [--json]

What the feeder's preparation of issues (claim -> bulk/live OCR -> filters -> Haiku screen -> zooms -> ready ->
handed to a lane) cost, per issue and per stage, the LoC requests by service (loc_rate.py's services) and the time
spent waiting on the machine-wide limiter, Hugging Face staged-image hits, Haiku calls, and how often lanes found
nothing ready. --since: only the last MIN minutes.
"""
import argparse, collections, json, statistics as S, sys


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else 0.0


def summary(ev):
    out = {}
    if not ev:
        return {"events": 0}
    t0, t1 = min(e["t"] for e in ev), max(e["t"] for e in ev)
    mins = max((t1 - t0) / 60, 1e-9)
    out["minutes"] = round(mins, 1)
    by = collections.defaultdict(list)
    for e in ev:
        by[e["k"]].append(e)
    iss = by["issue"]
    n = len(iss)
    out["issues_prepared"] = n
    out["issues_per_min"] = round(n / mins, 2)
    out["flagged"] = sum(1 for e in iss if e.get("flagged"))
    out["source"] = dict(collections.Counter(e.get("source") for e in iss))
    out["pages_per_issue"] = round(S.mean([e["pages"] for e in iss if e.get("pages")] or [0]), 2)
    tot = [e["total"] for e in iss]
    out["issue_seconds"] = {"mean": round(S.mean(tot), 1) if tot else 0, "median": round(pct(tot, .5), 1),
                            "p90": round(pct(tot, .9), 1)}
    st = collections.defaultdict(list)
    for e in iss:
        for k, v in (e.get("stages") or {}).items():
            st[k].append(v)
    allsum = sum(tot) or 1
    out["stages"] = {k: {"issues": len(v), "mean_s": round(S.mean(v), 1), "p90_s": round(pct(v, .9), 1),
                         "share_of_issue_time": round(sum(v) / allsum, 3)} for k, v in sorted(st.items())}
    cl = by["claim"]
    if cl:
        out["claims"] = {"n": len(cl), "mean_s": round(S.mean(e["s"] for e in cl), 1),
                         "max_s": max(e["s"] for e in cl), "got": sum(e.get("got") or 0 for e in cl),
                         "failed": sum(1 for e in cl if not e.get("got"))}
    loc = collections.defaultdict(list)
    for e in by["loc"]:
        loc[e["svc"]].append(e["wait"])
    out["loc_requests"] = {k: {"n": len(v), "per_issue": round(len(v) / max(n, 1), 2), "per_min": round(len(v) / mins, 1),
                               "mean_wait_s": round(S.mean(v), 2), "total_wait_min": round(sum(v) / 60, 1)}
                           for k, v in sorted(loc.items())}
    sg = by["staged"]
    out["staged_images"] = {"hit": sum(1 for e in sg if e["hit"]),
                            "miss": dict(collections.Counter(e.get("why") for e in sg if not e["hit"]))}
    out["hf_tars"] = [{"shard": e["shard"], "s": e["s"], "mb": e["mb"]} for e in by["hf_tar"]]
    hk = by["haiku"]
    if hk:
        out["haiku"] = {"calls": len(hk), "per_issue": round(len(hk) / max(n, 1), 2),
                        "call_mean_s": round(S.mean(e["call"] for e in hk), 1),
                        "call_p90_s": round(pct([e["call"] for e in hk], .9), 1),
                        "queued_mean_s": round(S.mean(e["queued"] for e in hk), 1),
                        "busy_slots_mean": round(sum(e["call"] for e in hk) / (mins * 60), 2)}
    si = by["screen_image"]
    if si:
        out["screen_image"] = {"n": len(si), "mean_s": round(S.mean(e["s"] for e in si), 1),
                               "failed": sum(1 for e in si if not e["ok"])}
    for k in ("zoom", "overview"):
        z = by[k]
        if z:
            out[k] = {src: {"n": len(v), "mean_s": round(S.mean(v), 1)} for src, v in
                      ((s, [e["s"] for e in z if e["src"] == s]) for s in sorted({e["src"] for e in z}))}
    sm = by["sample"]
    if sm:
        out["samples"] = {"n": len(sm), "ready_mean": round(S.mean(e["ready"] for e in sm), 1),
                          "ready_empty_share": round(sum(1 for e in sm if not e["ready"]) / len(sm), 3),
                          "handed_mean": round(S.mean(e["handed"] for e in sm), 1),
                          "haiku_busy_mean": round(S.mean(e.get("haiku") or 0 for e in sm), 1),
                          "stage_occupancy_mean": {k: round(sum((e.get("stages") or {}).get(k, 0) for e in sm) / len(sm), 1)
                                                   for k in sorted({k for e in sm for k in (e.get("stages") or {})})}}
    ho = by["handoff"]
    if ho:
        got = [e for e in ho if e.get("issue")]
        out["handoffs"] = {"issues": len(got), "empty_asks": len(ho) - len(got),
                           "ready_wait_mean_s": round(S.mean(e["ready_wait"] for e in got), 1) if got else None,
                           "lane_wait_mean_s": round(S.mean(e["lane_wait"] for e in got), 1) if got else None}
        firsts = sorted(e["t"] for e in got)
        if firsts:
            out["first_handoff_after_s"] = round(firsts[0] - t0, 1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--since", type=float, default=None, help="only the last MIN minutes")
    ap.add_argument("--from-ts", type=float, default=None, help="only events from this unix time")
    ap.add_argument("--to-ts", type=float, default=None)
    a = ap.parse_args()
    ev = []
    for line in open(a.file, encoding="utf-8"):
        try:
            ev.append(json.loads(line))
        except ValueError:
            pass
    if a.since and ev:
        cut = max(e["t"] for e in ev) - a.since * 60
        ev = [e for e in ev if e["t"] >= cut]
    if a.from_ts:
        ev = [e for e in ev if e["t"] >= a.from_ts]
    if a.to_ts:
        ev = [e for e in ev if e["t"] <= a.to_ts]
    json.dump(summary(ev), sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
