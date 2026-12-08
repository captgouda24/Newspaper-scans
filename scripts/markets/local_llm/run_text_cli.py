"""OCR-text-only transcription through the headless Claude Code CLI (Claude models are not called via OpenRouter).

  python3 -I scripts/markets/local_llm/run_text_cli.py [--model haiku] [--tag text_claude_cli_haiku] [--par 4]
      [--budget DOLLARS] [--ids ID,ID]

Same prompt as run_text.py (text_messages), sent on stdin to
  claude -p --model MODEL --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence --output-format json
run from an empty scratch directory. Writes runs/<tag>/<id>.json in the run_transcribe.py format (cost =
total_cost_usd as the CLI reports it, list price).
"""
import argparse, concurrent.futures as cf, csv, json, os, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, ISSUES, RUNS  # noqa: E402
from run_text import OCR, text_messages  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku"); ap.add_argument("--tag", default="text_claude_cli_haiku")
    ap.add_argument("--par", type=int, default=4); ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--ids"); ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    ids = [r["task_id"] for r in csv.DictReader(open(EVAL / "sample.csv"))]
    if a.ids:
        want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
    ids = [i for i in ids if (ISSUES / i / "zooms.json").exists() and (OCR / f"{i}.json").exists()]
    out = RUNS / a.tag
    out.mkdir(parents=True, exist_ok=True)
    spent = [sum(json.load(open(f)).get("cost") or 0 for f in out.glob("*.json"))]; lock = threading.Lock()
    cwd = tempfile.mkdtemp(prefix="cli_run_")

    def one(tid):
        f = out / f"{tid}.json"
        if f.exists() and json.load(open(f)).get("ok"):
            return tid, "cached"
        with lock:
            if spent[0] > a.budget:
                return tid, "budget"
        prompt = text_messages(tid)[0]["content"]
        t0 = time.time()
        try:
            p = subprocess.run(["claude", "-p", "--model", a.model, "--tools", "", "--setting-sources", "",
                                "--strict-mcp-config", "--no-session-persistence", "--output-format", "json"],
                               input=prompt, capture_output=True, text=True, timeout=a.timeout, cwd=cwd)
            x = json.loads(p.stdout)
            txt = x.get("result") or ""
            u = x.get("usage") or {}
            r = {"ok": bool(txt.strip()) and not x.get("is_error"), "text": txt,
                 "usage": {"prompt_tokens": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                           + (u.get("cache_read_input_tokens") or 0), "completion_tokens": u.get("output_tokens") or 0},
                 "provider": "claude-cli", "finish": x.get("stop_reason"), "seconds": round(time.time() - t0, 2),
                 "cost": x.get("total_cost_usd"), "error": None if txt.strip() else (p.stderr[-300:] or "empty reply")}
        except Exception as e:
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"[:400], "seconds": round(time.time() - t0, 2)}
        r.update(model="claude-cli:" + a.model, id=tid, extra={}, input="ocr_text")
        with lock:
            spent[0] += r.get("cost") or 0
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
        return tid, ("ok" if r["ok"] else "FAIL " + (r.get("error") or "")[:150]) + f" {r.get('seconds')}s ${r.get('cost')}"

    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, msg in ex.map(one, ids):
            print(tid, msg, flush=True)
    print(f"spent ${spent[0]:.3f}")


if __name__ == "__main__":
    main()
