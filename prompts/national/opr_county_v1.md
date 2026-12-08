# Shard prompt: county road mileage tables, Office of Public Roads (v1)

Source: OPR Bulletin 41, *Mileage and cost of public roads in the United States in 1909* (1912), appendix tables
"Mileage of public roads, 1909", one per state (archive.org `mileagecostofpub41penn`). Also usable for Bulletin 32 (1904)
and USDA Bulletins 386/390 (1914), which have similar tables.
Pinned model: the model in work/map_shards.csv. Output: JSON per `prompts/national/opr_county_v1.schema.json`.

## Instructions
1. Read every page image listed by `run_shard.py prepare`. Pages without a county mileage table (text, recapitulation
   tables of expenditure, etc.) are recorded in `skipped_pages` with a one-line reason.
2. For each state county table, transcribe **every county row**. In Bulletin 41 (1909) the tables are titled
   "Mileage of public roads, 1909". In Bulletin 32 (1904) they are "Public-road mileage and expenditures in <State>
   in 1904". Take only the mileage columns there ("Total of all public roads", "Surfaced with gravel",
   "Surfaced with stone", ...) and ignore the tax and expenditure columns. Include "—Continued" pages. Fields:
   - `state`: the state heading printed above the table (e.g. "ALABAMA" -> "Alabama").
   - `county`: as printed (fix only obvious OCR-looking breaks; keep "De Kalb", "St. Clair").
   - `total_mi`: "Total mileage of all public roads".
   - `improved`: an object mapping each improved-road column header on that table (lowercased, e.g. "stone",
     "gravel", "sand-clay", "brick", "shell", "other") to the miles printed; omit columns printed as dots or blank.
   - `improved_total_mi`: the "Total" improved miles (null if dots/blank); `pct_improved`: the printed percentage (null if blank).
   - `page`: the printed page number.
3. Also transcribe the state **Total** row as `state_total` (same fields) when printed.
4. Numbers exactly as printed: "1,500" -> 1500, ".5" -> 0.5. Never compute a missing value. If a digit is unreadable,
   give your best reading and add the county to `uncertain` with a note.
5. Check: for each row, the improved columns should sum to `improved_total_mi` (within 1). List rows that do not in `uncertain`.
