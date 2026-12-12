#!/usr/bin/env python3
"""Add up the checkers' answers of a quality check (see qa_prepare.py).
Usage: qa_tally.py <work dir>      reads <work>/answers/page_*.txt, empty_*.txt, nocrop_*.txt (the workers' replies)
Prints, for the rows check, how many rows were right, wrong, or could not be judged in each field, in all and by kind
of page, and the pages with the most wrong towns; for the other two checks, every page said to hold listings."""
import collections, re, sys
from pathlib import Path
work = Path(sys.argv[1]).expanduser(); ans = work / "answers"
kind_of = {f.stem: (re.search(r"side [LR], (\w+)", f.read_text()) or [None, "?"])[1] for f in work.glob("page_*.txt")}
tot = collections.defaultdict(collections.Counter); per_kind = collections.defaultdict(collections.Counter); bad_pages = collections.Counter(); n = 0
for f in sorted(ans.glob("page_*.txt")):
    for l in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(\d+)\s*\|(.*)", l)
        if not m: continue
        n += 1; fields = dict(re.findall(r"(town|firm|trade|capital|credit):\s*([a-z -]+?)\s*(?=\||$)", m.group(2)))
        for k, v in fields.items(): tot[k][v] += 1
        v = fields.get("town", "?"); per_kind[kind_of.get(f.stem, "?")][v] += 1
        if v == "wrong": bad_pages[f.stem] += 1
print(f"rows checked: {n} on {len(list(ans.glob('page_*.txt')))} pages")
for k in ("town", "firm", "trade", "capital", "credit"):
    c = tot[k]; judged = c["right"] + c["wrong"] + c["wrong-spelling"]
    print(f"  {k:8s} right {c['right']:4d}  wrong {c['wrong']:3d}" + (f"  misspelt {c['wrong-spelling']:3d}" if k == "town" else "")
          + (f"  ({100 * c['wrong'] / judged:.1f}% of {judged} judged)" if judged else "") + "  other: " + ", ".join(f"{a} {b}" for a, b in c.items() if a not in ("right", "wrong", "wrong-spelling")))
for kd, c in per_kind.items(): print(f"  towns on {kd} pages: " + ", ".join(f"{a} {b}" for a, b in c.most_common()))
if bad_pages: print("  pages with the most wrong towns: " + ", ".join(f"{p[5:]} ({k})" for p, k in bad_pages.most_common(5)))
for name, col in (("empty", r"\|\s*(?:left|right):\s*(listing|part listing)"), ("nocrop", r"\|\s*[LR]\s*\|\s*(listing|short listing)")):
    hits = [l.strip() for f in sorted(ans.glob(f"{name}_*.txt")) for l in f.read_text(encoding="utf-8").splitlines() if re.search(col, l)]
    lines = sum(1 for f in ans.glob(f"{name}_*.txt") for l in f.read_text(encoding="utf-8").splitlines() if "|" in l)
    print(f"{name}: {lines} answers, {len(hits)} say the page holds listings"); [print("   ", h[:200]) for h in hits]
