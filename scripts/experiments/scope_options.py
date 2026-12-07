"""Cost idea #12 (narrower scope) for market_local: how many issues, expected model reads and towns each scope cut removes.

  python3 -I scripts/experiments/scope_options.py [--index work/idx_markets_local.tsv.gz] [--out output/cost_tests/scope_options.csv]

Read-only. Frequency is not in ca_titles.json (title/city/state only), so it is inferred per paper-year from the index:
issues in that year (all editions) >= 200 -> daily, 80-199 -> semi/tri-weekly, < 80 -> weekly. Years with fewer issues
than the true frequency (gaps in digitisation) can only push a daily toward "weekly", so the daily counts are a floor.

Three views per option:
  raw      issues in the full index removed;
  expected issues actually expected to be read under the paper-decade screen (sample issues + rest of open eras +
           pending eras x share-open + closed eras x 1/50 audit), using the queue's era_status as of now;
  reads    expected x share needing a model (from done records: issues not finished as "nothing to read").
"""
import argparse, collections, csv, gzip, importlib.util, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))


def qmod():
    s = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=str(ROOT / "work" / "idx_markets_local.tsv.gz"))
    ap.add_argument("--out", default=str(ROOT / "output" / "cost_tests" / "scope_options.csv"))
    ap.add_argument("--share-open", type=float, default=None, help="share of pending paper-decades assumed open")
    a = ap.parse_args()
    titles = json.load(open(WT / "tasks" / "sources" / "titles" / "ca_titles.json"))

    rows = []
    with gzip.open(a.index, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            r = dict(zip(hdr, line.rstrip("\n").split("\t")))
            rows.append((r["lccn"], int(r["date"][:4]), r["era"], r["screen"] == "1", int(r["dateed"][:8]), r["edition"]))
    print(f"index: {len(rows):,} issues")

    # frequency per paper-year
    py = collections.Counter((l, y) for l, y, *_ in rows)
    freq = {k: ("daily" if n >= 200 else "semiweekly" if n >= 80 else "weekly") for k, n in py.items()}

    # share needing a model, from done records
    done = [json.load(open(p)) for p in (WT / "done").glob("ML_*.json")]
    done = [d for d in done if not d["task_id"].endswith("_R")]
    empty = lambda d: "nothing to read" in (d.get("notes") or "") or (d.get("notes") or "").startswith("0 regions")
    share_model = sum(not empty(d) for d in done) / max(len(done), 1)

    # era status (screen)
    q = qmod()
    src = json.load(open(WT / "tasks" / "sources" / "markets_local.json"))
    eras = q.era_status(src)
    st = collections.Counter(eras.values())
    # share of pending eras assumed open: same rule as queue.local_market_progress (35% until 20 fully sampled)
    n_open, n_closed = st["open"], st["closed"]
    frac = a.share_open if a.share_open is not None else (n_open / (n_open + n_closed) if n_open + n_closed >= 20 else 0.35)
    print(f"eras: {dict(st)}; eras with no screen row yet: treated as pending; share-open used {frac:.2f}; "
          f"share of done issues needing a model {share_model:.2f} (n={len(done)})")

    def weight(era, sample):
        if sample:
            return 1.0
        s = eras.get(era, "pending")
        return 1.0 if s == "open" else frac if s == "pending" else 1 / q.AUDIT_EVERY

    town = {l: (titles.get(l, {}).get("city", "?"), titles.get(l, {}).get("state", "?")) for l in {r[0] for r in rows}}
    # town-years that have at least one weekly (or semiweekly) paper-year
    tw_weekly = {(town[l], y) for (l, y), f in freq.items() if f != "daily"}

    opts = {
        "baseline": lambda l, y: True,
        "stop at 1900 (keep <=1900)": lambda l, y: y <= 1900,
        "stop at 1915 (keep <=1915)": lambda l, y: y <= 1915,
        "drop dailies": lambda l, y: freq[(l, y)] != "daily",
        "drop dailies where same-town weekly exists (same year)": lambda l, y: not (freq[(l, y)] == "daily" and (town[l], y) in tw_weekly),
        "stop at 1915 + drop dailies with same-town weekly": lambda l, y: y <= 1915 and not (freq[(l, y)] == "daily" and (town[l], y) in tw_weekly),
    }
    base = None
    out = []
    for name, keep in opts.items():
        raw = exp = 0.0
        towns, papers, sample = set(), set(), 0
        for l, y, era, smp, *_ in rows:
            if keep(l, y):
                raw += 1
                exp += weight(era, smp)
                towns.add(town[l]); papers.add(l); sample += smp
        rec = {"option": name, "issues_kept": int(raw), "expected_reads_kept": round(exp), "model_reads_kept": round(exp * share_model),
               "towns_kept": len(towns), "papers_kept": len(papers), "sample_issues_kept": sample}
        if base is None:
            base = rec
        rec.update({"issues_removed": base["issues_kept"] - rec["issues_kept"],
                    "issues_removed_pct": round(100 * (1 - rec["issues_kept"] / base["issues_kept"]), 1),
                    "expected_removed": base["expected_reads_kept"] - rec["expected_reads_kept"],
                    "expected_removed_pct": round(100 * (1 - rec["expected_reads_kept"] / base["expected_reads_kept"]), 1),
                    "model_reads_removed": base["model_reads_kept"] - rec["model_reads_kept"],
                    "towns_lost": base["towns_kept"] - rec["towns_kept"], "papers_lost": base["papers_kept"] - rec["papers_kept"]})
        out.append(rec)
        print(f"{name:58s} issues -{rec['issues_removed']:>9,} ({rec['issues_removed_pct']:4.1f}%)  expected -{rec['expected_removed']:>8,} "
              f"({rec['expected_removed_pct']:4.1f}%)  model reads -{rec['model_reads_removed']:>8,}  towns lost {rec['towns_lost']:>4} of "
              f"{base['towns_kept']}  papers lost {rec['papers_lost']}")

    # frequency mix
    fi = collections.Counter(freq[(l, y)] for l, y, *_ in rows)
    fpy = collections.Counter(freq.values())
    print("issues by inferred frequency:", dict(fi), " paper-years:", dict(fpy))
    dec = collections.Counter(y // 10 * 10 for _, y, *_ in rows)
    print("issues by decade:", dict(sorted(dec.items())))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
