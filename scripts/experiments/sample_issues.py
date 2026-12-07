"""Cost idea #1: read only some issues of each paper. How much do monthly / annual average prices and their variance
change versus the full series?

  python3 -I scripts/experiments/sample_issues.py PRICES_CSV [--out-prefix output/cost_tests/sample_issues]

PRICES_CSV: one row per issue (commodity blank = issue read, no price) or per issue x commodity with a price, as
written by ocr_local_prices.py (dense OCR series) -- or by --from-results (the finished model readings in the queue,
far too sparse for this test: kept to show the count).

Full series = every issue. Weekly price = median of the week's issue prices (dailies repeat a quote all week).
Sampling is done on ISSUES as published (an issue with no price is still a read), in every phase, then averaged:
  half     every 2nd issue of the paper
  quarter  every 4th issue
  monthly  one issue per calendar month (the k-th issue of the month, k = phase)
For each paper-year-commodity with >= MIN_WEEKS weekly prices in the full series ("enough data"):
  monthly mean error  |sample month mean - full month mean| / full, months where both have data
  month coverage      share of the full series' months that the sample still has
  annual mean error   |sample year mean - full year mean| / full (year mean = mean of weekly prices)
  sd error            |sd of sample prices - sd of full weekly prices| / full sd (within-year variability)
  correlation         Pearson r of sample vs full monthly means within the paper-year (needs >= 4 months)
"""
import argparse, collections, csv, datetime as dt, glob, json, math, os, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIN_WEEKS = 20


def load(path):
    issues = collections.defaultdict(set)      # lccn -> {(date, ed)}
    px = collections.defaultdict(dict)         # (lccn, commodity) -> {(date, ed): price}
    for r in csv.DictReader(open(path)):
        k = (r["date"], r.get("edition", "1"))
        issues[r["lccn"]].add(k)
        if r["commodity"] and r["price"]:
            px[(r["lccn"], r["commodity"])][k] = float(r["price"])
    return issues, px


def from_results():
    """Finished model readings -> same shape (local reports only; first price of each commodity row)."""
    import re
    issues, px = collections.defaultdict(set), collections.defaultdict(dict)
    for f in glob.glob(str(Path.home() / ".newspaper-queue/results/market_local/ML_*/issue.json")):
        j = json.load(open(f)); i = j["issue"]
        if i.endswith("_R"):
            continue
        _, lccn, de = i.split("_")[:3]
        k = (f"{de[:4]}-{de[4:6]}-{de[6:8]}", de.split("e")[1]); issues[lccn].add(k)
        for rep in j.get("reports", []):
            if rep.get("distant"):
                continue
            for row in rep.get("rows", []):
                c = (row.get("commodity_text") or "").lower()
                for name in ("wheat", "corn", "oats", "butter", "eggs", "hogs", "potatoes"):
                    if name.rstrip("s") in c:
                        m = re.search(r"(\d+(?:[.,]\d+)?)", row.get("price_text") or "")
                        if m:
                            px[(lccn, name)].setdefault(k, float(m.group(1).replace(",", ".")))
    return issues, px


def clean(series):
    """Drop OCR outliers: > 35% from the median of the 9 surrounding observations."""
    ks = sorted(series)
    out = {}
    for i, k in enumerate(ks):
        nb = [series[ks[j]] for j in range(max(0, i - 4), min(len(ks), i + 5)) if j != i]
        if len(nb) >= 3:
            md = statistics.median(nb)
            if abs(series[k] - md) / md > 0.35:
                continue
        out[k] = series[k]
    return out


def week(d):
    y, w, _ = dt.date.fromisoformat(d).isocalendar()
    return (y, w)


def stats(prices):
    """prices: {(date, ed): price} -> weekly, monthly means, annual mean, sd of weekly."""
    wk = collections.defaultdict(list)
    for (d, _), p in prices.items():
        wk[(d[:4], week(d))].append(p)
    weekly = {k: statistics.median(v) for k, v in wk.items()}
    mo = collections.defaultdict(list)
    for (d, _), p in prices.items():
        mo[d[:7]].append(p)
    monthly = {k: statistics.mean(v) for k, v in mo.items()}
    return weekly, monthly


def corr(a, b):
    if len(a) < 4:
        return None
    ma, mb = statistics.mean(a), statistics.mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def samples(iss):
    """iss: sorted issue keys of one paper-year -> {scheme: [list of kept-key sets, one per phase]}."""
    out = {"half": [set(iss[p::2]) for p in range(2)], "quarter": [set(iss[p::4]) for p in range(4)]}
    bym = collections.defaultdict(list)
    for k in iss:
        bym[k[0][:7]].append(k)
    ph = []
    for p in range(4):     # k-th issue of each month (or its last if fewer)
        ph.append({v[min(p, len(v) - 1)] for v in bym.values()})
    out["monthly"] = ph
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prices", nargs="?")
    ap.add_argument("--from-results", action="store_true")
    ap.add_argument("--min-weeks", type=int, default=MIN_WEEKS)
    ap.add_argument("--as-weekly", action="store_true",
                    help="first thin each paper to one issue per ISO week (the one nearest Thursday): a pseudo-weekly paper")
    ap.add_argument("--out-prefix", default=str(ROOT / "output" / "cost_tests" / "sample_issues"))
    a = ap.parse_args()
    issues, px = from_results() if a.from_results else load(a.prices)
    if a.as_weekly:
        for l in list(issues):
            byw = collections.defaultdict(list)
            for k in issues[l]:
                byw[week(k[0])].append(k)
            issues[l] = {min(v, key=lambda k: abs(dt.date.fromisoformat(k[0]).weekday() - 3)) for v in byw.values()}
        px = {lc: {k: v for k, v in s.items() if k in issues[lc[0]]} for lc, s in px.items()}
    print(f"{len(issues)} papers, {sum(len(v) for v in issues.values()):,} issues, {len(px)} paper-commodity series")
    res = collections.defaultdict(lambda: collections.defaultdict(list))
    cells, n_py, skipped = [], set(), collections.Counter()
    for (lccn, com), s in sorted(px.items()):
        s = clean(s)
        years = sorted({k[0][:4] for k in s})
        for y in years:
            full = {k: v for k, v in s.items() if k[0][:4] == y}
            wf, mf = stats(full)
            if len(wf) < a.min_weeks:
                skipped["too few weeks"] += 1
                continue
            n_py.add((lccn, y))
            iss = sorted(k for k in issues[lccn] if k[0][:4] == y)
            per_week = len(iss) / 52
            yf = statistics.mean(wf.values()); sdf = statistics.pstdev(wf.values())
            for scheme, phases in samples(iss).items():
                for keep in phases:
                    sub = {k: v for k, v in full.items() if k in keep}
                    if not sub:
                        res[scheme]["empty"].append(1); continue
                    ws, ms = stats(sub)
                    common = [m for m in mf if m in ms]
                    res[scheme]["month_err"] += [abs(ms[m] - mf[m]) / mf[m] for m in common]
                    res[scheme]["month_cov"].append(len(common) / len(mf))
                    ys = statistics.mean(ws.values())
                    res[scheme]["year_err"].append(abs(ys - yf) / yf)
                    if sdf > 0 and len(ws) >= 3:
                        res[scheme]["sd_err"].append(abs(statistics.pstdev(ws.values()) - sdf) / sdf)
                        res[scheme]["sd_ratio"].append(statistics.pstdev(ws.values()) / sdf)
                    r = corr([mf[m] for m in common], [ms[m] for m in common])
                    if r is not None:
                        res[scheme]["corr"].append(r)
                    res[scheme]["kept_issue_share"].append(len(keep) / len(iss))
                    res[scheme]["daily" if per_week >= 4 else "weekly"].append(1)
                    cells.append({"lccn": lccn, "year": y, "commodity": com, "scheme": scheme, "issues_year": len(iss),
                                  "weeks_with_price": len(wf), "kept": len(keep),
                                  "year_err_pct": round(100 * abs(ys - yf) / yf, 2),
                                  "month_err_pct_mean": round(100 * statistics.mean([abs(ms[m] - mf[m]) / mf[m] for m in common]), 2) if common else "",
                                  "month_cov": round(len(common) / len(mf), 3), "corr": round(r, 3) if r is not None else ""})
    print(f"paper-years with enough data (>= {a.min_weeks} weekly prices for a commodity): {len(n_py)}; "
          f"paper-year-commodity series used: {len({(c['lccn'], c['year'], c['commodity']) for c in cells})}; skipped {dict(skipped)}")
    q = lambda v, p: sorted(v)[int(p * (len(v) - 1))] if v else float("nan")
    summ = []
    for scheme in ("half", "quarter", "monthly"):
        r = res[scheme]
        row = {"scheme": scheme, "issues_kept_pct": round(100 * statistics.mean(r["kept_issue_share"]), 1) if r["kept_issue_share"] else "",
               "month_err_mean_pct": round(100 * statistics.mean(r["month_err"]), 2) if r["month_err"] else "",
               "month_err_p90_pct": round(100 * q(r["month_err"], .9), 2),
               "month_coverage_pct": round(100 * statistics.mean(r["month_cov"]), 1) if r["month_cov"] else "",
               "year_err_mean_pct": round(100 * statistics.mean(r["year_err"]), 2) if r["year_err"] else "",
               "year_err_p90_pct": round(100 * q(r["year_err"], .9), 2),
               "sd_err_mean_pct": round(100 * statistics.mean(r["sd_err"]), 1) if r["sd_err"] else "",
               "sd_ratio_median": round(statistics.median(r["sd_ratio"]), 3) if r["sd_ratio"] else "",
               "corr_median": round(statistics.median(r["corr"]), 3) if r["corr"] else "",
               "corr_p10": round(q(r["corr"], .1), 3), "n_sims": len(r["year_err"])}
        summ.append(row)
        print(row)
    os.makedirs(os.path.dirname(a.out_prefix), exist_ok=True)
    for name, rows in (("_summary.csv", summ), ("_cells.csv", cells)):
        if rows:
            with open(a.out_prefix + name, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("wrote", a.out_prefix + "_summary.csv", a.out_prefix + "_cells.csv")


if __name__ == "__main__":
    main()
