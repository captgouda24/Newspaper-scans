#!/usr/bin/env python3
"""Turn accepted nd results into the folders the project queue takes, with no further reading.
Usage: package_tasks.py <coordinator data dir> [--jobs N] [--loop SECONDS] [--again] [--task ID ...]
--again: package everything once more, also what is up to date. Do it once when an edition's run has finished: a
task packaged while its neighbour was not read yet could not look over its edge (neighbour_heads).

For every accepted task that has a trace (worker 0.4.0 on) and no up-to-date package (PACKAGER), package() builds the
task's rows again from the two stored readings, with the rules of this checkout:
  - rebuild_task.py runs the pipeline's own steps on the trace: sanitising, the towns (dun_towns.py) and
    scripts/dun/build_rows.py. It is given the running heads of the pages (from the trace, worker 0.6.0 on; for older
    results from <data>/running_heads/<loc_id>.json, which running_heads.py reads from the scans) and what the task
    before carried out, so the volumes are packaged in page order (package_volume);
  - a city that begins and ends inside one page takes the name the worker gave it at the time (recover_cities), for
    traces that do not hold the city headings (before worker 0.6.2);
  - towns.csv lists the towns of the task in reading order, with county, map grid, population and number of firms.
The second, independent town reading of the task guide (scripts/dun/town_index.py: Library of Congress OCR plus
tesseract) is not run: where it disagreed with the readers, a check against the scans found the readers right on 33
of 36 rows (2026-12-11).

Result: <data>/submissions/<task>/out/ with the strip .txt files, rows.csv, check_report.txt and towns.csv, and
<task>/entry.json, one entry of a `scripts/queue.py done-many --file` list (<data>/submissions/batch.json holds them
all). Nothing is sent anywhere: publishing is a separate step (nd/tools/hf_upload.py). No OCR and no network: a task
takes under a second. --loop keeps looking for new results.

After packaging, finish() writes out/rows.csv of every package again from the rows as built (<task>/rows.read.csv, not
submitted), adding three columns that say where the values are from (state_source, town_source, running_head) and
three repairs; see its docstring."""
import csv, json, os, re, shutil, sqlite3, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(R / "scripts/smallmodel"))
import dun_trace  # noqa: E402
from dun_heads import parse_head  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebuild_task  # noqa: E402

# 2: the readers' towns are kept (no town index). 3: rows.read.csv kept for finish(). 4: the rows are built again from
# the two readings with the pipeline rules of this checkout and the pages' running heads. An older package is made again.
# 5: town rules of 2026-12-12 (a city's start seen in one column); rows of pages between two states set aside.
# 6: cities that begin and end inside one page take the name the worker gave them (recover_cities).
PACKAGER = 7                                            # 7: towns.csv built from the rows
NO_CITY = "(city, heading not read)"                    # scripts/smallmodel/dun_towns.py
CONT = "(continued from previous task)"                # scripts/dun/build_rows.py: a row above the task's first town heading
TOWN_FIELDS = ["image", "side", "column", "segment", "town", "county", "grid", "population", "banking_note", "other_note", "firms"]


def accepted(con):
    q = """SELECT tr.task_id, sub.id, sub.path, sub.summary FROM stretches s
           JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
           JOIN task_results tr ON tr.submission_id = sub.id WHERE s.kind = 'main' AND s.status = 'done'"""
    return con.execute(q).fetchall()


def run(cmd, log):
    r = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True)
    log.write(f"$ {' '.join(map(str, cmd[:1]))} -> {r.returncode}\n{r.stdout[-2000:]}{r.stderr[-2000:]}\n")
    return r.returncode


def towns(trace, work):
    """The towns of the task in reading order, from the rows as built: one line for each run of rows under one town,
    with where it starts, the county, population and banking note the rows carry, the map grid and other note of the
    town's heading where the readers wrote one, and the number of firms. (Until 2026-12-12 this listed the heading
    lines of the pipe files, which include the readers' false headings: a slice of Wheeling's heading read as
    "ROANOKE" stood here with 307 firms while the rows, rightly, said WHEELING.)"""
    heads = {}
    for s in trace["strips"]:
        f = work / s["file"].replace(".jpg", ".txt")
        for l in (f.read_text(encoding="utf-8").split("\n") if f.is_file() else []):
            p = [x.strip() for x in l.split("|")] + [""] * 7
            if p[0] == "T" and p[1] not in ("", "?") and not l.rstrip().endswith("|cont"): heads.setdefault(p[1], (p[3], p[6]))
    out, cur = [], None
    rows = work / "rows.csv"
    for r in (csv.DictReader(open(rows, newline="", encoding="utf-8")) if rows.is_file() and rows.stat().st_size else []):
        if cur is None or cur["town"] != r["town"] or cur["_state"] != r["state"]:
            g = heads.get(r["town"], ("", ""))
            cur = dict(image=int(r["image"]), side=r["side"], column=int(r["column"]), segment=int(r["segment"]), town=r["town"], county=r["county"],
                       grid=g[0], population=r["town_population_if_given"], banking_note=r["banking_note"], other_note=g[1], firms=0, _state=r["state"])
            out.append(cur)
        cur["firms"] += 1
    for x in out: x.pop("_state")
    return out


def recover_cities(trace, work):
    """A city that begins and ends inside one page (Charleston, Wheeling, Galveston) has a state for running head, so
    only its full-width heading names it. The worker read that heading (dun_city_headings.py) and named the city's
    rows, but kept the heading nowhere except in the lines it wrote, and the rebuild, which has no such reading,
    leaves the block as NO_CITY. So the name is taken back from the worker's own final lines: a continued-town name
    that the worker wrote in at least three columns of the page side is a city of that page, and a NO_CITY line gets
    the nearest such name in the same strip (or, at the top of a later crop, the one found above it in the column).
    Returns the number of lines named. (Traces of worker 0.6.2 on hold the headings themselves, as city_headings.)"""
    old = {s["file"].replace(".jpg", ".txt"): [l for l in (s.get("final") or [])] for s in trace["strips"]}
    side_of = lambda n: re.search(r"_(\d{4}_[LR])_c(\d)_s\d\.txt$", n)
    cities = {}                                          # page side -> {name: set of columns}
    for n, lines in old.items():
        m = side_of(n)
        for l in lines:
            p = l.split("|")
            if m and p[0] == "T" and l.rstrip().endswith("|cont") and len(p) > 1 and real_town(p[1].strip()) and p[1].strip() == p[1].strip().upper():
                cities.setdefault(m.group(1), {}).setdefault(p[1].strip(), set()).add(m.group(2))
    named = 0; cur = {}                                  # (page side, column) -> the city named last in that column
    for f in sorted(work.glob("*_c?_s?.txt")):
        m = side_of(f.name)
        if not m: continue
        ok = {c for c, cols in cities.get(m.group(1), {}).items() if len(cols) >= 3}
        lines = f.read_text(encoding="utf-8").split("\n"); key = (m.group(1), m.group(2)); hit = False
        was = [(i, l.split("|")[1].strip()) for i, l in enumerate(old.get(f.name, [])) if l.startswith("T|") and l.rstrip().endswith("|cont") and l.split("|")[1].strip() in ok]
        for j, l in enumerate(lines):
            if not l.startswith(f"T|{NO_CITY}|"): continue
            near = min(was, key=lambda w: abs(w[0] - j)) if was else None
            if near and abs(near[0] - j) <= 8: cur[key] = near[1]
            if cur.get(key): lines[j] = f"T|{cur[key]}|||||cont"; named += 1; hit = True
        if hit: f.write_text("\n".join(lines), encoding="utf-8")
    return named


def neighbour_heads(data, task, where):
    """The running heads kept in the traces of the tasks just before and after `task` (worker 0.6.0 on), so that the
    town rules can look one page over a task's edge: {} when those tasks are not read yet or hold none.
    `where`: {task id: results path} of the accepted tasks."""
    m = re.match(r"(D.+_)(\d{4})$", task); out = {}
    for step in (-2, 2):
        nb = f"{m.group(1)}{int(m.group(2)) + step:04d}" if m else None
        try: out.update(dun_trace.load(data / where[nb] / nb / "trace.json.gz").get("running_heads") or {})
        except (KeyError, OSError, ValueError): pass
    return out


def package(data, task, sub_id, path, summary, carry=None, where=None):
    """Build the package of one task. The rows are built again from the stored readings (rebuild_task.py: sanitising,
    towns and build_rows.py as they are in this checkout), with the running heads of the volume (<data>/running_heads/,
    read by running_heads.py for results older than worker 0.6.0) and those the worker stored in the trace, and with
    the town and city carried out of the task before (`carry`). Returns the entry, with carry_out for the next task."""
    dst = data / "submissions" / task; tr = data / path / task / "trace.json.gz"; out = dst / "out"
    shutil.rmtree(dst, ignore_errors=True); dst.mkdir(parents=True)
    t = dun_trace.load(tr); log = open(dst / "package.log", "w")
    try: vol = json.load(open(data / "running_heads" / f"{t['loc_id']}.json"))
    except (OSError, ValueError): vol = {}
    heads = {**vol, **neighbour_heads(data, task, where or {}), **(t.get("running_heads") or {})}; hf = None
    if heads: hf = dst / "heads.json"; json.dump(heads, open(hf, "w"), ensure_ascii=False)
    cf = None
    if t.get("city_headings"): cf = dst / "city_headings.json"; json.dump(t["city_headings"], open(cf, "w"), ensure_ascii=False)
    try: work, plog = rebuild_task.rebuild(tr, dst / "rebuild", cf, True, hf, carry or dict(town=None, city=None))
    except SystemExit as e: log.write(f"rebuild failed: {e}\n"); return None
    log.write(plog[-4000:] + "\n")
    tw = next((json.loads(l[7:]) for l in plog.splitlines() if l.startswith("towns: ")), {})
    carry_out = dict(town=tw.get("carry_town") or (carry or {}).get("town"), city=tw.get("carry_city"))
    if not (work / "rows.csv").exists(): log.write("no rows.csv: not packaged\n"); return None
    got = recover_cities(t, work)
    if got:                                              # the rows again, from the pipe files as they are now
        log.write(f"{got} city lines named from the worker's own lines\n")
        run([R / "scripts/dun/build_rows.py", work, "--edition", t["edition"], "--loc-id", t["loc_id"], "--towns-from-index"]
            + (["--state", t["state"]] if t.get("state") else []), log)
    out.mkdir()
    for f in sorted(work.glob("*_c?_s?.txt")) + [work / "rows.csv", work / "check_report.txt"]:
        if f.exists(): shutil.copy(f, out / f.name)
    with open(out / "towns.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, TOWN_FIELDS); w.writeheader(); w.writerows(towns(t, work))
    shutil.copy(work / "rows.csv", dst / "rows.read.csv"); shutil.rmtree(dst / "rebuild")
    if hf: hf.unlink()
    if cf: cf.unlink()
    rows = max(0, sum(1 for _ in csv.reader(open(out / "rows.csv", newline="", encoding="utf-8"))) - 1) if (out / "rows.csv").stat().st_size else 0
    rep = (out / "check_report.txt").read_text(encoding="utf-8") if (out / "check_report.txt").exists() else ""
    hard = int(m.group(1)) if (m := re.search(r"HARD ERRORS \((\d+)\)", rep)) else 0
    v = json.loads(summary or "{}") or {}; p = t.get("pipeline") or {}
    note = (f"machine read by the nd small-model pipeline (worker {v.get('worker_version')}, readers {p.get('reader_a')}/{p.get('reader_b')}, "
            f"merge {p.get('merge_rules')}); rows built again by packager {PACKAGER}: "
            + ("towns from the readers' headings, cities and states from each page's running head"
               if heads else "towns as read, state from the task (no running heads for this volume)")
            + f"; {hard} hard errors left flagged in check_report.txt; no spot check by a person")
    host = os.environ.get("ND_HOST_DATA")                 # the data folder's path outside the container, for queue.py
    entry = dict(id=task, results=str(out).replace(str(data), host, 1) if host else str(out), items=rows, tokens=0, notes=note)
    json.dump(dict(entry, submission_id=sub_id, hard_errors=hard, packager=PACKAGER, state_hint=t.get("state") or "", heads=bool(heads),
                   carry_out=carry_out, town_notes=tw.get("notes", [])[:40], cities_recovered=got), open(dst / "entry.json", "w"), indent=1, ensure_ascii=False)
    return entry


def package_volume(data, tasks, where=None):
    """Package the tasks of one volume in page order, each with what the task before it carried out (from this run, or
    from that task's package when it is up to date). `tasks`: [(task, submission id, path, summary)]."""
    done = []
    for task, sub_id, path, summary in sorted(tasks, key=lambda x: x[0]):
        m = re.match(r"(D.+_)(\d{4})$", task); carry = None
        if m:
            try:
                x = json.load(open(data / "submissions" / f"{m.group(1)}{int(m.group(2)) - 2:04d}" / "entry.json"))
                if x.get("packager") == PACKAGER: carry = x.get("carry_out")
            except (OSError, ValueError): pass
        try: e = package(data, task, sub_id, path, summary, carry, where)
        except Exception as ex: print(f"packaging {task} failed: {ex!r}", flush=True); e = None
        if e: done.append(e)
    return done


def real_town(t):
    return bool(t) and t[0].isalpha() and t not in (CONT, "cont")


def split_states(rows, a, b, a_began):
    """Row number where state `b` starts in a task that spans the end of state `a` and the start of `b` (0: all of it is
    `b`; len(rows): all of it is `a`). Towns run in alphabetical order through a state, so `b` starts at the first town
    heading that begins with A, B or C after a heading from the second half of the alphabet, with the two headings
    after it early in the alphabet too. The District of Columbia has one town: it starts at the first WASHINGTON, and a task
    with no heading at all is the city's listing running on.
    No such place: the task holds one state only. It is `b` when its first headings are early in the alphabet and `a`
    began in an earlier task (`a_began`: the task before names `a` too); otherwise `a`."""
    heads = []                                           # (row number, town) at every change of town
    for i, r in enumerate(rows):
        t = r["town"].strip().upper()
        if real_town(t) and (not heads or heads[-1][1] != t): heads.append((i, t))
    if b == "DISTRICT OF COLUMBIA":
        return next((i for i, t in heads if t == "WASHINGTON"), len(rows) if heads else 0)
    hi = ""                                              # the latest letter among the headings so far (pages between two
    for k, (i, t) in enumerate(heads):                   # states, maps and county lists, leave stray early headings)
        after = [x[1][0] for x in heads[k + 1:k + 3]]
        if t[0] <= "C" and hi >= "N" and all(x <= "F" for x in after): return i
        hi = max(hi, t[0])
    first = sorted(t[0] for _, t in heads[:5])
    if first and first[len(first) // 2] <= "F" and a_began: return 0
    return len(rows)


def states_from_hint(rows, hints, next_hint, prev_hints, n):
    """For a package built WITHOUT running heads (no file for the volume, a trace older than worker 0.6.0): the state
    of each row from the task's state hint, since a reader's own state lines are not to be trusted. The hint is the
    state the task starts in. A task whose hint names two states, or whose next task starts in another state, is split
    where the town headings start the alphabet again (split_states; Boston's listing starts in a task hinted
    MARYLAND). With running heads the pipeline writes the state of every page and this is not used."""
    cut = None
    if len(hints) == 2: cut = split_states(rows, hints[0], hints[1], hints[0] in prev_hints)
    elif len(hints) == 1 and next_hint and next_hint[0] != hints[0]:
        cut = split_states(rows, hints[0], next_hint[0], hints[0] in prev_hints); hints = hints + next_hint
        if cut == len(rows): cut = None; hints = hints[:1]
    for i, r in enumerate(rows):
        if not hints: r["state_source"] = "read"; continue
        want = hints[0] if cut is None or i < cut else hints[-1]
        r["state_source"] = "task" if cut is None else "task, split by town order"
        if r["state"] != want: n["state_set"] += 1
        r["state"] = want


def carry_towns(rows, prev, why, n):
    """The rows at the top of a task that stand under a town begun in the task before (CONT) get that task's last town
    (`prev`, its last row) with its county, population and banking note, when the state is the same; `why` says why
    there is none to give."""
    for r in rows:
        if r["town"] != CONT: continue
        if prev and prev["state"] == r["state"]:
            for k in ("town", "county", "town_population_if_given", "banking_note"): r[k] = prev.get(k, "")
            r["town_source"] = "previous task"; n["town_carried"] += 1
        elif r["state"] == "DISTRICT OF COLUMBIA":
            r["town"] = "WASHINGTON"; r["town_source"] = "the District's only town"; n["town_carried"] += 1
        else:
            r["town_source"] = "none: " + ("the task before is in another state" if prev else why); n["town_missing"] += 1


def finish(data):
    """Write out/rows.csv of every package again from rows.read.csv (the rows as built), volume by volume in page
    order, with the columns state_source, town_source and running_head and three repairs:
      - the top of a task takes the last town of the task before (carry_towns);
      - a package built without running heads takes its states from the task's hint (states_from_hint);
      - rows of a page between two states go to rows_not_listing.csv beside the package.
    Always from the rows as built, so it can run any number of times and follows a neighbour that was packaged again."""
    vols = {}; extra = ["state_source", "town_source", "running_head"]
    for e in sorted((data / "submissions").glob("*/entry.json")):
        try: x = json.load(open(e))
        except ValueError: continue
        m = re.match(r"D(.+)_(\d{4})$", x.get("id", ""))
        if m and (e.parent / "rows.read.csv").is_file(): vols.setdefault(m.group(1), []).append((int(m.group(2)), e.parent, x))
    n = dict(tasks=0, rows=0, state_set=0, town_carried=0, town_missing=0, set_aside=0)
    hint = lambda x: [h.strip() for h in (x.get("state_hint") or "").split("/") if h.strip()]
    for loc in sorted(vols):
        try: raw = json.load(open(data / "running_heads" / f"{loc}.json"))
        except (OSError, ValueError): raw = {}
        head_text = {k: next((l.strip() for l in v.split("\n")[:6] if parse_head(l)), "") for k, v in raw.items()}
        prev = None; prev_img = None; prev_hints = []; why = "first task of the volume"   # the task before: its last row, first image, states
        seq = sorted(vols[loc], key=lambda v: v[0])
        for k, (img, d, x) in enumerate(seq):
            with open(d / "rows.read.csv", newline="", encoding="utf-8") as f:
                rd = csv.DictReader(f); fields = list(rd.fieldnames or []); rows = list(rd)
            if prev_img is not None and img - prev_img > 2: prev = None; prev_hints = []; why = "the task before is missing"
            if not fields:                               # a task with no rows (rows.csv empty): nothing to write
                prev = None; why = "the task before has no rows"; prev_img = img; prev_hints = hint(x); continue
            piped = bool(x.get("heads"))                 # built with running heads: states and cities are the pipeline's
            if piped:
                for r in rows: r["state_source"] = "running head"
            else:
                states_from_hint(rows, hint(x), hint(seq[k + 1][2])[:1] if k + 1 < len(seq) and seq[k + 1][0] - img <= 2 else [], prev_hints, n)
            for r in rows: r["town_source"] = "read"; r["running_head"] = head_text.get(f"{int(r['image']):04d}_{r['side']}", "")
            carry_towns(rows, prev, why, n)
            if rows and real_town(rows[-1]["town"].strip()): prev = rows[-1]
            elif rows: prev = None; why = "the task before ends with no town"
            else: prev = None; why = "the task before has no rows"
            prev_img = img; prev_hints = hint(x); n["tasks"] += 1; n["rows"] += len(rows)
            # A page with no running head in a task that spans two states is one of the pages between them (state map,
            # bank directory, list of counties: all ten such pages of 1913 and 1920 were, 2026-12-12). What the readers
            # wrote there is not a firm listing. Those rows keep the task's two-state value; they go to a file of their
            # own beside the package (not in out/, so not submitted).
            aside = [r for r in rows if "/" in r["state"]] if piped else []
            if aside:
                rows = [r for r in rows if "/" not in r["state"]]; n["set_aside"] += len(aside)
                with open(d / "rows_not_listing.csv", "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fields + [c for c in extra if c not in fields]); w.writeheader(); w.writerows(aside)
            elif (d / "rows_not_listing.csv").exists(): (d / "rows_not_listing.csv").unlink()
            tmp = d / "out" / "rows.csv.part"
            with open(tmp, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fields + [c for c in extra if c not in fields]); w.writeheader(); w.writerows(rows)
            os.replace(tmp, d / "out" / "rows.csv")
    return n


def pending(data, con, only=None, again=False):
    todo = []
    for task, sub_id, path, summary in accepted(con):
        if only and task not in only: continue
        if not (data / path / task / "trace.json.gz").is_file(): continue
        e = data / "submissions" / task / "entry.json"
        try:
            x = json.load(open(e))
            if x.get("submission_id") == sub_id and x.get("packager") == PACKAGER and not again: continue      # already packaged from this reading
        except (OSError, ValueError): pass
        todo.append((task, sub_id, path, summary))
    return todo


def batch(data):
    es = []
    for e in sorted((data / "submissions").glob("*/entry.json")):
        try: x = json.load(open(e))
        except ValueError: continue
        es.append({k: x[k] for k in ("id", "results", "items", "tokens", "notes")})
    tmp = data / "submissions" / "batch.json.part"; json.dump(es, open(tmp, "w"), indent=1); os.replace(tmp, data / "submissions" / "batch.json")
    return len(es)


def main():
    a = sys.argv[1:]
    opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
    data = Path(a[0]).expanduser(); jobs = int(opt("--jobs", 4)); loop = opt("--loop")
    only = set(a[a.index("--task") + 1:]) if "--task" in a else None; again = "--again" in a
    (data / "submissions").mkdir(exist_ok=True)
    while True:
        con = sqlite3.connect(f"file:{data / 'nd.sqlite3'}?mode=ro", uri=True); todo = pending(data, con, only, again)
        where = {t: p for t, _, p, _ in accepted(con)}; con.close(); again = False
        if todo:
            vols = {}
            for t in todo: vols.setdefault(re.sub(r"_\d{4}$", "", t[0]), []).append(t)
            with ThreadPoolExecutor(jobs) as ex:              # the volumes side by side, each in page order
                done = [e for es in ex.map(lambda ts: package_volume(data, ts, where), vols.values()) for e in es]
            print(f"{time.strftime('%H:%M')} packaged {len(done)} of {len(todo)} tasks; {batch(data)} packages in all", flush=True)
            print(f"{time.strftime('%H:%M')} finished rows: {finish(data)}", flush=True)
        if not loop: break
        time.sleep(int(loop))


if __name__ == "__main__":
    main()
