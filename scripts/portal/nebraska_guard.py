"""Guard for the owner's firm rule (2026-12-13): Nebraska county-archive issues (Advantage + UNL) must never stop
flowing into the reading queue.

  python3 scripts/portal/nebraska_guard.py [--min 500] [--write]

Counts, from queue-state and Hugging Face:
  * unclaimed: Nebraska issues of the markets_portal source (tasks/sources/index_markets_portal.tsv.gz, state from
    titles/portal_titles.json) that nobody has claimed or finished;
  * unfetched: Nebraska title-months of data/portal/adv/sample.tsv.gz not yet in any HF portal/adv/done/ list (nor
    in a volunteer's shard waiting for adv_mirror.py);
  * unstaged: Advantage / UNL source shards on HF not yet staged for reading (market_local/bulk_regions/portal/).
If unclaimed < --min while unfetched or unstaged work remains, it prints a loud GitHub Actions ::error:: annotation
(and a line in the job summary); it never fails the job. --write also stores the result as portal_guard.json on
queue-state (status.json shows it as "portal_guard"). Called by .github/scripts/portal_queue.sh (with --write) and
at the end of every scrape_portals adv/unl job.
"""
import argparse, csv, gzip, importlib.util, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MIN_UNCLAIMED = 500


def _load(name, path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def unclaimed_nebraska(q):
    src = q.read_json(q.WT / "tasks" / "sources" / "markets_portal.json")
    if not src:
        return 0, 0
    titles = q.read_json(q.WT / src["titles"]) or {}
    taken = {p.stem for d in ("claims", "done") for p in (q.WT / d).glob("*.json")}
    n = tot = 0
    for r in q._source_rows(src):
        if (titles.get(r.get("lccn", "")) or {}).get("state", "Nebraska") != "Nebraska":
            continue
        tot += 1
        if q._source_tid(r, 1, src) not in taken:
            n += 1
    return n, tot


def unfetched_nebraska():
    sys.path.insert(0, str(HERE))
    S = _load("adv_scrape", HERE / "adv_scrape.py")
    done, _ = S.hf_done()
    try:
        F = _load("adv_fetch_g", HERE / "adv_fetch.py")
        done.update(F.pending_done())
    except Exception:
        pass
    with gzip.open(ROOT / "data" / "portal" / "adv" / "sample.tsv.gz", "rt") as f:
        neb = [r["unit"] for r in csv.DictReader(f, delimiter="\t") if (r.get("state") or "Nebraska") == "Nebraska"]
    return sum(1 for u in neb if u not in done), len(neb)


def unstaged():
    RS = _load("reading_stage_g", HERE / "reading_stage.py")
    staged = {Path(p).name.removesuffix(".jsonl.gz") for p in RS.list_dir(RS.STAGE_REGIONS)}
    return {s: sum(1 for sh in RS.source_shards(s) if f"{s}-{sh}" not in staged) for s in ("adv", "unl")}


def check(q, min_unclaimed=MIN_UNCLAIMED):
    un, tot = unclaimed_nebraska(q)
    uf, nt = unfetched_nebraska()
    us = unstaged()
    alarm = un < min_unclaimed and (uf > 0 or sum(us.values()) > 0)
    return {"at": q.now().isoformat(), "nebraska_unclaimed": un, "nebraska_in_index": tot,
            "nebraska_unfetched_units": uf, "nebraska_sample_units": nt, "unstaged_shards": us,
            "min_unclaimed": min_unclaimed, "alarm": alarm}


def report(r, out=print):
    msg = (f"Nebraska portal issues: {r['nebraska_unclaimed']} unclaimed of {r['nebraska_in_index']} in "
           f"markets_portal; {r['nebraska_unfetched_units']} of {r['nebraska_sample_units']} Nebraska Advantage "
           f"title-months not fetched; unstaged shards {r['unstaged_shards']}")
    if r["alarm"]:
        out(f"::error title=Nebraska portal backlog low::{msg} -- fewer than {r['min_unclaimed']} unclaimed while "
            "work remains: check scrape_portals (adv/unl fetch + staging) and portal_queue")
    else:
        out(msg)
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a") as fh:
            fh.write(("- **ALARM** " if r["alarm"] else "- ") + msg + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min", type=int, default=MIN_UNCLAIMED)
    ap.add_argument("--write", action="store_true", help="store portal_guard.json on queue-state")
    a = ap.parse_args()
    try:
        q = _load("nebraska_guard_queue", ROOT / "scripts" / "queue.py")
        q.ensure_worktree()
        r = check(q, a.min)
    except Exception as e:          # a guard must never break the job it runs in
        print(f"::warning::nebraska_guard could not check ({type(e).__name__}: {e})")
        return
    report(r)
    if a.write:
        (q.WT / "portal_guard.json").write_text(json.dumps(r, indent=1))
        if not q.push_change(["portal_guard.json"], "queue: Nebraska portal guard [skip ci]"):
            print("(portal_guard.json not pushed)")


if __name__ == "__main__":
    main()
