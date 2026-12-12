"""How trustworthy is LoC's OCR of a newspaper page? A language-aware score from the page's ALTO file.

  python3 scripts/markets/ocr_quality.py ALTO.xml [ALTO2.xml ...] [--lang de | --lang "German, English" | --lccn sn...]
  python3 scripts/markets/ocr_quality.py --issue PARAMS.json WORKDIR      (every page of one issue, fetched from loc.gov)

Why: issues where the OCR shows no market report are finished without a model looking, which is only safe when the
OCR is readable. ALTO's word confidence (WC) is no help: it is 1.0 on every word, garbage included. What works is a
dictionary check: the share of alphabetic words of 3+ letters that are real words of the paper's language(s).

page_quality(alto, langs) returns:
  n_words           words (ALTO <String> elements) on the page
  n_checked         alphabetic words of 3+ letters (the ones looked up)
  real_word_share   share of n_checked found in the word list of any of the paper's languages, or English
                    (US foreign-language papers carry English ads); this is the main signal
  real_word_share_by_lang   the same per language, e.g. {"de": 0.88, "en": 0.21}
  best_lang         the language with the highest share
  real_word_share_rel  real_word_share / CEILING[best_lang], capped at 1: the share relative to what clean modern
                    text in that language reaches with these lists (0.98 English, 0.81 Hungarian)
  clean_token_share share of all words that look like words or numbers (no letters mixed with digits or stray
                    symbols, no case changes inside a word)
  digit_token_share share of words containing a digit (market tables and prices are number-heavy, and numbers are not
                    in any dictionary, so a low real_word_share with a high digit share is not by itself bad OCR)
  q                 0..1: real_word_share_rel x clean_token_share, scaled down when the page has under 1,000 words
  band              good / fair / poor / no_ocr (thresholds below; justification in notes/ocr_quality.md)
  langs             the language codes checked

Word lists: data/ref/wordlists/<code>.txt.gz, the 50,000-200,000 most frequent words of each language from wordfreq
(CC BY-SA 4.0), folded like the OCR (lower case, accents dropped, so OCR that loses umlauts or hacheks still matches).
Built by scripts/markets/make_wordlists.py; wordfreq is not needed to run this file. 19th-century German: the
umlaut-as-e spellings are in the list, and a word not found is tried again with f read as s (Fraktur long s, which OCR
reads as f: "fein" for "sein"); the same for Danish, Norwegian and Swedish, also often printed in Fraktur, whose lists
also carry the old aa spelling of å.
"""
import functools, gzip, html, itertools, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WORDLIST_DIR = os.path.join(ROOT, "data", "ref", "wordlists")
TITLES_CSV = os.path.join(ROOT, "data", "raw", "ca_titles.csv")
PORTAL_TITLES_CSV = os.path.join(ROOT, "data", "portal", "reading_titles.csv")   # scripts/portal/reading_stage.py

# Chronicling America language names (ca_titles.csv `language`) -> word lists. Danish and Norwegian (Dano-Norwegian
# before 1907) are checked against both lists, Slovak also against Czech. Languages with no list (e.g. Yiddish,
# Japanese) are skipped: their pages are scored on the other languages given, or English.
LANG_CODES = {"english": ["en"], "german": ["de"], "czech": ["cs"], "polish": ["pl"], "romanian": ["ro"],
              "danish": ["da", "nb"], "norwegian": ["nb", "da"], "swedish": ["sv"], "finnish": ["fi"],
              "hungarian": ["hu"], "slovak": ["sk", "cs"]}

# Share of words found on clean modern text in each language (the 488 FLORES passages of facebook/belebele, scored by
# page_quality with the paper's languages + English; `python3 scripts/markets/make_wordlists.py --calibrate`). Languages
# that build many word forms reach less (Hungarian 0.81), so real_word_share is divided by this before banding.
CEILING = {"en": 0.979, "de": 0.95, "cs": 0.962, "pl": 0.961, "ro": 0.938, "da": 0.924, "nb": 0.947, "sv": 0.946,
           "fi": 0.887, "hu": 0.811, "sk": 0.917}

LONG_S = {"de", "da", "nb", "sv"}     # languages often set in Fraktur (long s read as f): try f -> s

# Bands (see notes/ocr_quality.md for the pages behind them).
NO_OCR_WORDS = 300      # fewer words than this on a page: OCR failed or missing (a printed page has 2,000-15,000)
GOOD_Q = 0.75           # q >= GOOD_Q: OCR reads well; trusting "no market report here" is safe
FAIR_Q = 0.55           # FAIR_Q <= q < GOOD_Q: readable but noisy; q < FAIR_Q: poor, do not trust an empty result
FULL_WORDS = 1000       # q is scaled by n_words / FULL_WORDS below this

_STRING = re.compile(r"<String\b([^>]*?)/?>", re.S)
_ATTR = re.compile(r'\b(CONTENT|SUBS_TYPE|SUBS_CONTENT)="([^"]*)"')
_EDGE = re.compile(r"^[\W_]+|[\W_]+$")
_LETTERS = re.compile(r"[^\W\d_]+")
_NUMBER = re.compile(r"[$£]?\d+(?:[.,:/-]\d+)*(?:[¢c%]|ths?|st|nd|rd|d)?|\d*[½¼¾⅓⅔⅛⅜⅝⅞]")


def fold(w):
    """Lower case without accents, so 'Mädchen', 'madchen' and 'MADCHEN' are one word; ß -> ss, long s -> s."""
    w = w.lower().replace("ß", "ss").replace("ſ", "s").replace("æ", "ae").replace("ø", "o").replace("œ", "oe")
    return "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))


@functools.lru_cache(maxsize=None)
def wordlist(code):
    p = os.path.join(WORDLIST_DIR, code + ".txt.gz")
    if not os.path.exists(p):
        return frozenset()
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return frozenset(f.read().split())


def lang_codes(langs):
    """Word-list codes for a language given as codes (['de']), Chronicling America names ('German, English', 'German;
    English') or None (English). English is always added last."""
    if langs is None:
        langs = []
    if isinstance(langs, str):
        langs = re.split(r"[,;/]| and ", langs)
    out = []
    for l in langs:
        l = l.strip().lower()
        if not l:
            continue
        for c in LANG_CODES.get(l, [l] if len(l) <= 3 else []):
            if c not in out and wordlist(c):
                out.append(c)
    if "en" not in out:
        out.append("en")
    return out


@functools.lru_cache(maxsize=None)
def _titles():
    import csv
    out = {}
    for f in (TITLES_CSV, PORTAL_TITLES_CSV):   # + the portal papers in the reading queue (title ids like "adv32482")
        try:
            out.update({r["lccn"]: r.get("language") or "" for r in csv.DictReader(open(f, encoding="utf-8"))})
        except OSError:
            pass
    return out


def title_language(lccn):
    """The paper's language(s) from data/raw/ca_titles.csv, e.g. 'German, English'; '' if unknown."""
    return _titles().get(lccn, "")


def words(alto):
    """The page's words from ALTO bytes/str (hyphenated line-end words joined: SUBS_CONTENT once), or from plain text."""
    if isinstance(alto, bytes):
        alto = alto.decode("utf-8", "replace")
    if "<String" not in alto and not alto.lstrip().startswith("<"):
        return alto.split()
    out = []
    for m in _STRING.finditer(alto):
        a = dict(_ATTR.findall(m.group(1)))
        t = a.get("SUBS_TYPE")
        if t == "HypPart2" and a.get("SUBS_CONTENT"):
            continue
        w = a.get("SUBS_CONTENT") if t == "HypPart1" and a.get("SUBS_CONTENT") else a.get("CONTENT", "")
        w = html.unescape(w).strip()
        if w:
            out.append(w)
    return out


def _clean(core):
    if _NUMBER.fullmatch(core):
        return True
    parts = re.split(r"['’-]", core)
    return all(p.isalpha() and (p.islower() or p.isupper() or p.istitle()) for p in parts)


def _found(w, sets, long_s):
    if any(w in s for s in sets):
        return True
    if long_s and "f" in w:                       # Fraktur long s read as f: try each f (at most 3) as s
        idx = [i for i, c in enumerate(w) if c == "f"][:3]
        for k in range(1, len(idx) + 1):
            for sub in itertools.combinations(idx, k):
                v = "".join("s" if i in sub else c for i, c in enumerate(w))
                if any(v in s for s in sets):
                    return True
    return False


def band(q, n_words):
    if n_words < NO_OCR_WORDS:
        return "no_ocr"
    return "good" if q >= GOOD_Q else "fair" if q >= FAIR_Q else "poor"


def page_quality(alto, langs=None):
    """Quality of one page's OCR. alto: ALTO XML (bytes or str) or plain text; langs: see lang_codes()."""
    codes = lang_codes(langs)
    ws = words(alto)
    n = len(ws)
    cores = [_EDGE.sub("", w) for w in ws]
    checked = [fold(c) for c in cores if len(c) >= 3 and _LETTERS.fullmatch(c)]
    n_clean = sum(1 for c in cores if not c or _clean(c))
    n_digit = sum(1 for w in ws if any(ch.isdigit() for ch in w))
    by_lang = {}
    for c in codes:
        s, ls = [wordlist(c)], c in LONG_S
        by_lang[c] = round(sum(_found(w, s, ls) for w in checked) / len(checked), 3) if checked else 0.0
    sets, ls = [wordlist(c) for c in codes], bool(LONG_S & set(codes))
    rws = round(sum(_found(w, sets, ls) for w in checked) / len(checked), 3) if checked else 0.0
    clean = round(n_clean / n, 3) if n else 0.0
    best = max(by_lang, key=by_lang.get) if checked else None
    rel = round(min(1.0, rws / CEILING.get(best, 0.95)), 3) if checked else 0.0
    q = round(rel * clean * min(1.0, n / FULL_WORDS), 3)
    return dict(n_words=n, n_checked=len(checked), real_word_share=rws, real_word_share_by_lang=by_lang,
                best_lang=best, real_word_share_rel=rel, clean_token_share=clean,
                digit_token_share=round(n_digit / n, 3) if n else 0.0, q=q, band=band(q, n), langs=codes)


def summary_fields(alto, langs=None):
    """The compact subset stored in prelocate/bulk_prelocate page summaries (key names prefixed ocr_)."""
    r = page_quality(alto, langs)
    return dict(ocr_words=r["n_words"], ocr_real_words=r["real_word_share"], ocr_clean=r["clean_token_share"],
                ocr_digits=r["digit_token_share"], ocr_q=r["q"], ocr_band=r["band"], ocr_langs=r["langs"])


def score_issue(params_path, workdir):
    """Score every page of the issue in a params JSON (lccn, pub_date, edition, or pages[]), fetching ALTO from
    tile.loc.gov through prelocate.fetch (rate-limited; cached in WORKDIR/alto/). One loc.gov lookup per issue."""
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(HERE, "..", "ads"))
    import prelocate                                   # noqa: E402  (also puts loc_rate on the path)
    from fetch_page_tiles import resolve_issue         # noqa: E402
    P = json.load(open(params_path))
    first = (P.get("pages") or [P])[0]
    issue = dict(lccn=first.get("lccn") or P.get("lccn"), pub_date=first.get("pub_date") or P.get("pub_date"),
                 edition=first.get("edition") or P.get("edition") or 1)
    langs = P.get("language") or title_language(issue["lccn"]) or None
    os.makedirs(os.path.join(workdir, "alto"), exist_ok=True)
    services, n = resolve_issue(issue, workdir)
    if not services:
        sys.exit(f"issue lookup on loc.gov failed for {issue}")
    rows = []
    for seq, base in enumerate(services, 1):
        fp = os.path.join(workdir, "alto", f"{issue['lccn']}_{issue['pub_date']}_e{issue['edition']}_s{seq:02d}.xml")
        if base and not os.path.exists(fp):
            x = prelocate.fetch("https://tile.loc.gov/storage-services/service/" +
                                base.split("service:")[1].replace(":", "/") + ".xml")
            if x:
                open(fp, "wb").write(x)
        r = page_quality(open(fp, "rb").read(), langs) if os.path.exists(fp) else \
            dict(n_words=0, q=0.0, band="no_ocr", note="no OCR file on loc.gov")
        rows.append(dict(page_seq=seq, **r))
    return rows


def _line(name, r):
    return (f"{name}: {r['band']:6} q {r['q']:.2f}  words {r['n_words']:5}  real {r.get('real_word_share', 0):.2f} "
            f"{r.get('real_word_share_by_lang', '')}  clean {r.get('clean_token_share', 0):.2f}  "
            f"digits {r.get('digit_token_share', 0):.2f}")


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="ALTO XML files")
    ap.add_argument("--lang", help="language codes or names, e.g. de or 'German, English' (default English)")
    ap.add_argument("--lccn", help="take the language from data/raw/ca_titles.csv")
    ap.add_argument("--issue", nargs=2, metavar=("PARAMS", "WORKDIR"), help="score every page of one issue")
    ap.add_argument("--json", action="store_true", help="print full JSON")
    a = ap.parse_args()
    langs = a.lang or (title_language(a.lccn) if a.lccn else None)
    if a.issue:
        for r in score_issue(*a.issue):
            print(json.dumps(r) if a.json else _line(f"p{r['page_seq']}", r))
        return
    if not a.files:
        ap.error("give ALTO files or --issue")
    for fp in a.files:
        r = page_quality(open(fp, "rb").read(), langs)
        print(json.dumps(dict(file=fp, **r)) if a.json else _line(fp, r))


if __name__ == "__main__":
    main()
