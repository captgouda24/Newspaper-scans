#!/usr/bin/env python3
"""score.py <holdout.jsonl> <out dir> [label]: compare a reader's output with the collaborators' text, crop by crop."""
import json, sys, os, re, glob
from difflib import SequenceMatcher
recs = [json.loads(l) for l in open(sys.argv[1])]; d = sys.argv[2]; label = sys.argv[3] if len(sys.argv) > 3 else d
n = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
def parse(txt):
    F, T = [], []
    for l in txt.splitlines():
        p = [x.strip() for x in l.split("|")] + [""] * 7
        if p[0] == "F": F.append((n(p[2]), n(p[3]), p[4].replace(" ", ""), p[5].replace(" ", "")))
        elif p[0] == "T" and p[6].lower() != "cont" and p[1] not in ("?", ""): T.append(n(p[1]))
    return F, T
def read(name):
    f = f"{d}/{name}.txt"
    if os.path.exists(f): return open(f, encoding="utf-8").read()
    parts = sorted(glob.glob(f"{d}/{name}__*.txt"))
    return "\n".join(open(p, encoding="utf-8").read().strip("\n") for p in parts)
tot = dict(ref=0, hyp=0, pair=0, name=0, cap=0, cred=0, full=0, tref=0, tok=0, by={})
for r in recs:
    name = os.path.basename(r["image"])[:-4]; yr = name[3:7]
    R, RT = parse(r["target"]); H, HT = parse(read(name)); b = tot["by"].setdefault(yr, [0, 0])
    tot["ref"] += len(R); tot["hyp"] += len(H); tot["tref"] += len(RT); tot["tok"] += len(set(RT) & set(HT)) if RT else 0
    sm = SequenceMatcher(None, [x[0] for x in R], [x[0] for x in H], autojunk=False); b[0] += len(R)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("equal", "replace"):
            for k in range(min(i2 - i1, j2 - j1)):
                a, h = R[i1 + k], H[j1 + k]; tot["pair"] += 1
                tot["name"] += a[0] == h[0]; tot["cap"] += a[2] == h[2]; tot["cred"] += a[3] == h[3]; f = a == h; tot["full"] += f; b[1] += f
p = lambda k: f"{100 * tot[k] / tot['ref']:.1f}"
print(f"{label:14s} ref {tot['ref']} written {tot['hyp']} | found {p('pair')} name {p('name')} capital {p('cap')} credit {p('cred')} FULL {p('full')} | "
      + " ".join(f"{y}:{100 * v[1] / v[0]:.1f}" for y, v in sorted(tot['by'].items())) + f" | town headings {tot['tok']}/{tot['tref']}")
