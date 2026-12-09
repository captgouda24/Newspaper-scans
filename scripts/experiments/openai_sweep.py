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


def lean_preflight():
    check = subprocess.run(["codex", "sandbox", "linux", "--", "/bin/true"],
                           capture_output=True, text=True, timeout=30)
    if check.returncode:
        return {"lean": (check.stderr.strip().splitlines() or ["Sandbox tool preflight failed"])[-1]}
    return {}


def run_arm(arm, *, budget, screen=False, rep=1):
    opts = ["--screen"] if screen else ["--batch-read"]
    proc = subprocess.run([sys.executable, str(Path(bench.__file__)), "run", *arm,
                           "--rep", str(rep), "--budget", str(budget), *opts])
    scored = subprocess.run([sys.executable, str(Path(bench.__file__)), "score"])
    return proc.returncode or scored.returncode


def token_proxy(per):
    # A routing heuristic only. It does not estimate a plan's actual charge.
    return sum(max(0, t.get("input_tokens", 0) - t.get("cached_input_tokens", 0))
               + t.get("output_tokens", 0)
               for r in per.values() for a in r["attempts"] for t in [a.get("tokens", {})]) / len(per)


def pick(rank, limit):
    """Use real weekly efficiency if measurable, otherwise provisional token proxy."""
    return sorted(rank, key=lambda r: (r[2] is None, -(r[2] or 0), -r[1] / max(1, r[3]), -r[1]))[:limit]


def select_full(samples, limit):
    best = max(r[1] for r in samples)
    low_cost = min(r[3] for r in samples if r[1] >= .9 * best)
    eligible = [r for r in samples if r[1] >= .9 * best or r[3] < .7 * low_cost]
    best_score = min(eligible, key=lambda r: (-r[1], r[3]))
    cheapest = min(eligible, key=lambda r: (r[3], -r[1]))
    priority = [best_score, cheapest]
    default = next((r for r in eligible if r[0] == PRIORITY[0]), None)
    if default:
        priority.append(default)
    selected = []
    for r in priority + pick(eligible, len(eligible)):
        if r not in selected and len(selected) < limit:
            selected.append(r)
    return selected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--budget", type=float, default=15)
    p.add_argument("--limit-arms", type=int, help="Stop after this many arms (including previously completed ones)")
    p.add_argument("--full", action="store_true", help="Continue with the selected full arms and repeats")
    p.add_argument("--max-full-arms", type=int, default=6)
    p.add_argument("--followup", action="store_true", help="Continue with tuning and held-out validation")
    a = p.parse_args()
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    arms = matrix(json.loads((home / "models_cache.json").read_text()))
    blocked = lean_preflight()
    bench.dump(bench.RUNS / "blocked_structures.json", blocked)
    arms = [arm for arm in arms if arm[2] not in blocked]
    print(f"{len(arms)} runnable advertised screen arms, blocked={blocked}", flush=True)
    for n, arm in enumerate(arms[:a.limit_arms], 1):
        print(f"[{n}/{len(arms)}]", *arm, flush=True)
        if rc := run_arm(arm, budget=a.budget, screen=True):
            return rc
    if a.full:
        score = json.loads(bench.OUT.read_text())
        samples = []
        for arm in arms[:a.limit_arms]:
            name = "_".join(arm) + "_r1"
            if name not in score["summary"]:
                continue
            total = score["summary"][name]["totals"]["lumber_out"]
            per = {k: v for k, v in score["per_issue"][name].items() if k in bench.SCREEN}
            if len(per) != len(bench.SCREEN):
                continue
            hits = sum(r["scores"]["lumber_out"]["matched"] for r in per.values())
            samples.append((arm, hits, score["summary"][name]["matched_rows_per_week"], token_proxy(per)))
        if not samples:
            return 1
        finalists = select_full(samples, a.max_full_arms)
        for arm, *_ in pick(finalists, len(finalists)):
            print("Full sample:", *arm, flush=True)
            if rc := run_arm(arm, budget=a.budget):
                return rc
        score = json.loads(bench.OUT.read_text())
        full = []
        for arm, *_ in finalists:
            name = "_".join(arm) + "_r1"
            metrics = score["summary"][name]
            full.append((arm, metrics["totals"]["lumber_out"]["matched"],
                         metrics["matched_rows_per_week"], token_proxy(score["per_issue"][name])))
        for arm, *_ in pick(full, 2):
            for rep in (2, 3):
                print("Full replicate:", *arm, rep, flush=True)
                if rc := run_arm(arm, budget=a.budget, rep=rep):
                    return rc
        if a.followup:
            return subprocess.run([sys.executable, str(Path(__file__).with_name("openai_followup.py")),
                                   "--budget", str(a.budget)]).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
