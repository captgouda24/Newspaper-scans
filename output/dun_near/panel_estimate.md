# All-firms panel, Kansas + Nebraska + Iowa, one edition a year (estimate, 2026-12-08)

Source: `output/dun_near/edition_costs.csv`. Page counts come from the LoC running heads. Editions the locator under-counted
(IA 1913 and 1915, KS 1911 and 1914) and the 1901 edition it missed were filled in from the neighbouring years.

- **Editions on LoC:** 48 years from 1864 to 1924. 1867, 1890–98 and 1920–22 are missing.
  - Kansas starts in 1865 and Nebraska in 1868.
  - 1890 is on the Internet Archive, which we already used. The other 1890s years may be on IA or HathiTrust.
- **Pages:** about 5,400 page sides (1,900 before 1900, 3,500 from 1900), on about 3,650 LoC images.
- **Firm lines:** roughly 2–2.5 million firm-years.
- **Reader cost** at the measured rates ($0.40 a page before 1900, $0.55 a side from 1900): **about $2,700**.
  - With the Opus fixes, re-reads and town checks: **about $3,000–3,500**.
  - Each extra 1890s year found elsewhere: about $45–50.
- **Time:**
  - One process cuts an image in about 2 minutes. The LoC limit of 150 image requests a minute is not the bottleneck.
  - One process reads a side in about 1.3 minutes.
  - With 6–8 volumes running at once, that is **about 1–2 days** of running time.
  - Then about a day for linking firms across years and for the hand checks.

## Correction and the national panel (added later the same day)

- **More years on LoC.** The LoC item list does have July 1890 and January 1920, 1921 and 1922. They were missed
  because the locator failed on them: the 1920–22 volumes come in several parts, some with merged titles. Only 1867 and
  1891–98 are truly missing from LoC.
  - That makes 52 years for KS/NE/IA, about 6,100 sides.
  - The reader cost becomes about $3,100 at list prices, or about $3.5–4k with the fixes.
- **Whole United States, one edition a year (LoC volumes only).**
  - About 41,000 single-page images before 1900 and about 40,000 two-page images from 1900, so about 120,000 sides.
  - About $60k at list prices.
  - That is about 50 million firm-year lines, as a rough guess.
- **What "cost" means.** The reader calls `claude -p` on the account the session is logged in to. The dollar figures
  are list-price equivalents from the logs, not a bill: on a subscription they use up that account's usage allowance.
