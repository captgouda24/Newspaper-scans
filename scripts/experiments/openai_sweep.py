"""Run the advertised vision-model screen serially on the signed-in Codex plan."""
import argparse
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import openai_readers as bench

PRIORITY = [
    ("gpt-6.1-sol", "medium", "single"),
    ("gpt-6.1-sol", "medium", "lean"),
    ("gpt-5.6-luna", "low", "single"),
    ("gpt-5.6-luna", "low", "lean"),
    ("gpt-6-luna", "low", "single"),
    ("gpt-6-luna", "low", "lean"),
    ("gpt-6.2-sol", "medium", "single"),
]
EFFORTS = ("minimal", "low", "medium", "high", "xhigh")


def matrix(catalog):
    models = {}
    for model in catalog["models"]:
        if model.get("visibility") != "list" or "image" not in model.get("input_modalities", []):
            continue
        models[model["slug"]] = {e["effort"] for e in model["supported_reasoning_levels"]}
    arms = [(m, e, s) for m, e, s in itertools.product(models, EFFORTS, ("single", "lean"))
            if e in models[m]]
    return [a for a in PRIORITY if a in arms] + [a for a in arms if a not in PRIORITY]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--budget", type=float, default=15)
    p.add_argument("--limit-arms", type=int, help="Stop after this many arms (including previously completed ones)")
    a = p.parse_args()
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    arms = matrix(json.loads((home / "models_cache.json").read_text()))
    print(f"{len(arms)} advertised screen arms", flush=True)
    for n, arm in enumerate(arms[:a.limit_arms], 1):
        print(f"[{n}/{len(arms)}]", *arm, flush=True)
        proc = subprocess.run([sys.executable, str(Path(bench.__file__)), "run", *arm, "--screen",
                               "--budget", str(a.budget)])
        # Checkpoint scores after each arm, including any completed issues of a stopped arm.
        try:
            bench.score()
        except SystemExit as e:
            print(e, flush=True)
        if proc.returncode:
            return proc.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
