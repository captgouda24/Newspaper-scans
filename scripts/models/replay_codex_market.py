"""Fixed market_local Codex A/B replay. No production queue code is executed."""
import argparse
from collections import Counter
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/markets"))
import codex_reader as reader
from market_evidence import Evidence, read, write

KIT = ROOT / "work/model_tests/market_local/params"
GOLD = ROOT / "output/market_local_model_test_reference"
# All are checked issues from the repository's model kit. Two stress variants
# modify only replay evidence, not data scope, gold rows, or the production OCR.
CASES = {
    "ML_sn83035083_18700113e1": "clean",
    "ML_sn83035174_18700413e1": "poor_ocr",
    "ML_sn84027239_18700223e1": "clipped",
    "ML_sn85038121_18700120e1": "missing_ocr",
    "ML_sn84024207_18700526e1": "false_positive",
    "ML_sn85038121_18700421e1": "false_positive",
}
ARMS = ("baseline", "tools", "flow", "combined")
WHO = "Offline replay (GPT-6.1 Sol, medium)"

STUB = '''"""Offline queue stub. Anything other than done fails closed."""
import argparse, json
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument("cmd", choices=["done"])
p.add_argument("--id", required=True)
p.add_argument("--who", required=True)
p.add_argument("--results", required=True)
p.add_argument("--items")
p.add_argument("--tokens")
p.add_argument("--notes")
a = p.parse_args()
base = Path(__file__).resolve().parents[1]
if Path(a.results).resolve() != base / "work" / "cases" / a.id / "out":
    raise SystemExit("not a replay result")
f = base / "work" / "completed.jsonl"
seen = [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []
if a.id in seen:
    raise SystemExit("duplicate replay submit")
with f.open("a") as handle:
    handle.write(json.dumps(a.id) + chr(10))
print("Recorded replay only", a.id)
'''

FETCH = '''"""Replay adapter serving byte-identical initial crops; real fetch for extra crops."""
import json, shutil, sys
from pathlib import Path
import actual_fetch as actual
root = Path(__file__).resolve().parents[2]
a = sys.argv[1:]
work = Path(a[-1]).parent
packet = json.loads((work / "packet.json").read_text(encoding="utf-8"))
params = json.loads(Path(a[-2]).read_text(encoding="utf-8"))
pages = {p["page_id"]: p["page_seq"] for p in params["pages"]}
if a[0] == "--zoom":
    pid, box = a[1], list(map(float, a[2:6]))
elif "--overview-only" in a and "--only" in a:
    pid, box = a[a.index("--only") + 1], None
else:
    raise SystemExit("only targeted replay zooms/overviews are allowed")
for meta, path in packet:
    if meta["page_seq"] == pages.get(pid) and meta["box"] == box:
        d = Path(a[-1]) / pid
        d.mkdir(parents=True, exist_ok=True)
        n = 1 + max([int(f.stem[4:]) for f in d.glob("zoom*.jpg")] or [0])
        dest = d / ("overview.jpg" if box is None else f"zoom{n}.jpg")
        shutil.copyfile(work / path, dest)
        print(dest)
        break
else:
    actual.main()
'''

VALIDATOR = '''import runpy, sys
from pathlib import Path
try:
    runpy.run_path(str(Path(__file__).with_name("actual_validate.py")), run_name="__main__")
except SystemExit as e:
    if e.code:
        with (Path(sys.argv[2]).parent / "validation-failures.txt").open("a") as f:
            f.write("failed" + chr(10))
    raise
'''


def module(file):
    spec = importlib.util.spec_from_file_location(file.stem, file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iou(a, b):
    if not a or not b:
        return 0.0
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = w * h
    total = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / total if total > 0 else 0.0


def stress(tid, reg):
    kind = CASES[tid]
    if kind not in ("clipped", "missing_ocr"):
        return reg
    local = next(r for r in read(GOLD / f"{tid}.json")["reports"] if not r["distant"])
    page = local["page_seq"]
    if kind == "missing_ocr":
        reg["regions"] = [r for r in reg["regions"] if r["page_seq"] != page]
        reg["pages_without_ocr"] = sorted(set(reg.get("pages_without_ocr", [])) | {page})
    else:
        regions = [r for r in reg["regions"] if r["page_seq"] == page]
        box = local["bbox"]
        hit = max(regions, key=lambda r: iou(r["box"], box), default=None)
        if not hit or iou(hit["box"], box) <= 0:
            raise ValueError(f"{tid}: prelocation no longer overlaps reference for clipped replay")
        cut = round(box[1] + .60 * (box[3] - box[1]), 3)
        if not hit["box"][1] < cut < hit["box"][3]:
            raise ValueError(f"{tid}: prelocation has already clipped this table")
        hit["box"][3] = cut
        # Ensure a second overlapping region does not supply the omitted rows.
        reg["regions"] = [r for r in reg["regions"] if r is hit or r["page_seq"] != page
                          or iou(r["box"], box) == 0]
    return reg


def prepare(base):
    """Freeze prelocation and initial pixels before starting any meter window."""
    for tid in CASES:
        w = base / tid
        if (w / "packet.json").is_file():
            continue
        w.mkdir(parents=True, exist_ok=True)
        p = w / "params.json"
        shutil.copyfile(KIT / f"{tid}.json", p)
        proc = subprocess.run([sys.executable, "-X", "utf8", "-I", str(ROOT / "scripts/markets/prelocate.py"),
                               str(p), str(w)], cwd=ROOT)
        if proc.returncode:
            raise RuntimeError(f"{tid}: prelocate failed")
        reg = stress(tid, read(w / "regions.json"))
        if not (reg["regions"] or reg.get("pages_without_ocr")):
            raise ValueError(f"{tid}: expected model-readable evidence, found none")
        write(w / "regions.json", reg)
        record = Evidence(p, w)
        packet = record.initial()
        write(w / "packet.json", [(m, str(path.relative_to(w))) for m, path in packet])
    write(base / "manifest.json", CASES)


def norm(x):
    # Keep currencies, slashes, punctuation, fractions and uncertainty. Only
    # whitespace and case are normalized across transcribers.
    return " ".join(str(x or "").casefold().split())


def rows(reports):
    return [(rep["page_seq"], norm(row.get("commodity_text")),
             *(norm(row.get(k)) for k in ("price_text", "per_text", "grade_text", "side")))
            for rep in reports if not rep["distant"] for row in rep["rows"]]


def matched_reports(a, b, distant):
    a = [r for r in a if r["distant"] == distant]
    b = [r for r in b if r["distant"] == distant]
    matched = {}

    def augment(i, seen):
        for j, y in enumerate(b):
            x = a[i]
            if (j in seen or x["page_seq"] != y["page_seq"] or
                    not (iou(x["bbox"], y["bbox"]) >= .1 or
                         norm(x.get("heading")) and norm(x.get("heading")) == norm(y.get("heading")))):
                continue
            seen.add(j)
            if j not in matched or augment(matched[j], seen):
                matched[j] = i
                return True
        return False

    return sum(augment(i, set()) for i in range(len(a)))


def quality(ref, got):
    a, b = ref["reports"], got["reports"]
    r, g = rows(a), rows(b)
    hit = sum((Counter(r) & Counter(g)).values())
    return {"reference_rows": len(r), "returned_rows": len(g), "verified_rows": hit,
            "missed_rows": len(r) - hit, "extra_rows": len(g) - hit,
            "reference_local_reports": sum(not x["distant"] for x in a),
            "returned_local_reports": sum(not x["distant"] for x in b),
            "matched_local_reports": matched_reports(a, b, False),
            "reference_distant_reports": sum(x["distant"] for x in a),
            "returned_distant_reports": sum(x["distant"] for x in b),
            "matched_distant_reports": matched_reports(a, b, True),
            **{f"{k}_matches": sum((Counter(x[:2] + (x[i],) for x in r)
                                    & Counter(x[:2] + (x[i],) for x in g)).values())
               for i, k in enumerate(("price", "unit", "grade", "side"), 2)}}


def staging(dest, fixtures):
    # No checkout, remote, reference files, queue-state, real queue implementation,
    # or production feeder state are copied inside a replay workspace.
    for f in ("AGENTS.md", "work/types/market_local.md", "scripts/markets/feeder.py", "scripts/loc_rate.py",
              "scripts/markets/market_evidence.py"):
        (dest / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / f, dest / f)
    (dest / "scripts/queue.py").write_text(STUB, encoding="utf-8")
    (dest / "scripts/ads").mkdir()
    shutil.copyfile(ROOT / "scripts/ads/fetch_page_tiles.py", dest / "scripts/ads/actual_fetch.py")
    shutil.copyfile(ROOT / "scripts/markets/validate_local.py", dest / "scripts/markets/actual_validate.py")
    (dest / "scripts/markets/validate_local.py").write_text(VALIDATOR, encoding="utf-8")
    (dest / "scripts/ads/fetch_page_tiles.py").write_text("import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n"
                                                        + FETCH, encoding="utf-8")
    cases = dest / "work/cases"
    for tid in CASES:
        shutil.copytree(fixtures / tid, cases / tid, ignore=shutil.ignore_patterns("alto", "reader-stage"))
        # Recreate a blank baseline stub from the frozen prelocation, not gold.
        work = cases / tid
        reg = read(work / "regions.json")
        write(work / "out/issue.json", {"issue": tid, "schema": "market_local/v1", "pages_checked": [],
                                      "reports": [], "notes": None, "screen": {"regions": len(reg["regions"]),
                                      "pages_without_ocr": reg["pages_without_ocr"]}})
    return cases


def delta(before, after, rows_verified):
    out = {}
    for name in ("five_hour", "seven_day"):
        old, new = (before or {}).get(name) or {}, (after or {}).get(name) or {}
        a, b = old.get("used_pct"), new.get("used_pct")
        if a is None or b is None or not old.get("resets_at") or old["resets_at"] != new.get("resets_at") or b < a:
            continue
        out[name] = {"percent_points": b - a,
                     "points_per_100_verified_rows": (b - a) * 100 / rows_verified if rows_verified else None}
    return out


def rollout_metrics(event_metrics):
    """Count sampled model response rounds by matching the exact exec sessions."""
    sessions = {sid for m in event_metrics for sid in m.get("session_ids", [])
                if re.fullmatch(r"[0-9a-fA-F-]{36}", sid)}
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    observed = set()
    rounds = inspected = 0
    for path in home.rglob("rollout-*.jsonl") if sessions else ():
        if not any(path.stem.endswith(sid) for sid in sessions):
            continue
        inspected += 1
        last_total = None
        with path.open(encoding="utf-8", errors="replace") as log:
            for line in log:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                payload = event.get("payload") or {}
                if event.get("type") == "turn_context" and payload.get("model"):
                    observed.add(payload["model"])
                if event.get("type") == "event_msg" and payload.get("type") == "token_count":
                    usage = (payload.get("info") or {}).get("total_token_usage") or {}
                    total = usage.get("total_tokens")
                    if total is not None and total != last_total:
                        last_total = total
                        rounds += 1
    return {"matched_sessions": inspected, "observed_models": sorted(observed),
            "model_rounds_from_usage_events": rounds if inspected == len(sessions) and rounds else None}


def run(a):
    fixtures, dest = a.fixtures.resolve(), a.dir.resolve()
    if read(fixtures / "manifest.json") != CASES:
        raise ValueError("prepare the matching frozen evidence first")
    dest.mkdir(parents=True, exist_ok=False)
    cases = staging(dest, fixtures)
    managed = a.arm in ("flow", "combined")
    model = getattr(a, "model", reader.MODEL)
    effort = getattr(a, "effort", reader.EFFORT)
    flags = reader.cli_setup(a.cmd, lean=a.arm in ("tools", "combined"), reader=managed, cwd=dest)
    q = module(ROOT / "scripts/queue.py")  # usage reader only, never a queue command
    before = q.codex_probe()
    start = time.monotonic()
    event_metrics, issues, failures = [], {}, {}
    if managed:
        for tid in CASES:
            work = cases / tid
            try:
                reader.run_read(a.cmd, flags, work / "params.json", work, model, effort,
                                observer=event_metrics.append)
                issues[tid] = read(work / "out/issue.json")
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as e:
                failures[tid] = str(e)
    else:
        lanes = module(ROOT / "scripts/lanes.py")
        feeder = module(dest / "scripts/markets/feeder.py")
        d = dest / "work/market-feed" / feeder.slug(WHO)
        d.mkdir(parents=True)
        ready = [{"task_id": tid, "params_file": str(cases / tid / "params.json"), "workdir": str(cases / tid),
                  "regions": len(read(cases / tid / "regions.json")["regions"])} for tid in CASES]
        feeder.save(d, {"ready": ready, "handed": {}, "finished": [], "empty_done": 0, "width": 1,
                        "stopping": False, "done": False, "notes": "offline replay"})
        # Keep the live legacy prompt and six-issue session. Replace only
        # executable path and offline termination after the known fixture count.
        prompt = lanes.PROMPT.format(lane=1, n=1, who=WHO, k=len(CASES), py="python3" if os.name != "nt" else "py")
        argv = ["exec", *reader.model_args(), "--skip-git-repo-check", "--json", "--sandbox", "workspace-write",
                "-c", "sandbox_workspace_write.network_access=true", *flags, "-"]
        env = reader.subscription_env()
        for k in ("MARKET_FEED_DIR", "QUEUE_WORKTREE", "QUEUE_TASKS_DIR"):
            env.pop(k, None)
        env.setdefault("LOC_RATE_FILE", str(ROOT / "work/loc-rate.json"))
        try:
            proc = subprocess.run([a.cmd, *argv], cwd=dest, env=env, input=prompt, text=True,
                                  encoding="utf-8", errors="replace", capture_output=True, timeout=3600)
        except subprocess.TimeoutExpired as e:
            proc = subprocess.CompletedProcess(argv, 124, (e.stdout or b"").decode("utf-8", "replace"),
                                               (e.stderr or b"").decode("utf-8", "replace"))
        (dest / "events.jsonl").write_text(proc.stdout, encoding="utf-8")
        (dest / "stderr.txt").write_text(proc.stderr, encoding="utf-8")
        event_metrics.append(reader.metrics(proc.stdout))
        if proc.returncode:
            failures["runtime"] = f"exit {proc.returncode}, see stderr.txt and events.jsonl"
        journal = dest / "work/completed.jsonl"
        completed = {json.loads(s) for s in journal.read_text().splitlines()} if journal.is_file() else set()
        for tid in CASES:
            if tid in completed:
                issues[tid] = read(cases / tid / "out/issue.json")
            else:
                failures[tid] = "legacy worker did not validate and submit this fixture"
    elapsed, after = time.monotonic() - start, q.codex_probe()
    scores = {tid: quality(read(GOLD / f"{tid}.json"), issues.get(tid, {"reports": []})) for tid in CASES}
    total = sum((Counter(s) for s in scores.values()), Counter())
    meter = delta(before, after, total["verified_rows"]) if before != after else {}
    def sum_stat(k):
        vals = [m.get(k) for m in event_metrics]
        return sum(vals) if vals and all(v is not None for v in vals) else None
    inp, out = sum_stat("input_tokens"), sum_stat("output_tokens")
    # Baseline's one session counts as one user turn even when it does many
    # assistant/tool cycles. Expose tool use separately, not as a fake user turn.
    retries = (sum(m.get("purpose") == "repair" for m in event_metrics) if managed else
               sum(len(f.read_text().splitlines()) for f in cases.glob("*/validation-failures.txt")))
    rollout = rollout_metrics(event_metrics)
    observed = rollout["observed_models"]
    if observed and observed != [model]:
        failures["model"] = f"requested {model} but observed {observed}"
    report = {"arm": a.arm, "model": model, "reasoning": effort, "plan": a.plan,
              "fixtures": CASES, "completed": len(issues), "wall_s": elapsed, "failures": failures,
              "token_proxy": {"input": inp, "cached_input": sum_stat("cached_input_tokens"), "output": out,
                              "total_per_model_read_issue": (inp + out) / len(issues) if
                              inp is not None and out is not None and len(issues) == len(CASES) else None},
              "cli_user_turns": sum_stat("turns"), "recorded_tool_actions": sum_stat("commands"),
              "rollouts": rollout,
              "validation_retries": retries,
              "extra_image_turns": sum(m.get("purpose") == "fallback" for m in event_metrics) if managed else None,
              "plan_meter": meter, "raw_meter_before": before, "raw_meter_after": after, "controls": flags,
              "total_quality": dict(total), "issue_quality": scores}
    write(dest / "report.json", report)
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    fp = sub.add_parser("prepare")
    fp.add_argument("--fixtures", type=Path, required=True)
    rp = sub.add_parser("run")
    rp.add_argument("--fixtures", type=Path, required=True)
    rp.add_argument("--dir", type=Path, required=True)
    rp.add_argument("--arm", choices=ARMS, required=True)
    rp.add_argument("--cmd", default="codex")
    rp.add_argument("--plan", required=True)
    mp = sub.add_parser("meter", help="add manually observed readings from an unchanged meter window")
    mp.add_argument("--report", type=Path, required=True)
    mp.add_argument("--window", choices=("five_hour", "seven_day"), required=True)
    mp.add_argument("--before", type=float, required=True)
    mp.add_argument("--after", type=float, required=True)
    sp = sub.add_parser("sweep", help="separate offline test of GPT models listed for this ChatGPT login")
    sp.add_argument("--fixtures", type=Path, required=True)
    sp.add_argument("--dir", type=Path, required=True)
    sp.add_argument("--cmd", default="codex")
    sp.add_argument("--plan", required=True)
    sp.add_argument("--all-efforts", action="store_true", help="include every advertised reasoning setting")
    a = p.parse_args()
    if a.action == "prepare":
        prepare(a.fixtures.resolve())
        return 0
    if a.action == "meter":
        if not 0 <= a.before <= a.after <= 100:
            p.error("use readings from the same window without a reset")
        report = read(a.report)
        n = report["total_quality"].get("verified_rows", 0)
        change = a.after - a.before
        report["plan_meter"]["manual_" + a.window] = {
            "percent_points": change, "points_per_100_verified_rows": change * 100 / n if n else None}
        write(a.report, report)
        return 0
    if a.action == "sweep":
        from replay_codex_sweep import sweep
        return sweep(a, run)
    return run(a)


if __name__ == "__main__":
    sys.exit(main())

