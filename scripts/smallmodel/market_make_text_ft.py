#!/usr/bin/env python3
"""Text fine-tuning pairs for market reports: OCR text of a clipping -> the collaborator's reports and prices.
Usage: market_make_text_ft.py <pairs.jsonl from market_make_ft_data.py> [more.jsonl ...] --ocr <ocr root> --titles ca_titles.json
                              --out <out.jsonl> [--max-none 0.3] [--max-chars 9000]
<ocr root>/<issue>/r<k>.txt is the released GLM-OCR's text of each clipping (ocr_api.py). The prompt is
market_ft_text_prompt.md, filled exactly as market_structure.py fills it, so the same file is used when reading.
Targets are the R| and P| lines of market_make_ft_data.py (prices only under local reports; NONE for no report).
--max-none: at most this share of pairs may be clippings with no report. Pairs whose OCR text is missing or longer than
--max-chars, or whose target is longer than 8,000 characters, are left out."""
import json, random, sys
from pathlib import Path
A = sys.argv[1:]
def opt(k, d=None):
    if k in A: i = A.index(k); v = A[i + 1]; del A[i:i + 2]; return v
    return d
ocr, titles, out = Path(opt("--ocr")), json.load(open(opt("--titles"))), opt("--out"); max_none, max_chars = float(opt("--max-none", 0.3)), int(opt("--max-chars", 9000))
PROMPT = Path(__file__).with_name("market_ft_text_prompt.md").read_text(); random.seed(2); pos, none, skipped = [], [], 0
for f in A:
    for l in open(f):
        r = json.loads(l); issue, k = r["image"][:-4].split("__"); t = ocr / issue / f"{k}.txt"
        if not t.exists() or len(r["target"]) > 8000: skipped += 1; continue
        text = t.read_text(encoding="utf-8")
        if len(text) > max_chars or not text.strip(): skipped += 1; continue
        ti = titles.get(issue.split("_")[1], {}); dt = issue.split("_")[2][:8]
        p = (PROMPT.replace("{city}", (ti.get("city") or "an unknown town").title()).replace("{state}", ti.get("state") or "unknown state")
             .replace("{date}", f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}").replace("{text}", text))
        (none if r["target"] == "NONE" else pos).append(dict(task=issue, prompt=p, target=r["target"]))
random.shuffle(none); keep = none[:int(len(pos) * max_none / (1 - max_none))]; S = pos + keep; random.shuffle(S)
open(out, "w").write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in S))
print(len(pos), "with reports,", len(keep), "of", len(none), "with none kept,", skipped, "left out")
