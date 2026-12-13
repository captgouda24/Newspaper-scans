"""Pilot statistics for the report: per-roll counts, timings, storage, VLM cost, and extrapolation to 1915-25.
usage: python3 pilot_stats.py > data/passports/pilot_stats.md"""
import csv, gzip, json, os, statistics as st

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "passports")
apps = list(csv.DictReader(open(os.path.join(D, "pilot_applications.csv"))))
faces = list(csv.DictReader(open(os.path.join(D, "pilot_faces.csv"))))
rolls = sorted({a["roll"] for a in apps})
tot = {"frames": 0, "raw": 0, "pages": 0, "faces_b": 0, "cost": 0.0, "calls": 0, "apps": 0, "dl_s": [], "loc_s": []}
print("| roll | frames | applications | apps with ≥1 applicant face | multi-face apps | applicant faces | raw GB | pages MB | crops MB | VLM calls | VLM $ | $/app | mean dl s/frame | mean local proc s/frame |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rolls:
    s = json.load(open(os.path.join(D, "rolls", f"{r}_summary.json")))
    hs = [json.loads(l) for l in gzip.open(os.path.join(D, "rolls", f"{r}_halves.jsonl.gz"), "rt")]
    tm = [json.loads(l) for l in gzip.open(os.path.join(D, "rolls", f"{r}_timing.jsonl.gz"), "rt")]
    cost = calls = 0
    for h in hs:
        for k in ("usage", "usage_v1"):
            u = h.get(k) or {}
            if "cost" in u:
                cost += u["cost"]; calls += 1
    ra = [a for a in apps if a["roll"] == r]
    rf = [f for f in faces if f["roll"] == r and f["role"] == "applicant"]
    withf = sum(1 for a in ra if int(a["n_faces"]) > 0)
    multi = sum(1 for a in ra if int(a["n_faces"]) > 1)
    loc = [t.get("local_s", t["total_s"]) for t in tm if t["frame"] > 70]
    print(f"| {r} | {s['raw_frames']} | {len(ra)} | {withf} ({100*withf/max(1,len(ra)):.0f}%) | {multi} | {len(rf)} | "
          f"{s['raw_bytes']/1e9:.2f} | {s['pages_bytes']/1e6:.0f} | {s['faces_bytes']/1e6:.1f} | {calls} | {cost:.2f} | "
          f"{cost/max(1,len(ra)):.4f} | {s['download_seconds_mean']:.2f} | {st.mean(loc):.2f} |")
    tot["frames"] += s["raw_frames"]; tot["raw"] += s["raw_bytes"]; tot["pages"] += s["pages_bytes"]
    tot["faces_b"] += s["faces_bytes"]; tot["cost"] += cost; tot["calls"] += calls; tot["apps"] += len(ra)
    tot["dl_s"].append(s["download_seconds_mean"]); tot["loc_s"] += loc
F = 2_100_000
per = lambda x: x / tot["frames"]
print(f"\nTotals: {tot['frames']} frames, {tot['apps']} applications, raw {tot['raw']/1e9:.1f} GB, "
      f"pages {tot['pages']/1e9:.2f} GB, crops {tot['faces_b']/1e6:.0f} MB, VLM {tot['calls']} calls ${tot['cost']:.2f} "
      f"(${tot['cost']/tot['apps']:.4f}/application, ${tot['cost']/tot['frames']:.4f}/frame)")
apps_per_frame = tot["apps"] / tot["frames"]
dl = st.mean(tot["dl_s"])
cyc = 1.64  # measured wall-clock cycle per frame (frame file mtimes, roll 2540: 602 frames in 984 s); transfer ~0.35 s
print(f"\nExtrapolation to {F:,} frames (1915-Mar 1925):")
print(f"- applications ≈ {F*apps_per_frame:,.0f} (at {apps_per_frame:.2f} per frame)")
for k in (1, 3):
    print(f"- download time with {k} polite downloader(s) at {cyc:.2f} s/request: {F*cyc/k/86400:.0f} days")
print(f"- raw bytes passing through: {per(tot['raw'])*F/1e12:.1f} TB (not stored)")
print(f"- HF storage: half-page images {per(tot['pages'])*F/1e12:.2f} TB, face crops {per(tot['faces_b'])*F/1e9:.0f} GB")
print(f"- VLM cost (this model, every non-blank half-page): ${per(tot['cost'])*F:,.0f}")
print(f"- local CPU per frame {st.mean(tot['loc_s']):.2f} s -> {F*st.mean(tot['loc_s'])/3600/24:.0f} core-days")
