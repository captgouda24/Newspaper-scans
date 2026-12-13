"""queue_compact.yml keeps itself alive (2026-12-13). Its keepalive job was skipped in every run from 2026-12-10 to
12-13, scheduled or dispatched, so the hourly compaction and duplicate-claim watchdog ran only when GitHub's cron
fired (5 times in 3 days; the cron skipped 02:23-08:23 on 12-13). The condition was `vars.QUEUE_COMPACT_CHAIN != '0'`:
an unset repository variable is null, and GitHub's expressions coerce null and '0' to the number 0 when comparing, so
the test was false. format('{0}', vars.X) turns null into '' first (as portal_queue.yml and scrape_portals.yml do).

This test evaluates the workflow's own `if:` strings with a small evaluator of GitHub's expression rules (loose
equality with number coercion, case-insensitive strings, && / || returning operands). No network, under a second:

  python3 scripts/tests/test_queue_compact_keepalive.py
"""
import re, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "queue_compact.yml"

TOK = re.compile(r"\s*(?:(?P<s>'(?:[^']|'')*')|(?P<n>-?\d+(?:\.\d+)?)|(?P<op>&&|\|\||==|!=|!|\(|\)|,)"
                 r"|(?P<id>[A-Za-z_][A-Za-z0-9_\-]*(?:\.[A-Za-z_][A-Za-z0-9_\-]*)*))")


def tokens(src):
    out, i = [], 0
    while i < len(src):
        if src[i:].strip() == "":
            break
        m = TOK.match(src, i)
        if not m or m.end() == i:
            raise ValueError(f"cannot parse expression at: {src[i:]!r}")
        out.append((m.lastgroup, m.group(m.lastgroup)))
        i = m.end()
    return out


def to_num(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = v.strip()
    if s == "":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return float("nan")


def loose_eq(a, b):
    """GitHub Actions `==`: same type compares directly (strings case-insensitively), else both become numbers."""
    if type(a) is type(b) or (a is None and b is None):
        return a.lower() == b.lower() if isinstance(a, str) else a == b
    return to_num(a) == to_num(b)


def truthy(v):
    return not (v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool)
                                                       and (v == 0 or v != v)))


def evaluate(expr, ctx, funcs):
    expr = expr.strip()
    if expr.startswith("${{") and expr.endswith("}}"):
        expr = expr[3:-2]
    toks, pos = tokens(expr), [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def take():
        pos[0] += 1
        return toks[pos[0] - 1]

    def primary():
        kind, val = take()
        if kind == "s":
            return val[1:-1].replace("''", "'")
        if kind == "n":
            return float(val)
        if val == "(":
            v = or_()
            assert take()[1] == ")"
            return v
        if val == "!":
            return not truthy(primary())
        if kind == "id":
            if val in ("true", "false"):
                return val == "true"
            if val == "null":
                return None
            if peek()[1] == "(":
                take()
                args = []
                while peek()[1] != ")":
                    args.append(or_())
                    if peek()[1] == ",":
                        take()
                take()
                return funcs[val](*args)
            cur = ctx
            for part in val.split("."):
                cur = cur.get(part) if isinstance(cur, dict) else None
            return cur
        raise ValueError(f"unexpected token {val!r}")

    def cmp_():
        v = primary()
        while peek()[1] in ("==", "!="):
            op = take()[1]
            r = primary()
            v = loose_eq(v, r) if op == "==" else not loose_eq(v, r)
        return v

    def and_():
        v = cmp_()
        while peek()[1] == "&&":
            take()
            r = cmp_()
            v = r if truthy(v) else v
        return v

    def or_():
        v = and_()
        while peek()[1] == "||":
            take()
            r = and_()
            v = v if truthy(v) else r
        return v

    out = or_()
    assert pos[0] == len(toks), f"trailing tokens in {expr!r}"
    return truthy(out)


def fmt(template, *args):
    def show(a):
        if a is None:
            return ""
        if isinstance(a, bool):
            return "true" if a else "false"
        if isinstance(a, float) and a.is_integer():
            return str(int(a))
        return str(a)
    return re.sub(r"\{(\d+)\}", lambda m: show(args[int(m.group(1))]), template)


def keepalive_runs(cond, event, chain_var, inputs=None, compact="success", cancelled=False):
    ctx = {"github": {"event_name": event, "event": {"inputs": inputs}}, "inputs": inputs or {},
           "vars": {} if chain_var is None else {"QUEUE_COMPACT_CHAIN": chain_var},
           "needs": {"compact": {"result": compact}}}
    return evaluate(cond, ctx, {"cancelled": lambda: cancelled, "format": fmt, "success": lambda: compact == "success",
                                "always": lambda: True, "failure": lambda: compact == "failure"})


def main():
    fails = []

    def check(cond, msg):
        print(("ok    " if cond else "FAIL  ") + msg)
        if not cond:
            fails.append(msg)

    # the evaluator itself, on the rule that broke the chain
    check(not evaluate("vars.X != '0'", {"vars": {}}, {}), "evaluator: unset variable (null) != '0' is false")
    check(evaluate("format('{0}', vars.X) != '0'", {"vars": {}}, {"format": fmt}),
          "evaluator: format('{0}', unset) != '0' is true")
    check(not evaluate("format('{0}', vars.X) != '0'", {"vars": {"X": "0"}}, {"format": fmt}),
          "evaluator: format('{0}', '0') != '0' is false")

    wf = yaml.safe_load(WF.read_text())
    on = wf.get(True) or wf.get("on")
    check("schedule" in on and "workflow_dispatch" in on, "queue_compact has both a schedule and workflow_dispatch")
    ka = wf["jobs"]["keepalive"]
    cond = ka["if"]
    check(ka.get("needs") == "compact", "keepalive runs after compact")
    run = " ".join(s.get("run", "") for s in ka["steps"])
    check("gh workflow run queue_compact.yml" in run, "keepalive dispatches the next queue_compact run")
    check(ka.get("permissions", {}).get("actions") == "write", "keepalive has actions: write")

    apply_on = {"apply": True, "max_files": "30000", "max_commits": "0", "watch_minutes": "50"}
    apply_off = dict(apply_on, apply=False)
    check(keepalive_runs(cond, "schedule", None), "scheduled run, QUEUE_COMPACT_CHAIN unset: keepalive runs")
    check(keepalive_runs(cond, "workflow_dispatch", None, apply_on),
          "dispatched run (apply on, as keepalive's own dispatch), variable unset: keepalive runs")
    check(keepalive_runs(cond, "schedule", "1"), "scheduled run, QUEUE_COMPACT_CHAIN=1: keepalive runs")
    check(not keepalive_runs(cond, "schedule", "0"), "QUEUE_COMPACT_CHAIN=0: keepalive skipped (the stop switch)")
    check(not keepalive_runs(cond, "workflow_dispatch", None, apply_off), "dry run dispatched by hand: no keepalive")
    check(keepalive_runs(cond, "schedule", None, compact="failure"),
          "compact failed (e.g. a push race): keepalive still runs, so one bad hour does not end the chain")
    check(not keepalive_runs(cond, "schedule", None, cancelled=True), "cancelled run: no keepalive (stops the chain)")
    check(not keepalive_runs(cond, "schedule", None, compact="skipped"), "compact skipped: no keepalive")

    # the compact job's --apply switch (same event/input logic) still applies on schedule and keepalive dispatches
    apply_expr = wf["jobs"]["compact"]["env"]["APPLY"]
    ctx = lambda ev, inp: {"github": {"event_name": ev}, "inputs": inp or {}}
    tern = lambda e, c: evaluate(e.replace("&& '--apply' || ''", ""), c, {})
    check(tern(apply_expr, ctx("schedule", None)) and tern(apply_expr, ctx("workflow_dispatch", apply_on))
          and not tern(apply_expr, ctx("workflow_dispatch", apply_off)),
          "compact applies on schedule and on dispatch, not on a dry run")

    print("\nall passed" if not fails else f"\n{len(fails)} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
