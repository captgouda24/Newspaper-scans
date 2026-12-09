"""Refresh the measured-results section of the Codex reader benchmark report."""
import json
import statistics
from collections import defaultdict

import openai_readers as bench

START = "<!-- measured-results:start -->"
END = "<!-- measured-results:end -->"


def fmt(v, digits=1):
    return "unresolved" if v is None else f"{v:.{digits}f}"


def report():
    data = json.loads(bench.OUT.read_text())
    path = bench.OUT.with_name("openai_readers.md")
    doc = path.read_text()
    rows = [
        START, "",
        "| Arm | Issues | Matched excluding lumber | Matched including lumber | Differ / missed / extra / invalid | "
        "Weekly points observed | Weekly %/issue | Issues/week | Matched rows/week | Seconds/issue |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    replicates = defaultdict(list)
    shared = data.get("meter_context", {}).get("concurrent_pipeline_reported", False)
    for name, v in data["summary"].items():
        l, b = (v["totals"][k] for k in ("lumber_out", "lumber_in"))
        counts = " / ".join(str(l[k]) for k in ("differ", "missed", "extra", "invalid_files"))
        rows.append(f"| `{name}` | {v['issues']} | {l['matched']}/{l['target']} | {b['matched']}/{b['target']} | "
                    f"{counts} | {fmt(v['weekly_points'])} | {fmt(v['weekly_pct_per_issue'], 4)} | "
                    f"{fmt(v['issues_per_week'], 0)} | {fmt(v['matched_rows_per_week'], 0)} | "
                    f"{fmt(v['seconds_per_issue'])} |")
        if v["issues"] == len(bench.nc.IDS) and not name.startswith("completeness_"):
            replicates[name.rsplit("_r", 1)[0]].append((l["matched"], v["weekly_points"]))
    rows.extend(["", "A displayed zero is below the meter's resolution, not zero billed usage. See the JSON for "
                 "per-issue attempts, cached and uncached input, reasoning, differ rows, and input-gap misses."])
    if shared:
        rows.append("A separate scanning pipeline ran during the benchmark. If it used the same Codex account, "
                    "the observed meter points include its activity. Per-arm token and accuracy results are still valid.")
    for name, reps in replicates.items():
        if len(reps) <= 1:
            continue
        hits, points = zip(*reps)
        rows.append(f"- `{name}` full-run matches /225: {', '.join(map(str, hits))}. "
                    f"Mean {statistics.mean(hits):.1f}, sample standard deviation {statistics.stdev(hits):.1f}.")
        if not shared and all(p is not None for p in points) and sum(points) >= 3:
            charge = sum(points) / (len(reps) * len(bench.nc.IDS))
            rows.append(f"  Pooled weekly charge {charge:.4f}%/issue, about {100 / charge:.0f} issues/week "
                        f"and {100 * sum(hits) / sum(points):.0f} matched rows/week.")
    tuning = bench.OUT.with_name("openai_tuning_results.json")
    if tuning.exists():
        tuning_data = json.loads(tuning.read_text())
        rows.extend(["", "| Arm | Total input tokens/issue | Cached input tokens/issue | Output tokens/issue | "
                     "Reasoning tokens/issue |", "|---|---:|---:|---:|---:|"])
        for label, item in tuning_data.get("tokens", {}).items():
            keys = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
            vals = [fmt(item[k] / item["issues"], 0) if item.get(k) is not None else "not reported" for k in keys]
            rows.append(f"| `{label}` | " + " | ".join(vals) + " |")
        rows.extend(["", "Cached input is a subset of input, and reasoning is a subset of output. Totals include "
                     "format retries. These are measured counts, not plan-price estimates.", ""])
        baselines = tuning_data.get("claude", {})
        for name, v in baselines.items():
            s = v["lumber_out"]
            rows.append(f"- {name} under matching report alignment and digit rules: "
                        f"{s['screen']['matched']}/96 on the screen, {s['full']['matched']}/225 overall. "
                        f"API cost ${v['api_cost_per_issue']:.3f}/issue, not a ChatGPT meter equivalent.")
    validation = bench.OUT.with_name("openai_validation_results.json")
    if validation.exists():
        held = json.loads(validation.read_text())
        rows.extend(["", f"Held-out validation for `{held['arm']}` completed {held['completed']} of "
                     f"{len(held['cohort']['issues'])} issues with {held['invalid']} invalid files."])
        for i, totals in enumerate(held["totals_by_reading"], 1):
            rows.append(f"- Stored reading {i}: {totals['matched']}/{totals['target']} price rows matched, "
                        f"{totals['local_reports_without_rows']} local reports with no mapped rows.")
    rows.extend(["", END])
    rendered = "\n".join(rows)
    if START in doc:
        doc = doc[:doc.index(START)] + rendered + doc[doc.index(END) + len(END):]
    else:
        i, j = doc.index("| Screen arm"), doc.index("\n\nThe GPT-6.1")
        doc = doc[:i] + rendered + doc[j:]
    path.write_text(doc)


if __name__ == "__main__":
    report()
