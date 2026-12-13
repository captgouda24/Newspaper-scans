import re
FR = {"½": "h", "¼": "q", "¾": "Q", "⅛": "e", "⅜": "E", "⅝": "f", "⅞": "F", "1/2": "h", "1/4": "q", "3/4": "Q",
      "1/8": "e", "3/8": "E", "5/8": "f", "7/8": "F"}
tok_re = re.compile(r"\d+/\d+|[½¼¾⅛⅜⅝⅞]|\d+|\?+")
def toks(s):
    return [FR.get(t, "?" if t.startswith("?") else t) for t in tok_re.findall(s.replace("[", "").replace("]", ""))]
def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
def classify(x, y):
    if x.strip() == y.strip(): return "identical"
    a, b = toks(x), toks(y)
    if a == b: return "format"
    if ("?" in x) != ("?" in y): return "qmark"
    nf = lambda L: [t for t in L if t.isdigit() or t == "?"]
    if nf(a) == nf(b): return "fraction"
    if len(a) == len(b):
        d = [(p, q) for p, q in zip(a, b) if p != q]
        if len(d) == 1 and d[0][0].isdigit() and d[0][1].isdigit():
            p, q = d[0]
            if len(p) == len(q) and sorted(p) == sorted(q) and sum(u != v for u, v in zip(p, q)) == 2:
                i = [j for j in range(len(p)) if p[j] != q[j]]
                if i[1] == i[0] + 1: return "leading_zero_transposition" if "0" in (p[0], q[0]) else "transposition"
            if len(p) == len(q) and sum(u != v for u, v in zip(p, q)) == 1: return "one_digit_sub"
            if p.lstrip("0") == q.lstrip("0"): return "leading_zero_dropped"
            if lev(p, q) == 1: return "digit_dropped_or_doubled"
    if len(a) != len(b) and (all(t in b for t in a) or all(t in a for t in b)): return "range_partial"
    return "more"

