#!/usr/bin/env python3
"""Lean-batch helper for Gemini / Antigravity `market_local` transcription.

Implements the benchmarked Gemini best practices (notes/gemini_efficiency.md):
  1. Pre-fetches all flagged region zoom images in Python (no shell turns inside the worker).
  2. Emits a compact batch prompt for K issues (4-5 issues / 12-16 images) designed for a
     stripped-down read-only `lean-reader` subagent (no write/shell/MCP/subagent tool schemas).
  3. Parses compact pipe-delimited (`I|`, `R|`, `W|`) output into `market_local/v1` `issue.json`
     files (preserving `schema`, `issue`, `screen`) and validates each with `validate_local.py`.

Usage:
  python3 scripts/models/gemini_batch.py prefetch WORKDIR [WORKDIR ...]
  python3 scripts/models/gemini_batch.py prompt   WORKDIR [WORKDIR ...]
  python3 scripts/models/gemini_batch.py apply    --run-dir RUNDIR --tsv-file REPLY.txt [--validate]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIDE_MAP = {"b": "buying", "s": "selling", "u": "unspecified",
            "buying": "buying", "selling": "selling", "unspecified": "unspecified"}

WORKER_RULES_CARD = (
    "Rules: Skip retail ads/news (and lumber-yard retail ads). "
    "Distant big-city markets (Chicago, St. Louis, NY, Cleveland, Cincinnati, etc.): distant=1, no W lines. "
    "Local = own town OR nearby towns (farm produce, livestock, grain, hay, wood, hides, wool, poultry, dairy): "
    "verbatim, ? if unclear, 1 W line per printed price, repeat commodity on grade lines. "
    "If a multi-column table has both local/nearby and distant columns, emit separate R blocks per market column.\n"
    "Reply ONLY with pipe-delimited lines (empty=null):\n"
    "I|issue_id|pages_checked_csv|notes\n"
    "R|page_seq|x0,y0,x1,y1|distant(0/1)|heading|place|date|source|note\n"
    "W|section|commodity|grade|price|per|side(b/s/u)|legible(1/0)"
)


def _norm(s: str) -> str | None:
    s = s.strip()
    return None if (not s or s.lower() == "null") else s


def cmd_prefetch(a: argparse.Namespace) -> None:
    fetch_py = ROOT / "scripts" / "ads" / "fetch_page_tiles.py"
    for w_str in a.workdirs:
        w = Path(w_str)
        params_p = w / "params.json"
        reg_p = w / "regions.json"
        pages_dir = w / "pages"
        reg = json.loads(reg_p.read_text(encoding="utf-8"))
        for r in reg.get("regions") or []:
            b = r["box"]
            cmd = [
                sys.executable, "-I", str(fetch_py),
                "--zoom", r["page_id"],
                str(b[0]), str(b[1]), str(b[2]), str(b[3]),
                str(params_p), str(pages_dir),
            ]
            subprocess.run(cmd, cwd=ROOT, check=True)
        for pid in reg.get("pages_without_ocr") or []:
            cmd = [
                sys.executable, "-I", str(fetch_py),
                "--overview-only", "--only", pid,
                str(params_p), str(pages_dir),
            ]
            subprocess.run(cmd, cwd=ROOT, check=True)
        print(f"prefetched {w.name}")


def cmd_prompt(a: argparse.Namespace) -> None:
    workdirs = [Path(w) for w in a.workdirs]
    blocks = []
    total_imgs = 0
    for w in workdirs:
        p = json.loads((w / "params.json").read_text(encoding="utf-8"))
        p0 = p["pages"][0]
        imgs = sorted((w / "pages").rglob("*.jpg"))
        total_imgs += len(imgs)
        lines = [f"ISSUE {p['task_id']} ({p0.get('place', '')}, {p0.get('state', '')}):"]
        for im in imgs:
            lines.append(f"- {im.parent.name}/{im.name}: {im}")
        blocks.append("\n".join(lines))
    header = (
        f"Read {len(workdirs)} issues in ONE batch. Open ALL {total_imgs} images in ONE parallel turn, "
        f"then reply ONLY with pipe-delimited lines.\n"
    )
    print(header + "\n" + "\n\n".join(blocks) + "\n\n" + WORKER_RULES_CARD)


def parse_tsv(text: str) -> dict[str, dict]:
    """Parse pipe-delimited I/R/W blocks into per-issue dicts."""
    issues: dict[str, dict] = {}
    cur_issue: dict | None = None
    cur_report: dict | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("```"):
            continue
        parts = line.split("|")
        tag = parts[0].strip()
        if tag == "I" and len(parts) >= 3:
            tid = parts[1].strip()
            pages = [int(x.strip()) for x in parts[2].split(",") if x.strip().isdigit()]
            notes = "|".join(parts[3:]).strip() if len(parts) > 3 else ""
            cur_issue = {"issue": tid, "pages_checked": pages, "reports": [], "notes": notes}
            issues[tid] = cur_issue
            cur_report = None
        elif tag == "R" and cur_issue is not None and len(parts) >= 5:
            page_seq = int(parts[1].strip())
            bbox = [round(float(x.strip()), 4) for x in parts[2].split(",")]
            distant = parts[3].strip() in ("1", "true", "True")
            heading = (parts[4].strip() if len(parts) > 4 else "")
            if heading.lower() == "null":
                heading = ""
            place = _norm(parts[5]) if len(parts) > 5 else None
            date_text = _norm(parts[6]) if len(parts) > 6 else None
            source_text = _norm(parts[7]) if len(parts) > 7 else None
            note = _norm("|".join(parts[8:])) if len(parts) > 8 else None
            cur_report = {
                "page_seq": page_seq,
                "bbox": bbox,
                "distant": distant,
                "heading": heading,
                "market_place": place,
                "date_text": date_text,
                "source_text": source_text,
                "note": note,
                "rows": [],
            }
            cur_issue["reports"].append(cur_report)
        elif tag == "W" and cur_report is not None and not cur_report["distant"] and len(parts) >= 5:
            section = _norm(parts[1])
            commodity = (parts[2].strip() if len(parts) > 2 else "")
            grade = _norm(parts[3]) if len(parts) > 3 else None
            price = (parts[4].strip() if len(parts) > 4 else "")
            per = _norm(parts[5]) if len(parts) > 5 else None
            side_raw = (parts[6].strip().lower() if len(parts) > 6 else "u")
            side = SIDE_MAP.get(side_raw, "unspecified")
            leg_raw = (parts[7].strip().lower() if len(parts) > 7 else "1")
            legible = leg_raw not in ("0", "false", "no")
            cur_report["rows"].append({
                "section": section,
                "commodity_text": commodity,
                "grade_text": grade,
                "price_text": price,
                "per_text": per,
                "side": side,
                "legible": legible,
            })
    return issues


def cmd_apply(a: argparse.Namespace) -> None:
    text = Path(a.tsv_file).read_text(encoding="utf-8") if a.tsv_file != "-" else sys.stdin.read()
    parsed = parse_tsv(text)
    val_py = ROOT / "scripts" / "markets" / "validate_local.py"
    failed = 0
    for tid, data in parsed.items():
        w = Path(a.run_dir) / tid
        out_p = w / "out" / "issue.json"
        existing = json.loads(out_p.read_text(encoding="utf-8")) if out_p.exists() else {}
        merged = {
            "schema": existing.get("schema", "market_local/v1"),
            "issue": tid,
            "pages_checked": data["pages_checked"],
            "reports": data["reports"],
            "screen": existing.get("screen", {}),
            "notes": data["notes"],
        }
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(merged, indent=1) + "\n", encoding="utf-8")
        if a.validate:
            r = subprocess.run(
                [sys.executable, "-I", str(val_py), str(w / "params.json"), str(w / "out")],
                cwd=ROOT, capture_output=True, text=True,
            )
            if r.returncode != 0:
                failed += 1
                print(f"FAIL {tid}: {r.stdout.strip()} {r.stderr.strip()}")
            else:
                print(f"OK   {tid}: {r.stdout.strip()}")
        else:
            print(f"WROTE {tid}")
    if failed:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Lean-batch helper for Gemini market_local transcription.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("prefetch", help="Pre-fetch all zoom images for one or more issue workdirs")
    p1.add_argument("workdirs", nargs="+")
    p1.set_defaults(fn=cmd_prefetch)

    p2 = sub.add_parser("prompt", help="Emit compact lean-reader batch prompt for workdirs")
    p2.add_argument("workdirs", nargs="+")
    p2.set_defaults(fn=cmd_prompt)

    p3 = sub.add_parser("apply", help="Parse pipe-delimited batch output into issue.json files")
    p3.add_argument("--run-dir", required=True, help="Parent directory containing <task_id>/ folders")
    p3.add_argument("--tsv-file", required=True, help="File containing worker TSV reply (or '-' for stdin)")
    p3.add_argument("--validate", action="store_true", help="Run validate_local.py on every written issue")
    p3.set_defaults(fn=cmd_apply)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
