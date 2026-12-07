"""Cost idea #11 (idle windows): how much weekly allowance goes unused, and what running overnight adds.

  python3 -I scripts/experiments/idle_windows.py [--now 2026-12-07T02:30] [--out output/cost_tests/idle_windows.csv]

Read-only. Uses the usage meters recorded in the queue's done records (~/.newspaper-queue/done/*.json, "limits":
5-hour and 7-day percent used, with reset times; recorded since 2026-12-06), for every account with >= 2 readings.
Per account:
  * week position: f = elapsed share of the current 7-day window at the last reading; used u.
    Pace-projected use at reset = u / f (if the account keeps working as it has this week); unused = 100 - that.
  * active hours: clock hours (UTC) since the week started in which the account finished >= 1 queue task (any type).
    Idle hours = hours elapsed in the week - active hours (we only see queue work; other Claude use is invisible,
    so idle hours here mean "no project work", which is what the meter's spend on the project depends on).
  * points per 5-hour window: delta weekly / delta 5-hour over readings inside one 5-hour window (both meters rising):
    how many weekly points one fully used 5-hour window costs, so weekly 100% = 100 / that many full windows.
  * overnight: an unattended run of H hours/night (default 8) can use up to H/5 five-hour windows a night (capped at
    one window per 5 h); nights left until reset x that, in weekly points, capped at the allowance left.
"""
import argparse, collections, csv, datetime as dt, glob, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
P = dt.datetime.fromisoformat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default=None)
    ap.add_argument("--night-hours", type=float, default=8.0)
    ap.add_argument("--out", default=str(ROOT / "output" / "cost_tests" / "idle_windows.csv"))
    a = ap.parse_args()
    now = P(a.now).replace(tzinfo=dt.timezone.utc) if a.now else dt.datetime.now(dt.timezone.utc)
    recs = [json.load(open(f)) for f in glob.glob(str(WT / "done" / "*.json"))]
    by = collections.defaultdict(list)
    for r in recs:
        by[r.get("who")].append(r)
    out, ratios_all = [], []
    for who, l in sorted(by.items()):
        lim = sorted([r["limits"] for r in l if r.get("limits") and (r["limits"].get("seven_day") or {}).get("used_pct") is not None],
                     key=lambda x: x["at"])
        if len(lim) < 2:
            continue
        last = lim[-1]
        reset = P(last["seven_day"]["resets_at"])
        start = reset - dt.timedelta(days=7)
        u = last["seven_day"]["used_pct"]
        t = P(last["at"])
        f = (t - start) / dt.timedelta(days=7)
        proj = u / f if f > 0 else None
        # active hours this week
        hrs = {P(r["done_at"]).replace(minute=0, second=0, microsecond=0) for r in l if r.get("done_at") and P(r["done_at"]) >= start}
        el_h = (min(now, reset) - start).total_seconds() / 3600
        # weekly points per full 5-hour window
        ratios = []
        for x, y in zip(lim, lim[1:]):
            a5, b5 = (x.get("five_hour") or {}), (y.get("five_hour") or {})
            if a5.get("used_pct") is None or b5.get("used_pct") is None or a5.get("resets_at") != b5.get("resets_at"):
                continue
            d5 = b5["used_pct"] - a5["used_pct"]; d7 = y["seven_day"]["used_pct"] - x["seven_day"]["used_pct"]
            if d5 > 0 and d7 >= 0:
                ratios.append((d5, d7))
        s5, s7 = sum(r[0] for r in ratios), sum(r[1] for r in ratios)
        ppw = 100 * s7 / s5 if s5 >= 20 else None       # weekly points per full 5-hour window
        if ppw:
            ratios_all.append((s5, s7))
        # weekly points per active hour (meter rise between first and last reading / active hours in between)
        t0 = P(lim[0]["at"])
        rise = u - lim[0]["seven_day"]["used_pct"]
        act_between = len({h for h in hrs if t0.replace(minute=0, second=0, microsecond=0) <= h <= t})
        pph = rise / act_between if act_between else None
        nights_left = max(0.0, (reset - now).total_seconds() / 86400)
        left = max(0.0, 100 - u)
        rec = {"who": who, "readings": len(lim), "weekly_used": u, "week_elapsed_pct": round(100 * f, 1),
               "pace_projected_at_reset": round(proj, 1) if proj else None,
               "unused_at_reset_if_pace": round(max(0.0, 100 - proj), 1) if proj else None,
               "hours_elapsed": round(el_h, 1), "active_hours": len(hrs), "idle_hours": round(el_h - len(hrs), 1),
               "weekly_pts_per_full_5h_window": round(ppw, 1) if ppw else None,
               "weekly_pts_per_active_hour": round(pph, 2) if pph is not None else None,
               "days_to_reset": round(nights_left, 2), "weekly_left": left}
        out.append(rec)
    # pooled points per window
    S5, S7 = sum(r[0] for r in ratios_all), sum(r[1] for r in ratios_all)
    ppw_pool = 100 * S7 / S5 if S5 else None
    print(f"pooled: one fully used 5-hour window = {ppw_pool:.1f} weekly points (so ~{100 / ppw_pool:.1f} full windows use a week; "
          f"a week has 33.6 five-hour windows)\n")
    for r in out:
        ppw = r["weekly_pts_per_full_5h_window"] or ppw_pool
        wins = int(r["days_to_reset"]) * a.night_hours / 5      # whole nights left before reset
        add = min(r["weekly_left"], wins * ppw)
        r["overnight_nights_left"] = int(r["days_to_reset"])
        r["overnight_adds_pts_max"] = round(wins * ppw, 1)
        r["overnight_adds_pts_capped"] = round(add, 1)
        print(f"{r['who'][:34]:34s} weekly {r['weekly_used']:5.1f}% at {r['week_elapsed_pct']:5.1f}% of week; pace->{r['pace_projected_at_reset']}% "
              f"(unused {r['unused_at_reset_if_pace']}); active {r['active_hours']:3d} of {r['hours_elapsed']:5.1f} h; "
              f"pts/5h-window {r['weekly_pts_per_full_5h_window']}; pts/active-h {r['weekly_pts_per_active_hour']}; "
              f"overnight {r['overnight_nights_left']} nights -> +{r['overnight_adds_pts_capped']} pts (cap {r['weekly_left']})")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
