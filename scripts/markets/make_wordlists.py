"""Build the bundled word lists that ocr_quality.py checks OCR words against (run once; needs `pip install wordfreq`).

  python3 scripts/markets/make_wordlists.py              -> data/ref/wordlists/<code>.txt.gz
  python3 scripts/markets/make_wordlists.py --calibrate  -> prints ocr_quality.CEILING (needs huggingface_hub; reads
      the FLORES passages of the HF dataset facebook/belebele, CC BY-SA 4.0: clean modern text in each language)

For each language: the N most frequent words in wordfreq 3.1.1 (`top_n_list`, 'best' list) that are letters only and
3+ letters long, lower-cased and folded with ocr_quality.fold() (accents dropped, ß -> ss, long s -> s), one per line,
sorted. N (below) is 50,000 for English, more for languages that build many word forms (compounds in German and the
Scandinavian languages, case endings in Czech, Polish, Finnish, Hungarian), or all the words wordfreq has for the
small lists (da 29k, ro 43k, hu 46k, sk 59k).
Extra spellings, so that 19th-century print matches modern lists:
  de: the umlaut as a following e (Mädchen -> maedchen) besides the folded form (madchen);
  da, nb: å as aa (på -> paa), the spelling before the 1917/1948 reforms.
wordfreq's code is Apache-2.0; its word-frequency data is CC BY-SA 4.0 (see wordfreq's README, "License"), so these
lists are CC BY-SA 4.0, derived from wordfreq (Robyn Speer, https://github.com/rspeer/wordfreq). Recorded in
data/MANIFEST.md.
"""
import gzip, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# scripts/markets/locate.py would shadow wordfreq's dependency `locate`: import wordfreq with this folder off the path
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
import wordfreq                       # noqa: E402
sys.path.append(HERE)
from ocr_quality import fold, WORDLIST_DIR   # noqa: E402

N = {"en": 50000, "de": 100000, "nb": 100000, "sv": 100000, "da": 100000, "cs": 200000, "pl": 200000, "fi": 200000,
     "hu": 200000, "sk": 200000, "ro": 200000}
WORD = re.compile(r"[^\W\d_]{3,}")


BELEBELE = {"en": "eng_Latn", "de": "deu_Latn", "cs": "ces_Latn", "pl": "pol_Latn", "ro": "ron_Latn", "da": "dan_Latn",
            "nb": "nob_Latn", "sv": "swe_Latn", "fi": "fin_Latn", "hu": "hun_Latn", "sk": "slk_Latn"}
NAMES = {"en": "English", "de": "German", "cs": "Czech", "pl": "Polish", "ro": "Romanian", "da": "Danish",
         "nb": "Norwegian", "sv": "Swedish", "fi": "Finnish", "hu": "Hungarian", "sk": "Slovak"}


def calibrate():
    import json
    from huggingface_hub import hf_hub_download
    from ocr_quality import page_quality
    out = {}
    for code, f in BELEBELE.items():
        p = hf_hub_download("facebook/belebele", f"data/{f}.jsonl", repo_type="dataset")
        passages = list(dict.fromkeys(json.loads(line)["flores_passage"] for line in open(p, encoding="utf-8")))
        out[code] = page_quality(" ".join(passages), NAMES[code])["real_word_share"]
    print("CEILING =", out)


def main():
    if "--calibrate" in sys.argv:
        return calibrate()
    os.makedirs(WORDLIST_DIR, exist_ok=True)
    for code in N:
        top = [w for w in wordfreq.top_n_list(code, 400000) if WORD.fullmatch(w)][:N[code]]
        out = set()
        for w in top:
            w = w.lower()
            out.add(fold(w))
            if code == "de" and re.search("[äöü]", w):
                out.add(fold(w.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")))
            if code in ("da", "nb") and "å" in w:
                out.add(fold(w.replace("å", "aa")))
        out = sorted(x for x in out if len(x) >= 3)
        p = os.path.join(WORDLIST_DIR, code + ".txt.gz")
        with gzip.GzipFile(p, "wb", mtime=0) as f:     # mtime 0: identical bytes on every run
            f.write(("\n".join(out) + "\n").encode("utf-8"))
        print(f"{code}: {len(top)} words -> {len(out)} entries, {os.path.getsize(p) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
