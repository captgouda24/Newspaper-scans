# OCR quality score for Chronicling America pages (2026-12-08)

`scripts/markets/ocr_quality.py` scores how trustworthy LoC's ALTO OCR of a page is, so that an issue whose OCR shows
no market report is only finished as empty when the OCR can be believed. It is wired into
`prelocate.page_regions`, so every page summary written by `prelocate.py` and `bulk_prelocate.py` now carries
`ocr_words, ocr_real_words, ocr_clean, ocr_digits, ocr_q, ocr_band, ocr_langs` (keys only added; bulk files made
before 2026-12-08 lack them). Tests: `python3 scripts/tests/test_ocr_quality.py`.

## The measure

ALTO's `WC` word confidence is useless (1.0 on every word, garbage included). The score is a dictionary check:

- **real-word share**: of the alphabetic words of 3+ letters (punctuation stripped, hyphenated line ends joined), the
  share found in the word list of any of the paper's languages or English (US foreign-language papers carry English
  ads). Words and lists are folded the same way (lower case, accents dropped, ß -> ss), so OCR that loses umlauts or
  hacheks still matches; German lists also hold the umlaut-as-e spelling, Danish/Norwegian the old `aa` for å, and for
  German, Danish, Norwegian and Swedish a word not found is retried with `f` read as long `s`.
- **relative share** = real-word share / the share clean modern text reaches in the best-matching language
  (`CEILING`, measured on the 488 FLORES passages of `facebook/belebele`: English 0.98, German 0.95, Czech 0.96,
  Polish 0.96, Romanian 0.94, Danish 0.92, Norwegian 0.95, Swedish 0.95, Finnish 0.89, Slovak 0.92, Hungarian 0.81).
  Without this, good Hungarian or Finnish OCR would look as bad as mediocre English OCR.
- **clean-token share**: share of all words that look like a word (lower, Capitalised or ALL CAPS letters, internal
  hyphen/apostrophe allowed) or a number/price (`1.05`, `$5`, `25c`, `½`).
- **digit-token share**: share of words with a digit. Not in q; reported because market tables are number-heavy.
- **q** = relative share x clean share x min(1, words / 1,000).

Word lists: `data/ref/wordlists/<code>.txt.gz` (2.9 MB in all), the most frequent letters-only words of 3+ letters
from wordfreq 3.1.1: 50k for English, 100k for German/Norwegian/Swedish, 200k for the inflecting languages (Czech,
Polish, Finnish), all wordfreq has for the small lists (Danish 29k, Romanian 43k, Hungarian 46k, Slovak 59k). The
50k English list covers the prototype's zipf >= 3.0 words and more. Built by `scripts/markets/make_wordlists.py`
(CC BY-SA 4.0, see `data/MANIFEST.md`); wordfreq is not needed at run time.

## Bands and thresholds

| Band | Rule | Meaning for market_local |
|---|---|---|
| `no_ocr` | fewer than 300 words | OCR failed or missing, or a page with almost no text (a photo cover). A printed news page has 1,400-12,000 words. |
| `good` | q >= 0.75 | OCR reads well; "no market report here" can be trusted. |
| `fair` | 0.55 <= q < 0.75 | Readable but noisy (about 1 word in 4 garbled). A market heading may be misread; check by eye if the issue matters. |
| `poor` | q < 0.55 | Do not trust an empty OCR result: a model should look at the page images. |

Why these values: on the pages whose missed words we sampled, the misses on pages at 0.75-0.85 are a mix of OCR
errors and real words (names, compounds, old spellings; Detroiter Abend-Post 1918, 0.80, is mostly OCR errors like
`nntcrsncht`, but at a rate of 1 in 5 words that still leaves most text readable); pages from 0.55-0.75 have mostly
OCR errors (`aad`, `tbo`, `tlio`, `nnd`) at 1 word in 4 or more; pages below 0.55 are dominated by garbage (`llnU`,
`liver` for `hver`). Clean 1900-1922 English pages score 0.90-0.98; clean 1870s English pages 0.82-0.94; clean German Fraktur
0.77-0.92. The 0.75 line sits below nearly all of those and above the noisy 1870s pages (McArthur Enquirer 1873,
pages 2-4: 0.62-0.70; the earlier prototype also flagged this paper). The bands rate the OCR, not the image: the
Stjernen 1893 page is crisply printed but its OCR is garbage (0.35, poor), and the Leavenworth 1874 tax list looks
clean but its OCR is full of `aad`/`tbo` errors (0.69, fair). 300 words separates the one photo cover (36 words) and the
earlier prototype's failed page (44 words) from the smallest real text page seen (1,238 words).

Suggested use: finish an issue as empty without a model only if every page is `good`; treat `fair` pages as a
second-pass check; always look at `poor` and `no_ocr` pages (unless no_ocr is a known picture page).

## Languages of the papers (data/raw/ca_titles.csv, `language` field)

`ca_titles.json` (the queue's titles table, queue-state and main) has only title, city, state; the language is in
`data/raw/ca_titles.csv` on main, which `ocr_quality.title_language(lccn)` reads. Multilingual papers are listed as
e.g. `German, English`. Papers with digitized issues overlapping 1870-1922 filed under Kansas, Nebraska, Iowa, Ohio,
Michigan (the CSV's state; a few are published elsewhere, e.g. Pokrok, Chicago, filed under Iowa):

| Language | Papers | By state | Issues (all years) |
|---|---|---|---|
| English | 273 | Ohio 79, Kansas 75, Nebraska 55, Iowa 34, Michigan 30 | 220,609 |
| German | 14 | Nebraska 9, Ohio 4, Michigan 1 | 9,907 |
| German, English | 10 | Ohio 6, Iowa 3, Nebraska 1 | 9,651 |
| Polish | 5 | Ohio 5 | 868 |
| Czech, English | 3 | Ohio 2, Iowa 1 | 2,468 |
| Czech | 2 | Nebraska 2 | 1,881 |
| Romanian, English | 2 | Ohio 1, Michigan 1 | 2,540 |
| English, Hungarian | 1 | Ohio | 1,149 |
| Finnish | 1 | Michigan | 2,531 |
| Danish | 1 | Nebraska | 1,573 |
| Danish, English | 1 | Nebraska | 418 |
| Norwegian | 1 | Iowa | 2,006 |
| English, Norwegian | 1 | Iowa | 2,207 |
| English, Polish | 1 | Nebraska | 1,345 |
| Swedish | 1 | Iowa | 1,357 |
| Slovak, English | 1 | Ohio | 879 |

Word lists exist for all of these (en, de, cs, pl, ro, hu, fi, da, nb, sv, sk); Danish and Norwegian are checked
against both lists, Slovak also against Czech.

## Validation: 98 pages, 49 issues, 49 papers, 1870-1922

Pages 1 and n/2+1 of each issue, ALTO from tile.loc.gov (one loc.gov issue lookup per issue, all requests through
`scripts/loc_rate.py`). 34 papers drawn at random (3 English papers per state across 1870s/1890s/1910s, every
non-English language group), plus the 1873 McArthur Enquirer and 1887 Wichita Eagle from the earlier prototype, 10
more 1870-1876 English papers (2 per state) and 3 more German papers. Bands: 79 good, 13 fair, 5 poor, 1 no_ocr.

Image check: for 12 pages (5 poor/borderline, 4 fair, 3 good plus the no_ocr page) we opened a full-resolution crop
and the overview from the IIIF service and, where the crop looked clean, a random sample of the words not found.
The band agreed with what we saw on 11 of 12. The exception is a crop that fell on an illustration (Pokrok Západu
1916 p7), not judgeable from the crop; its word sample is mostly garbage. One borderline case: Nebraska Advertiser
1870 p3 (q 0.54, poor) is legible to a reader despite bleed-through, so fair would be as defensible.
Fraktur long-s retry: it raised German/Scandinavian shares by at most 0.02 (LoC's OCR mostly reads long s as s
already); the folding and the CEILING correction matter more.

| Date | State | Language | Paper | Page | Words | Real-word share (by lang) | Rel. | Clean | Digits | q | Band | Image check |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1870-08-18 | Nebraska | English | Nebraska Advertiser | 1 | 7876 | 0.86 (en 0.86) | 0.88 | 0.96 | 0.03 | 0.84 | good |  |
| 1870-08-18 | Nebraska | English | Nebraska Advertiser | 3 | 8338 | 0.63 (en 0.63) | 0.64 | 0.84 | 0.05 | 0.54 | poor | legible, bleed-through and bold faces; borderline poor/fair |
| 1871-01-26 | Ohio | English | The Vinton Record | 1 | 4147 | 0.83 (en 0.83) | 0.85 | 0.96 | 0.03 | 0.82 | good |  |
| 1871-01-26 | Ohio | English | The Vinton Record | 3 | 5477 | 0.66 (en 0.66) | 0.67 | 0.90 | 0.04 | 0.60 | fair | mostly clean, some bleed: fair (agrees) |
| 1871-03-09 | Iowa | English | Tama County Republican | 1 | 5405 | 0.81 (en 0.81) | 0.82 | 0.94 | 0.03 | 0.78 | good |  |
| 1871-03-09 | Iowa | English | Tama County Republican | 3 | 4950 | 0.45 (en 0.45) | 0.46 | 0.70 | 0.08 | 0.32 | poor | faded, heavy bleed-through: poor (agrees) |
| 1871-09-28 | Iowa | English | The Weekly Ottumwa Courier | 1 | 8251 | 0.85 (en 0.85) | 0.87 | 0.97 | 0.02 | 0.85 | good |  |
| 1871-09-28 | Iowa | English | The Weekly Ottumwa Courier | 3 | 7390 | 0.75 (en 0.75) | 0.77 | 0.91 | 0.04 | 0.70 | fair |  |
| 1872-02-01 | Iowa | English | Iowa Voter | 1 | 4196 | 0.86 (en 0.86) | 0.88 | 0.93 | 0.04 | 0.82 | good |  |
| 1872-02-01 | Iowa | English | Iowa Voter | 5 | 3755 | 0.79 (en 0.79) | 0.81 | 0.91 | 0.06 | 0.73 | fair |  |
| 1873-03-19 | Ohio | English | The McArthur Enquirer | 1 | 6082 | 0.84 (en 0.84) | 0.85 | 0.94 | 0.03 | 0.81 | good |  |
| 1873-03-19 | Ohio | English | The McArthur Enquirer | 3 | 5957 | 0.73 (en 0.73) | 0.75 | 0.94 | 0.03 | 0.70 | fair | crop clean, but OCR sample full of errors: fair (agrees) |
| 1874-01-08 | Kansas | English | The Leavenworth Weekly Times | 1 | 12415 | 0.88 (en 0.88) | 0.90 | 0.98 | 0.01 | 0.89 | good |  |
| 1874-01-08 | Kansas | English | The Leavenworth Weekly Times | 3 | 11447 | 0.73 (en 0.73) | 0.74 | 0.94 | 0.26 | 0.69 | fair | clean tax-list table, but OCR has aad/tbo errors: fair (agrees) |
| 1875-06-03 | Ohio | English | Fayette County Herald | 1 | 8208 | 0.92 (en 0.92) | 0.94 | 0.98 | 0.03 | 0.93 | good |  |
| 1875-06-03 | Ohio | English | Fayette County Herald | 3 | 6534 | 0.92 (en 0.92) | 0.94 | 0.98 | 0.04 | 0.92 | good |  |
| 1875-07-17 | Michigan | English | Northern Tribune | 1 | 6082 | 0.84 (en 0.84) | 0.85 | 0.94 | 0.05 | 0.81 | good |  |
| 1875-07-17 | Michigan | English | Northern Tribune | 3 | 5528 | 0.93 (en 0.93) | 0.94 | 0.99 | 0.01 | 0.94 | good |  |
| 1875-07-29 | Kansas | English | The Weekly Kansas Chief | 1 | 9664 | 0.88 (en 0.88) | 0.90 | 0.98 | 0.01 | 0.88 | good |  |
| 1875-07-29 | Kansas | English | The Weekly Kansas Chief | 3 | 10080 | 0.86 (en 0.86) | 0.88 | 0.96 | 0.05 | 0.84 | good |  |
| 1876-03-02 | Nebraska | English | The Red Cloud Chief | 1 | 6135 | 0.90 (en 0.90) | 0.92 | 0.99 | 0.01 | 0.91 | good |  |
| 1876-03-02 | Nebraska | English | The Red Cloud Chief | 3 | 5230 | 0.66 (en 0.66) | 0.67 | 0.86 | 0.05 | 0.58 | fair | worn broken type: fair (agrees) |
| 1876-07-06 | Michigan | English | The Cass County Republican | 1 | 6123 | 0.85 (en 0.85) | 0.87 | 0.97 | 0.03 | 0.84 | good |  |
| 1876-07-06 | Michigan | English | The Cass County Republican | 3 | 4846 | 0.93 (en 0.93) | 0.94 | 0.98 | 0.03 | 0.92 | good |  |
| 1876-08-10 | Ohio | English | The Eaton Democrat | 1 | 10702 | 0.92 (en 0.92) | 0.94 | 0.99 | 0.01 | 0.93 | good |  |
| 1876-08-10 | Ohio | English | The Eaton Democrat | 3 | 6158 | 0.85 (en 0.85) | 0.86 | 0.96 | 0.05 | 0.83 | good |  |
| 1882-05-11 | Kansas | English | The Colored Patriot | 1 | 5773 | 0.94 (en 0.94) | 0.95 | 0.98 | 0.01 | 0.94 | good |  |
| 1882-05-11 | Kansas | English | The Colored Patriot | 3 | 2709 | 0.86 (en 0.86) | 0.88 | 0.95 | 0.04 | 0.84 | good |  |
| 1882-12-21 | Ohio | English | The Jackson Standard | 1 | 9974 | 0.92 (en 0.92) | 0.94 | 0.98 | 0.02 | 0.93 | good |  |
| 1882-12-21 | Ohio | English | The Jackson Standard | 3 | 6358 | 0.92 (en 0.92) | 0.94 | 0.99 | 0.05 | 0.93 | good |  |
| 1887-03-08 | Kansas | English | Wichita Eagle | 1 | 5243 | 0.89 (en 0.89) | 0.91 | 0.98 | 0.02 | 0.89 | good |  |
| 1887-03-08 | Kansas | English | Wichita Eagle | 5 | 4908 | 0.83 (en 0.83) | 0.85 | 0.94 | 0.08 | 0.79 | good |  |
| 1889-10-31 | Iowa | English | The Iowa Plain Dealer | 1 | 8555 | 0.90 (en 0.90) | 0.92 | 0.97 | 0.02 | 0.90 | good |  |
| 1889-10-31 | Iowa | English | The Iowa Plain Dealer | 3 | 5804 | 0.84 (en 0.84) | 0.86 | 0.93 | 0.04 | 0.80 | good |  |
| 1892-08-09 | Kansas | English | The Wichita Daily Eagle | 1 | 6184 | 0.88 (en 0.88) | 0.90 | 0.97 | 0.02 | 0.87 | good |  |
| 1892-08-09 | Kansas | English | The Wichita Daily Eagle | 5 | 7645 | 0.87 (en 0.87) | 0.89 | 0.97 | 0.02 | 0.86 | good |  |
| 1892-12-29 | Nebraska | English | The Alliance-Independent | 1 | 4830 | 0.93 (en 0.93) | 0.95 | 0.99 | 0.02 | 0.94 | good |  |
| 1892-12-29 | Nebraska | English | The Alliance-Independent | 4 | 5369 | 0.93 (en 0.93) | 0.95 | 0.98 | 0.01 | 0.93 | good |  |
| 1900-01-13 | Michigan | English | The Detroit Informer | 1 | 3997 | 0.94 (en 0.94) | 0.96 | 0.98 | 0.06 | 0.95 | good |  |
| 1900-01-13 | Michigan | English | The Detroit Informer | 3 | 5274 | 0.94 (en 0.94) | 0.96 | 0.99 | 0.02 | 0.95 | good |  |
| 1906-03-03 | Michigan | English | The L'anse Sentinel | 1 | 3436 | 0.91 (en 0.91) | 0.92 | 0.99 | 0.02 | 0.92 | good |  |
| 1906-03-03 | Michigan | English | The L'anse Sentinel | 5 | 2608 | 0.89 (en 0.89) | 0.91 | 0.97 | 0.02 | 0.89 | good |  |
| 1906-03-16 | Nebraska | English | The Wageworker | 1 | 4976 | 0.96 (en 0.96) | 0.99 | 0.99 | 0.01 | 0.98 | good |  |
| 1906-03-16 | Nebraska | English | The Wageworker | 3 | 2876 | 0.94 (en 0.94) | 0.96 | 0.98 | 0.03 | 0.95 | good |  |
| 1912-06-18 | Iowa | English | Webster City Freeman | 1 | 3270 | 0.94 (en 0.94) | 0.96 | 0.97 | 0.02 | 0.94 | good |  |
| 1912-06-18 | Iowa | English | Webster City Freeman | 5 | 3444 | 0.89 (en 0.89) | 0.91 | 0.94 | 0.04 | 0.86 | good |  |
| 1919-02-11 | Nebraska | English | The Gordon Semi-Weekly Journal | 1 | 4139 | 0.94 (en 0.94) | 0.96 | 0.98 | 0.02 | 0.94 | good |  |
| 1919-02-11 | Nebraska | English | The Gordon Semi-Weekly Journal | 3 | 1436 | 0.96 (en 0.96) | 0.98 | 0.99 | 0.04 | 0.97 | good |  |
| 1920-02-14 | Michigan | English | Dearborn Independent | 1 | 36 | 0.76 (en 0.76) | 0.78 | 0.97 | 0.08 | 0.03 | no_ocr | full-page photo cover, almost no text: no_ocr (right: nothing to read) |
| 1920-02-14 | Michigan | English | Dearborn Independent | 9 | 1471 | 0.88 (en 0.88) | 0.89 | 0.95 | 0.02 | 0.85 | good |  |
| 1920-03-12 | Ohio | English | The American Issue | 1 | 2943 | 0.96 (en 0.96) | 0.98 | 0.99 | 0.02 | 0.97 | good |  |
| 1920-03-12 | Ohio | English | The American Issue | 3 | 4025 | 0.96 (en 0.96) | 0.98 | 0.99 | 0.02 | 0.97 | good |  |
| 1922-06-29 | Kansas | English | The Hays Free Press | 1 | 2967 | 0.97 (en 0.97) | 0.99 | 1.00 | 0.02 | 0.98 | good | clean 1922 print: good (agrees) |
| 1922-06-29 | Kansas | English | The Hays Free Press | 5 | 2675 | 0.91 (en 0.91) | 0.93 | 0.98 | 0.02 | 0.91 | good |  |
| 1916-11-08 | Nebraska | Czech | Pokrok Západu | 1 | 2807 | 0.65 (cs 0.65 en 0.11) | 0.68 | 0.95 | 0.02 | 0.65 | fair |  |
| 1916-11-08 | Nebraska | Czech | Pokrok Západu | 7 | 3336 | 0.45 (cs 0.44 en 0.11) | 0.46 | 0.93 | 0.04 | 0.43 | poor | crop fell on an illustration; OCR sample mostly garbage |
| 1875-02-25 | Iowa | Czech, English | Pokrok | 1 | 3106 | 0.80 (cs 0.79 en 0.13) | 0.83 | 0.98 | 0.04 | 0.81 | good |  |
| 1875-02-25 | Iowa | Czech, English | Pokrok | 3 | 3872 | 0.74 (cs 0.74 en 0.15) | 0.77 | 0.93 | 0.08 | 0.72 | fair |  |
| 1903-04-10 | Nebraska | Danish | Danskeren | 1 | 2253 | 0.61 (da 0.55 nb 0.53 en 0.35) | 0.67 | 0.96 | 0.02 | 0.64 | fair |  |
| 1903-04-10 | Nebraska | Danish | Danskeren | 5 | 3577 | 0.69 (da 0.64 nb 0.63 en 0.38) | 0.75 | 0.97 | 0.02 | 0.73 | fair |  |
| 1893-09-28 | Nebraska | Danish, English | Stjernen | 1 | 3244 | 0.45 (da 0.36 nb 0.41 en 0.28) | 0.47 | 0.93 | 0.03 | 0.44 | poor |  |
| 1893-09-28 | Nebraska | Danish, English | Stjernen | 5 | 3603 | 0.38 (da 0.31 nb 0.35 en 0.26) | 0.40 | 0.87 | 0.03 | 0.35 | poor | print clean, but OCR garbage (h->li, m->ni): agrees, the score rates the OCR |
| 1920-02-05 | Ohio | English, Hungarian | Amerikai Magyar Hirlap = American Magy | 1 | 2710 | 0.69 (en 0.18 hu 0.68) | 0.86 | 0.95 | 0.04 | 0.81 | good |  |
| 1920-02-05 | Ohio | English, Hungarian | Amerikai Magyar Hirlap = American Magy | 4 | 2408 | 0.76 (en 0.20 hu 0.74) | 0.94 | 0.96 | 0.04 | 0.91 | good |  |
| 1906-04-06 | Iowa | English, Norwegian | Decorah-Posten Og Ved Arnen | 1 | 4413 | 0.79 (en 0.41 nb 0.70 da 0.72) | 0.86 | 0.98 | 0.04 | 0.84 | good |  |
| 1906-04-06 | Iowa | English, Norwegian | Decorah-Posten Og Ved Arnen | 5 | 4782 | 0.78 (en 0.38 nb 0.69 da 0.71) | 0.84 | 0.98 | 0.04 | 0.83 | good |  |
| 1920-08-27 | Nebraska | English, Polish | Gwiazda Zachodu = Western Star | 1 | 2569 | 0.84 (en 0.14 pl 0.83) | 0.87 | 0.98 | 0.03 | 0.85 | good |  |
| 1920-08-27 | Nebraska | English, Polish | Gwiazda Zachodu = Western Star | 5 | 2089 | 0.86 (en 0.13 pl 0.85) | 0.89 | 0.98 | 0.02 | 0.87 | good |  |
| 1920-02-26 | Michigan | Finnish | Auttaja | 1 | 2350 | 0.74 (fi 0.74 en 0.13) | 0.84 | 0.98 | 0.03 | 0.82 | good |  |
| 1920-02-26 | Michigan | Finnish | Auttaja | 5 | 2109 | 0.72 (fi 0.72 en 0.12) | 0.81 | 0.98 | 0.03 | 0.80 | good |  |
| 1892-02-26 | Nebraska | German | Grand Island Anzeiger | 1 | 3365 | 0.75 (de 0.74 en 0.37) | 0.79 | 0.97 | 0.02 | 0.77 | good | clean Fraktur: good (agrees) |
| 1892-02-26 | Nebraska | German | Grand Island Anzeiger | 5 | 3734 | 0.76 (de 0.75 en 0.35) | 0.80 | 0.97 | 0.02 | 0.78 | good |  |
| 1909-10-28 | Nebraska | German | Die Bloomfield Germania | 1 | 1238 | 0.72 (de 0.72 en 0.32) | 0.76 | 0.97 | 0.03 | 0.74 | fair |  |
| 1909-10-28 | Nebraska | German | Die Bloomfield Germania | 5 | 2209 | 0.69 (de 0.69 en 0.34) | 0.73 | 0.96 | 0.02 | 0.70 | fair |  |
| 1910-06-02 | Nebraska | German | Cedar County Wächter | 1 | 2672 | 0.81 (de 0.81 en 0.37) | 0.85 | 0.98 | 0.01 | 0.84 | good |  |
| 1910-06-02 | Nebraska | German | Cedar County Wächter | 5 | 4321 | 0.85 (de 0.85 en 0.39) | 0.90 | 0.99 | 0.00 | 0.89 | good |  |
| 1912-10-26 | Ohio | German | Echo : Wochenblatt Der Vereinigten Deu | 1 | 3418 | 0.88 (de 0.88 en 0.40) | 0.93 | 0.96 | 0.02 | 0.90 | good |  |
| 1912-10-26 | Ohio | German | Echo : Wochenblatt Der Vereinigten Deu | 5 | 3323 | 0.89 (de 0.88 en 0.45) | 0.93 | 0.98 | 0.03 | 0.91 | good |  |
| 1914-10-12 | Nebraska | German | Tägliche Omaha Tribüne | 1 | 3936 | 0.85 (de 0.84 en 0.40) | 0.90 | 0.98 | 0.02 | 0.88 | good |  |
| 1914-10-12 | Nebraska | German | Tägliche Omaha Tribüne | 5 | 6066 | 0.85 (de 0.85 en 0.41) | 0.90 | 0.97 | 0.01 | 0.87 | good |  |
| 1918-05-08 | Michigan | German | Detroiter Abend-Post | 1 | 3015 | 0.78 (de 0.78 en 0.41) | 0.82 | 0.97 | 0.04 | 0.80 | good | clean Fraktur: good (agrees) |
| 1918-05-08 | Michigan | German | Detroiter Abend-Post | 5 | 4024 | 0.80 (de 0.79 en 0.38) | 0.84 | 0.96 | 0.05 | 0.81 | good |  |
| 1875-11-24 | Ohio | German, English | Ohio Waisenfreund | 1 | 1781 | 0.88 (de 0.88 en 0.42) | 0.93 | 0.97 | 0.03 | 0.91 | good |  |
| 1875-11-24 | Ohio | German, English | Ohio Waisenfreund | 5 | 3029 | 0.89 (de 0.88 en 0.36) | 0.93 | 0.98 | 0.02 | 0.92 | good |  |
| 1880-10-12 | Iowa | German, English | Luxemburger Gazette | 1 | 3706 | 0.87 (de 0.86 en 0.40) | 0.92 | 1.00 | 0.02 | 0.91 | good |  |
| 1880-10-12 | Iowa | German, English | Luxemburger Gazette | 5 | 4939 | 0.82 (de 0.82 en 0.40) | 0.87 | 1.00 | 0.02 | 0.87 | good |  |
| 1915-10-08 | Iowa | German, English | Der Tägliche Demokrat | 1 | 3615 | 0.77 (de 0.77 en 0.36) | 0.81 | 0.96 | 0.05 | 0.78 | good |  |
| 1915-10-08 | Iowa | German, English | Der Tägliche Demokrat | 4 | 3646 | 0.82 (de 0.82 en 0.40) | 0.87 | 0.96 | 0.05 | 0.83 | good |  |
| 1902-02-07 | Iowa | Norwegian | Decorah-Posten | 1 | 4548 | 0.76 (nb 0.68 da 0.69 en 0.40) | 0.82 | 0.98 | 0.03 | 0.80 | good |  |
| 1902-02-07 | Iowa | Norwegian | Decorah-Posten | 5 | 6071 | 0.75 (nb 0.69 da 0.68 en 0.39) | 0.80 | 0.97 | 0.04 | 0.77 | good |  |
| 1890-02-08 | Ohio | Polish | Ameryka | 1 | 3399 | 0.87 (pl 0.86 en 0.20) | 0.90 | 0.99 | 0.02 | 0.89 | good |  |
| 1890-02-08 | Ohio | Polish | Ameryka | 3 | 2654 | 0.85 (pl 0.84 en 0.21) | 0.89 | 0.98 | 0.02 | 0.87 | good |  |
| 1920-01-10 | Michigan | Romanian, English | America | 1 | 3172 | 0.77 (ro 0.75 en 0.24) | 0.82 | 0.96 | 0.04 | 0.79 | good |  |
| 1920-01-10 | Michigan | Romanian, English | America | 4 | 3374 | 0.69 (ro 0.68 en 0.22) | 0.74 | 0.94 | 0.07 | 0.69 | fair |  |
| 1920-10-29 | Ohio | Slovak, English | Youngstownské Slovenské Noviny = Young | 1 | 2953 | 0.81 (sk 0.75 cs 0.59 en 0.20) | 0.89 | 0.96 | 0.04 | 0.85 | good |  |
| 1920-10-29 | Ohio | Slovak, English | Youngstownské Slovenské Noviny = Young | 6 | 1645 | 0.83 (sk 0.75 cs 0.60 en 0.17) | 0.91 | 0.98 | 0.06 | 0.89 | good |  |
| 1906-10-12 | Iowa | Swedish | Svenska Monitoren | 1 | 3156 | 0.85 (sv 0.84 en 0.40) | 0.90 | 0.99 | 0.01 | 0.89 | good |  |
| 1906-10-12 | Iowa | Swedish | Svenska Monitoren | 5 | 2287 | 0.80 (sv 0.79 en 0.41) | 0.85 | 0.97 | 0.03 | 0.83 | good |  |

Rel. = real-word share / CEILING of the best language. Rerun a page: `python3 scripts/markets/ocr_quality.py
ALTO.xml --lccn <lccn>`, or a whole issue: `python3 -I scripts/markets/ocr_quality.py --issue PARAMS.json WORKDIR`.

## Doubts

- The thresholds rest on 98 pages and 12 image checks, not on a labelled set; the fair band is the uncertain one.
- Proper names, abbreviations (`do` for ditto is too short to count, but `Macaulay` counts) and tables lower the
  share; a pure price table could land in fair with good OCR. Digit share is reported so such pages can be spotted.
- The relative share assumes the paper's language field is right; a German page scored as English alone falls to
  poor (Grand Island Anzeiger: 0.77 with German, 0.37 English-only).
- `no_ocr` also catches real picture pages (photo covers), which have no market report anyway.
