"""Run blind Codex arms without touching the production queue. Run --help for usage."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import json
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import no_local_call as nc

_queue_spec = importlib.util.spec_from_file_location("benchmark_queue", nc.ROOT / "scripts/queue.py")
_queue = importlib.util.module_from_spec(_queue_spec)
_queue_spec.loader.exec_module(_queue)
codex_probe = _queue.codex_probe

RUNS = nc.ROOT / "work/cost_tests/openai"
OUT = nc.OUT.with_name("openai_readers_results.json")
SCREEN = ("ML_sn82015486_18700113e1", "ML_sn83035174_18700413e1", "ML_sn85038121_18700120e1")
RAVENNA = "ML_sn83035083_18700113e1"
GAP = {"wheat", "rye", "oats", "butter", "cheese"}


def dump(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def events(stream):
    result = {}
    for line in stream.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "thread.started":
            result["session_id"] = e["thread_id"]
        if e.get("type") == "turn.completed":
            result["tokens"] = e.get("usage", {})
        if e.get("type") == "turn.failed":
            result["error"] = e.get("error")
    return result


def session_tokens(sid):
    import os
    root = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    if not sid:
        return {}
    for log in root.rglob(f"rollout-*-{sid}.jsonl"):
        total = {}
        for line in log.read_text(encoding="utf-8").splitlines():
            if '"type":"token_count"' not in line:
                continue
            try:
                total = json.loads(line)["payload"]["info"]["total_token_usage"]
            except (ValueError, KeyError, TypeError):
                continue
        return total
    return {}


def delta(before, after, window):
    b, a = (m.get(window, {}) for m in (before or {}, after or {}))
    if not b.get("resets_at") or b["resets_at"] != a.get("resets_at"):
        return None
    if "used_pct" not in b or "used_pct" not in a or a["used_pct"] < b["used_pct"]:
        return None
    return round(a["used_pct"] - b["used_pct"], 4)


def errors(text, tid):
    if not any(line.startswith("P\t") for line in text.splitlines()):
        return ["Missing P record"]
    return nc.validate(text, tid)[0]


def codex(model, effort, structure, tid, item, attempt, previous="", problems=(), feedback=None):
    prompt, images = nc.parts(tid)
    cmd = ["codex", "-a", "never", "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"',
           "--skip-git-repo-check", "--json"]
    last = item / f"reply-{attempt}.txt"
    if structure == "single":
        cmd += ["--sandbox", "read-only", "--output-last-message", str(last)]
        for _, path in images:
            cmd += ["-i", str(Path(path).resolve())]
        prompt += "\n" + nc.TAIL + "\nDo not use tools."
        cwd = None
    else:
        # Match the production Codex flags, except no queue worktree or feeder prompt.
        cmd += ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]
        kit = nc.KIT / tid
        local = item / "input"
        if not local.exists():
            shutil.copytree(kit, local, ignore=shutil.ignore_patterns("out", "issue.tsv"))
        zooms = json.loads((kit / "zooms.json").read_text())
        for i, z in enumerate(zooms, 1):
            prompt += f"\n- image {i} file: {local / Path(z['path']).relative_to(kit)}"
        prompt += (
            "\nView every listed image. Read no other files. If a report is cut off, fetch one extra zoom using "
            f"python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> "
            f"{local / 'params.json'} {local / 'pages'} and view the returned image."
            f"\nWrite ONLY the complete compact TSV to {last}. Do not use the queue or git."
        )
        cwd = nc.ROOT
    if feedback:
        prompt += "\n" + feedback
    if problems:
        prompt += "\nYour earlier reply:\n----\n" + previous + "\n----\n" + nc.RETRY.format(
            errs="\n".join("- " + e for e in problems[:20]))
        if structure == "lean":
            prompt += f"\nWrite the corrected TSV to {last}."
    start = time.monotonic()
    before = codex_probe()
    with (
        tempfile.TemporaryDirectory(prefix="codex-reader-") as neutral,
        (item / f"events-{attempt}.jsonl").open("w") as stdout,
        (item / f"stderr-{attempt}.txt").open("w") as stderr,
    ):
        try:
            proc = subprocess.run(cmd + ["--", "-"], cwd=cwd or neutral, input=prompt, text=True, stdout=stdout,
                                  stderr=stderr, timeout=900)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            rc = 124
    rec = events((item / f"events-{attempt}.jsonl").read_text())
    rec["tokens"] = {**rec.get("tokens", {}), **session_tokens(rec.get("session_id"))}
    rec.update(returncode=rc, before=before, after=codex_probe(), seconds=time.monotonic() - start,
               command=cmd + ["--", "-"])
    return last.read_text() if last.exists() else "", rec


def guard(baseline, now, budget):
    weekly = delta(baseline, now, "seven_day")
    if weekly is None:
        return "Missing weekly meter, reset, or account change"
    if weekly >= budget or now["seven_day"]["used_pct"] >= 99:
        return "Weekly budget reached"
    if now.get("five_hour", {}).get("used_pct", 0) >= 99:
        return "5-hour limit reached"
    return None


def run(a):
    selected = SCREEN if a.screen else a.only or nc.IDS
    for tid in selected:
        _, images = nc.parts(tid)
        for _, path in images:
            if not Path(path).is_file():
                sys.exit(f"Missing crop: {path}")
    RUNS.mkdir(parents=True, exist_ok=True)
    import fcntl
    with (RUNS / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        base = RUNS / "baseline.json"
        if not base.exists():
            meter = codex_probe()
            if guard(meter, meter, a.budget):
                sys.exit("No usable weekly baseline. First run a small Codex probe on the intended ChatGPT plan.")
            dump(base, meter)
        baseline = json.loads(base.read_text())
        prefix = getattr(a, "prefix", "")
        arm = RUNS / f"{prefix}{a.model}_{a.effort}_{a.structure}_r{a.rep}"
        pending = []
        for tid in selected:
            path = arm / tid / "result.json"
            if path.exists():
                if json.loads(path.read_text())["done"]:
                    continue
                sys.exit(f"Incomplete attempt exists at {path}. Inspect it before resuming.")
            pending.append(tid)
        while pending:
            before = codex_probe()
            if stop := guard(baseline, before, a.budget):
                sys.exit(stop)
            remaining = a.budget - delta(baseline, before, "seven_day")
            # Start only one call near the budget. Never mix arms in parallel.
            short_used = before.get("five_hour", {}).get("used_pct", 0)
            batch_read = a.screen or getattr(a, "batch_read", False)
            jobs = min(len(pending), 3) if batch_read and remaining > 2 and short_used < 97 else 1
            batch, pending = pending[:jobs], pending[jobs:]
            if jobs == 1:
                run_item(a, arm, batch[0], baseline)
                continue
            batch_id = str(time.time_ns())
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futures = [pool.submit(run_item, a, arm, tid, baseline, batch_id) for tid in batch]
                for future in futures:
                    future.result()
            for tid in batch:
                path = arm / tid / "result.json"
                if not json.loads(path.read_text())["done"]:
                    run_item(a, arm, tid, baseline, batch_id, retry=True)
            dump(arm / f"meter-{batch_id}.json", dict(before=before, after=codex_probe(), ids=batch))


def run_item(a, arm, tid, baseline, batch_id=None, retry=False):
    item = arm / tid
    item.mkdir(parents=True, exist_ok=True)
    path = item / "result.json"
    text, problems, recs = "", [], []
    if retry:
        prior = json.loads(path.read_text())
        text, problems, recs = prior["text"], prior["errors"], prior["attempts"]
    attempts = (2,) if retry else (1,) if batch_id else (1, 2)
    for attempt in attempts:
        if not batch_id or retry:
            if stop := guard(baseline, codex_probe(), a.budget):
                sys.exit(stop)
        feedback = getattr(a, "feedback", {}).get(tid)
        kwargs = {"feedback": feedback} if feedback else {}
        text, rec = codex(a.model, a.effort, a.structure, tid, item, attempt, text, problems, **kwargs)
        recs.append(rec)
        problems = errors(text, tid)
        done = not rec["returncode"] and not rec.get("error") and (not problems or attempt == 2)
        dump(path, dict(id=tid, model=a.model, effort=a.effort, structure=a.structure, rep=a.rep,
                        text=text, attempts=recs, errors=problems, invalid=bool(problems), done=done,
                        meter_batch=batch_id))
        if rec["returncode"] or rec.get("error"):
            sys.exit(f"Codex failed. See {item}")
        if done:
            break
    if done:
        print(tid, f"attempts={len(recs)} invalid={bool(problems)}", flush=True)


def canon_price(s):
    return re.sub(r"[^0-9/?]", "", nc.norm(s))


def align(target, rows):
    # Pair exact labels before fuzzy ones, and all matching prices before digit differences.
    t, r = list(target), [w for w in rows if w["bucket"] == "local"]
    matched, differ, label_split = [], [], 0
    for good, fuzzy in ((True, False), (True, True), (False, False), (False, True)):
        for row in r[:]:
            for i, ref in enumerate(t):
                same = canon_price(ref["val"]) == canon_price(row["val"])
                label = nc.label_same(ref["key"], row["key"]) if fuzzy else ref["key"] == row["key"]
                if label and same == good:
                    (matched if good else differ).append({"reference": t.pop(i), "reader": row})
                    label_split += bool(good and fuzzy)
                    r.remove(row)
                    break
    def doubtful(row):
        text = row.get("raw") or row["val"]
        return "?" in text or bool(re.search(r"\[[^\]]*\d[^\]]*\]", text))

    return dict(target=len(target), matched=len(matched), exact=len(matched) - label_split,
                label_split=label_split, differ=len(differ), missed=len(t), extra=len(r),
                out_of_scope_rows=sum(w["bucket"] == "out" for w in rows),
                reader_flag_distant_rows=sum(w.get("flag") == "D" for w in rows),
                differ_rows=differ, missed_rows=t, extra_rows=r,
                nonlocal_rows=sum(w["bucket"] == "nonlocal" for w in rows),
                reader_marked_doubtful=sum(doubtful(w) for w in rows),
                doubtful_filled=sum(doubtful(x["reference"]) and not doubtful(x["reader"])
                                    for x in matched + differ))


def targets():
    # Rebuild from the published CSV instead of ignored work/adj/ scratch artifacts.
    result = {}
    for tid in nc.IDS:
        issue = json.loads((nc.mlt.REF / f"{tid}.json").read_text())
        result[tid] = [dict(key=nc.norm(w["commodity_text"]) + "|" + nc.norm(w.get("grade_text")),
                            val=nc.norm(w["price_text"]), raw=w["price_text"], rep=i)
                       for i, r in enumerate(issue["reports"]) if not r.get("distant") for w in r["rows"]]
    seen = set()
    corrections = 0
    with nc.OUT.with_name("adjudication.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            qid, kind, tid = (row[k] for k in ("item_id", "kind", "issue"))
            if not qid or qid in seen or row["who_is_right"] != "model":
                continue
            seen.add(qid)
            value = nc.norm(row["model_value"])
            label = nc.norm(re.sub(r" \([^()]*\)$", "", row["commodity_label"]))
            if kind == "extra" and tid == nc.LUMBER_ISSUE:
                result[tid].append(dict(key=label + "|", val=value, raw=row["model_value"], rep="lumber"))
            elif kind == "differ":
                matches = [r for r in result[tid] if r["key"].replace("|", "") == label
                           and r["val"] == nc.norm(row["reference_value"])]
                if len(matches) != 1:
                    raise ValueError(f"Ambiguous reference correction {qid}")
                matches[0].update(val=value, raw=row["model_value"])
                corrections += 1
    counts = sum(map(len, result.values())), sum(r["rep"] != "lumber" for v in result.values() for r in v)
    if counts != (247, 225) or corrections != 4:
        raise ValueError(f"Unexpected adjudication shape: {counts}, {corrections} corrections")
    return result


def score():
    paths = sorted(p for p in RUNS.glob("*/*/result.json")
                   if not p.parents[1].name.startswith("validation_"))
    records = [json.loads(path.read_text()) for path in paths]
    if not any(r["done"] for r in records):
        sys.exit("No completed reads to score; reference remains unopened.")
    target = targets()
    blocked_file = RUNS / "blocked_structures.json"
    blocked = json.loads(blocked_file.read_text()) if blocked_file.exists() else {}
    arms = {}
    for path, r in zip(paths, records):
        if not r["done"] or r["structure"] in blocked:
            continue
        tid = r["id"]
        per = arms.setdefault(path.parents[1].name, {})
        reps = [] if r["invalid"] else nc.reports_of(r["text"], tid)
        scores = {}
        for scope, lumber in (("lumber_out", False), ("lumber_in", True)):
            score = align([w for w in target[tid] if lumber or w["rep"] != "lumber"],
                          nc.reader_rows(reps, tid, lumber))
            score["input_gap_misses"] = sum(
                w["key"].split("|")[0] in GAP for w in score["missed_rows"]
            ) if tid == RAVENNA and r["structure"] == "single" and not r["invalid"] else 0
            scores[scope] = score
        per[tid] = {**{k: v for k, v in r.items() if k != "text"}, "scores": scores}
    context_file = RUNS / "meter_context.json"
    meter_context = json.loads(context_file.read_text()) if context_file.exists() else {}
    shared_meter = meter_context.get("concurrent_pipeline_reported", False)
    summaries, meter_batches = {}, {}
    for name, per in arms.items():
        attempts = [a for r in per.values() for a in r["attempts"]]
        deltas = [delta(a["before"], a["after"], "seven_day") for r in per.values()
                  if not r.get("meter_batch") for a in r["attempts"]]
        for batch_id in {r["meter_batch"] for r in per.values() if r.get("meter_batch")}:
            path = RUNS / name / f"meter-{batch_id}.json"
            snapshot = json.loads(path.read_text()) if path.exists() else {}
            deltas.append(delta(snapshot.get("before"), snapshot.get("after"), "seven_day"))
            meter_batches.setdefault(name, {})[batch_id] = snapshot
        # Only extrapolate several points of measured movement, not a quantized zero.
        points = sum(deltas) if all(d is not None for d in deltas) else None
        rate = points / len(per) if not shared_meter and points is not None and points >= 3 else None
        totals = {scope: nc.tot({tid: {**r["scores"][scope], "invalid": r["invalid"]}
                                for tid, r in per.items()}) for scope in ("lumber_out", "lumber_in")}
        accuracy = totals["lumber_out"]["matched"] / max(totals["lumber_out"]["target"], 1)
        for scope, total in totals.items():
            for key in ("input_gap_misses", "doubtful_filled", "reader_marked_doubtful"):
                total[key] = sum(r["scores"][scope][key] for r in per.values())
        summaries[name] = dict(issues=len(per), totals=totals, weekly_points=points, weekly_pct_per_issue=rate,
                               issues_per_week=100 / rate if rate else None,
                               accuracy_weighted_issues_per_week=100 / rate * accuracy if rate else None,
                               matched_rows_per_week=100 / rate * totals["lumber_out"]["matched"] / len(per) if rate else None,
                               seconds_per_issue=sum(a["seconds"] for a in attempts) / len(per))
    base = RUNS / "baseline.json"
    dump(OUT, dict(summary=summaries, per_issue=arms, blocked_structures=blocked, meter_batches=meter_batches,
                   weekly_budget_baseline=json.loads(base.read_text()) if base.exists() else None,
                   meter_context=meter_context))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    r.add_argument("model", type=lambda s: s if re.fullmatch(r"[a-zA-Z0-9_.-]+", s) else p.error("invalid model"))
    r.add_argument("effort", choices=["minimal", "low", "medium", "high", "xhigh"])
    r.add_argument("structure", choices=["single", "lean"])
    r.add_argument("--rep", type=int, default=1)
    subset = r.add_mutually_exclusive_group()
    subset.add_argument("--only", nargs="+", choices=nc.IDS)
    subset.add_argument("--screen", action="store_true")
    r.add_argument("--budget", type=float, default=15)
    r.add_argument("--batch-read", action=argparse.BooleanOptionalAction, default=True, help="Read up to three issues in a single arm at once")
    sub.add_parser("score")
    a = p.parse_args()
    if a.action == "run":
        if not 0 < a.budget <= 15:
            p.error("--budget must be in (0,15]")
        run(a)
    else:
        score()


if __name__ == "__main__":
    main()
