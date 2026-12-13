"""Fetch clean (unannotated) region crops and page ALTO OCR for the Paddle test sample, through the shared LoC limiter.

python3 -I scripts/paddle_test/fetch.py SAMPLE.json PARAMS_DIR OUTDIR
SAMPLE.json: [{"issue": id, "crops": [{"page_seq": n, "page_id": pid, "box": [x0,y0,x1,y1], "tag": str}], "alto": [page_seq...],
               "pages": [page_seq ...] (full page images, optional)}]
Writes OUTDIR/<issue>/<tag>.jpg, OUTDIR/<issue>/alto_s<NN>.xml, OUTDIR/<issue>/page_s<NN>.jpg, OUTDIR/<issue>/meta.json
Set LOC_RATE_FILE to the machine's shared limiter file (the reading run's) so this counts against the same budget.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "ads")); sys.path.insert(0, os.path.join(HERE, "..", "markets"))
import fetch_page_tiles as F          # noqa: E402  (shared limiter, UA, batch-version handling)
from prelocate import fetch as fetch_alto   # noqa: E402

FULL_PX = 4000   # long side of a full page image for screening (tiled locally into column strips)


def page_info(P, seq, regs, out):
    for pg in (regs or {}).get("pages", []):
        if pg.get("page_seq") == seq and pg.get("iiif_base"):
            base = pg["iiif_base"]; break
    else:
        p = next(p for p in P["pages"] if int(p["page_seq"]) == seq)
        base, _ = F.page_service(p, out)
    svc, dims = (F.resolve_service(base)[:2]) if base else (None, None)
    if not svc:      # some bulk region files carry a malformed iiif_base (scripts/markets/fix_bulk_iiif.py): ask loc.gov
        p = next(p for p in P["pages"] if int(p["page_seq"]) == seq)
        base, _ = F.page_service(dict(p, resolve=True), out)
        svc, dims = (F.resolve_service(base)[:2]) if base else (None, None)
    return svc, dims


def main():
    S = json.load(open(sys.argv[1])); PD, OUT = sys.argv[2], sys.argv[3]
    for it in S:
        iid = it["issue"]; d = os.path.join(OUT, iid); os.makedirs(d, exist_ok=True)
        mp = os.path.join(d, "meta.json")
        meta = json.load(open(mp)) if os.path.exists(mp) else {"svc": {}}
        P = json.load(open(os.path.join(PD, iid + ".json")))
        regs = it.get("regions")
        seqs = sorted({c["page_seq"] for c in it.get("crops", [])} | set(it.get("alto", [])) | set(it.get("pages", [])))
        for s in seqs:
            if not (meta["svc"].get(str(s)) or [None])[0]:
                svc, dims = page_info(P, s, regs, d)
                meta["svc"][str(s)] = [svc, dims]
                json.dump(meta, open(mp, "w"))
        for c in it.get("crops", []):
            fp = os.path.join(d, c["tag"] + ".jpg")
            svc, dims = meta["svc"][str(c["page_seq"])]
            if svc and not os.path.exists(fp):
                F.fetch_region(svc, dims, c["box"], fp, label=False)
        for s in it.get("alto", []):
            fp = os.path.join(d, f"alto_s{s:02d}.xml"); svc = meta["svc"][str(s)][0]
            if svc and not os.path.exists(fp):
                x = fetch_alto("https://tile.loc.gov/storage-services/service/" + svc.split("service:")[1].replace(":", "/") + ".xml")
                if x:
                    open(fp, "wb").write(x)
        for s in it.get("pages", []):
            fp = os.path.join(d, f"page_s{s:02d}.jpg"); svc = meta["svc"][str(s)][0]
            if svc and not os.path.exists(fp):
                b = F.get(f"{svc}/full/!{FULL_PX},{FULL_PX}/0/default.jpg")
                if b:
                    open(fp, "wb").write(b)
        print(iid, "ok", flush=True)


if __name__ == "__main__":
    main()
