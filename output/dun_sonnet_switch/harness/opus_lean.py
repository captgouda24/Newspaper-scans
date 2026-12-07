# production Opus reader (scan-worker, Opus low) for one printed page side, as the Dun guide dispatches it
import json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
loc, img = sys.argv[1], int(sys.argv[2])
W = ROOT / "work" / "reptest" / loc
names = sorted(p.name for p in (W / "crops").glob("*_L_c?_s?.jpg"))
names.sort(key=lambda n: (n.split("_c")[1]))
crops = ", ".join(str(W / "crops" / n) for n in names)
brief = (f"Transcribe all 15 crops of one printed page side (left page L) of a Dun Reference Book scan image. Work in {ROOT}. "
         f"First read {ROOT}/scripts/dun/dun_prompt.md and follow it exactly for every crop. Then view {crops} in order "
         "(column 1 segments 1-3, then column 2, and so on to column 5), one column or more per turn with parallel Read "
         "calls. The crops are at full resolution. Each column continues from the bottom of the previous one, and below a "
         "full-width city heading all five columns belong to that city. Write the 15 transcriptions with as few tool calls "
         f"as possible (ideally one script) to {W}/<image name with .jpg replaced by .txt>. If you can't see which town a "
         "column starts in, use `T|?|||||cont`. Don't read any other files. Reply with one line only: "
         "`<files written>, <total lines>, <number of X notes>`.")
cmd = ["claude", "-p", brief, "--agent", "scan-worker", "--strict-mcp-config", "--permission-mode", "dontAsk",
       "--settings", str(ROOT / ".claude" / "settings.json"), "--no-session-persistence", "--model", "opus",
       "--effort", "low", "--output-format", "stream-json", "--verbose"]
env = dict(os.environ, FORCE_PROMPT_CACHING_5M="1", CLAUDE_CODE_MAX_OUTPUT_TOKENS="64000")
log = W / "opus.jsonl"
with open(log, "w") as f:
    subprocess.run(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=3600)
res = {}
for l in open(log):
    try:
        e = json.loads(l)
    except ValueError:
        continue
    if e.get("type") == "result":
        res = e
    if e.get("type") == "rate_limit_event":
        meter = e.get("rate_limit_info")
print(loc, "cost", res.get("total_cost_usd"), "turns", res.get("num_turns"), "err", res.get("is_error"),
      "denials", len(res.get("permission_denials") or []), (res.get("result") or "")[:200], "files",
      len(list(W.glob("*_c?_s?.txt"))))
