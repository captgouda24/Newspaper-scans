#!/usr/bin/env python3
"""Merge two readers' pipe files for the same crops into one, crop by crop.
Usage: dun_merge.py <reader A raw dir> <reader B raw dir> <out raw dir>
Each dir holds <crop>.txt (pipe lines) and <crop>.conf.json (lowest token probability per line, from ocr_api.py --logprobs);
sub-folders are searched. Reader A is the main reader.
- Firm lines are aligned on the firm name. Where the two agree on name, capital code and credit code, A's line is kept.
  Where they differ, a rule settles it if one applies (see by_rule: rating fields that hold no rating code, the same text
  cut into fields at different places, a line that broke off); otherwise the line of the more confident reader is kept.
  An X| note records the other reading either way.
- A firm line only one reader has is kept (with an X| note) when that reader was confident of it (probability >= 0.5).
- Town lines: A's are kept. A real town heading that only B read, between the same firm lines, is added; if A has an
  unnamed town line (T|?|||||cont) in that place, B's heading follows it. (A tends to drop a heading that sits directly
  under a full-width rule.)
- A reading that loops (one line repeated five times in a row, or four firm lines with no name) is dropped and the other
  reader's text is used alone, with an X| note; if both loop the crop is written as "no listings" with a note.
- A crop the second reader calls "no listings" is taken as such when the first reader wrote no firm lines there.
Writes the merged .txt and .conf.json to <out raw dir> and prints counts."""
import difflib, html, json, re, sys
from pathlib import Path


def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def load(f):
    cf = f.with_suffix(".conf.json"); C = json.load(open(cf)) if cf.exists() else []
    out = []
    for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")):
        l = html.unescape(l.rstrip())                       # GLM-OCR now and then writes "&amp;" for "&"
        if l: out.append((l, (C[i] or {}).get("min_p", 0.0) if i < len(C) and C[i] else 0.0))
    return out


def looping(L):
    """True if a reading (list of (line, p)) shows a loop or junk: four or more firm lines without a name or outside the
    line format, or one line five times in a row."""
    lines = [l for l, _ in L]
    empty = sum(1 for l in lines if l.startswith("F|") and (l.count("|") < 5 or not norm((l.split("|") + [""] * 3)[2])))
    empty += sum(1 for l in lines if l[:2] not in ("F|", "T|", "S|", "X|"))          # lines outside the format
    run = best = 1
    for x, y in zip(lines, lines[1:]):
        run = run + 1 if x == y else 1; best = max(best, run)
    return empty >= 4 or best >= 5


def real_heading(l):
    if not l.startswith("T|") or l.endswith("|cont"): return None
    p = l.split("|") + [""] * 4; n = p[1].strip()
    return n if n not in ("?", "") and len(n) > 1 and (p[2].strip() or p[3].strip()) else None


def key(l):
    p = l.split("|") + [""] * 7
    return (norm(p[2]), p[4].strip(), p[5].strip())


RULES = "rules-1"            # the set of picking rules in by_rule; recorded with every task
CAPS = set("AA A+ A B+ B C+ C D+ D E F G H J K L M".split())
CREDS = set("A1 1 1½ 2 2½ 3 3½ 4".split())


def fields(l):
    p = [x.strip() for x in l.split("|")] + [""] * 7
    return p[2], p[3], p[4], p[5]


def valid(l):
    """True if the capital and credit fields hold rating codes (or are blank) and the trade does not repeat the capital."""
    _, trade, cap, cred = fields(l)
    return (cap in CAPS or not cap) and (cred in CREDS or not cred) and not (cap and trade.endswith(" " + cap))


def by_rule(la, lb):
    """Which of two readings of one line a rule can settle: "a", "b" or None (then the more confident reader is kept).
    1. A reading whose rating fields hold something that is not a rating code loses to one whose fields are in order.
    2. The same text cut into fields at different places ("G. S. M" with no rating, against "G. S." rated M): the reading
       that puts more of it into the trade and rating fields wins, since rating codes come from a closed list.
    3. Same name, and one trade is the start of the other with no ratings after it (a line that broke off): the longer wins."""
    va, vb = valid(la), valid(lb)
    if va != vb: return "a" if va else "b"
    if not va: return None
    fa, fb = fields(la), fields(lb)
    if norm("".join(fa)) == norm("".join(fb)):
        ca, cb = sum(1 for x in fa[1:] if x), sum(1 for x in fb[1:] if x)
        if ca != cb: return "a" if ca > cb else "b"
        return None
    if norm(fa[0]) == norm(fb[0]):
        for x, short, long in (("b", fa, fb), ("a", fb, fa)):
            ts, tl = norm(short[1]), norm(long[1])
            if ts and len(tl) > len(ts) + 2 and tl.startswith(ts) and not short[2] and not short[3] and (long[2] or long[3]):
                return x
    return None


def merge(A, B, T):
    fa = [i for i, (l, _) in enumerate(A) if l.startswith("F|")]; fb = [i for i, (l, _) in enumerate(B) if l.startswith("F|")]
    na = [key(A[i][0])[0] for i in fa]; nb = [key(B[i][0])[0] for i in fb]
    pairs = {}
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1): pairs[fa[i1 + k]] = fb[j1 + k]
        elif tag == "replace":
            j = j1
            for i in range(i1, i2):
                best, bj = 0.0, None
                for jj in range(j, min(j2, j + 4)):
                    r = difflib.SequenceMatcher(None, na[i], nb[jj]).ratio()
                    if r > best: best, bj = r, jj
                if bj is not None and best >= 0.75: pairs[fa[i]] = fb[bj]; j = bj + 1
    used_b = set(pairs.values()); out = []
    # B's headings and B-only firm lines, placed after the A line that precedes them
    after = {}                                              # A index (or -1) -> list of (line, p) to add after it
    inv = {v: k for k, v in pairs.items()}; last_a = -1
    a_heads = {norm(real_heading(l) or "") for l, _ in A}
    for j, (l, p) in enumerate(B):
        if j in inv: last_a = inv[j]; continue
        h = real_heading(l)
        if h and norm(h) not in a_heads:
            after.setdefault(last_a, []).append((l, p)); T["headings_from_B"] += 1
        elif l.startswith("F|") and j not in used_b and p >= 0.5 and key(l)[0]:
            after.setdefault(last_a, []).append((l, p)); after[last_a].append((f"X|line read only by the second reader: {key(l)[0]}", 1.0)); T["F_only_B"] += 1
    def flush(idx):
        adds = after.get(idx, [])
        if not adds: return
        # B's heading goes after A's unnamed town line if one follows directly
        out.extend(adds)
    lead = 0 if (A and A[0][0].startswith("T|")) else -1     # additions before A's first firm line go after its opening town line
    if lead == 0 and -1 in after: after.setdefault(0, []); after[0] = after.pop(-1) + after[0]
    flush(-1)
    for i, (l, p) in enumerate(A):
        if l.startswith("F|"):
            T["F"] += 1
            if i in pairs:
                lb, pb = B[pairs[i]]
                if key(l) == key(lb): T["agree"] += 1; out.append((l, max(p, pb)))
                else:
                    T["differ"] += 1
                    rule = by_rule(l, lb); T["differ_by_rule"] += rule is not None
                    keep, other = ((l, p), lb) if rule == "a" or (rule is None and p >= pb) else ((lb, pb), l)
                    T["differ_took_B"] += keep[0] == lb
                    out.append((keep[0], min(p, pb))); out.append(("X|the two readers differ; other reading: " + other.replace("|", "/"), 1.0))
            else:
                T["F_only_A"] += 1
                if p >= 0.5 or not B: out.append((l, p)); out.append(("X|line read only by the first reader", 1.0))
                else: T["F_only_A_dropped"] += 1
        else:
            out.append((l, p))
        if i in after:
            # keep A's unnamed town line that directly follows, then B's heading
            flush(i)
    return out


def main():
    A, B, O = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True)
    import collections
    T = collections.Counter(); fb = {f.name: f for f in B.rglob("*_c?_s?.txt")}
    for f in sorted(A.rglob("*_c?_s?.txt")):
        a = load(f); b = load(fb[f.name]) if f.name in fb else []
        if not b: T["crops_without_B"] += 1
        # A reader sometimes falls into a loop (the same line over and over, or firm lines with no name), mostly on pages
        # with no firm listing (bank lists, maps), now and then in the middle of a normal crop. A looping reading is
        # dropped: the other reader's text is used alone, with a note so the crop is looked at.
        la, lb = looping(a), looping(b)
        if la and b and not lb:
            a, b = b + [("X|the first reader looped on this crop; second reader's text used alone", 1.0)], []; T["A_looped_used_B"] += 1
        elif lb and not la: b = []; T["B_looped_used_A"] += 1
        elif la and (lb or not b):
            a, b = [("T|(no listings)|||||cont", 1.0), ("X|both readers looped on this crop; nothing kept", 1.0)], []; T["both_looped"] += 1
        elif b and not any(l.startswith("F|") for l, _ in b) and any("no listing" in l.lower() for l, _ in b) and not any(l.startswith("F|") for l, _ in a):
            a, b = b, []; T["no_listings_from_B"] += 1
        m = merge(a, b, T) if b else a
        # an unnamed town line directly before a heading added from B is redundant
        def unnamed(x): return x.startswith("T|?|") and x.endswith("|cont")
        cl = []
        for l, p in m:                                      # an unnamed town line next to a real heading is superseded by it
            if real_heading(l) and cl and unnamed(cl[-1][0]): cl.pop()
            if unnamed(l) and cl and real_heading(cl[-1][0]): continue
            cl.append((l, p))
        (O / f.name).write_text("\n".join(l for l, _ in cl) + "\n", encoding="utf-8")
        (O / f.name).with_suffix(".conf.json").write_text(json.dumps([dict(min_p=round(p, 4)) for _, p in cl]))
        T["crops"] += 1
    print(json.dumps(dict(T)))


if __name__ == "__main__":
    main()
