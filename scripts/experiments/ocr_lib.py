"""Shared helpers for the OCR cost tests (scripts/experiments/*): labels, params, ALTO lines and words.

ALTO cache: work/cost_tests/ocr_ideas/alto/<issue>/<page_id>.xml (filled by fetch_ocr.py).
"""
import html, json, os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import importlib.util  # noqa: E402
# load scripts/markets/locate.py under its own name: a pip package (wordfreq) also imports a module called "locate"
_spec = importlib.util.spec_from_file_location("markets_locate", os.path.join(ROOT, "scripts", "markets", "locate.py"))
locate = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(locate)

RES = os.path.expanduser("~/.newspaper-queue/results/market_local")
PAR = os.path.expanduser("~/.newspaper-queue/tasks/params")
DONE = os.path.expanduser("~/.newspaper-queue/done")
CACHE = os.path.join(ROOT, "work", "cost_tests", "ocr_ideas")
ALTO = os.path.join(CACHE, "alto")
OUT = os.path.join(ROOT, "output", "cost_tests")


def issues():
    """{issue: dict(issue=..., regions=..., read=bool, local_rows=int, reports=[...], replicate=...)} for base issues."""
    out = {}
    for d in sorted(os.listdir(RES)):
        if d.endswith("_R"):
            continue
        j = json.load(open(os.path.join(RES, d, "issue.json")))
        try:
            rg = json.load(open(os.path.join(RES, d, "regions.json")))
        except Exception:
            rg = {"regions": [], "pages_without_ocr": []}
        loc = [r for r in j["reports"] if not r.get("distant") and r.get("rows")]
        rec = dict(issue=d, result=j, regions=rg.get("regions") or [], no_ocr=rg.get("pages_without_ocr") or [],
                   local_reports=loc, local_rows=sum(len(r["rows"]) for r in loc))
        rec["read"] = bool(rec["regions"] or rec["no_ocr"])
        rp = os.path.join(RES, d + "_R", "issue.json")
        if os.path.exists(rp):
            jr = json.load(open(rp))
            rec["replicate"] = jr
            rec["replicate_local_rows"] = sum(len(r["rows"]) for r in jr["reports"] if not r.get("distant"))
        out[d] = rec
    return out


def params(iid):
    return json.load(open(os.path.join(PAR, iid + ".json")))


def tokens(iid):
    p = os.path.join(DONE, iid + ".json")
    try:
        return json.load(open(p)).get("tokens")
    except Exception:
        return None


def alto_path(iid, page_seq):
    P = params(iid)
    for p in P["pages"]:
        if int(p["page_seq"]) == int(page_seq):
            f = os.path.join(ALTO, iid, p["page_id"] + ".xml")
            return f if os.path.exists(f) else None
    return None


def has_alto(iid, seqs=None):
    """True when the ALTO of every page in seqs (default: every page) is cached."""
    P = params(iid)
    return all(os.path.exists(os.path.join(ALTO, iid, p["page_id"] + ".xml")) for p in P["pages"]
               if seqs is None or int(p["page_seq"]) in seqs)


_lines_cache = {}


def lines(path):
    """locate.lines(): merged printed rows with page-fraction boxes."""
    if path not in _lines_cache:
        _lines_cache[path] = locate.lines(path)
    return _lines_cache[path]


def words(path):
    """Every ALTO String: dict(x0, y0, x1, y1, t, wc) in page fractions; wc = word confidence (None if absent)."""
    x = open(path, encoding="utf-8", errors="replace").read()
    pg = re.search(r"<Page [^>]*>", x).group(0)
    H = float(re.search(r'HEIGHT="([\d.]+)"', pg).group(1)); W = float(re.search(r'WIDTH="([\d.]+)"', pg).group(1))
    out = []
    for m in re.finditer(r"<String\b([^>]*)/?>", x):
        a = m.group(1)

        def g(k):
            mm = re.search(r"\b" + k + r'="([^"]*)"', a)
            return mm.group(1) if mm else None
        try:
            h, v, w, hh = (float(g(k) or 0) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        except ValueError:
            continue
        wc = g("WC")
        out.append(dict(x0=h / W, y0=v / H, x1=(h + w) / W, y1=(v + hh) / H, t=html.unescape(g("CONTENT") or ""),
                        wc=float(wc) if wc else None))
    return out


def in_box(l, b, tol=0.005):
    cx = (l["x0"] + l["x1"]) / 2; cy = (l["y0"] + l["y1"]) / 2
    return b[0] - tol <= cx <= b[2] + tol and b[1] - tol <= cy <= b[3] + tol


def box_lines(path, box, tol=0.005):
    L = [l for l in lines(path) if in_box(l, box, tol)]
    return sorted(L, key=lambda l: (l["y0"], l["x0"]))


def norm_price(x):
    x = (x or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4").replace("⅛", " 1/8")
    return re.sub(r"[^0-9/@]+", "", x)


def norm_text(x):
    x = (x or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    return re.sub(r"[^a-z0-9/@]+", "", x)


def raw_lines(path):
    """ALTO TextLines as printed (no merging across blocks): dict(x0, y0, x1, y1, t, wc) in page fractions."""
    x = open(path, encoding="utf-8", errors="replace").read()
    pg = re.search(r"<Page [^>]*>", x).group(0)
    H = float(re.search(r'HEIGHT="([\d.]+)"', pg).group(1)); W = float(re.search(r'WIDTH="([\d.]+)"', pg).group(1))

    def att(tag, k):
        m = re.search(r"\b" + k + r'="([\d.]+)"', tag)
        return float(m.group(1)) if m else 0.0
    out = []
    for ln in re.finditer(r"(<TextLine\b[^>]*>)(.*?)</TextLine>", x, re.S):
        lt = ln.group(1); h, v, w, hh = att(lt, "HPOS"), att(lt, "VPOS"), att(lt, "WIDTH"), att(lt, "HEIGHT")
        ws = re.findall(r"<String\b([^>]*)/?>", ln.group(2))
        toks, wcs = [], []
        for a in ws:
            c = re.search(r'CONTENT="([^"]*)"', a)
            toks.append(html.unescape(c.group(1)) if c else "")
            wc = re.search(r'\bWC="([\d.]+)"', a)
            if wc:
                wcs.append(float(wc.group(1)))
        out.append(dict(x0=h / W, y0=v / H, x1=(h + w) / W, y1=(v + hh) / H, t=" ".join(toks).replace("«", "s").replace("»", "$"),
                        wc=(sum(wcs) / len(wcs)) if wcs else None, n=len(toks)))
    return out


def box_raw_lines(path, box, tol=0.005):
    return sorted((l for l in raw_lines(path) if in_box(l, box, tol)), key=lambda l: (l["x0"] // 0.05, l["y0"]))
