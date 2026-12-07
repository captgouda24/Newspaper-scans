#!/usr/bin/env python3
"""Contributed by a collaborator (2026-12-07). Report Newspaper-scans market_local calibration test results + Antigravity token & subscription usage for Claude.

Reads:
  1. Official score output from `scripts/models/market_local_test.py score`.
  2. Per-issue and coordinator token usage & wall-clock timing from Antigravity's local
     transcript logs (`~/.gemini/antigravity/brain/<conversation_id>/.system_generated/logs/transcript.jsonl`).
  3. Optional subscription usage meter readings passed via CLI flags (Antigravity does not
     write account quota percentages into local transcript logs).

Outputs (into --out-dir, default ./market_local_report):
  - report.json  : machine-readable JSON for Claude / project owner scripts
  - REPORT.md    : Markdown report + ready-to-paste models_tested.md table row

Usage:
  python report_market_local_test.py \
      --who "Jane Doe (Gemini 4 Neon, medium)" \
      --plan "Google AI Pro" --meter-before 12 --meter-after 18 --window "5-hour"
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path


DEFAULT_BRAIN = Path.home() / ".gemini" / "antigravity" / "brain"
DEFAULT_REPO = Path(__file__).resolve().parents[2]
DEFAULT_CONV = None   # default: the most recently changed Antigravity conversation


def parse_iso(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def human_model(raw: str | None) -> str:
    if not raw:
        return "Unknown"
    if raw == "gemini-4-neon-medium":
        return "Gemini 4 Neon (Medium)"
    parts = raw.replace("_", "-").split("-")
    return " ".join(p.capitalize() for p in parts)


def summarize_transcript(transcript_path: Path) -> dict:
    """Aggregate token counts, turns, model, and timestamps from a transcript.jsonl file."""
    in_tok = cache_tok = out_tok = turns = 0
    models: set[str] = set()
    t0: dt.datetime | None = None
    t1: dt.datetime | None = None
    rate_limits: list[dict] = []

    if not transcript_path.exists():
        return {"missing": True, "path": str(transcript_path)}

    for line in transcript_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        ts = parse_iso(e.get("created_at"))
        if ts:
            t0 = ts if t0 is None or ts < t0 else t0
            t1 = ts if t1 is None or ts > t1 else t1
        if "input_tokens" in e or "output_tokens" in e:
            turns += 1
            in_tok += int(e.get("input_tokens") or 0)
            cache_tok += int(e.get("cache_read_tokens") or 0)
            out_tok += int(e.get("output_tokens") or 0)
            if e.get("model"):
                models.add(str(e["model"]))
        if "rate_limits" in e and isinstance(e["rate_limits"], dict):
            rate_limits.append(e["rate_limits"])

    duration_s = round((t1 - t0).total_seconds(), 1) if (t0 and t1) else None
    return {
        "turns": turns,
        "input_tokens": in_tok,
        "cache_read_tokens": cache_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + cache_tok + out_tok,
        "uncached_tokens": in_tok + out_tok,
        "models": sorted(human_model(m) for m in models),
        "started_at": t0.isoformat() if t0 else None,
        "ended_at": t1.isoformat() if t1 else None,
        "duration_s": duration_s,
        "rate_limits_in_log": rate_limits[-1] if rate_limits else None,
    }


def discover_issue_subagents(brain_dir: Path, conv_id: str) -> dict[str, str]:
    """Map ML_* issue IDs to subagent conversation IDs from the coordinator transcript."""
    tpath = brain_dir / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not tpath.exists():
        return {}
    lines = tpath.read_text(encoding="utf-8", errors="replace").splitlines()
    call_to_issue: dict[str, str] = {}
    issue_to_cid: dict[str, str] = {}
    pending_issues: list[str] = []

    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        # Look for invoke_subagent tool calls
        for tc in e.get("tool_calls") or []:
            if tc.get("name") == "invoke_subagent":
                args_str = json.dumps(tc.get("arguments") or tc.get("args") or "")
                m = re.search(r"ML_[A-Za-z0-9_]+", args_str)
                if m:
                    issue = m.group(0)
                    cid_key = tc.get("id") or tc.get("call_id")
                    if cid_key:
                        call_to_issue[str(cid_key)] = issue
                    pending_issues.append(issue)
        # Look for subagent creation response with conversationId
        content = e.get("content")
        if isinstance(content, str) and "conversationId" in content:
            m_cid = re.search(r'"conversationId"\s*:\s*"([0-9a-f-]{36})"', content)
            if m_cid:
                sub_cid = m_cid.group(1)
                # Also check if issue ID is in the subagent's own first line
                sub_t = brain_dir / sub_cid / ".system_generated" / "logs" / "transcript.jsonl"
                issue = None
                if sub_t.exists():
                    head = sub_t.read_text(encoding="utf-8", errors="replace")[:4000]
                    m_iss = re.search(r"ML_[A-Za-z0-9_]+", head)
                    if m_iss:
                        issue = m_iss.group(0)
                if not issue and pending_issues:
                    issue = pending_issues.pop(0)
                if issue:
                    issue_to_cid[issue] = sub_cid
    return issue_to_cid


def run_scorer(repo: Path, run_dir: Path) -> tuple[str, list[dict], dict]:
    """Run scripts/models/market_local_test.py score and parse per-issue + total metrics."""
    scorer = repo / "scripts" / "models" / "market_local_test.py"
    r = subprocess.run(
        [sys.executable, str(scorer), "score", "--dir", str(run_dir)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    raw = r.stdout.strip()
    per_issue: list[dict] = []
    totals: dict = {}

    row_re = re.compile(
        r"^(ML_\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+local\s+(\d+)/(\d+),\s+distant\s+(\d+)/(\d+)$"
    )
    tot_re = re.compile(
        r"^TOTAL:\s+(\d+)\s+reference local price rows;\s+matched exactly\s+(\d+)\s+\((\d+)%\);\s+"
        r"same commodity, different price\s+(\d+)\s+\((\d+)%\);\s+missed\s+(\d+)\s+\((\d+)%\);\s+"
        r"extra rows not in the reference\s+(\d+)\."
    )
    rep_re = re.compile(
        r"^Local reports with prices:\s+(\d+)\s+\(reference\s+(\d+)\);\s+distant reports:\s+(\d+)\s+"
        r"\(reference\s+(\d+)\);\s+invalid files:\s+(\d+)\."
    )

    for line in raw.splitlines():
        s = line.strip()
        m = row_re.match(s)
        if m:
            ref_rows = int(m.group(2))
            matched = int(m.group(3))
            per_issue.append({
                "issue": m.group(1),
                "ref_rows": ref_rows,
                "matched": matched,
                "match_pct": round(100.0 * matched / ref_rows, 1) if ref_rows else 100.0,
                "missed": int(m.group(4)),
                "extra": int(m.group(5)),
                "price_differs": int(m.group(6)),
                "local_reports_model": int(m.group(7)),
                "local_reports_ref": int(m.group(8)),
                "distant_reports_model": int(m.group(9)),
                "distant_reports_ref": int(m.group(10)),
            })
            continue
        m = tot_re.match(s)
        if m:
            totals.update({
                "ref_rows": int(m.group(1)),
                "matched_exact": int(m.group(2)),
                "matched_pct": int(m.group(3)),
                "price_differs": int(m.group(4)),
                "price_differs_pct": int(m.group(5)),
                "missed": int(m.group(6)),
                "missed_pct": int(m.group(7)),
                "extra_rows": int(m.group(8)),
            })
            continue
        m = rep_re.match(s)
        if m:
            totals.update({
                "local_reports_model": int(m.group(1)),
                "local_reports_ref": int(m.group(2)),
                "distant_reports_model": int(m.group(3)),
                "distant_reports_ref": int(m.group(4)),
                "invalid_files": int(m.group(5)),
            })
    return raw, per_issue, totals


def format_markdown(report: dict) -> str:
    meta = report["meta"]
    tot = report["totals"]
    u = report["usage"]
    sub = report["subscription"]

    lines = [
        f"# {meta['model']}: `market_local` accuracy test report",
        "",
        f"- **Collaborator:** {meta['who']}",
        f"- **Model & setting:** {meta['model']}",
        f"- **Date:** {meta['date']}",
        f"- **Issues tested:** {len(report['per_issue'])} (invalid files: {tot.get('invalid_files', 0)})",
        f"- **Worker wall-clock time:** {u['workers_wall_clock_s']} s ({u['workers_wall_clock_s']/60:.1f} min, parallel)",
        "",
        "## Score summary (`scripts/models/market_local_test.py score`)",
        "",
        "```text",
        report["raw_score_output"],
        "```",
        "",
        "## Per-issue scores and token usage",
        "",
        "| Issue | Ref rows | Matched | Missed | Extra | Price diffs | Reports (L / D) | Turns | Input tok | Cache read tok | Output tok | Total tok | Duration (s) |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in report["per_issue"]:
        wu = r.get("usage") or {}
        rep_str = f"{r['local_reports_model']}/{r['local_reports_ref']} L, {r['distant_reports_model']}/{r['distant_reports_ref']} D"
        lines.append(
            f"| `{r['issue']}` | {r['ref_rows']} | {r['matched']} | {r['missed']} | {r['extra']} | {r['price_differs']} | "
            f"{rep_str} | {wu.get('turns', '-')} | {wu.get('input_tokens', 0):,} | {wu.get('cache_read_tokens', 0):,} | "
            f"{wu.get('output_tokens', 0):,} | {wu.get('total_tokens', 0):,} | {wu.get('duration_s', '-')} |"
        )

    wt = u["workers_total"]
    ct = u["coordinator"]
    gt = u["grand_total"]
    lines += [
        "",
        "## Token and subscription usage",
        "",
        "| Scope | Turns | Input tokens | Cache-read tokens | Output tokens | Total tokens (incl. cache) | Uncached tokens (in + out) |",
        "|---|---:|---:|---:|---:|---:|---:|",
        f"| 13 issue workers | {wt['turns']} | {wt['input_tokens']:,} | {wt['cache_read_tokens']:,} | {wt['output_tokens']:,} | {wt['total_tokens']:,} | {wt['uncached_tokens']:,} |",
        f"| Coordinator session | {ct['turns']} | {ct['input_tokens']:,} | {ct['cache_read_tokens']:,} | {ct['output_tokens']:,} | {ct['total_tokens']:,} | {ct['uncached_tokens']:,} |",
        f"| **Grand total** | **{gt['turns']}** | **{gt['input_tokens']:,}** | **{gt['cache_read_tokens']:,}** | **{gt['output_tokens']:,}** | **{gt['total_tokens']:,}** | **{gt['uncached_tokens']:,}** |",
        "",
        f"- **Average per issue (workers only):** {wt['total_tokens'] // max(1, len(report['per_issue'])):,} total tokens ({wt['uncached_tokens'] // max(1, len(report['per_issue'])):,} uncached).",
        f"- **Subscription plan:** {sub['plan']}",
        f"- **Subscription meter:** {sub['meter_summary']}",
        f"- **Source:** {sub['source']}",
        "",
        "## Suggested row for `models_tested.md` (`queue-state` branch)",
        "",
        "```markdown",
        f"| {meta['model']} | tested, awaiting owner | {meta['who']} | {meta['date']} | "
        f"market_local 13-issue test: {tot.get('matched_exact')}/{tot.get('ref_rows')} ({tot.get('matched_pct')}%) exact; "
        f"{tot.get('price_differs')} price diffs; {tot.get('missed')} missed; {tot.get('extra_rows')} extra; 0 invalid | "
        f"n/a | workers {wt['total_tokens']:,} tok ({wt['uncached_tokens']:,} uncached); {sub['meter_summary']} | |",
        "```",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Report market_local test scores + Antigravity token & subscription usage for Claude.")
    ap.add_argument("--repo", type=Path, default=DEFAULT_REPO, help="Path to Newspaper-scans repo")
    ap.add_argument("--run-dir", type=Path, default=None, help="Path to market_local test run dir")
    ap.add_argument("--brain-dir", type=Path, default=DEFAULT_BRAIN, help="Antigravity brain directory")
    ap.add_argument("--conversation", default=DEFAULT_CONV, help="Coordinator conversation ID")
    ap.add_argument("--who", required=True, help="Collaborator name with model, as in --who for the queue")
    ap.add_argument("--model", default="Gemini 4 Neon (Medium)", help="Human-readable model name and setting")
    ap.add_argument("--plan", default="Google AI / Antigravity subscription", help="Subscription plan name")
    ap.add_argument("--window", default="quota window", help="Usage meter window label (e.g. '5-hour' or 'weekly')")
    ap.add_argument("--meter-before", type=float, default=None, help="Subscription usage % before test")
    ap.add_argument("--meter-after", type=float, default=None, help="Subscription usage % after test")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_REPO / "work" / "model_tests" / "market_local" / "report",
                    help="Directory to write report.json and REPORT.md")
    ap.add_argument("--print-json", action="store_true", help="Print report.json to stdout")
    ap.add_argument("--print-md", action="store_true", help="Print REPORT.md to stdout")
    a = ap.parse_args()

    if not a.conversation:
        convs = sorted((p for p in a.brain_dir.iterdir() if (p / ".system_generated" / "logs" / "transcript.jsonl").exists()),
                       key=lambda p: (p / ".system_generated" / "logs" / "transcript.jsonl").stat().st_mtime)
        if not convs:
            sys.exit(f"no Antigravity conversations under {a.brain_dir}; pass --conversation")
        a.conversation = convs[-1].name
    run_dir = a.run_dir or (a.repo / "work" / "model_tests" / "market_local" / "run")
    raw_score, per_issue, totals = run_scorer(a.repo, run_dir)

    coord_usage = summarize_transcript(a.brain_dir / a.conversation / ".system_generated" / "logs" / "transcript.jsonl")
    issue_to_cid = discover_issue_subagents(a.brain_dir, a.conversation)

    w_in = w_cache = w_out = w_turns = 0
    w_t0: dt.datetime | None = None
    w_t1: dt.datetime | None = None

    for row in per_issue:
        cid = issue_to_cid.get(row["issue"])
        if cid:
            wu = summarize_transcript(a.brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl")
            wu["conversation_id"] = cid
            row["usage"] = wu
            w_in += wu.get("input_tokens", 0)
            w_cache += wu.get("cache_read_tokens", 0)
            w_out += wu.get("output_tokens", 0)
            w_turns += wu.get("turns", 0)
            s0 = parse_iso(wu.get("started_at"))
            s1 = parse_iso(wu.get("ended_at"))
            if s0:
                w_t0 = s0 if w_t0 is None or s0 < w_t0 else w_t0
            if s1:
                w_t1 = s1 if w_t1 is None or s1 > w_t1 else w_t1
        else:
            row["usage"] = None

    workers_wall_s = round((w_t1 - w_t0).total_seconds(), 1) if (w_t0 and w_t1) else 0.0
    workers_total = {
        "turns": w_turns,
        "input_tokens": w_in,
        "cache_read_tokens": w_cache,
        "output_tokens": w_out,
        "total_tokens": w_in + w_cache + w_out,
        "uncached_tokens": w_in + w_out,
    }
    grand_total = {
        "turns": w_turns + coord_usage.get("turns", 0),
        "input_tokens": w_in + coord_usage.get("input_tokens", 0),
        "cache_read_tokens": w_cache + coord_usage.get("cache_read_tokens", 0),
        "output_tokens": w_out + coord_usage.get("output_tokens", 0),
        "total_tokens": (w_in + w_cache + w_out) + coord_usage.get("total_tokens", 0),
        "uncached_tokens": (w_in + w_out) + coord_usage.get("uncached_tokens", 0),
    }

    if a.meter_before is not None and a.meter_after is not None:
        delta = round(a.meter_after - a.meter_before, 2)
        meter_summary = f"{a.meter_before:g}% -> {a.meter_after:g}% ({delta:+g}% of {a.window})"
        sub_source = "user_reported_cli"
    elif coord_usage.get("rate_limits_in_log"):
        meter_summary = json.dumps(coord_usage["rate_limits_in_log"])
        sub_source = "transcript_log"
    else:
        meter_summary = "not exposed in local Antigravity logs (pass --meter-before / --meter-after to include)"
        sub_source = "unavailable_in_local_logs"

    report = {
        "schema": "market_local_model_report/v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "meta": {
            "who": a.who,
            "model": a.model,
            "date": dt.date.today().isoformat(),
            "repo": str(a.repo),
            "run_dir": str(run_dir),
            "coordinator_conversation_id": a.conversation,
        },
        "totals": totals,
        "per_issue": per_issue,
        "usage": {
            "workers_wall_clock_s": workers_wall_s,
            "workers_started_at": w_t0.isoformat() if w_t0 else None,
            "workers_ended_at": w_t1.isoformat() if w_t1 else None,
            "workers_total": workers_total,
            "coordinator": coord_usage,
            "grand_total": grand_total,
        },
        "subscription": {
            "plan": a.plan,
            "window": a.window,
            "meter_before_pct": a.meter_before,
            "meter_after_pct": a.meter_after,
            "meter_delta_pct": round(a.meter_after - a.meter_before, 2)
            if (a.meter_before is not None and a.meter_after is not None) else None,
            "meter_summary": meter_summary,
            "source": sub_source,
        },
        "raw_score_output": raw_score,
    }

    a.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = a.out_dir / "report.json"
    md_path = a.out_dir / "REPORT.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_text = format_markdown(report)
    md_path.write_text(md_text, encoding="utf-8")

    if a.print_json:
        print(json.dumps(report, indent=2))
    elif a.print_md:
        print(md_text)
    else:
        print(f"Wrote {json_path}")
        print(f"Wrote {md_path}")
        print(f"Workers: {workers_total['total_tokens']:,} total tok ({workers_total['uncached_tokens']:,} uncached) across {len(per_issue)} issues in {workers_wall_s}s")
        print(f"Coordinator: {coord_usage['total_tokens']:,} total tok ({coord_usage['uncached_tokens']:,} uncached)")
        print(f"Subscription meter: {meter_summary}")


if __name__ == "__main__":
    main()
