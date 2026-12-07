#!/usr/bin/env python3
"""Turns, tokens and desk calls per issue from a `claude -p --output-format stream-json --verbose` log.

  python3 desk/tests/agent_stats.py RUN.jsonl

One API call = one assistant message (its final usage is the stream's message_delta). An issue's span runs from the
API call after the /next that returned it OK to the call that ran its accepted /submit. Tokens: in = uncached input,
cw = cache writes (new context: rules, images, results), cr = cache reads (context re-read), out = output (incl.
thinking). The result events carry the session's cumulative cost.
"""
import json, sys


def main(path):
    ev = [json.loads(l) for l in open(path) if l.strip().startswith("{")]
    msgs, order, cur = {}, [], None
    calls = {}        # tool_use id -> (message id, tool name, input)
    results = {}      # tool_use id -> result text
    for e in ev:
        t = e.get("type")
        if t == "stream_event":
            x = e["event"]
            if x.get("type") == "message_start":
                cur = x["message"]["id"]
                if cur not in msgs:
                    order.append(cur)
                    msgs[cur] = {"tools": []}
            elif x.get("type") == "message_delta" and cur:
                u = x.get("usage") or {}
                msgs[cur].update({"in": u.get("input_tokens", 0), "cw": u.get("cache_creation_input_tokens", 0),
                                  "cr": u.get("cache_read_input_tokens", 0), "out": u.get("output_tokens", 0)})
        elif t == "assistant":
            m = e["message"]
            msgs.setdefault(m["id"], {"tools": []})
            if m["id"] not in order:
                order.append(m["id"])
            for c in m.get("content", []):
                if c.get("type") == "tool_use":
                    calls[c["id"]] = (m["id"], c["name"], json.dumps(c.get("input")))
                    msgs[m["id"]]["tools"].append(f"{c['name']}: {json.dumps(c.get('input'))[:110]}")
        elif t == "user" and isinstance(e["message"].get("content"), list):
            for c in e["message"]["content"]:
                if c.get("type") == "tool_result":
                    results[c["tool_use_id"]] = str(c.get("content"))
    for m in msgs.values():
        for k in ("in", "cw", "cr", "out"):
            m.setdefault(k, 0)
    idx = {mid: i for i, mid in enumerate(order)}
    spans, start = [], None
    for tid, (mid, name, inp) in calls.items():
        r = results.get(tid, "")
        if "/next" in inp and '"status": "OK"' in r:
            start = idx[mid] + 1
        if "/submit" in inp and r.startswith("OK") and start is not None:
            spans.append((start, idx[mid]))
            start = None
    tot = lambda ids: {k: sum(msgs[i][k] for i in ids) for k in ("in", "cw", "cr", "out")}
    print(f"API calls (assistant messages): {len(order)}; totals {tot(order)}")
    for r in (e for e in ev if e.get("type") == "result"):
        print(f"result event: num_turns={r.get('num_turns')} cumulative cost_usd={r.get('total_cost_usd'):.3f} "
              f"duration_s={r.get('duration_ms', 0) / 1000:.0f}")
    for k, (a, b) in enumerate(spans, 1):
        ids = order[a:b + 1]
        t = tot(ids)
        tools = [x for i in ids for x in msgs[i]["tools"]]
        print(f"issue {k}: {len(ids)} API calls, {len(tools)} tool calls (incl. its /next before); tokens {t}; "
              f"new context+output (in+cw+out) {t['in'] + t['cw'] + t['out']}")
    print("\nper call:")
    for i, mid in enumerate(order):
        m = msgs[mid]
        print(f"  {i:2d} in={m['in']:3d} cw={m['cw']:6d} cr={m['cr']:6d} out={m['out']:5d}  {' || '.join(m['tools'])[:150]}")


if __name__ == "__main__":
    main(sys.argv[1])
