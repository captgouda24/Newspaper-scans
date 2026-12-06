"""Real token usage of one queue task: the coordinator session's own API calls plus every subagent it ran, since a time.

python3 -I scripts/efficiency/task_usage.py --since 2026-12-06T07:00:00Z [--session-dir DIR]
Claude Code keeps transcripts in ~/.claude/projects/<project-slug>/<session-id>.jsonl, with subagents in
<session-id>/subagents/agent-<id>.jsonl (same layout in cloud sessions and the local CLI). By default the newest
session transcript of the project for the current directory is used. Prints one line; the 'tokens' number
(input + cache writes + cache reads + output) is what goes in `queue.py done --tokens`.
"""
import argparse, glob, json, os

ap = argparse.ArgumentParser()
ap.add_argument("--since", required=True, help="ISO time, e.g. the task's claimed_at")
ap.add_argument("--session-dir", help="~/.claude/projects/<slug>/<session-id> (default: newest for this cwd)")
a = ap.parse_args()
if a.session_dir:
    sd = a.session_dir
else:
    proj = os.path.expanduser("~/.claude/projects/" + os.getcwd().replace("/", "-").replace(".", "-"))
    sd = max(glob.glob(proj + "/*.jsonl"), key=os.path.getmtime)[:-6]

def tally(path, since):
    seen, t = set(), [0, 0, 0, 0, 0]
    for line in open(path):
        try: e = json.loads(line)
        except ValueError: continue
        m = e.get("message") or {}; u = m.get("usage")
        if e.get("type") != "assistant" or not u or (e.get("timestamp") or "") < since or m.get("id") in seen: continue
        seen.add(m.get("id")); t[0] += 1
        t[1] += u.get("input_tokens", 0); t[2] += u.get("cache_creation_input_tokens", 0)
        t[3] += u.get("cache_read_input_tokens", 0); t[4] += u.get("output_tokens", 0)
    return t

main = tally(sd + ".jsonl", a.since) if os.path.exists(sd + ".jsonl") else [0] * 5
subs = [tally(p, a.since) for p in glob.glob(sd + "/subagents/agent-*.jsonl") if os.path.getmtime(p) >= 0]
subs = [s for s in subs if s[0]]
tot = [main[i] + sum(s[i] for s in subs) for i in range(5)]
usd = lambda t: (t[1] * 4 + t[2] * 5 + t[3] * 0.2 + t[4] * 20) / 1e6
print(f"since {a.since}: coordinator calls {main[0]} ${usd(main):.2f}; subagents {len(subs)} calls {sum(s[0] for s in subs)} "
      f"${sum(usd(s) for s in subs):.2f}; tokens {sum(tot[1:])} api_equiv ${usd(tot):.2f}")
