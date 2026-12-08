"""Unit tests of scripts/markets/ocr_quality.py with small embedded ALTO snippets. No network, about a second.

  python3 scripts/tests/test_ocr_quality.py      # or: python3 -m pytest scripts/tests/test_ocr_quality.py
"""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import ocr_quality as OQ  # noqa: E402

HEAD = ('<?xml version="1.0" encoding="UTF-8"?><alto xmlns="http://schema.ccs-gmbh.com/ALTO"><Layout>'
        '<Page ID="P1" HEIGHT="9000" WIDTH="7000"><PrintSpace><TextBlock ID="B1">')
TAIL = '</TextBlock></PrintSpace></Page></Layout></alto>'


def alto(text, repeat=1):
    """An ALTO page whose words are text's words (repeated), one TextLine per 8 words, WC 1.0 as LoC's files have."""
    ws = text.split() * repeat
    lines = []
    for i in range(0, len(ws), 8):
        s = "".join(f'<String CONTENT="{w}" WC="1.00" HPOS="{100 * k}" VPOS="{i}" WIDTH="90" HEIGHT="30"/><SP/>'
                    for k, w in enumerate(ws[i:i + 8]))
        lines.append(f'<TextLine HPOS="0" VPOS="{i}" WIDTH="900" HEIGHT="30">{s}</TextLine>')
    return HEAD + "".join(lines) + TAIL


EN_GOOD = ("HOME MARKETS. Corrected every Thursday by the merchants of this city. Wheat, per bushel, 1.05; "
           "corn, new, 35 to 40; oats 28; butter, fresh roll, 20 cents; eggs, per dozen, 12; potatoes 50; "
           "lard 10; hogs, dressed, 5.50; the farmers report that the crop is better than was expected last spring.")
EN_GARBAGE = ("nK tbe ,ii rnarkct8 wlieal ofr .1 iiu tlio liuttor tggS p0tat0e8 Hie iu nnd ot— fcc ]a "
              "cqrn~ 0ats h0g5 » lnrd tlie wns ot’ nl tho bnshcl inr ccnts fnrmcrs rcport tlmt crnp")
DE_GOOD = ("Marktbericht. Weizen, per Buschel, 1.05; Korn 35; Hafer 28; Butter 20 Cents; Eier, das Dutzend, 12; "
           "Kartoffeln 50. Die Farmer berichten, daß die Ernte in diesem Jahre besser ist als man im "
           "Frühjahr erwartet hatte, und die Preise sind gestiegen.")
# 19th-century Fraktur OCR: long s read as f, umlauts lost
DE_FRAKTUR = "Die Ernte ift beffer als man im Fruhjahr erwartet hatte, und die Preife find geftiegen. Er fagt es fei fo."


def test_english_good():
    r = OQ.page_quality(alto(EN_GOOD, 40), "English")
    assert r["real_word_share"] > 0.9, r
    assert r["band"] == "good" and r["q"] >= OQ.GOOD_Q
    assert r["digit_token_share"] > 0.15                      # a market report is number-heavy
    assert r["langs"] == ["en"]


def test_english_garbage():
    r = OQ.page_quality(alto(EN_GARBAGE, 40), "English")
    assert r["real_word_share"] < 0.4, r
    assert r["band"] == "poor"
    assert r["clean_token_share"] < OQ.page_quality(alto(EN_GOOD, 40))["clean_token_share"]


def test_german_good_needs_german():
    page = alto(DE_GOOD, 40)
    de = OQ.page_quality(page, "German")
    assert de["real_word_share_by_lang"]["de"] > 0.9, de
    assert de["band"] == "good" and de["best_lang"] == "de"
    en_only = OQ.page_quality(page, ["en"])
    assert en_only["real_word_share"] < 0.6                     # good German OCR looks poor against English alone
    assert en_only["band"] != "good"


def test_german_fraktur_long_s():
    r = OQ.page_quality(DE_FRAKTUR, "de")
    assert r["real_word_share"] == 1.0, r                      # ift, beffer, Preife, find, geftiegen, fagt, fei, fo


def test_multilingual_names():
    assert OQ.lang_codes("German, English") == ["de", "en"]
    assert OQ.lang_codes("Danish; English") == ["da", "nb", "en"]
    assert OQ.lang_codes("Yiddish") == ["en"]                  # no list: English only
    assert OQ.lang_codes(None) == ["en"]


def test_empty_and_tiny_pages():
    for page in (HEAD + TAIL, b"", alto(EN_GOOD, 2)):          # no words; nothing; 44 good words (failed OCR)
        r = OQ.page_quality(page, "English")
        assert r["band"] == "no_ocr", r
    assert OQ.page_quality(HEAD + TAIL)["q"] == 0.0


def test_hyphenated_line_end_and_entities():
    x = (HEAD + '<TextLine><String CONTENT="mar-" SUBS_TYPE="HypPart1" SUBS_CONTENT="market"/><HYP CONTENT="-"/>'
         '</TextLine><TextLine><String CONTENT="ket" SUBS_TYPE="HypPart2" SUBS_CONTENT="market"/><SP/>'
         '<String CONTENT="Smith&amp;Co."/></TextLine>' + TAIL)
    assert OQ.words(x) == ["market", "Smith&Co."]


def test_summary_fields_keys():
    f = OQ.summary_fields(alto(EN_GOOD, 40), "English")
    assert set(f) == {"ocr_words", "ocr_real_words", "ocr_clean", "ocr_digits", "ocr_q", "ocr_band", "ocr_langs"}


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v(); n += 1
    print(f"{n} tests passed")
