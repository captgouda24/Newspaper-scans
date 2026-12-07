"""Cost test #3 data: for every finished issue with a local market report, fetch the OCR of the same paper's
previous issue (the latest earlier issue in the Chronicling America index, at most 14 days before), only the pages
that held the local report in the later issue.

python3 -I scripts/experiments/fetch_prev.py   (issues with >= 8 local rows, at most 2 per paper)
Writes work/cost_tests/ocr_ideas/prev/<issue>/{prev.json,<page_id>.xml}. All loc.gov requests go through
scripts/loc_rate.py (fetch_page_tiles.get, project User-Agent).
"""
import collections, datetime as dt, gzip, csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr_lib as L  # noqa: E402
sys.path.insert(0, os.path.join(L.ROOT, "scripts", "ads"))
import fetch_page_tiles as fpt  # noqa: E402

IDX = os.path.expanduser("~/.newspaper-queue/tasks/sources/index_markets_local.tsv.gz")
PREV = os.path.join(L.CACHE, "prev")


def main():
    # issues with a real local table (>= 8 rows), at most 2 per paper, so the loc.gov lookups stay few
    I, per = {}, collections.Counter()
    for k, v in sorted(L.issues().items()):
        if v["local_rows"] >= 8 and per[k.split("_")[1]] < 2:
            I[k] = v; per[k.split("_")[1]] += 1
    want = {iid.split("_")[1] for iid in I}
    dates = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(IDX, "rt"), delimiter="\t"):
        if r["lccn"] in want:
            dates[r["lccn"]].append((r["date"], int(r["edition"]), int(r["n_pages"])))
    for v in dates.values():
        v.sort()
    stats = collections.Counter()

    def one(item):
        iid, rec = item
        _, lccn, de = iid.split("_")
        d = f"{de[:4]}-{de[4:6]}-{de[6:8]}"
        earlier = [x for x in dates[lccn] if x[0] < d]
        if not earlier:
            stats["no earlier issue"] += 1; return
        pd_, ped, pn = earlier[-1]
        gap = (dt.date.fromisoformat(d) - dt.date.fromisoformat(pd_)).days
        if gap > 14:
            stats["gap>14"] += 1; return
        od = os.path.join(PREV, iid); os.makedirs(od, exist_ok=True)
        seqs = sorted({r["page_seq"] for r in rec["local_reports"]})
        meta = dict(issue=iid, prev_date=pd_, prev_edition=ped, gap_days=gap, pages={})
        page = dict(lccn=lccn, pub_date=pd_, edition=ped)
        pages, npg = fpt.resolve_issue(page, od)           # cached in prev/<issue>/_issues.json (one file per thread)
        for s in seqs:
            pid = f"{lccn}_{pd_.replace('-', '')}_e{ped}_s{s:02d}"
            fp = os.path.join(od, pid + ".xml")
            if not os.path.exists(fp):
                base = pages[s - 1] if pages and s <= len(pages) else None
                x = fpt.get("https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/")
                            + ".xml") if base else None
                if x:
                    open(fp, "wb").write(x)
            meta["pages"][s] = pid if os.path.exists(fp) else None
            stats["page ok" if os.path.exists(fp) else "page missing"] += 1
        json.dump(meta, open(os.path.join(od, "prev.json"), "w"), indent=1)
        stats["issues"] += 1

    # 3 threads; every request still waits for its slot in the machine-wide limiter (scripts/loc_rate.py)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:
        for n, _ in enumerate(ex.map(one, sorted(I.items()))):
            if n % 10 == 0:
                print(n, len(I), dict(stats), flush=True)
    print("DONE", dict(stats), flush=True)


if __name__ == "__main__":
    main()
