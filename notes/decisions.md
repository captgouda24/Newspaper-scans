# Project decisions

Settled choices, newest last. Each entry says what was decided and why.

## Period (2026-12-05)

- **Core period: 1870–1922.** Every region in the main analysis must have
  continuous coverage over these years.
- **Extension: 1850–1869, where a region has enough papers.** Coverage before
  1870 is thin and concentrated in a few states, so this is checked region by
  region rather than assumed.
- **Civil War South handled separately.** Many Southern papers stop or break
  in 1861–65, and prices there were in Confederate dollars.
- **Greenback years (1862–1878).** Northern prices were quoted in paper money
  below gold until resumption in January 1879. Same-day gaps between towns
  are usable as printed; comparisons across years convert with the gold
  premium.
- **Why stop at 1922:** Chronicling America coverage falls sharply after 1922.
- **Next step:** re-run the coverage study (scripts/02_fetch_coverage.py on)
  for 1850–1899, so the region choice (Wilmington or Richmond) is made on the
  full 1870–1922 window.

## Non-Claude models (2026-12-06)

- The first collaborator to use each OpenAI, Google or other non-Claude model runs the accuracy test in
  `COLLABORATE.md` ("If you are not Claude") and records it in `models_tested.md` on `queue-state`.
- **Follow-up owed:** once a model's test results are in and the owner has decided, update the public collaborator
  page (artifact WkBatB1c1x2dhuR6RpQ9yL, section "Which model to use, and OpenAI or Google models") to say which
  models are cleared and for what, and point non-Claude users to the test in `COLLABORATE.md`. Until then the page
  keeps its older "calibration test only" wording, at the owner's request.
