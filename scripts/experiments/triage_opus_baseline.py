"""Measure what one Opus compact read of a market_local issue costs (tokens by kind), with headless claude -p,
using the same compact reader prompt the feeder hands readers (scripts/markets/prefetch_zooms.reader_prompt).
  python3 scripts/experiments/triage_opus_baseline.py <issue_id> [...]
Work dirs: work/cost_tests/triage/opus/<id>/ (copies of the triage issue dirs)."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "work" / "cost_tests" / "triage"
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms

for t in sys.argv[1:]:
    S, W = D / "issues" / t, D / "opus" / t
    if (W / "result.json").exists():
        continue
    shutil.copytree(S, W, dirs_exist_ok=True)
    z = json.load(open(W / "zooms.json"))
    for x in z:
        x["path"] = x["path"].replace(str(S.resolve()), str(W.resolve()))
    json.dump(z, open(W / "zooms.json", "w"))
    lab = json.load(open(W / "label.json"))
    (W / "out").mkdir(exist_ok=True)
    json.dump({"schema": lab["schema"], "issue": lab["issue"], "screen": lab.get("screen"), "reports": [],
               "pages_checked": [], "notes": None}, open(W / "out" / "issue.json", "w"))
    prompt = prefetch_zooms.reader_prompt(t, str((W / "params.json").resolve()), str(W.resolve()), z)
    cmd = ["claude", "-p", "--model", "opus", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--strict-mcp-config", "--permission-mode", "acceptEdits", "--tools", "Read,Write,Bash",
           "--allowedTools", "Read", "Write", "Bash(python3 -I scripts/ads/fetch_page_tiles.py:*)"]
    t0 = time.time()
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=1200, cwd=str(ROOT))
    res = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{") and '"type":"result"' in l]
    turns = sum(1 for l in r.stdout.splitlines() if '"type":"assistant"' in l)
    out = {"issue": t, "images": len(z), "secs": round(time.time() - t0), "assistant_events": turns,
           "result": res[-1] if res else None, "stderr": r.stderr[-500:]}
    json.dump(out, open(W / "result.json", "w"), indent=1)
    u = (res[-1] if res else {}).get("usage", {})
    print(t, len(z), "imgs", {k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens",
          "cache_read_input_tokens", "output_tokens")}, "cost", (res[-1] if res else {}).get("total_cost_usd"), flush=True)
