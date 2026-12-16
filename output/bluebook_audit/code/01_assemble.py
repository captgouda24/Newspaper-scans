"""Assemble every finished bluebook_routes result on the queue-state branch into flat tables.

Usage: python3 01_assemble.py QUEUE_FOLDER OUT_DIR [VERSIONS_TSV]
QUEUE_FOLDER: a (sparse) checkout of queue-state holding results/bluebook_routes, archive/results/bluebook_routes,
archive/index and done/BB_*.json. Archived results are read the way scripts/queue_view.py reads them: parts in order,
a later part replaces a task's whole folder, a live results folder hides its archived files.
VERSIONS_TSV: main_commit -> rules version (v1/v2), from the RULES text at that commit.
Writes readings.csv (one row per task reading), routes.csv.gz, places.csv.gz. Reader identity is reduced to a role
(lane model); volunteer names are not written (public repo)."""
import csv, glob, gzip, json, os, re, sys

Q, OUT = sys.argv[1], sys.argv[2]
VER = {}
if len(sys.argv) > 3:
    for ln in open(sys.argv[3]):
        f = ln.rstrip("\n").split("\t")
        if len(f) >= 5:
            VER[f[0]] = (f[2], f[3], f[4])
os.makedirs(OUT, exist_ok=True)


def part_key(p):
    h, _, n = p.partition("-")
    return (h, int(n) if n.isdigit() else 0)


res = {}      # tid -> routes.json dict
src = {}
parts = sorted(glob.glob(f"{Q}/archive/results/bluebook_routes/*.jsonl.gz"),
               key=lambda f: part_key(os.path.basename(f)[:-9]))
for f in parts:
    for ln in gzip.decompress(open(f, "rb").read()).split(b"\n"):
        if not ln:
            continue
        tab = ln.index(b"\t")
        rel = ln[:tab].decode()
        if not rel.endswith("/routes.json"):
            continue
        tid = rel.split("/")[2]
        res[tid] = json.loads(json.loads(ln[tab + 1:]))
        src[tid] = "archive:" + os.path.basename(f)
for f in glob.glob(f"{Q}/results/bluebook_routes/*/routes.json"):
    tid = f.split("/")[-2]
    res[tid] = json.load(open(f))
    src[tid] = "live"

done = {}
for f in glob.glob(f"{Q}/done/BB_*.json"):
    d = json.load(open(f))
    done[d["task_id"]] = d

shards = {r["task_id"]: r for r in csv.DictReader(open("data/maps/bluebook_shards.csv"))}


def base_id(tid):
    return re.sub(r"_R\d*$", "", tid)


def reader_of(d):
    n = (d or {}).get("notes") or ""
    m = re.search(r"path=bluebook_routes (\S+) (\w+)", n)
    if m:
        return f"lane-{m.group(1)}-{m.group(2)}"
    m = re.search(r"model[=: ]+([\w.-]+)", n)
    return f"hand-{m.group(1)}" if m else "hand-unknown"


rd_rows, r_rows, p_rows = [], [], []
for tid in sorted(set(res) | set(done)):
    d = res.get(tid)
    dm = done.get(tid)
    b = base_id(tid)
    sh = shards.get(b, {})
    ver = VER.get((dm or {}).get("main_commit"), ("?", "?", "?"))
    is_rep = tid != b
    rd = dict(task_id=tid, base_id=b, replicate=int(is_rep), has_result=int(d is not None), has_done=int(dm is not None),
              source=src.get(tid, ""), done_at=(dm or {}).get("done_at", ""), reader=reader_of(dm),
              main_commit=((dm or {}).get("main_commit") or "")[:10], rules_version=ver[0], prose_rule=ver[1],
              station_rule=ver[2], tier=sh.get("tier", ""), archive_id=sh.get("archive_id") or (d or {}).get("archive_id", ""),
              series=sh.get("series", ""), year=sh.get("year") or (d or {}).get("year", ""),
              volume=sh.get("volume") or (d or {}).get("volume", ""), region=sh.get("region", ""),
              shard_states=sh.get("states", ""), n_core=len((d or {}).get("leaves") or []),
              none_found=int(bool((d or {}).get("none_found"))), n_routes=len((d or {}).get("routes") or []),
              tokens=(dm or {}).get("tokens", ""), notes=((d or {}).get("notes") or "")[:300])
    rd_rows.append(rd)
    if d is None:
        continue
    for i, r in enumerate(d.get("routes") or []):
        pl = r.get("places") or []
        mis = [p.get("mi") for p in pl if isinstance(p.get("mi"), (int, float))]
        rid = f"{tid}#{i}"
        r_rows.append(dict(route_uid=rid, task_id=tid, base_id=b, replicate=int(is_rep), route=r.get("route", ""),
                           origin=r.get("origin", ""), destination=r.get("destination", ""), total_mi=r.get("total_mi"),
                           reverse_route=r.get("reverse_route", ""), complete=r.get("complete"),
                           n_places=len(pl), last_mi=mis[-1] if mis else None,
                           n_null_mi=sum(1 for p in pl if p.get("mi") is None),
                           n_notes=sum(1 for p in pl if p.get("note")),
                           notes_kinds=";".join(sorted({str(p.get("note")) for p in pl if p.get("note")})),
                           surface=(r.get("surface") or "").replace("\n", " "),
                           year=rd["year"], volume=rd["volume"], archive_id=rd["archive_id"], series=rd["series"],
                           tier=rd["tier"], region=rd["region"], reader=rd["reader"], rules_version=rd["rules_version"]))
        for j, p in enumerate(pl):
            p_rows.append(dict(route_uid=rid, task_id=tid, base_id=b, replicate=int(is_rep), route=r.get("route", ""),
                               seq=j, name=p.get("name", ""), mi=p.get("mi"), printed_mi=p.get("printed_mi"),
                               note=p.get("note") or "", page=p.get("page"), leaf=p.get("leaf"),
                               year=rd["year"], volume=rd["volume"], archive_id=rd["archive_id"],
                               reader=rd["reader"], rules_version=rd["rules_version"]))


def dump(name, rows):
    op = (lambda p: gzip.open(p, "wt", newline="")) if name.endswith(".gz") else (lambda p: open(p, "w", newline=""))
    with op(f"{OUT}/{name}") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


dump("readings.csv", rd_rows)
dump("routes.csv.gz", r_rows)
dump("places.csv.gz", p_rows)
print(len(rd_rows), "readings;", sum(r["has_result"] for r in rd_rows), "with results;", len(r_rows), "routes;",
      len(p_rows), "places")
