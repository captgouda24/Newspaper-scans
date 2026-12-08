"""Paper-decade screen samples as RUNS of consecutive issues (owner's decision, 2026-12-08).

A paper that prints a weekly market report shows it in any run of consecutive issues, so the screen reads runs:
  * weekly (and any paper printing fewer than ~4 days a week): a run is 4 CONSECUTIVE issues;
  * daily (~4+ days a week): a run is every issue in a window of 8 consecutive calendar days (every weekday once).
The sample is one run; an era whose sample shows no local market reads one more run (two more if it printed distant
markets) in a different season (and a different year if the decade allows) before it is skipped.

Used by scripts/markets/build_local_index.py (pick: the sample run) and scripts/queue.py (extension_ids: the next
runs). Works on issue dates only: `days` is a sorted list of distinct datetime.date of the paper in the era.
"""
import collections, datetime as dt, statistics

RUN_WEEKLY = 4      # consecutive issues per run of a weekly
WINDOW_DAILY = 8    # consecutive calendar days per run of a daily


def season(m):
    return (m % 12) // 3          # 0 winter (Dec-Feb), 1 spring, 2 summer, 3 autumn


def is_daily(days):
    """~4+ issues a week: the median number of issues in the weeks the paper has any."""
    weeks = collections.Counter(d.isocalendar()[:2] for d in days)
    return bool(weeks) and statistics.median(weeks.values()) >= 4


def _candidates(days, daily):
    """[(dates of the run, quality)]: quality 1 if the run is really consecutive (no missing issues), else 0."""
    out = []
    if daily:
        used = collections.Counter(d.weekday() for d in days)
        wds = {w for w, n in used.items() if n >= 0.05 * len(days)}      # the paper's publishing weekdays
        j = 0
        for i, d in enumerate(days):
            while j < len(days) and (days[j] - d).days < WINDOW_DAILY:
                j += 1
            run = days[i:j]
            out.append((run, int(wds <= {x.weekday() for x in run})))
    else:
        if len(days) <= RUN_WEEKLY:
            return [(list(days), 1)]
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        g = statistics.median(gaps)
        for i in range(len(days) - RUN_WEEKLY + 1):     # consecutive: no gap in the run over 1.5 usual gaps
            out.append((days[i:i + RUN_WEEKLY], int(max(gaps[i:i + RUN_WEEKLY - 1]) <= 1.5 * g + 1)))
    return out


def next_run(days, used, daily=None):
    """The next run of the era: no issue in `used` (dates already sampled), really consecutive if possible, in a season
    and year not used yet (the least used season; the opposite season of the first used run preferred), far from used years; if no run fits
    between the used issues, a run of the issues left. With nothing used: the run nearest the era's middle. Returns a list of dates ([] if none left)."""
    days = sorted(set(days))
    if daily is None:
        daily = is_daily(days)
    used = sorted(set(used))
    uset = set(used)
    seas = collections.Counter(season(d.month) for d in used)
    yrs = {d.year for d in used}
    opp = (season(used[0].month) + 2) % 4 if used else None
    mid = days[len(days) // 2] if days else None
    best, bk = [], None
    rest = [d for d in days if d not in uset]
    cands = [c for c in _candidates(days, daily) if c[0] and not uset & set(c[0])]
    if not cands and rest:            # no whole run left between the used issues: the rest, as a run of its own
        cands = _candidates(rest, daily)
    for run, q in cands:
        m = run[len(run) // 2]
        s, y = season(m.month), m.year
        if used:
            far = min(abs(y - u) for u in yrs)
            k = (q, -seas[s], y not in yrs, s == opp, far, len(run), -run[0].toordinal())
        else:
            k = (q, len(run), -abs((m - mid).days), -run[0].toordinal())
        if bk is None or k > bk:
            best, bk = run, k
    return best


def runs(days, used=(), n=1, daily=None):
    """n successive runs after `used` (each new run counts as used for the next): a list of lists of dates."""
    days = sorted(set(days))
    if daily is None:
        daily = is_daily(days)
    used, out = list(used), []
    for _ in range(n):
        r = next_run(days, used, daily)
        if not r:
            break
        out.append(r)
        used += r
    return out


def as_date(s):
    """'1870-02-23' or '1870022301' (dateed) or '18700223' -> date."""
    s = s.replace("-", "")
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
