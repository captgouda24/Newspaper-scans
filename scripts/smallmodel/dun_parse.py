#!/usr/bin/env python3
"""Turn plain OCR text of Dun Reference Book crops into the project's pipe format (T| F| X| lines), with rules only.
Usage: dun_parse.py <ocr_txt_dir> <out_dir> [--lexicon trades.txt] [--pp-ocr]
<ocr_txt_dir> holds one .txt per crop (the OCR model's text, one printed line per text line). The output files have the
same names and can be fed to scripts/dun/build_rows.py unchanged.
The trade lexicon (one line of trade per line, most frequent first) is used to split "name. trade" when the OCR model
dropped the dot leaders between them."""
import re, sys
from pathlib import Path

CAPS = ["AA", "A+", "B+", "C+", "D+", "A", "B", "C", "D", "E", "F", "G", "H", "J", "K", "L", "M"]
CREDS = ["A1", "1½", "2½", "3½", "1", "2", "3", "4"]
RATING = re.compile(r"(?:^|(?<=[\s.]))(?P<d>\(d\)\s*)?(?P<cap>AA|A\+|B\+|C\+|D\+|[A-HJ-M])?\s*(?P<cred>A1|[123]½|[1234])?\s*[.,]?$")
SYMS = "■S*ZC‖¬⊐●◆▲+─═✓XO□VUL>T"


def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())


PPOCR = False   # --pp-ocr: extra repairs for PP-OCR style output (TurboOCR, RapidOCR)


def fix_ppocr(s):
    s = re.sub(r"\s\.\.\.\s\S{1,2}$", "", s)                                   # a sliver of the next column after the rating
    s = re.sub(r"\s*\.\.\.\s*", " .... ", s)                                    # wide gap = dot leader
    s = re.sub(r"(?<=[A-M+] )([123])\s?(?:%\s?2?|1/2|/2|/%|7[29]|\$|¾|%)$", r"\1½", s)   # garbled "3½"
    s = re.sub(r"(?<=[A-M+])([123])\s?(?:%\s?2?|1/2|/2|/%)$", r" \1½", s)
    s = re.sub(r"^([S*ZCTXOVUL=■])(?=[A-Z][a-z'])", r"\1 ", s)                    # margin symbol glued to the name
    s = re.sub(r"(?<=[a-z])(?=[A-Z][a-z]{2,}\b)(?<![A-Z]c)(?<!Mc)", " ", s) if " " not in s.split(" .... ")[0] else s   # "RuntzelJohn"
    return s


def fix_chars(s):
    if PPOCR: s = fix_ppocr(s)
    s = s.replace("—", "—").replace(" 1/2", "½").replace("1/2", "½")
    s = re.sub(r"\bAl\b", "A1", s)                       # "A+Al" -> "A+A1"
    s = re.sub(r"\s*\(d\)\s*", " (d) ", s)                # "Drugs(d) F 3" -> "Drugs (d) F 3"
    s = re.sub(r"\bAAA1\b", "AA A1", s)
    s = re.sub(r"(?<=[A-M+]\s)([123])\s*[%Y]\s*2?$", r"\1½", s)   # PP-OCR style "3%2", "3/%"
    return s.strip()


def split_rating(s):
    """Return (body, cap, cred, d). Ratings sit at the right end of the line."""
    m = RATING.search(s)
    if not m or not (m.group("cap") or m.group("cred")): return s.rstrip(" ."), "", "", False
    body = s[:m.start()].rstrip()
    cap, cred = m.group("cap") or "", m.group("cred") or ""
    # a bare capital letter with no leader before it is more likely the end of a name ("Smith & Co A")
    if cap and not cred and not body: return s, "", "", False
    return body, cap, cred, bool(m.group("d"))


class Lex:
    def __init__(self, path):
        self.full, self.words = set(), set()
        if path and Path(path).exists():
            for l in Path(path).read_text(encoding="utf-8").splitlines():
                l = l.strip()
                if not l: continue
                self.full.add(norm(l))
                for w in re.findall(r"[A-Za-z']+", l): self.words.add(w.lower())

    def split(self, body):
        """Split 'name trade' -> (name, trade). Prefers dot leaders if the OCR kept them."""
        m = list(re.finditer(r"\.{2,}|…+|(?:\s\.){2,}", body))
        if m:
            return body[:m[0].start()].strip(), body[m[-1].end():].strip(" .")
        cuts = [i.end() for i in re.finditer(r"\.\s+", body)] + [i.end() for i in re.finditer(r"\s+", body)]
        best = None
        for c in sorted(set(cuts)):                      # leftmost cut = longest suffix
            suf = body[c:].strip(" .")
            if not suf or not body[:c].strip(): continue
            if norm(suf) in self.full: best = c; break
        if best is None:
            for c in sorted(i.end() for i in re.finditer(r"\.\s+", body)):
                suf = body[c:].strip(" .")
                ws = re.findall(r"[A-Za-z']+", suf)
                if ws and all(w.lower() in self.words for w in ws) and len(body[:c].split()) >= 2: best = c; break
        if best is None: return body.strip(), ""
        return body[:best].strip(), body[best:].strip(" .")


HEAD_RUN = re.compile(r"^[A-Z][A-Za-z]{0,4}\s*[—–-]+\s*[A-Z ]{3,}$|^[A-Z ]{3,}\s*[—–-]+\s*[A-Z][a-z]{0,4}$")
TOWN = re.compile(r"^(?P<town>[A-Z][A-Z .'&-]{2,}?),\s*(?P<county>[A-Z][A-Za-z .']+?)\s+Co\.?\s*(?:[—–-]+\s*(?P<grid>[0-9A-Z ]{1,6}))?\s*(?P<rest>\(.*\))?\.?$")
POP = re.compile(r"^(?:Population|Pop\.?)\s*(?P<pop>[\d,]+)?\s*[—–-]*\s*(?P<bank>.*)$", re.I)


LEADER = re.compile(r"\.{2,}|…")


def parse_crop(text, lex):
    out, last_f, last_t, hold = [], None, None, None
    lines = [fix_chars(re.sub(r"^#+\s*", "", l)) for l in text.splitlines()]
    lines = [l for l in lines if l]

    def emit(l, note=""):
        nonlocal last_f
        sym = ""
        m = re.match(rf"^([{re.escape(SYMS)}=•·I])\s+(?=[A-Z])", l)
        if m: sym, l = m.group(1), l[m.end():]
        body, cap, cred, d = split_rating(l)
        name, trade = lex.split(body)
        if not name: out.append(["X", f"no firm name: {l}"]); return
        name = re.sub(r"\)\.+$", ")", name)
        out.append(["F", "" if sym == "I" else sym, name, trade, cap, cred, (("(d) " if d else "") + note).strip()]); last_f = out[-1]

    def flush():
        nonlocal hold
        if hold is not None: emit(hold); hold = None

    for l in lines:
        if HEAD_RUN.match(l) or re.fullmatch(r"[A-Z]|\d{1,4}", l): continue
        mt = TOWN.match(l)
        if mt:
            flush()
            out.append(["T", mt.group("town").strip(), mt.group("county").strip(), (mt.group("grid") or "").strip(), "", "",
                        (mt.group("rest") or "").strip("() .")]); last_t = out[-1]; last_f = None; continue
        mp = POP.match(l)
        if mp and last_t is not None and last_f is None and hold is None:
            last_t[4] = (mp.group("pop") or "").replace(",", ""); last_t[5] = mp.group("bank").strip(" ."); continue
        if l.startswith("(") and last_t is not None and last_f is None and hold is None:
            last_t[6] = (last_t[6] + " " + l.strip("() .")).strip(); continue
        note = ""
        mt2 = re.match(r"^(.*\S)\s+\(((?!not inc|inc\b|d\))[^()]{3,})\)\.?$", l, re.I)
        if mt2 and not l.startswith("("): l, note = mt2.group(1), mt2.group(2).rstrip(".")   # "(Also Branches.)" after the rating
        body, cap, cred, d = split_rating(l)
        if l.startswith("("):
            if hold is not None and re.match(r"^\((?:not inc|inc)\b", l, re.I):   # "Cumberland ... Co" + "(not inc.)........ 3"
                emit(hold + " " + l, note); hold = None
            elif not cap and not cred:
                flush(); n2 = l.strip().strip("()").rstrip(".").strip()
                if last_f is not None: last_f[6] = (last_f[6] + " " + n2).strip()
                else: out.append(["X", f"unplaced parenthetical line: {l}"])
            else:
                flush(); out.append(["X", f"unplaced parenthetical line with a rating: {l}"])
            continue
        if hold is not None:
            ws = re.findall(r"[A-Za-z']+", body)
            cont = bool(re.search(r"(?:&|,|-)$", hold)) or (not LEADER.search(l) and (cap or cred) and all(w.lower() in lex.words for w in ws))
            if cont: l = hold + " " + l; body, cap, cred, d = split_rating(l); hold = None
            else: flush()
        if not cap and not cred and not note:
            hold = l; continue                             # no rating yet: may run on to the next printed line
        emit(l, note)
    flush()
    res = []
    if not out or out[0][0] != "T": res.append("T|?|||||cont")
    for r in out: res.append("|".join(r))
    return "\n".join(res) + "\n"


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src, dst = Path(args[0]), Path(args[1]); dst.mkdir(parents=True, exist_ok=True)
    lex = Lex(sys.argv[sys.argv.index("--lexicon") + 1] if "--lexicon" in sys.argv else None)
    PPOCR = "--pp-ocr" in sys.argv
    n = 0
    for f in sorted(src.glob("*_c?_s?.txt")):
        (dst / f.name).write_text(parse_crop(f.read_text(encoding="utf-8"), lex), encoding="utf-8"); n += 1
    print(n, "files ->", dst)
