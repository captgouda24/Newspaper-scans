"""List finished market_local issues that the distant filter's local override would reopen (does not requeue anything).

  python3 -I scripts/markets/local_override_requeue.py --cache DIR [--ref origin/queue-state] [--out LIST.tsv]
         [--max-fetch N] [--nonempty] [--kept-sample N]

An issue is a candidate when the distant filter dropped a region of it (regions.json "distant_filter") and its read
found no local report. For each, the page ALTO of every dropped region is fetched once from tile.loc.gov (through the
machine-wide LoC rate limiter; cached in DIR/<task id>/alto/, rerunning reuses the cache) using the page's IIIF
address (from regions.json, or the bulk pre-locate record in data/markets/bulk_regions/), and
distant_filter.override() is run: an issue with a new "local_override" crop is listed. Issues whose page has no
known IIIF address (located in a feeder work directory) are fetched through the legacy chroniclingamerica.loc.gov
ALTO address (counted as a loc.gov JSON request: 15 a minute machine-wide); "unchecked" is left for fetch failures and
--max-fetch. --nonempty also checks issues whose read did find local reports, and --kept-sample N fetches the
pages of N issues whose KEPT regions name a big city (both for scripts/experiments/local_override_eval.py).

Output TSV columns: task_id, status (reopen | unchecked | no_change | has_local), era (lccn:decade),
era_has_local (does any finished issue of that paper-decade have a local report now: "no" means the era is closed or
still being sampled, and a reopened issue would open it), new_crops, first crop's OCR text.
"""
import argparse, collections, glob, gzip, json, os, random, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts", "experiments"))
import distant_filter as DF  # noqa: E402
from local_override_eval import git_json, titles, page_id  # noqa: E402


def results(ref):
    ls = subprocess.run(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", ref, "--", "results/market_local"],
                        capture_output=True, text=True).stdout.split()
    J = git_json(ref, [p for p in ls if p.endswith((".json",))])
    out = collections.defaultdict(dict)
    for p, d in J.items():
        _, _, tid, f = p.split("/")
        out[tid][f[:-5]] = d
    return out


def has_local(iss):
    return any(not r.get("distant") and r.get("rows") for r in (iss or {}).get("reports") or [])


def chronam_alto(tid, seq):
    """The legacy chroniclingamerica.loc.gov address of a page's ALTO (redirects to tile.loc.gov storage): for issues
    located in a feeder work directory, whose regions.json keeps no IIIF address. Counted as a loc.gov JSON request by
    the rate limiter (15 a minute)."""
    _, lccn, de = tid.removesuffix("_R").split("_")[:3]
    return (f"https://chroniclingamerica.loc.gov/lccn/{lccn}/{de[:4]}-{de[4:6]}-{de[6:8]}/ed-{int(de.split('e')[1])}/"
            f"seq-{int(seq)}/ocr.xml")


def bulk_bases():
    B = {}
    for f in glob.glob(os.path.join(ROOT, "data", "markets", "bulk_regions", "*.jsonl.gz")):
        with gzip.open(f, "rt") as fh:
            for line in fh:
                d = json.loads(line)
                B[d["issue"]] = {p["page_seq"]: p["iiif_base"] for p in d["pages"] if DF.alto_url(p.get("iiif_base"))}
    return B


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/queue-state")
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", default="local_override_requeue.tsv")
    ap.add_argument("--max-fetch", type=int, default=5000)
    ap.add_argument("--nonempty", action="store_true")
    ap.add_argument("--kept-sample", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=1.5, help="extra seconds between fetches (be gentle with loc.gov)")
    a = ap.parse_args()
    R = results(a.ref)
    T = titles()
    B = bulk_bases()
    era_local = collections.defaultdict(bool)
    for tid, d in R.items():
        p = tid.split("_")
        era_local[f"{p[1]}:{int(p[2][:4]) // 10 * 10}"] |= has_local(d.get("issue"))
    todo = []
    for tid, d in sorted(R.items()):
        reg = d.get("regions") or {}
        if (reg.get("distant_filter") or {}).get("dropped") and (a.nonempty or not has_local(d.get("issue"))):
            todo.append((tid, "dropped"))
    if a.kept_sample:
        ks = [tid for tid, d in sorted(R.items()) if has_local(d.get("issue")) and any(
            not r.get("source") and DF.cities_in(DF.head_text(r.get("ocr_hint") or ""))
            for r in (d.get("regions") or {}).get("regions") or [])
              and B.get(tid.removesuffix("_R"))]
        random.Random(1).shuffle(ks)
        todo += [(t, "kept") for t in ks[:a.kept_sample]]
    fetched = 0
    rows = collections.Counter()
    with open(a.out, "w", encoding="utf-8") as out:
        out.write("task_id\tstatus\tera\tera_has_local\tnew_crops\tcrop_text\n")
        for tid, why in todo:
            d = R[tid]
            reg, iss = d["regions"], d.get("issue")
            place, state = T.get(tid.split("_")[1], (None, None))
            bases = {p["page_seq"]: p["iiif_base"] for p in reg.get("pages") or [] if DF.alto_url(p.get("iiif_base"))}
            bases = {**B.get(tid.removesuffix("_R"), {}), **bases}
            dropped = [{**x, "page_id": x.get("page_id") or page_id(tid, x["page_seq"])}
                       for x in (reg.get("distant_filter") or {}).get("dropped") or []]
            kept = [{**r, "page_id": r.get("page_id") or page_id(tid, r["page_seq"])} for r in reg.get("regions") or []]
            want = {x["page_seq"]: x["page_id"] for x in (dropped if why == "dropped" else
                    [r for r in kept if not r.get("source") and DF.cities_in(DF.head_text(r.get("ocr_hint") or ""))])}
            W = os.path.join(a.cache, tid)
            ok = True
            for s, pid in want.items():
                f = os.path.join(W, "alto", pid + ".xml")
                if os.path.exists(f):
                    continue
                u = DF.alto_url(bases.get(s)) or chronam_alto(tid, s)
                if not u or fetched >= a.max_fetch:
                    ok = False
                    continue
                fetched += 1
                __import__("time").sleep(a.sleep)
                if not DF._fetch_alto(u, f):
                    ok = False
            era = f"{tid.split('_')[1]}:{int(tid.split('_')[2][:4]) // 10 * 10}"
            if why == "kept":
                continue
            prm = {"pages": [{"place": place, "state": state}]}
            new = DF.override({"regions": kept, "distant_filter": {"dropped": dropped}, "pages": []}, prm, W, fetch=False)
            add = [r for r in new["regions"] if r.get("source") == "local_override"]
            st = "has_local" if has_local(iss) else "reopen" if add else "no_change" if ok else "unchecked"
            rows[st] += 1
            txt = add[0]["ocr_hint"].replace("\n", " / ").replace("\t", " ") if add else ""
            out.write(f"{tid}\t{st}\t{era}\t{'yes' if era_local[era] else 'no'}\t{len(add)}\t{txt}\n")
    print(dict(rows), f"pages fetched: {fetched}", f"-> {a.out}")


if __name__ == "__main__":
    main()
