# Blind hand-check: Qwen4-35B-A3B vs Opus 5.5 (2026-12-08)

40 row disagreements between Qwen4-35B-A3B and the Opus gold (both single shot, same crops), drawn by
`scripts/markets/local_llm/blind_check.py` (seed 5): 20 price disagreements, 10 rows only Opus recorded, 10 rows only
Qwen4 recorded. Each was shown with the two readings labelled A/B at random. A separate Claude agent judged them
against the zoom images without the key (items, key and verdicts are in
`data/markets/local_llm_eval/blind_check_qwen4/`).

| verdict (unblinded) | all 40 | price disagreements | row only in Opus | row only in Qwen4 |
|---|---|---|---|---|
| Opus right | 17 | 7 | 7 | 3 |
| Qwen4 right | 11 | 3 | 3 | 5 |
| same price, only written differently ("20 a 22" vs "20@22", "7 cents" vs "7") | 8 | 8 | – | – |
| unreadable or no image | 3 | 2 | – | 1 |
| both wrong | 1 | – | – | 1 |

- **Opus is a good but imperfect gold.** Where exactly one side was right, Opus was right 17 times and Qwen4 11
  (61% to 39%). So F1 against Opus understates every model somewhat, and a gap of a few points between two
  models is within the gold's own noise.
- **One in five "disagreements" was formatting only.** The scorer now normalises price ranges and units (`pnorm`:
  "a", "to", "-", "@"; "cents", "cts", a trailing "c", "$"). All scores in the report use it.
- **Qwen4's real errors** were faint digits and fractions (4 00 read for 5 00, 8¼ read as 8) and rows it skipped.
  It also recorded two rows from big-city reports as local (Cincinnati coffee, East Liberty sheep).
- **Judgement calls:** the judge counted a Wichita "Open/High/Low/Close" grain table and a store's "Retail Price
  Current" as not local. Counting them as local would flip 4 items: 2 to Opus, 2 to Qwen4.
