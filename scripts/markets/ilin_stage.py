"""Stage Chronicling America page images for states outside the reading focus (default Illinois and Indiana) ahead of
reading, without changing what the queue reads or when (notes/ilin_prep.md).

Owner, 2026-12-10: "Start work on preparing Illinois and Indiana. Like scraping images, because our readers greatly
outrun scraping." The reading order is NOT touched: the queue-state index stays as it is (no layers 4/5 for these
states; adding them, or moving the states forward, is a separate owner decision). Only the staging is done early.

  python3 -I scripts/markets/ilin_stage.py plan [--states Illinois,Indiana]   # counts + data/markets/ilin_staging/
  python3 -I scripts/markets/ilin_stage.py run --hours 5 --per-min 15         # CI: stage shards until the budget
  python3 -I scripts/markets/ilin_stage.py status FILE                        # read-only: shards left, LoC block

What is staged (shards under market_local/page_images/ on HF, the names bulk_images.py / staged_images.py use):
  <batch>         the batch's monthly sample (month_rank 0 and screen issues): the same shard loc_prep.py's images job
                  makes when it gets to the batch; whichever job claims it first does it (claims branch loc-prep-claims).
  <batch>.fill4   weekly fill, twice a month, and <batch>.fill5 the other weeks: the issues scope_order.py --weekly would
                  put in layers 4 / 5 for these states (scope_order.week_fill on the states' rows, the same rule as for
                  the five focus states), unread, and not in a paper-decade the screen has closed (no local market in
                  its sample and extra runs). Decades still being screened are included (they are most of them here).
                  If the owner later runs scope_order.py --weekly with these states, loc_prep.py finds these shards on
                  HF and does not stage them again; staged_images.py serves them to readers whenever they get there.
Batches whose index rows already carry focus-state fill layers (multi-state LoC batches) get no fill shard from here:
the shard names would collide with loc_prep's.
A batch not yet pre-located is pre-located first (bulk_prelocate.process + loc_prep.push_main, claim kind prelocate).

Order: rank-0 shards, then .fill4, then .fill5; within each, batches with the most issues first.
Pace: bulk_images.py runs in a child process with loc_rate's storage and image gaps set to 60/--per-min (default 15 a
minute: the slot the Sanborn job had, so loc_prep 120 + this 15 stays at 135 of LoC's published 150 a minute even
counted as one client). The JSON gap stays at loc_rate's 4 s. LoC blocks: obeys loc_prep's block.json, and sets it on a
block (exit 75 from bulk_images), like loc_prep.py.
"""
import argparse, collections, csv, gzip, json, os, subprocess, sys, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))

ROOT = Path(HERE).parents[1]
OUT = ROOT / "data" / "markets" / "ilin_staging"
STATES = ("Illinois", "Indiana")
FILL_MIN = int(os.environ.get("ILIN_FILL_MIN", "5"))      # fill issues a shard needs
PAGES_PER_ISSUE = 1.06       # market pages a fill issue, measured on 17,600 focus fill issues (notes/loc_prep_actions.md)
MB_PER_PAGE = 4.5            # staged JPEG
SRC_MB_PER_PAGE = 5.6        # jp2 downloaded


def rank0(r):
    return r.get("month_rank") == "0" or r.get("screen") == "1"


def state_plan(rows, state_of, taken, eras, states, tid_of):
    """[issue dicts] for the states' rows: {"tid", "batch", "lccn", "state", "date", "group": "0" | "4" | "5", "era",
    "era_state", "read"}. rows in the queue's order; state_of {lccn: state}; taken: task ids claimed or done; eras
    {era: open | closed | extend | pending} (queue.era_status); tid_of(row) -> task id."""
    import scope_order
    idx = [i for i, r in enumerate(rows) if state_of.get(r["lccn"]) in states]
    fill = scope_order.week_fill(rows, idx)
    out = []
    for i in idx:
        r = rows[i]
        g = "0" if rank0(r) else (str(fill[i]) if i in fill else None)
        if g is None:
            continue
        era = (r.get("era") or "").removeprefix("m:")
        tid = tid_of(r)
        out.append({"tid": tid, "batch": r["batch"], "lccn": r["lccn"], "state": state_of[r["lccn"]],
                    "date": r["dateed"][:8], "group": g, "era": era, "era_state": eras.get(era) or "pending",
                    "read": int(tid in taken)})
    return out


def shards(issues, focus_fill_batches=(), fill_min=None):
    """[(shard, batch, group, [fill issue ids])] in staging order. Rank 0: every batch with a rank-0 issue (bulk_images
    picks the issues itself). Fill: unread issues outside closed decades, batches with at least fill_min of them and no
    focus-state fill (name clash)."""
    fill_min = FILL_MIN if fill_min is None else fill_min
    n0, fill = collections.Counter(), collections.defaultdict(list)
    for d in issues:
        if d["group"] == "0":
            n0[d["batch"]] += 1
        elif not d["read"] and d["era_state"] != "closed":
            fill[(d["batch"], d["group"])].append(d["tid"])
    out = [(b, b, "0", []) for b in sorted(n0, key=lambda b: (-n0[b], b))]
    for g in ("4", "5"):
        ks = sorted((k for k in fill if k[1] == g and k[0] not in focus_fill_batches and len(fill[k]) >= fill_min),
                    key=lambda k: (-len(fill[k]), k[0]))
        out += [(f"{b}.fill{g}", b, g, sorted(fill[(b, g)])) for b, _ in ks]
    return out


def market_pages(batch, ids, regions_dir=ROOT / "data" / "markets" / "bulk_regions"):
    """(issues found, market pages) of these issue ids in the batch's bulk_regions on main, or None if not
    pre-located: pages with a candidate region, else (as bulk_images) the pages without OCR."""
    p = Path(regions_dir) / f"{batch}.jsonl.gz"
    if not p.exists():
        return None
    ids, n_i, n_p = set(ids), 0, 0
    with gzip.open(p, "rt") as f:
        for line in f:
            d = json.loads(line)
            if d["issue"] not in ids:
                continue
            n_i += 1
            seqs = {int(g["page_seq"]) for g in d.get("regions", [])} or set(d.get("pages_without_ocr") or [])
            n_p += len(seqs)
    return n_i, n_p


# ---------------------------------------------------------------- queue state
def load_queue(wt=None):
    """(queue.py module, worktree) on a fresh queue-state checkout (loc_prep.plan's, read-only)."""
    import importlib.util, loc_prep
    if wt is None:
        loc_prep.fetch("main", "queue-state")
        wt = loc_prep.QWT
        if not wt.exists():
            loc_prep.git("worktree", "add", "-q", "--detach", str(wt), "origin/queue-state")
        loc_prep.git("checkout", "-q", "-f", "--detach", "origin/queue-state", cwd=wt)
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location("ns_queue_ilin", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    return q, Path(wt)


def compute(q, wt, states):
    """(issues, shards, rows of the states' batches, header) from a loaded queue module."""
    src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
    titles = json.loads((Path(wt) / src["titles"]).read_text())
    state_of = {k: (v or {}).get("state", "") for k, v in titles.items()}
    eras = q.era_status(src)
    taken = {p.stem for d in ("claims", "done") for p in (Path(wt) / d).glob("ML_*.json")}
    rows = list(q.defer_noncommercial(q._source_rows(src)))
    tid_of = lambda r: q._source_tid(r, 1, src)
    issues = state_plan(rows, state_of, taken, eras, states, tid_of)
    batches = {d["batch"] for d in issues}
    focus_fill = {r["batch"] for r in rows if r.get("layer") in ("4", "5") and state_of.get(r["lccn"]) not in states}
    sh = shards(issues, focus_fill & batches)
    with gzip.open(Path(wt) / src["index"], "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
    return issues, sh, [r for r in rows if r["batch"] in batches], hdr


def write_index(path, rows, hdr, issues):
    """The states' batches' index rows (every state: bulk_prelocate and the rank-0 shard want the whole batch), with
    column layer set to 4/5 for this plan's fill issues and cleared on other rows of those groups, for bulk_images.py
    --index. Never written to queue-state."""
    lay = {d["tid"]: d["group"] for d in issues if d["group"] in ("4", "5")}
    cols = hdr if "layer" in hdr else hdr + ["layer"]
    with gzip.open(path, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            tid = f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
            r = dict(r, layer=lay.get(tid, ""))
            fh.write("\t".join(r.get(c, "") for c in cols) + "\n")


def summarize(issues, sh, on_hf=frozenset()):
    """Per state and group: issues, unread, by decade state; shard counts; page and GB estimates (measured market pages
    where the batch is pre-located on main, else PAGES_PER_ISSUE)."""
    s = {}
    for d in issues:
        k = f"{d['state']}|{d['group']}"
        c = s.setdefault(k, collections.Counter())
        c["issues"] += 1
        c["unread"] += 1 - d["read"]
        c[f"era_{d['era_state']}"] += 1
    tot = {"shards": len(sh), "shards_on_hf": sum(1 for x in sh if x[0] in on_hf), "pages_est": 0, "issues": 0,
           "pages_measured": 0, "issues_measured": 0}
    per = []
    for shard, b, g, ids in sh:
        if shard in on_hf:
            continue
        want = ids if g != "0" else [d["tid"] for d in issues if d["batch"] == b and d["group"] == "0"]
        m = market_pages(b, want)
        pages = m[1] if m else round(PAGES_PER_ISSUE * len(want))
        if m:
            tot["pages_measured"] += m[1]
            tot["issues_measured"] += m[0]
        tot["pages_est"] += pages
        tot["issues"] += len(want)
        per.append((shard, b, g, len(want), pages, bool(m)))
    tot["gb_hf"] = round(tot["pages_est"] * MB_PER_PAGE / 1000, 1)
    tot["gb_loc"] = round(tot["pages_est"] * SRC_MB_PER_PAGE / 1000, 1)
    return {k: dict(v) for k, v in sorted(s.items())}, tot, per


def hf_listing():
    from huggingface_hub import HfApi
    fs = HfApi().list_repo_files("captgouda24/newspaper-ads-data", repo_type="dataset")
    img = {Path(f).name.removesuffix(".tar") for f in fs
           if f.startswith("market_local/page_images/") and f.endswith(".tar") and "_partial" not in f}
    pre = {Path(f).name.removesuffix(".jsonl.gz") for f in fs if f.startswith("market_local/bulk_regions/")}
    return img, pre


def cmd_plan(a):
    q, wt = load_queue(Path(a.wt) if a.wt else None)
    states = tuple(s.strip() for s in a.states.split(",") if s.strip())
    issues, sh, _, _ = compute(q, wt, states)
    img, _ = hf_listing()
    by, tot, per = summarize(issues, sh, img)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "issues.tsv.gz", "wt") as fh:
        cols = ["tid", "batch", "lccn", "state", "date", "group", "era", "era_state", "read"]
        fh.write("\t".join(cols) + "\n")
        for d in issues:
            fh.write("\t".join(str(d[c]) for c in cols) + "\n")
    with open(out / "shards.tsv", "w") as fh:
        fh.write("shard\tbatch\tgroup\tissues\tmarket_pages\tpages_measured\n")
        for x in per:
            fh.write("\t".join(str(v) for v in (*x[:5], int(x[5]))) + "\n")
    summary = {"states": states, "made": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "by_state_group": by,
               "to_stage": tot}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


# ---------------------------------------------------------------- staging run
def paced_images(per_min, argv):
    """bulk_images.main() with loc_rate's storage/image gaps at 60/per_min (child process entry)."""
    import loc_rate, bulk_images
    loc_rate.GAP["storage"] = loc_rate.GAP["image"] = max(loc_rate.GAP["storage"], 60.0 / per_min)
    sys.argv = ["bulk_images.py", *argv]
    bulk_images.main()
    if bulk_images.BLOCKED.is_set():
        sys.exit(75)


def cmd_run(a):
    import loc_prep, bulk_prelocate
    loc_prep.W.mkdir(parents=True, exist_ok=True)
    loc_prep.OWNER = os.environ.get("LOC_PREP_OWNER") or loc_prep.OWNER
    t0 = time.time()
    left_min = lambda: a.hours * 60 - (time.time() - t0) / 60
    q, wt = load_queue(Path(a.wt) if a.wt else None)
    states = tuple(s.strip() for s in a.states.split(",") if s.strip())
    issues, sh, rows, hdr = compute(q, wt, states)
    idx = loc_prep.W / "index_ilin.tsv.gz"
    write_index(idx, rows, hdr, issues)
    img, pre = hf_listing()
    main_has = {Path(p).name.removesuffix(".jsonl.gz") for p in
                loc_prep.git("ls-tree", "--name-only", "origin/main", "data/markets/bulk_regions/").split()}
    claims, block = loc_prep.claims_read()
    todo = [x for x in sh if x[0] not in img and not loc_prep.held(claims, "images", x[0])]
    log = loc_prep.log
    log(f"ilin: {len(sh)} shards for {'/'.join(states)}, {len(todo)} to do; next {[x[0] for x in todo[:6]]}")
    if a.status:
        st = {"shards": len(sh), "left": len(todo), "block_left_s": round(loc_prep.block_left(block))}
        Path(a.status).write_text(json.dumps(st) + "\n")
        return 0
    if not todo:
        log("nothing left to do")
        return 0
    rows_of = collections.defaultdict(dict)
    for r in rows:
        rows_of[r["batch"]][f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"] = r
    n = 0
    for shard, b, g, ids in todo:
        if left_min() < a.reserve_min:
            log(f"ilin: budget: {left_min():.0f} min left; {n} shards done; exiting")
            break
        if a.max_shards and n >= a.max_shards:
            break
        if loc_prep.blocked():
            log("LOC BLOCKED (block.json on the claims branch): exiting 0")
            return 0
        if b not in pre and b not in main_has:          # pre-locate first (rank-0 shard and fill need the regions)
            if not loc_prep.claim("prelocate", b):
                continue
            status = "failed"
            try:
                found = bulk_prelocate.process(b, rows_of[b], max_time=min(7200, max(600, (left_min() - 5) * 60)))
                if found is not None:
                    pre.add(b)
                    loc_prep.push_main(b)
                    status = "done"
            except bulk_prelocate.LocBlocked as e:
                status = "released"
                loc_prep.block_set(f"{e} ({loc_prep.OWNER}, {b})")
                return 0
            except Exception as e:
                log(f"{b}: prelocate error {type(e).__name__}: {e}")
            finally:
                for f in (bulk_prelocate.WORK / f"{b}.tar.bz2", bulk_prelocate.WORK / f"{b}.jsonl.gz"):
                    f.unlink(missing_ok=True)
                loc_prep.release("prelocate", b, status, "ilin_stage.py")
            if status != "done":
                continue
        if not loc_prep.claim("images", shard):
            continue
        status, note = "released", "interrupted"
        try:
            if bulk_prelocate.on_hf(f"market_local/page_images/{shard}.tar"):
                status, note = "released", "already on HF"
                continue
            argv = ["--batches", b, "--ranks", g, "--workers", "4", "--index", str(idx),
                    "--hours", f"{max(0.2, (left_min() - 3) / 60):.2f}", "--reserve-min", "10"]
            if g != "0":
                f = loc_prep.W / f"issues_{shard}.txt"
                f.write_text("\n".join(ids) + "\n")
                argv += ["--issues", str(f)]
            t1 = time.time()
            r = subprocess.run([sys.executable, "-I", __file__, "_images", str(a.per_min), *argv], cwd=ROOT,
                               env=dict(os.environ, LOC_BLOCK_EXIT="1"))
            loc_prep.step_log("ilin_images", shard, len(ids), 0, round(time.time() - t1), r.returncode)
            log(f"{shard}: images step ended (exit {r.returncode}) in {time.time() - t1:.0f} s")
            if r.returncode == 75:
                note = "LoC blocked"
                loc_prep.block_set(f"bulk_images: repeated 429/CAPTCHA ({loc_prep.OWNER}, {shard})")
                return 0
            status, note = ("done", "ilin_stage.py") if r.returncode == 0 else ("failed", f"exit {r.returncode}")
            n += r.returncode == 0
        finally:
            import shutil
            shutil.rmtree(bulk_prelocate.WORK / "images" / shard, ignore_errors=True)
            (loc_prep.W / f"issues_{shard}.txt").unlink(missing_ok=True)
            loc_prep.release("images", shard, status, note)
    log(f"ilin: {n} shards staged this run")
    return 0


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "_images":
        return paced_images(float(sys.argv[2]), sys.argv[3:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("plan", "run", "status"))
    ap.add_argument("status_file", nargs="?")
    ap.add_argument("--states", default=",".join(STATES))
    ap.add_argument("--wt", help="queue-state worktree (default: loc_prep's, refreshed)")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--hours", type=float, default=5.0)
    ap.add_argument("--reserve-min", type=float, default=30)
    ap.add_argument("--per-min", type=float, default=15, help="LoC storage/image requests a minute (default 15)")
    ap.add_argument("--max-shards", type=int, default=0)
    a = ap.parse_args()
    a.status = a.status_file if a.cmd == "status" else None
    if a.cmd == "status" and not a.status:
        ap.error("status needs FILE")
    return cmd_plan(a) if a.cmd == "plan" else cmd_run(a)


if __name__ == "__main__":
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass
    sys.exit(main())
