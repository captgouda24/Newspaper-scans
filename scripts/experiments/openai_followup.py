"""Run completeness and held-out validation for the best completed full Codex arm."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import openai_readers as bench
from openai_sweep import pick, token_proxy

HERE = Path(__file__).resolve().parent


def call(script, *args):
    return subprocess.run([sys.executable, str(HERE / script), *args]).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--budget", type=float, default=15)
    a = p.parse_args()
    bench.score()
    result = json.loads(bench.OUT.read_text())
    full = []
    for name, per in result["per_issue"].items():
        if set(per) != set(bench.nc.IDS) or name.startswith("completeness_"):
            continue
        rec = next(iter(per.values()))
        if rec["rep"] != 1:
            continue
        s = result["summary"][name]
        full.append(((rec["model"], rec["effort"], rec["structure"]),
                     s["totals"]["lumber_out"]["matched"], s["matched_rows_per_week"], token_proxy(per)))
    if not full:
        sys.exit("No completed full arms. Finish the benchmark sweep first.")
    rank = pick(full, 2)
    for arm, *_ in rank:
        rc = call("openai_tuning.py", "--completeness", *arm, "--budget", str(a.budget))
        if rc:
            return rc
    winner = rank[0][0]
    print("Held-out setting:", *winner, "(provisional if plan charge was below resolution)", flush=True)
    if rc := call("openai_validation.py", "prepare"):
        return rc
    return call("openai_validation.py", "run", *winner, "--budget", str(a.budget))


if __name__ == "__main__":
    sys.exit(main())
