"""Claude arm of the transcription eval through the project's own headless Claude Code CLI (no OpenRouter):
one `claude -p` call per issue, all zooms in one message (stream-json), no tools, one turn, same prompt as
run_transcribe.py (common.transcribe_messages). Pattern of scripts/markets/haiku_screen.classify.

  python3 -I scripts/markets/local_llm/run_claude_cli.py MODEL [--tag TAG] [--par 4] [--effort medium] [--ids ...]

MODEL: opus | sonnet | haiku (or a full id). Replies go to data/markets/local_llm_eval/runs/<tag>/<id>.json
(tag default claude_cli_<model>); cost = the CLI's total_cost_usd (API-equivalent list price).
"""
import argparse, concurrent.futures as cf, csv, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, ISSUES, RUNS, transcribe_messages  # noqa: E402

SYSTEM = "You transcribe historical newspaper market reports exactly. Reply only in the requested line format."


def to_anthropic(messages):
    out = []
    for part in messages[0]["content"]:
        if part["type"] == "text":
            out.append({"type": "text", "text": part["text"]})
        else:
            data = part["image_url"]["url"].split(",", 1)[1]
            out.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
    return out


def call(model, content, effort, timeout=900):
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--system-prompt", SYSTEM, "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--model", model]
    if effort:
        cmd += ["--effort", effort]
    env = dict(os.environ, DISABLE_PROMPT_CACHING="1", CLAUDE_CODE_MAX_OUTPUT_TOKENS="32000")
    t0 = time.time()
    try:
        r = subprocess.run(cmd, input=msg, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "error": f"{type(e).__name__}", "seconds": round(time.time() - t0, 2)}
    res = None
    for line in r.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("type") == "result":
            res = x
    if not res or res.get("is_error"):
        return {"ok": False, "error": (json.dumps(res)[:400] if res else (r.stderr or r.stdout)[-400:]),
                "seconds": round(time.time() - t0, 2)}
    u = res.get("usage") or {}
    txt = res.get("result") or ""
    return {"ok": bool(txt.strip()), "text": txt, "seconds": round(time.time() - t0, 2),
            "cost": round(res.get("total_cost_usd") or 0.0, 5), "finish": res.get("stop_reason"),
            "usage": {"prompt_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                                                   "cache_read_input_tokens")),
                      "completion_tokens": u.get("output_tokens") or 0}, "provider": "claude-cli",
            "error": None if txt.strip() else "empty reply"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"); ap.add_argument("--tag"); ap.add_argument("--par", type=int, default=4)
    ap.add_argument("--effort", default="medium"); ap.add_argument("--ids"); ap.add_argument("--limit", type=int); ap.add_argument("--prompt", default="v1")
    a = ap.parse_args()
    ids = [r["task_id"] for r in csv.DictReader(open(EVAL / "sample.csv")) if (ISSUES / r["task_id"] / "zooms.json").exists()]
    if a.ids:
        want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
    ids = ids[:a.limit] if a.limit else ids
    out = RUNS / (a.tag or f"claude_cli_{a.model}")
    out.mkdir(parents=True, exist_ok=True)

    def one(tid):
        f = out / f"{tid}.json"
        if f.exists() and json.load(open(f)).get("ok"):
            return tid, "cached"
        r = call(a.model, to_anthropic(transcribe_messages(tid, a.prompt)), a.effort)
        r.update(model=a.model, id=tid, effort=a.effort, prompt=a.prompt)
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
        return tid, ("ok" if r["ok"] else "FAIL " + (r.get("error") or "")[:200]) + f" {r.get('seconds')}s ${r.get('cost')}"

    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, msg in ex.map(one, ids):
            print(tid, msg, flush=True)


if __name__ == "__main__":
    main()
