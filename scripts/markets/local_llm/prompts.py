"""Prompt variants for the transcription eval (prompt optimisation for open-weight models).

Tune on the DEV split only (data/markets/local_llm_eval/split.csv), score the chosen variant once on TEST, both
against the Opus gold run (score_transcribe.py --ref claude_cli_opus).

  v1  production reader rules + compact TSV spec (common.RULES), unchanged
  v2  v1 + a checklist aimed at the open-model failure modes seen in the first runs
  fs_<v>  variant <v> with two worked examples (images + Opus reading) as earlier turns (common.FEWSHOT)
  v3  v2 + "read first, then write": the model first copies every line of each report verbatim (in a block the
      parser ignores), then writes the TSV from that copy
"""
from common import RULES

CHECKLIST = """
CHECKLIST (common mistakes; follow strictly)
1. Transcribe EVERY price line of a local report, from the heading to the last line; do not stop early, do not
   summarise, do not skip a second column or a second market. Long lists (30-60 lines) are normal.
2. Copy figures exactly as printed, including odd ones ("0 00", "1 25@1 35", "12½"). NEVER correct, round or
   "fix" a price; if a digit is unclear write ? for that digit.
3. commodity_text is the commodity word(s) only ("Wheat", "Hides", "Butter"); qualities, numbers and kinds go in
   grade_text ("No. 2 red", "green", "1st quality"). For "do" / ditto lines repeat the commodity above.
4. per_text only if printed ("per bu", "per lb", "per doz", "per cwt", "per ton"); else leave it empty.
5. Store advertisements and big-city markets (Chicago, New York, St. Louis, Kansas City...) are not local.
6. Output only the P/R/row/N lines, one record per line, fields separated by a single TAB."""

READ_FIRST = """
METHOD: for each local report, first copy its printed lines verbatim between a line "BEGIN COPY" and a line
"END COPY" (these lines are ignored), then write its R line and price rows from that copy."""

OLD_Q = ("- Transcribe exactly what is printed; NEVER infer. An unclear character is ? in price_text (legible: false if the "
         "row is mostly unreadable). A wrong number is worse than a missing one.")
NEW_Q = ("- Transcribe exactly what is printed; never invent rows or prices. Write your best reading of EVERY digit: if a "
         "digit is faint, smudged or broken, put your reading of it in square brackets (\"4[0]\", \"1.[0]0\", \"12[½]\"). Use ? only "
         "for a digit you cannot read at all, and legible: false only if the row is mostly unreadable.")
assert OLD_Q in RULES, "production wording changed"
GUESS = RULES.replace(OLD_Q, NEW_Q)

VARIANTS = {"guess": GUESS, "v1": RULES, "v2": RULES + CHECKLIST, "v3": RULES + CHECKLIST + READ_FIRST}
