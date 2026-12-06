"""Sum token usage over the API calls in a Claude Code subagent transcript (JSONL).

python3 -I scripts/efficiency/agent_usage.py TRANSCRIPT.jsonl [...]
Prints calls (turns), fresh input, cache writes, cache reads, output, and the final context size.
Duplicate entries for the same message id are counted once.
"""
import json, sys

for path in sys.argv[1:]:
    seen, calls, inp, cw, cr, out, last = set(), 0, 0, 0, 0, 0, 0
    for line in open(path):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        m = e.get("message") or {}
        u = m.get("usage")
        if e.get("type") != "assistant" or not u:
            continue
        mid = m.get("id")
        if mid in seen:
            continue
        seen.add(mid)
        calls += 1
        inp += u.get("input_tokens", 0); cw += u.get("cache_creation_input_tokens", 0)
        cr += u.get("cache_read_input_tokens", 0); out += u.get("output_tokens", 0)
        last = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("output_tokens", 0)
    # API-list-price equivalent at Opus 5.5 rates ($/M): input 4, cache write 5, cache read 0.20, output 20
    usd = (inp * 4 + cw * 5 + cr * 0.2 + out * 20) / 1e6
    print(f"{path.split('/')[-1]}: calls {calls}, input {inp}, cache_write {cw}, cache_read {cr}, output {out}, "
          f"final_context {last}, api_equiv ${usd:.2f}")
