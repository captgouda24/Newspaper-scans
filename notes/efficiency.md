# Making the project cheaper and faster: options and measurements (2026-12-06)

A discussion memo. Nothing here changes the queue or the instructions; each change needs the owner's go-ahead.
Numbers marked **(est.)** are my estimates. Numbers without that mark come from files in the repo, which are linked.

## 1. The scale problem in one paragraph

Measured costs per subagent run are in `data/dun/model_test/usage_effort_tests.csv` (on branch `claude/dun`). These are total tokens reported by the Agent tool for the same 20-ad set:
Opus low 131k, Opus medium 184k, Opus high 232k, Opus max 334k, Sonnet 147k, Haiku 179k.
That works out to about 9k tokens per ad at medium and 17k at max.
A page carries about 12.5 ads ([ads_page test](../output/ads_page_test/summary.md)), and the inventory and sweep come on top, so **100–200k tokens per page** is the right order.

The open first wave is 2,944 tasks × 2 pages × ~150k, about **0.9 billion tokens (est.)**.
The core corpus is about 15 million pages, which comes to about **2 trillion tokens (est.)** at today's rate.
Even a 20-fold saving leaves the full corpus out of reach for volunteers.
So the plan has to combine three things: a sample chosen for the research questions, heavy use of free OCR and layout data, and a much leaner LLM step.

## 2. Where the tokens go on an `ads_page` page (est.)

| Component | Rough share | Why |
|---|---|---|
| Fixed overhead per subagent | 15–30k each | Claude Code system prompt, tool schemas, and the 20 KB `ads_page.md` (~5k tokens). The Dun runs show a high floor: Sonnet and Opus low both use ~80k on a Dun unit whatever the effort ([usage_heldout.csv on claude/dun](https://github.com/captgouda24/Newspaper-scans/blob/claude/dun/data/dun/model_test/usage_heldout.csv)). |
| Images | 30–80k on first read | One overview at 1600 px, 9–20 tiles at up to 2000 px (`MAX_PX` in `scripts/ads/fetch_page_tiles.py`), and some zooms. About 20 images at roughly 1.5–4k tokens each, depending on how the model downsamples. |
| Re-sent context | multiplies the above | Every tool call (each `Read`, each `Write` of an `aNNN.json`) re-sends the whole conversation. Cached tokens are cheaper, but they still count. One file per ad means 12–100+ write turns per page. |
| Output JSON | ~1.5k per ad | The pilot averaged 10 items per ad (5,008 items on 500 ads, [ads_pilot](../output/ads_pilot/summary.md)). Each item has 16 keys (~110 tokens), plus `full_text` and the header. That is about 19k output tokens per page, and the written files then sit in context. |
| Reasoning | the gap between effort levels | Going from low to max adds about 200k on 20 ads. |

The one figure I am least sure of is how many tokens a 2000 px tile costs this model, and whether it is downsampled before reading.
**Measurement (≈30k tokens):** spawn one subagent that opens exactly 5 tiles and replies "ok", and a second that opens none. The difference in reported tokens, divided by 5, is the cost of one tile.

## 3. Cheap wins inside the current design (no change to what is recorded)

1. **Run at Opus medium, not "highest effort".** COLLABORATE.md asks for the highest effort setting. On the 20-ad test, medium matched high and max in accuracy at 184k against 334k for max. That saves **about 45%** against max, and it is already measured.
   For Dun, Opus low scored 100% on a held-out page at ~80k, against 188k at max, a saving of **about 57%**.
   - Caveat: the ads test covers 20 ads. **Measurement:** two more 20-ad gold sets at medium and max (~1M tokens) would settle it.
   - This keeps the frontier-model rule. Only the effort setting changes.
2. **One output file per page, written in one call.** Write a JSONL with one ad per line instead of one file per ad. This cuts write turns from N ads to 1–3 per page.
   - **Est. saving:** 10–25% of a page's tokens, more on classified-heavy pages.
   - The validator would need a small change.
3. **Read several images per turn.** Open all of one column's tiles in a single turn with parallel `Read`s, instead of one tile per turn.
4. **A trimmed worker card.** Give workers a ~5 KB "worker card" with only the rules and schema, and keep the steps for the coordinator. A custom agent definition with only `Read`/`Write`/`Bash` (`.claude/agents/transcriber.md`) also trims the tool schemas.
   - **Est.:** 5–10k tokens saved per subagent spawn.
5. **Fewer, larger subagents.** Given the fixed floor, one subagent per page beats one per column, unless the page is so dense that context runs out.
   - **Measurement:** run the same page as 1 subagent and as 3, and compare reported tokens.
6. **Log tokens automatically.** No finished task has a usage reading yet. The one Dun note says "usage meter not visible".
   The coordinator does see each subagent's token total. `queue.py done` could take `--tokens` (the sum), so that every task measures its own cost at no extra spend.

Items 1–5 together plausibly cut the per-page cost by **2–3× (est.)** without changing what is recorded.

## 4. Slim what the image pass writes (the biggest lever that keeps every rule)

The owner's rule is that transcribers never infer, and that conversions are done later by script.
Yet the v2 schema asks the image-reading model to fill fields that are derived from the text:
- `price_cents`, `qty_for_price`, the normalized `unit`, `regular_price_cents` and `price_high_cents`;
- `product` (a generic name), `branded`, `ad_kind` and `has_prices`.

Most of the "OPEN" questions in [ads_pilot_interpretations.md](ads_pilot_interpretations.md) concern exactly these derived fields.

**Proposal: two passes.**
- **Pass 1, with images.** Record per ad: `bbox`, `columns`, `format`, `section_heading`, `full_text` (verbatim, line breaks kept), `legible`, `cut_off` and `notes`. Nothing else.
- **Pass 2, text only, no images.** Extract the advertiser, items, prices and rates from `full_text`. This can be done by script (prices like "3 for 25c" and "$1.19" parse with regexes), by a text-only Claude pass batched over hundreds of ads per session, or by both.
  - Pass 2 can be re-run whenever the schema changes, for example to settle the OPEN questions in v3, without re-reading a single image.

**Est. saving on pass 1:** output tokens per ad drop from ~1.5k to ~0.4–0.6k, and the reasoning about price rules disappears from the image pass. On a page that is perhaps **30–40% of the remaining tokens**.

A text-only pass 2 costs maybe 1–2k tokens per ad when batched, with no images. It is also the right place for the frontier model to apply the price rules carefully.

**Measurement:** take the 20 gold ads and run pass 1 lean, then pass 2 on the output. Compare field accuracy and total tokens with the existing medium run (~250k tokens).

## 5. Let existing OCR and layout decide where the model looks

**Free data available:**
- LoC ALTO OCR with word coordinates for every page.
- American Stories (AS) article boxes and text for all of CA. AS has no ad boxes in the release ([notes/american_stories.md](american_stories.md)).
- The AS layout model, which runs on CPU in 3.1 s per page ([ads_recall](../output/ads_recall/summary.md)).

**For ads.** The page sweep exists to catch what layout models miss: classifieds, legal notices and reading notices.
- Those categories are exactly the ones that are easy to find in text: "WANTED", "FOR SALE", "NOTICE", "adv.", "Sheriff's Sale", "Statement of the condition", and lines dense with `$`/`c` prices.
- Layout boxes (NN + AS, 87% of display ads) plus OCR keyword and price-density rules on the remaining text blocks could give a candidate map of the page. The model would then open only the tiles or zooms that hold candidates, and skip columns of plain news.

**Est.:**
- Ads and their candidates cover maybe 40–60% of a typical page's area (less on front and news pages). That saves **30–50% of image reads**.
- The risk is lower recall on reading notices. The current sweep found 19 of 100 records ([ads_page test](../output/ads_page_test/summary.md)).

**Measurement (CPU only, no LLM tokens):** on the 60 hand-labelled audit pages (`output/ads_recall/hand_boxes.csv`):
- compute the recall of "NN ∪ AS ∪ OCR-keyword blocks";
- compute the share of page area the model would then have to read.
A useful bar would be recall ≥ 95% while reading ≤ 60% of the area.

**Correcting OCR instead of reading pixels.** For a long legal notice, giving the model the ALTO text of its box plus one moderately sized crop, and asking it to correct the text, could save output effort. It would not save image tokens unless the crop is smaller. CA's OCR is weakest on exactly the figures that matter, so I'd treat this as a variant to test on legal notices and reading notices, not on price lists.

**Measurement:** 10 legal notices, OCR+crop vs crop only, compared on character error rate and tokens.

**For market reports the case is much stronger.**
- Reports are compact and announce themselves in text: MARKETS, wheat, corn, oats, hogs, butter and eggs, near a cluster of numbers.
- A text search over AS articles (or ALTO) can list, per issue, the page and box of each likely report. The worker then opens 1–3 zooms instead of the overview of every page plus tiles, as `market_tables` v1 now does.

**Est.:**
- Per issue today: 8–16 overviews plus tiles and zooms, about 60–120k tokens.
- Prelocated: about **15–30k tokens**, so **3–5× cheaper**.

**Measurement:**
- Stream one AS year (1910, ~7 GB, processed and discarded, keeping only candidate rows) and flag candidate reports.
- Hand-check 30 random issues for missed reports.
- This is CPU work plus about 30 overview checks.

## 6. Repeats across papers: transcribe once, link the rest

- **Wire market reports.** Chicago, New York and Baltimore grain, live stock and cotton quotes are printed in hundreds of papers on the same day. Transcribing the Chicago close in every paper is repeated work.
  - Proposal: transcribe each wire report in full from one or two reference papers per date. In the others, record its header, box and line count, marked `deferred` as v1 already allows for big securities tables, and fill it later only if needed.
  - Local reports, the unique content, are always transcribed in full.
  - This defers rather than drops. The duplicates also become a free accuracy check.
- **Syndicated ads and ready-print pages.** Patent-medicine, manufacturer and mail-order ads were 11% of the pilot's ads. Many weeklies ran "patent inside" pages printed by a syndicate, identical across papers in the same week.
  - Near-duplicate detection on AS or ALTO text, across papers on the same date, could flag these. Transcribe one copy, and link the others by a fingerprint plus their own box.
  - **Est.:** 10–25% of ads on 1900s weeklies.
  - **Measurement (CPU):** take one week of AS text and count pages and articles that are near-duplicates across titles.

## 7. Sampling: which issues the questions actually need

"Record everything, no filtering" can apply within each page that is read, while the set of pages is a designed sample. Each research use needs something different.

- **Trade costs from price gaps** need the same commodity on the same date in many towns.
  - What matters is the number of towns and the date alignment, not the frequency within a year.
  - Use synchronized dates: every paper's issue nearest a fixed calendar day, such as the 15th of each month (monthly) or of Jan/Apr/Jul/Oct (quarterly). Then pairs line up without interpolation.
  - The source is market reports, mostly the local ones. Retail ad prices are a weaker second source (mixed goods).
- **Public map of local price series** (corn, hogs, wheat): the same market reports, monthly per town. A monthly synchronized sample serves both uses.
- **Store catchments as cars and roads spread** need advertisers, their towns and addresses, and out-of-town advertisers. They do not need item prices.
  - Catchments change slowly, so one or two issues a year per paper is probably enough.
  - This might be done largely without an LLM: run town-name gazetteer matching on the OCR of ad regions, then use the model only to validate a sample.

**Rough sizes (est.).** 2.4M issues over 53 years at ~100 issues per title-year gives about 24k title-years.

| Design | Issues | Cost per unit (est.) | Total (est.) |
|---|---|---|---|
| Market reports, monthly synchronized, all papers | ~290k | 15–30k tokens, prelocated | 4–9B |
| Market reports, quarterly | ~96k | 15–30k | 1.5–3B |
| Market reports, monthly, ~10 regions of ~40 papers (~400 titles × 53 yrs × 12) | ~250k at most, fewer in practice because runs are short | same | |
| Ads, lean schema, 4 issues/yr, ad pages only, Wilmington wave | 5,888 pages | 40–70k per page | ~0.3B (vs ~0.9B today) |

Suggested order:
1. Market reports in the chosen regions, monthly and synchronized.
2. The ads wave with the lean pass 1.
3. A catchment pass done largely from OCR.
4. Widening the regions.

What collaborators can actually supply per week is the missing number. Section 3.6 gets it at no cost.

## 8. A cheaper first pass with escalation, within the frontier-only rule

- **Downgrading the model saves little and costs accuracy.** Measured: Sonnet 147k and Haiku 179k against Opus medium 184k on the same 20 ads, and both less accurate. The token floor is images and context, not the model.
- **Effort tiers within the frontier model are the useful version.**
  - Run Opus low or medium for pass 1, then flag ads with automatic checks:
    - fewer priced items than the price-like tokens in the ALTO text of the ad's box;
    - a price that does not appear in `full_text`;
    - a commodity price outside its range;
    - wire quotes that disagree across papers.
  - Re-read only the flagged ads at high effort.
  - Opus low dropped about 15% of items. The question is whether the OCR price-count check catches those drops.
  - **Measurement:** on the 20-ad set, check whether the OCR price-token count flags the ads where low dropped items. This needs no new LLM work, only ALTO for those ads.
  - If the flag catches ≥ 90% of drops while flagging ≤ 25% of ads, low plus escalation would beat medium.
- **Non-LLM tools for market tables.** Classical OCR (Tesseract, the CA OCR, EffOCR) is weak on small fractions and leaders, which are exactly what decide a price.
  - These tools are best used for finding reports, segmenting lines, and checking numbers, not as the transcription itself.
  - One possible exception: big securities tables in clean dailies, where a table OCR plus model spot-check might suffice. That is low priority for this project.

## 9. Validation cost

- **Calibration:** one gold set per person per type, about the cost of one task. Cheap.
- **Hidden duplicates:** the overhead equals the share of tasks duplicated. 3–5% is enough to estimate agreement rates.
- **Free checks, which should carry most of the load:**
  - cross-paper agreement on wire quotes;
  - commodity range checks;
  - comparison against OCR price counts;
  - prices that must appear in `full_text`.
- **Owner spot checks:** human time is the binding cost. A page with the records drawn as overlay boxes makes a check take minutes; `compare_hand.py` already has most of the logic.

## 10. Collaborators and coordination

Coordination costs few tokens: the git queue, and ~10k tokens per session to read COLLABORATE.md and the instructions. The main costs are the following.
- **Effort setting.** The "highest effort" instruction is the single largest avoidable cost (section 3.1).
- **No cost logging.** Without it, throughput can't be planned (section 3.6).
- **Session length.** The advice to start a fresh session after 3–4 tasks is right. A coordinator that never opens images can run longer.
- **loc.gov rate limit.** At 20 requests a minute, fetching is not the bottleneck for LLM work. It would be for CPU-only passes (OCR or layout on hundreds of thousands of pages). Those should use the bulk BagIt batches or the AS release rather than the loc.gov API.

## 11. Measurements in order of value per token

| # | Measurement | Cost | Settles |
|---|---|---|---|
| 1 | Add `--tokens` to `done` | none | real cost per task |
| 2 | Tokens per tile (5-image probe) | ~30k | the image share in section 2 |
| 3 | Prelocation recall for ads on the 60 audit pages | CPU only | section 5 |
| 4 | Market-report prelocation on one AS year, plus 30 issue checks | CPU + small | section 5 |
| 5 | Lean pass 1 + text pass 2 on the 20 gold ads | ~250k | section 4 |
| 6 | OCR price-count flag vs Opus-low drops | CPU only | section 8 |
| 7 | Medium vs max on two more gold sets | ~1M | section 3.1 |
| 8 | One week of near-duplicates across titles | CPU only | section 6 |

Items 1, 3, 4, 6 and 8 cost no Claude usage beyond writing the scripts. Items 2 and 5 cost about one task's worth together.

## 12. How much does one subscription supply? (very rough, added 2026-12-06)

Anthropic doesn't publish weekly token allowances for Pro or Max. Everything below is an **estimate** built from API list prices, and it can easily be off by 2–3×.

**What a page costs at API list prices.** Opus 5.5 lists at $4 per million input tokens, $20 per million output, and $0.20 per million cache reads; writing to the cache costs about 1.25× input.
- I read the Agent tool's per-run total (e.g. 184k for 20 ads) as roughly the final context size, not the sum over all turns. On that reading, each token is written to the cache once and then re-read on every later turn.
- For 20 ads at Opus medium:
  - cache writes: ~180k tokens, about $0.90;
  - output: ~20k tokens, about $0.40;
  - cache reads: ~40 turns × ~90k average context, about 3.6M tokens, about $0.70.
- That is about **$2 per 20 ads**, so **about $1–2 per page** in today's design.

**What a plan is worth per week (est.).** This assumes a heavy user gets a few times the plan's price back in API-equivalent usage.

| Plan | API-equivalent per week (est.) | Pages per week now (est.) | Pages per week, lean design 3–5× cheaper (est.) |
|---|---|---|---|
| Pro ($20/mo) | $10–30 | 5–20 | 20–100 |
| Max 5x ($100/mo) | $50–150 | 30–100 | 100–500 |
| Max 20x ($200/mo) | $200–600 | 100–400 | 400–2,000 |

In tokens, a Max 20x week is very roughly 5–15M fresh tokens, or 50–150M counting cache reads.

**What it implies.**
- The open Wilmington wave (5,888 pages) would take **15–60 Max-20x collaborator-weeks** at today's cost. With the lean design it would take 3–15.
- A quarterly market-report sample (~96k issues, at about $0.15–0.30 an issue once reports are prelocated) needs on the order of $15–30k of API-equivalent usage. That is 25–150 Max-20x weeks: large but possible with a group of collaborators.

**Measurement that replaces all of this.** Have one collaborator note the usage meter (%) before and after one `ads_page` task on a known plan. One reading turns this table into a measured pages-per-week figure.

## 13. Cropping (owner decision, 2026-12-06)

The owner asked for cropping to be used. The model will be sent only the regions that matter: no page margins, no blank gutters, and no news columns that the OCR and layout pre-screen rules out.

It will be built on this branch first and tested against the 8-page `ads_page` test, then adopted in a new version of the instructions. It will not be changed in the middle of the live wave, so that output in the wave stays comparable.

## 14. What a cheaper setting gets right and wrong (from the existing 20-ad model test)

**Source.** The data is in `data/dun/model_test/ads_effort_contested.json` on branch `claude/dun`. It lists every field where the 7 runs (Opus low, medium, high, xhigh and max, plus Sonnet and Haiku) disagreed on 20 ads from 1910. In the comparison below, the max run serves as the reference, because there is no hand gold for these 20 ads.

**Wrong prices are rare. Missing prices are the problem.** Each ad's set of price values was compared with the max run.

| Ad | Prices (max) | Opus low | Opus medium | Sonnet | Haiku |
|---|---|---|---|---|---|
| p413_005 (long price list) | 79 | 9 missing | 1 missing | 11 missing | 16 missing, 1 extra |
| p228_009 (long price list) | 43 | 1 missing | 0 | 0 | 1 missing |
| p671_003 | 3 | 1 missing | 0 | 1 missing | 1 missing |
| p502_001 | 4 | 0 | 0 | 2 missing | 2 missing |
| p460_005 | 7 | 2 extra | 2 extra | 2 extra | 0 |

- Across all runs there is almost no case of a price read as a different value. That would show up as one extra paired with one missing.
- The 2 "extra" prices on p460 are a classification question, not a misreading: the max run recorded those two values as rates rather than item prices.
- 13 of the 20 ads have no price disagreement at all in any run.

**Where errors concentrate:**
1. **Long price lists.** Omissions grow with the length of the ad: 9 of 79 dropped at Opus low, against 1 of 43 and 1 of 3. The pilot's 356-item full-page ad is the extreme case.
2. **Judgement fields.**
   - `ad_kind`, where runs split between classified and retail_store;
   - how much of the name to keep as the advertiser ("Wm. Hughes" vs "Wm. Hughes Big Whisky House");
   - what counts as an item in a classified florist ad (9 against 26 items);
   - whether a figure is a rate or an item price.
   These are rule questions. They move to the text-only second pass proposed in section 4.
3. **Small symbols and codes.** In Dun, Sonnet's errors are in the rating codes (216–230 correct of 232). Haiku's are in towns (194 of 232), a structural mistake. Opus low got everything right. (`scores_1905.json` on `claude/dun`.)

**Can the risky cases be told apart before reading, or right after?** Yes, for the main error, and without asking the model to judge itself.
- **Before reading:** route by ad size. The ad's area, or the number of price-like words in the OCR of its box, predicts the long-list risk. Short ads go to the cheap setting; long price lists go to a stronger setting or are split into chunks.
- **After reading:** omissions show up as a count mismatch. Compare the number of transcribed prices with the number of price-like words in the OCR of the box. Ads that fall short get escalated.
- A misread digit would not be caught by a count. In this sample such misreads barely occur, but that rests on n = 20, all from 1910.

**Market reports (no data yet; expectations).**
- Short local-market boxes, with about 10 lines of whole-cent prices, should be easy.
- Futures and city tables with fractions should be hard, and the risk there is misreading (1/4 against 1/2), not omission. Count checks won't catch it. Cross-paper agreement on wire quotes and a second OCR reader (section on PaddleOCR) would.

**Measurement.** Redo this table against hand gold, not the max run, on about 60 ads stratified by length (short, medium, long price lists) and year. This costs about 3 runs × 60 ads, roughly 1.5M tokens at low and medium, plus about an hour of owner checking.
The question it answers: at what ad length does the Opus-low omission rate pass, say, 2%? That threshold becomes the routing rule.

## 15. Test results: split transcription and mechanical fixes (2026-12-06)

**Setup.** Six pilot ads from 1900–1922, holding 151 items and 133 prices. They range from a 77-item Hecht's price list to a 5-item real-estate notice. The reference is the pilot's own records (Opus, run by a different session). It is not hand gold.

Every arm ran as one subagent at the default effort on the same crops. Usage was summed over every API call in each transcript (`scripts/efficiency/agent_usage.py`). All files are in `output/efficiency_test/`.

| Arm | What it does | API calls | Cache writes | Cache reads | Output | API-list-price equivalent |
|---|---|---|---|---|---|---|
| A | Current method: one crop per turn, one file per ad, full v2 schema | 24 | 135k | 2.37M | 16.8k | **$1.49** |
| A2 | A plus mechanical fixes: all crops opened in one turn, one output file | 7 | 128k | 0.55M | 29.2k | **$1.33** (−11%) |
| B | Lean image pass: full_text and flags only | 6 | 115k | 0.42M | 10.6k | **$0.87** (−42%) |
| C | Text-only pass on B's text (no images) | 7 | 36k | 0.51M | 11.9k | **$0.52** |
| B + C | Split transcription | | | | | **$1.39** (−7%) |

**What it shows:**
- **The subagent's reported "tokens" is its final context size, not its usage.** A reported 135k, but it read 2.4M cached tokens over 24 calls. Section 12's reading was right.
- **Most of the cost is content entering the context** (images and the instruction file, at cache-write rates), then output. Re-reading the cache is cheap per token.
  - So the mechanical fixes cut calls by 70% and cache reads by 77%, but saved only 11%. A2 also wrote nearly twice as much output: it laid its single file out over several lines, then rewrote it as one record per line.
  - Section 3's guess of 2–3× from mechanical fixes was **too optimistic**. Expect 10–20%.
- **The lean image pass is 42% cheaper than the full-schema pass.** The text pass adds a large fixed overhead: the subagent's context before any ad, plus the 10 KB instruction file. Its output is only about $0.24 for 6 ads.
  - Unbatched, the split saves only 7%.
  - Batched, with one text-pass session over ~100 ads, the overhead spreads out. The split would then cost roughly $1.10–1.15 per 6 ads, about **25% below today (est.)**.
  - Its main advantage stands either way: the rules can be re-run without the images.
- **Accuracy.**
  - On five of the six ads, every arm got every price the reference has.
  - On the 77-item ad:
    - A had 3 extra and 2 missing against the reference (reading differences);
    - A2 missed 3;
    - C missed 13.
  - All 13 of C's misses are a rule difference, not lost text. The lean pass's `full_text` holds every one of those lines. One shared price covers several named goods ("Cuff Buttons, Stick Pins, ... go at 19c"). The reference gave each product its own priced item; C recorded the price once. This is the OPEN rule in `ads_pilot_interpretations.md` (worker D against worker F).
  - So the lean pass loses no prices here, and the text pass follows whichever rule it is given. That rule must be settled in v3.
  - The reading differences on the long ad (A and A2 against the reference) were not checked against the image.
- **Caveats.** One run per arm. Differences under about 15% are within run-to-run noise, and 6 ads is a small sample.

**Done on this branch:**
- `queue.py done --tokens`;
- a draft "mechanics" section and a "very large ads" procedure in `work/types/ads_page.md` (not on main);
- the two scripts.

## 16. Very large ads

**The case.** The 356-item ad is M. Megary & Son Co., a full-page furniture ad in the *Evening Journal* (Wilmington), 20 Dec 1915. The pilot worker needed about 30 zooms in a single context to read it.

**Detecting them.** The truncated OCR hint in the params is useless here (correlation 0.22 with item count). Ad area works better (correlation 0.47).

| Ad area (share of page) | Ads | Mean priced items | Ads with 40+ priced items |
|---|---|---|---|
| under 0.10 | 341 | 3.7 | 1 |
| 0.10–0.25 | 117 | 8.4 | 3 |
| 0.25 or more | 42 | 33.4 | 9 |

Taking ads of a quarter of the page or more catches 9 of the 13 big ads while flagging 8% of all ads.
- The model can also flag them in the inventory, because size is obvious on the overview. Spotting them isn't the hard part.
- The real risk is that one context reading 300 lines starts dropping items, which is the omission pattern in section 14.
- A count of prices in the full ALTO OCR of the box would probably detect them better. Not yet measured.

**Proposed handling** (draft in `ads_page.md`):
1. Split the ad into horizontal bands of about 20–40 price lines, one zoom each.
2. Give each band to its own fresh worker. A line belongs to the band that contains its centre.
3. Join the bands into one record.
4. Re-read any band where the count of prices in the text and in the image differ.

Banding doesn't need more usage per item. Each worker's context stays small, which also cuts cache reads. It does need the coordinator to plan for it, which the "big" flag in the inventory provides.

## 17. What was adopted (2026-12-06, merged to main)

The owner's rule was to adopt changes only where we are confident they save usage without adding errors.

**Adopted** in `ads_page` v2.1, with the output schema unchanged (`ads_page/v2`):
- **Batched tool calls.** Open several tiles per turn, and write a page's records with one script call.
  - In the test this cut calls by 70% and cost by about 11% (section 15).
  - The output format is unchanged.
- **Opus at medium effort, not "highest".**
  - On 20 ads, medium was as accurate as high and max at about 45% fewer tokens than max (section 3).
  - It is still the frontier model; only the effort setting changes.
  - Applies to the main session and to workers.
- **`queue.py done --tokens`**, so each task records its cost.

**Tested and dropped: margin cropping.**
- On the 60 audit pages, CA images are already trimmed close to the page. The crop kept 97.5% of the area and saved 2.6% of tiles (649 to 632).
- It cut off 6 of the 563 hand-labelled ads, because the automatic border detection sometimes takes a column for the margin. Results: `output/efficiency_test/crop_test.csv`.
- The code stays in `fetch_page_tiles.py` behind `--crop`, off by default.
- The cropping that does save usage is reading only the regions the OCR and layout pre-screen picks out (section 5). That needs the prelocation recall test first.

**Not adopted yet** (the evidence doesn't meet the bar):
- **Split transcription.** The image pass alone was 42% cheaper and lost no prices on 6 ads. But the total saving depends on batching the text pass (untested). It needs the one-price-many-goods rule settled, and it changes the schema. Proposed for v3.
- **Banding very large ads.** Untested. The next test is the 356-item Megary ad, done in bands and compared with the pilot record.
- **OCR prelocation, sampling design, cross-paper deduplication.** Untested; see sections 5–7 and 11.

## 18. Embedding tests (2026-12-06; free local models on CPU, no LLM except for labelling)

Scripts are in `scripts/embeddings/`; outputs in `output/embeddings/`. The model is sentence-transformers `all-MiniLM-L6-v2` on CPU. Ad text is the Newspaper Navigator OCR; page text is LoC ALTO from `tile.loc.gov`.

### Test 1: repeated ads

**Sample.** Three Wilmington-area papers, 12 weekly issues each (Mar–May 1910; the issue nearest each Wednesday), 1,874 NN ad boxes:
- the Evening Journal (Wilmington, daily);
- the Cecil Whig (Elkton, weekly);
- the Democratic Advocate (Westminster, weekly).

**Rerun rule.** A rerun is the best match in the same paper with cosine ≥ 0.9, or ≥ 0.7 with the same box size (within 5%).
- On a 32-pair hand check of the rule's matches (checked from the images, `rerun/hand_check_judgments.csv`), 31 were the same ad.
- In the bands below 0.9, 15 of 16 were the same ad. The one miss was a Scott's Emulsion ad with the same footer but different copy.
- Recall (reruns the rule misses) was not measured, so these shares are lower bounds.
- Blank-OCR ads (36 of 1,874) don't change the numbers.

| Window | Ads that rerun one from the window | Ad area | Daily (Evening Journal) | Weeklies |
|---|---|---|---|---|
| previous 1 week | 38% | 34% | 27% | 44% |
| previous 4 weeks | 49% | 45% | 36% | 53–58% |
| previous 8 weeks | 50% | 43% | 41% | 48–59% |
| **13 weeks earlier (quarterly sample)** | **14%** | **10%** | 4–9% | 9–26% |

- **Across papers in the same week**, only 2% of ads matched, mostly one syndicated poultry-remedy ad, and with only 3 papers.
- **What reruns are.** Of 31 hand-checked reruns, 19 print no price (cards, services, banks, notices) and 25 are identical. Three changed figures: two theatre programmes (dates and plays) and a bank statement. Three changed wording only.
- **OCR can't tell "identical" from "price changed".** Most pairs whose OCR numbers differ are OCR noise.
- **An image check** (align the two scans, look for clusters of changed pixels) is not reliable yet: 6 of 25 identical pairs come out clean, and the changed ones don't stand out. See `rerun/image_diff.csv`.
- **Saving.** With dense sampling (weekly), linking reruns could skip roughly 35–45% of ad area. A light check would still cover reruns with prices: show the earlier transcription beside the new crop and ask only "any figure changed?".
  - Under the current design of 4 issues a year, reruns are only 10–14%. With the check, the saving is about **5–10% (est.)**.
  - So rerun linking matters only if we move to denser sampling. For trade costs, same-date sampling across towns matters more than density.

### Test 2: finding market reports in OCR

**Sample.** 295 pages (the same 36 issues), 4,438 ALTO text blocks.
- A loose screen (≥ 2 commodity words, or embedding similarity ≥ 0.45 to six market-report prototypes) picked 580 blocks.
- These, plus 150 random others, were labelled from their text by a subagent using the `market_tables` definition.
- **23 market blocks were found, on 21 pages (7% of pages). None of the 150 random others was a market block** (95% upper bound about 2%).
- A check for one-line blocks with a commodity word and a figure found none, so no table hid in tiny blocks.

**What the papers print:**
- The two **weeklies print no current local market report** in these 24 issues.
- The Cecil Whig's only "markets" are its weekly **"Fifty Years Ago" column, reprinting the Elkton market of 1860**. That is an unexpected source for the extension period.
- The Evening Journal prints New York stock-market letters, a broker's quotation table (F. D. Lackey & Co., with wheat and corn futures), and prose reports on the Wilmington produce market ("Prime ribs of beef went from 16 to 18 cents").

**Screens:**

| Screen | Pages flagged | Pages with a report caught |
|---|---|---|
| Headings ("THE MARKETS", "Stock Markets", "Financial and Commercial", "quotations from", "Stock Exchange", ...) | 18 of 295 (6%) | 17 of 21 |
| ≥ 3 commodity words | 64% | 18 of 21 |
| Zero-shot embedding, any threshold | 5–14% | 3–5 of 21 |

- The heading rule missed 4 Evening Journal pages, all prose produce reports or market commentary inside news columns.
- Embeddings did badly. Market-report vocabulary also fills farm sales, seed ads and grocery ads.
- **Saving.** A market_tables worker could open the 6% of pages the heading rule flags plus the city daily's news pages, instead of an overview of every page. For weeklies that cuts page viewing by roughly 90%.
- The unknown: prose market reports with no heading. A small trained classifier, on a few hundred labelled blocks across years and papers, is the next step.

### Test 3: can OCR flag reading notices, so workers skip the full-page sweep?

On the 60 audit pages (69 hand-labelled reading notices), a keyword rule (ad words, prices, patent-medicine words) plus embeddings:
- flagged 59% of all non-ad text;
- caught only 56 of 69 reading notices (81%).

The misses are mostly patent-medicine testimonials written as news (Hood's, Electric Bitters, Kodol, Hall's Catarrh), plus three short "adv." locals. The embedding added nothing over the keywords. **Verdict: no.** The OCR screen saves little reading and loses about one reading notice in five, so the full tile sweep stays.

### Other places embeddings could help (not tested)
- **Product to commodity.** After transcription, map `product` strings to a fixed commodity list by nearest neighbour, with a person or the model checking only low-similarity cases. This removes the generic-product field from the image pass.
- **`ad_kind` after transcription.** Classify from `full_text` with a small classifier trained on the pilot's labelled ads. This removes another judgement field from the image pass.
- **Page priority.** Rank pages by ad density (NN or AS boxes) and market headings, so workers read the most productive pages first. This orders the work and never discards anything.
- **Wire-report deduplication across papers** (section 6). Embeddings plus number checks would link the same Chicago or New York quotation printed in many papers on the same day.

## 19. Reruns: copy the unchanged copy, transcribe only the price block? (2026-12-06; no new downloads)

The question was whether there is a saving beyond linking reruns. For a rerun, the worker would copy the earlier transcription of the unchanged copy, verify it against the image, and transcribe only the price lines afresh. Records would still keep their full text and all items.

Script: `scripts/embeddings/rerun_parts.py`; output: `output/embeddings/rerun/parts_summary.txt`. The data is the same 36 issues and 1,874 NN ad boxes. ALTO lines are assigned to an ad when their centre falls in its box.

**1. How much of an ad is copy rather than prices.**
- A price line is one with a $ or cents figure, a number with a unit, a % or a number range.
- 46% of ads have at least one price line.
- Copy (non-price lines) is **91% of characters and 92% of line area over all ads, and 85% of characters (87% of area) in ads that print prices.**
- NN boxes are mostly display ads, so "all ads" here means mostly display ads.
- The price block is small: about 15% of a priced ad's text.

**2. Which part changes in a rerun.**
- Line-by-line OCR comparison can't measure this. On the 25 hand-checked pairs judged identical from the images, 42% of copy lines and 45% of price lines come out "changed" at a difflib ratio of 0.7 (34–58% at 0.6–0.8). Only 5 of 25 identical pairs come out identical.
- The cause is OCR reading the same plate differently, plus detector boxes that clip edge lines differently. The automatic counts (e.g. "69% copy changed") therefore measure OCR noise and are not reported as results.
- **The hand check is the evidence.** Of 31 reruns:
  - 25 are identical;
  - 3 changed wording only (one added full stop, one new address line, one rearranged layout);
  - 3 changed figures. Two are theatre programmes where dates and play titles changed too, so copy and figures together. The third is a bank statement, the one case where only the figures changed.
- So **"only the price block changed" is rare (about 1 in 31)**. Identical is the common case (about 80%); copy changes are about 16%.

**3. Cost.** Today's cost splits roughly as follows:
- **input** (images entering the conversation, re-reading the conversation, instructions) about 65–75%. In test arm A: cache writes $0.68 plus cache reads $0.47 of $1.49;
- **output** (full_text, items, and the model's reasoning) about 25–35% ($0.34 of $1.49).

For a rerun handled by verify-and-copy:

| Side | Saving | Why |
|---|---|---|
| Input | about 0–10% | The worker must still look at the whole ad at reading resolution to verify the copied text. The image cost stays, apart from perhaps a few zooms on copy that matched. |
| Output | about 50–80% of that ad's output | Copy is 85–91% of the text and is written as a reference ("lines 1–N as in record X, verified") that a script expands. Items for unchanged price lines are copied too. The reasoning needed to verify remains. |
| Per rerun ad | **about 12–28%** | 25–35% output share × 50–80% |
| Per page, quarterly sample (reruns about 10% of ad area) | **about 1–3%** | |
| Per page, weekly sample (reruns 35–45% of ad area) | **about 4–12%** | |

- **Most of the saving is on output.** Input barely moves, because the worker still has to look at every pixel of the ad to verify it.
- **Splitting copy from the price block adds little.** The price block is small, and when something changes it is usually the copy or the whole ad, not just the prices. "Link the rerun, verify everything, rewrite only what changed" gives nearly the same saving.
- **The bigger lever is avoiding the look.** Skipping the visual check for reruns judged identical would need a reliable automatic identity test. OCR and the pixel diff both failed (section 18).

**4. Practical catches:**
- **Finding the earlier transcription.**
  - A rerun index (NN/AS boxes plus embedding matches) must be built before tasks are handed out.
  - Each task must carry the matched earlier record. That means a paper's issues have to be done in date order, which conflicts with many collaborators working in parallel: the earlier issue may not be done yet.
  - Fallback: transcribe in full whenever the earlier record doesn't exist.
- **Coverage.** NN finds 45% of ads and NN plus AS 66%. Classifieds, legal notices and reading notices have no boxes, so no rerun link. The worker's own inventory would have to be matched to the boxes.
- **Moved or resized reruns.** The embedding match doesn't depend on page or position, so moved ads still match. Resized ads fail the size test unless their cosine is ≥ 0.9; then they are treated as new, which is safe.
- **Rubber-stamping.** A worker may approve copied text without reading it. Hidden duplicates on rerun ads, transcribed fresh by another worker, would measure this.
- **Verdict.** Worth doing only alongside denser sampling. Under the current 4-issues-a-year design it saves about 1–3% of a page and adds a dependency to the queue.

## 20. Cutting page images by layout, in code (2026-12-06)

**Data.** The 47 finished `ads_page` tasks on `queue-state` (100 pages, all Wilmington *Evening Journal*, 1900–1922, 1,316 records). Their ALTO OCR was fetched from `tile.loc.gov` for 88–90 pages.

Scripts: `scripts/efficiency/gutter_tiles.py`. Outputs: `output/efficiency_test/gutter_tiles.csv`, `template_and_readers.txt`.

**What tasks cost now.**
- Workers open 10.3 tiles and 3.1 zooms per page on average. The grid has 11.3 tiles, so nearly all are opened.
- The tokens reported per two-page task are 160k–330k.
- One collaborator logged a task as about 2% of their weekly usage ("usage 24%->26%").
- 95% of records were found on the overview; the tile sweep added 5% (65 of 1,316).

**1. Gutter-aligned tiles (no model).**
- Method:
  - column gutters are taken from ALTO block coordinates;
  - columns are grouped into strips no wider than the current tile limit;
  - each strip is cut at horizontal whitespace;
  - there is no overlap.
- On 90 pages:

  | | Current grid | Gutter tiles |
  |---|---|---|
  | Tiles per page | 11.3 | 6.2 |
  | Total pixels | 100% | 89% |
  | Agent-found ads wholly inside one tile | 73% (977 of 1,330) | 82% (1,092 of 1,330) |

- Expected saving (estimate):
  - about 11% fewer image tokens;
  - about 45% fewer image turns, so less re-sent context;
  - fewer zooms for split ads.
- That is perhaps **10–20% per page** in total.
- Not yet tested in a real task. It needs `fetch_page_tiles.py` to cut along gutters and a check that the model reads the tiles as well as before.

**2. Per-paper zone templates.**
- Zones were taken from ads on the same page number in earlier finished issues of the same paper.
- They cover 70% of the page but hold only **84% of ads** (979 of 1,170). By format:
  - display 83%;
  - classified 90%;
  - legal 78%;
  - reading notices 81%;
  - cards 74%.
- Layouts change a lot. Page counts vary from 2 to 16 between issues, and the finished issues are three months apart.
- **Verdict: no.** A template can't decide what to skip, because recall must be complete. With a fallback to the full sweep it saves nothing. A template built from consecutive issues might do better, but it would still have to fall back to the full sweep, so it gains nothing for skipping. It is useful only for ordering work.

**3. OCR check of news zones for reading notices.**
- On these pages, the keyword rule flags only **67% of the reading notices the agents found** (80 of 119) while flagging 53% of the text.
- It missed patent-medicine readers, excursion notices, a store "reader" and the paper's own circulation notice.
- On the audit pages it was 81% (section 18).
- **Verdict: no.** Recall is far from 100%, so the image sweep stays.

**4. Image comparison of standing ads.**
- Tested in section 18 (`output/embeddings/rerun/image_diff.csv`). After alignment, only 6 of 25 hand-checked identical pairs come out clean, and the changed pairs don't stand out.
- Not reliable yet. The cheap visual check by the model works instead (section 21).

**Recommended pipeline (from this test):**
1. Keep the overview and the full sweep.
2. Switch tiles to gutter-aligned cuts with no overlap. That gives fewer, cleaner images and fewer split ads. Next step: one live task with the new tiles, comparing tokens and records.
3. Use templates and OCR only to order and prioritise the work, never to skip.

## 21. A cheap first pass with routing by size? (2026-12-06)

Script: `scripts/efficiency/route_by_ocr.py`; results: `output/efficiency_test/routing_rules.txt`.

**Data.**
- The 17 effort-test ads with any disagreement between runs. The other 3 of the 20 agreed in every run, so they had no omissions.
- The 6 pilot ads of section 15.
- For each ad, the price-like words in the LoC ALTO OCR of its box.
- Reference: the majority across the 7 runs, or the max-effort run on ties.

**Where Opus low dropped items:**

| Ad | Items dropped (of reference) | Price words in OCR | Share of page |
|---|---|---|---|
| p413 (long price list) | 23 of 93 | 43 | 0.35 |
| p228 | 3 of 45 | 55 | 0.36 |
| p790 (classified florist) | 17 of 26 | 2 | 0.07 |
| p75 | 1 of 7 | — | — |
| p502 | 1 of 5 | — | — |
| p671 | 1 of 3 | — | — |

- The p790 drops are partly a dispute over what counts as an item.
- Opus medium got all four small or classified ads right.

**Rules:**
- **Before reading** (route by OCR price count ≥ 10, 20 or 30, or by box area ≥ 0.25 of the page):
  - flags 14–27% of ads;
  - catches the 2 large price-list omissions;
  - catches none of the 4 small or classified ones.
- **After reading** (flag when the transcribed price count is below the OCR count): fails. OCR undercounts prices on big ads (43 OCR prices on an ad that prints about 79), so low effort's 70 looked complete. It flagged 1 ad of 16.

**Size distribution in the 47 finished `ads_page` tasks (1,316 ads).**
- Writing work is approximated as characters written plus 60 per item.

| Priced items | Share of ads | Share of writing work |
|---|---|---|
| none | 70% | 51% |
| 1–4 | 24% | 24% |
| 5–19 | 5% | 12% |
| 20 or more | 1% | 14% |

- The "small and simple" bucket (fewer than 20 priced items and under a quarter of the page) is **98% of ads and 84% of the writing work.**

**Verdict.**
- Routing by size would send 98% of ads to the cheap setting.
- In this sample the cheap setting (Opus low) dropped an item in about 4 of 15 small ads. The 95% interval is roughly 8–55%, so the sample is small.
- So a cheap first pass is **not safe on present evidence**.
- The only clear win is the reverse: always give big price lists (≥ 20 OCR prices, or a quarter of the page) to medium or higher, split into bands (section 16).

**Usage-meter cost per token by model on Claude plans.** What Anthropic publishes:
- Usage depends on the model and the effort level chosen.
- Max gives 5× Pro's usage per five-hour window and per week.
- There is a weekly limit across all models, plus a separate weekly limit for the top model (Fable).
- Support pages recommend Sonnet or Haiku as "lower token costs than Opus" ([usage limits](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work), [best practices](https://support.claude.com/en/articles/9797557-usage-limit-best-practices), [Max plan](https://support.claude.com/en/articles/11049741-what-is-the-max-plan)).
- The Opus 4.5 announcement removed Opus-specific caps and said Max users would get about as many Opus tokens as they used to get Sonnet tokens ([announcement](https://www.anthropic.com/news/claude-opus-4-5)).

What is not published:
- the exact weight of an Opus token against a Sonnet token on the meter;
- whether cached tokens count at a discount on plans.

The ratio of API prices (Opus 5.5 at $4/$20 per million tokens in/out, Sonnet 5.5 at $2/$10) suggests about 2×, but that is an inference, not a published plan rule. One reading per model of the usage meter on the same task would settle it.

**Plan for the stratified test (about 60 ads against hand gold):**
- **Sample: 60 ads from finished `ads_page` records**, 20 in each stratum, spread over 1900–1922 and including classifieds and legal notices:
  - small: 0–4 priced items;
  - medium: 5–19;
  - large: 20 or more, or a quarter of the page or more.
- **Arms:**
  - Opus low;
  - Opus medium (current);
  - Opus max as a gold candidate.
- **Gold:**
  - the max run, plus every field where any arm disagrees, adjudicated by the owner from the image;
  - estimated 1–2 hours of owner time, mostly on the large stratum.
- **Cost (est.):**
  - about 60 × (6.5k + 9k + 17k) ≈ 2M reported tokens;
  - about $45–90 at API list prices;
  - very roughly 10–25% of one Max-20x week.
- **Output:** omission and error rates per stratum and arm, and the size threshold below which low is within 2% of medium. If no such threshold exists, routing is dropped.

## 22. Anchors and bisection when every issue is read (2026-12-06)

**Scope.** Every page of every issue, 1850–1922. The anchor levels only set the order of work. The saving comes from marking carried-forward ads so they are checked, not re-transcribed.

Data: Newspaper Navigator ad boxes and OCR, 1910, already downloaded; LoC ALTO for line structure. Scripts: `scripts/embeddings/ad_runs.py`, `ad_runs_issues.py`, `anchor_cost.py`. Outputs: `output/embeddings/anchor/`.

**How much repeats, issue to issue.**
- Every consecutive issue of 12 Wilmington-area papers for all of 1910: 1,589 issues and 70,631 NN ad printings (`every_issue_reruns.txt`).
- A printing counts as a rerun if it matches an ad in one of the previous 3 issues of the same paper (rule of section 18, one-to-one).
- Overall: **44% of printings and 30% of ad area are reruns**:
  - weeklies and semiweeklies: 58% (29–67% by paper);
  - dailies: 36% (29–44%; the Evening Journal 34%).
- Dailies' big department-store ads change almost daily, which is why the dailies' share of ad *area* rerun is lower (14–29%).
- NN boxes cover display ads; classifieds, legal notices and reading notices are not in these counts.

**Runs (weekly issue of 3 papers, full year 1910; `runs_summary.txt`):**
- 40% of printings (48% of area) are ads seen in one week only.
- 15% of printings are in runs of 8–15 weeks; 16% in runs of 16 weeks or more.
- The one-week ads are real, not linking failures. Only 3% of them have a near-identical neighbour (cosine ≥ 0.9) within 4 weeks. Another 33% are similar but not the same: mostly the same advertiser with new copy or prices, which must be transcribed anyway.

**b) Reversions.**
- 20 runs of priced ads with 6 or more printings were read printing by printing from the images (`run_versions.csv`). 17 had enough legible images to judge (176 images, 27 too blurred to read).
- Reversions (A→B→A): **0** (95% upper bound about 15% of runs).
- But **22% of consecutive printings within these "same ad" runs changed something**:
  - excursion dates and fares (rail ads change every week);
  - new weekly price lists from the same store;
  - one mid-run price change on rubber boots, $3.75 → $3.25, confirmed at zoom.
- So "matched as the same ad" does **not** mean unchanged, and every carried-forward printing of a priced ad needs a check.

**c) Ads appearing only between anchors** (weekly issues, averaged over offsets). Runs with no printing in an anchor week:

| Spacing | Runs | Printings | Ad area |
|---|---|---|---|
| 4 | 64% | 38% | 45% |
| 8 | 79% | 53% | 60% |
| 16 | 89% | 68% | 73% |

Under full reading these are all read anyway. They show that anchors alone would miss most ads.

**d) The cheap "same or different?" check.**
- 32 hand-checked pairs at low resolution, no zoom. It caught all 3 figure changes and 2 of 3 wording changes; the miss was an added full stop. It also flagged one difference the careful check had missed.
- Cost: $0.64 at API rates for 32 pairs, about **$0.02 a pair, against about $0.25 to transcribe an ad**, so roughly 0.08 of a transcription.
- Untested: a single changed digit in small type, at low resolution. That is the dangerous case; the check needs a test set with planted single-digit changes.

**e) Cost against full reading (all issues).** Per page, cost splits roughly into viewing (overview, tiles, sweep; about 60–70%) and transcription (writing full_text and items, plus the reasoning; about 30–40%).
- Carrying forward skips transcription for reruns, but the worker still views the page, and each carried ad needs a check:
  - carried share by area is 30% (44% by count);
  - about 22% of carried priced ads turn out changed and are transcribed after all;
  - the check costs about 10–20% of a transcription.
- Estimated saving: **about 6–11% per page** (0.30 × 0.30–0.40 × 0.8–0.9, minus the changed ones). Up to about 15% on weeklies.
- For contrast, in the earlier "sample" framing:
  - weekly series via anchors cost 53–63% of reading every issue, about 7× today's 4 issues a year;
  - the floor (each distinct ad transcribed once) is 52%;
  - the spacing barely matters.
- Under full reading the anchor order adds nothing to the saving. It only decides which issues are read first. Bisection is useful for ordering the checks: the issues between two identical anchors can be checked quickly, in one batch.

**f) Seasonality.**
- New runs are a steady 50% of each week's printings all year (January is inflated only because the data starts there).
- With 3 papers and one year, fixed and staggered starts catch the same share of short runs (13–17% by anchors alone).
- Too little data to say more. Settling it would need about 20 papers over 2–3 years of NN boxes: CPU only, about 400 MB of NN candidate files per year from Hugging Face.

**Recommendation:**
- Carrying forward is worth doing for weeklies (about 10–15% per page) and less for dailies (about 5–8%).
- Prerequisites:
  - a rerun index built from NN or AS boxes before tasks are handed out;
  - tasks for a paper done in date order, or a fallback to full transcription when the earlier record is missing;
  - the cheap check on every carried printing;
  - "carried forward, checked, not re-transcribed" stored on the record.
- Bigger levers, in order:
  1. medium effort (already adopted);
  2. gutter-aligned tiles (section 20, 10–20%);
  3. carrying forward (6–11%);
  4. split transcription with a batched text pass (section 15, about 25% est.).
- Together, roughly 35–45% below today's per-page cost (est.). Not tested in combination.

## 23. Correction: gutter-aligned tiles do not pay (2026-12-06)

**The section 20 numbers were wrong.**
- The analysis script let a strip of grouped columns grow wider than the tile size limit.
- So "6.2 tiles per page at 89% of the pixels" counted fewer but oversized tiles. Those would have been downscaled, losing resolution.

**What changed.** Gutter tiling was built into `fetch_page_tiles.py` (`gutter_layout`) with the limit enforced. It uses ALTO text lines rather than blocks, because some ALTO files lump a whole page into a few blocks.

**Corrected results:**

| | Fixed grid | Gutter tiles |
|---|---|---|
| 90 Evening Journal pages (`output/efficiency_test/gutter_tiles_recheck.txt`) | | |
| – pages where columns were found | — | 56% (the rest fall back to the grid) |
| – tiles per page | 11.3 | 10.8 |
| – pixels | 100% | 96% |
| – agent-found ads wholly in one tile | 977 of 1,330 | 947 of 1,330 |
| 8 test pages | | |
| – pages where columns were found | — | 3 of 8 |
| – pixels on those pages | 100% | 89–92% |
| – ads wholly in one tile | about the same | about the same |

**Why it fails.**
- LoC's OCR often runs lines across tight gutters, so the gutters don't show in the coordinates.
- Even perfect gutter cuts can only remove the grid's 8% overlap. They also split multi-column ads that the overlap used to catch whole.
- Detecting column rules in the image might find more gutters. It still couldn't save more than about 10% of pixels.

**Decision.**
- The fixed grid stays the default.
- Gutter tiling stays in the code behind `--gutter-tiles` (experimental, off).
- The combined estimate in section 22 falls by the 10–20% credited to gutter tiles. It becomes roughly 30–40% below today, untested in combination.

## 24. Live test of the cheaper ads_page method (2026-12-06)

**Setup.**
- 12 pages that collaborators had already finished with the current method (`queue-state` results/ads_page), from David Gringras's and Nathan Nguyen's tasks:
  - four consecutive issues of one 1872 paper (sn84020594, page 3);
  - one 1870 page and one 1872 page from two other papers;
  - six Evening Journal pages from 1900–1915, including the replicate pair AP_sn85042354_19100701e1_p15 / _p15_R.
- **Arm A** is the collaborators' output. The current method was also re-run here on 4 of the pages (Opus medium, one worker per page, `ads_page.md`), so its usage is measured the same way as arm B's.
- **Arm B** has three parts:
  1. a lean image pass, one worker per page, current tiles: inventory, boxes and full verbatim text only; all images opened in one turn; one output file (`lean_page_card.md`);
  2. a text-only pass, no images, batched about 155 ads per worker, that fills every v2 field from full_text (`text_pass_card.md`);
  3. on the three later 1872 issues, repeated ads matched to the previous issue by text and checked by image (same/different). Ads judged SAME carry their structured fields forward, flagged in notes.
- The parts were merged to `ads_page/v2`. **Validator: 0 errors.**
- Usage is summed over every API call in each worker's full transcript (`scripts/efficiency/agent_usage.py`), and shown as API-list-price dollars.
- All files are in `output/efficiency_live_test/`; every disagreement is in `disagreements.tsv` for the owner to adjudicate.

**Results:**

| | Ads matched to the collaborators' records | Missing / extra | Price values matched / mismatched | Price disagreement |
|---|---|---|---|---|
| Noise floor: two collaborators on the same 2 pages (A vs A_R) | 70 of 70 | 0 / 1 | 89 / 4 | about 4% |
| Current method re-run here, 4 pages | 148 of 151 | 3 / 1 | 172 / 13 | about 7% |
| **New method B, 12 pages** | 633 of 654 | 21 / 8 | 484 / 78 | **about 14%** |

- **Ads:** 16 of the 21 ads B missed are on one 1872 page. There the B worker left out a securities price list, a market table, and Married/Died notices that the collaborator had recorded. That is a rule question, but it is a real difference.
- **Prices:** about 14% of B's price values disagree, against 4–7% between careful runs of the current method.
  - Some disagreements are B recording more: for example, 15 farm prices in an 1870 ad that the collaborator didn't record as priced, and bank-statement totals.
  - Others are real differences ($50 against 60c on a carpet ad).
  - 8 of the 29 ads with price mismatches were carried forward.
  - None of this is adjudicated yet.

**Usage, on the 4 pages measured the same way for both arms:**

| Page | Current method (A) | New method (B) |
|---|---|---|
| EJ 1910-07-01 p16 | $1.02 | $1.15 |
| 1872-01-29 p3 | $2.58 | $4.11 (incl. $1.20 of check) |
| 1870-04-07 p3 | $3.27 | $1.73 |
| EJ 1915-01-01 p9 | $1.08 | $0.75 |
| **Total** | **$7.95** | **$7.74 (B/A = 0.97)** |

- Across all 12 pages, B cost $27.13, about **$2.26 per page**.
- By part:
  - **text pass:** $0.011 per ad;
  - **image check:** $0.021 per pair;
  - **lean image pass:** $0.70–2.47 per page, almost the whole cost.
- The image check was run twice. The first attempt (an extra $1.00) used crops the image server had blurred by enlarging small regions; the crops were re-fetched at native size.

**What this shows.**
1. **The image reading is the cost.** The lean pass isn't much cheaper than the full current pass, because the worker still opens every tile and zooms. Writing the structured fields is cheap once the text exists ($0.011 per ad in a batched text pass).
2. **Carrying forward lost money here.** The image check ($0.021 per pair) costs more than the text pass it saves ($0.011 per ad). The image pass had already read the ad, so nothing was left to save. Carrying forward could only pay if it skipped image reading, which the owner's "read every page" rule and the sweep don't allow. Of 172 candidate repeats, 110 were judged SAME.
   - The check failed safe: 48 pairs were marked different only because a crop cut a line.
   - It also caught the real changes: Inman Line sailing dates (twice) and an ad picture.
3. **Accuracy:** B disagrees with the collaborators about twice as often as the current method's own re-run does.

**Verdict: don't adopt the split method for `ads_page`.**
- It costs about the same per page (0.97× on 4 pages; the per-page spread is wide).
- It agrees less with the existing work.
- The earlier 6-ad estimate of 25% savings (section 15) does not hold at page level.
- Medium effort and the current instructions stay.

**What remains worth testing:** cutting image reading itself, and nothing found here does that safely.
- **Large, all-ad pages** (the 1872 pages are entirely ads) could skip the sweep, since the overview already finds 95% and the sweep finds little there. That breaks the full-sweep rule, so it is the owner's call.
- **Fewer zooms.** The 1870 re-run used 32 API calls against 7 for B on the same page, which accounts for most of the cost difference.

## 25. Dun cost variants (2026-12-06)

**Setup.**
- Gold: `work/gold/dun_refbook_pages` (Iowa, Jan 1910, image 300, left page, columns 1–2; 280 hand-checked lines).
- Same crops for every variant. Every worker ran Opus at low effort, as `dun_refbook_pages.md` requires.
- Scored with `scripts/dun/score_gold.py`, plus a town check (`scripts/efficiency/dun_score_town.py`), because score_gold ignores towns.
- Usage summed over every API call in each worker's full transcript, shown as API-list-price dollars.
- Files: `output/efficiency_dun_test/`.

**Results:**

| Variant | Runs | Cost per column | Lines found | Names | Trade | Capital | Credit | Towns |
|---|---|---|---|---|---|---|---|---|
| V0, current: one worker per column, crop by crop | 1 | **$0.28** | 99.6% | 98.2% | 99.6% | 99.6% | 99.6% | **62%** (101 Davenport rows under CUMMING) |
| V1, one worker per column, 3 crops in one turn, one write | 1 | $0.27 | 99.6% | 98.2% | 99.3% | 99.3% | 99.3% | 97.8% |
| V2, one worker for 2 columns, 6 crops in one turn | 1 | $0.20 | 100% | 99.3% | 100% | 100% | 98.9% | 100% |
| V3, one worker for a whole page side (5 columns, 15 crops) | 3 | **$0.15–0.16** | 100% | 98.9% | 99.6–100% | 99.3% | 96.8–99.6% | 97.8–100% |

- All variants pass the calibration thresholds (lines found ≥ 97%, names ≥ 95%, capital ≥ 97%, credit ≥ 95%).
- **Where the cost goes.** A worker's fixed setup is about 300k cached tokens re-read and 20k written, whatever it reads. A one-column worker spends about 90k input-equivalents (write ×1.25, read ×0.1, output ×5), of which the transcription output is only about 27k.
- **Fewer turns alone saves little** (V1: −4%), because a one-column worker already takes only about 5 turns.
- **More columns per worker spreads the setup.** V3 costs about $0.75 per 5 columns, about 41k input-equivalents per column, which is **45% less than the current method**. Output (the transcription itself) is now most of the cost.
- **Columns 3–5 (no gold):**
  - the three V3 runs agree on 100% of capital codes and 97–100% of credit codes for the same firms;
  - so no sign of the worker getting worse in later columns;
  - towns disagree on about 14% of rows between one run and the other two, at a city heading.
- **Towns are the weak field in every variant:**
  - the current method put 101 Davenport rows under the town above them;
  - V3 misassigned 6 rows at the CUMMING/DAVENPORT boundary in two of its three runs.
  - score_gold doesn't check towns.
- **Crop margins.** The crops are already tight: trimming whitespace would remove only 2–12% of a small image cost. Not run.

**Recommendation:**
- **Switch Dun workers to one per page side (5 columns, 15 crops):** read a column or more per turn, and write all files in one script call. Expected saving about 45% per task, with accuracy at least as good on the gold columns.
- **Add a town check to `build_rows.py` or `score_gold.py`** (town continuity across columns and segments, and city headings). Use the town-aware scorer in calibration, so a misassigned city block fails.
- Since Dun is now the first job in the queue, both changes are for the owner to approve before collaborators' instructions change.

## 26. Dun: why ratings were misread, and full-resolution crops (2026-12-06)

**The misreads were real.** The scan shows clean print on the entries most runs got wrong (crops in `output/efficiency_dun_test/checks/`):
- "Bein Wm. L. … Meat H 3": five of six runs read 4;
- "Lucas W. H. … Harness H 3½": all three page-side runs read K.

The gold is right.

**Cause.** `scripts/dun/crops.py` cuts crops at **50% of the scan's resolution** (450 px wide). At that size a "3" passes for a "4" and an "H" for a "K". Workers are told to open full resolution only for lines that look unreadable, and these don't look unreadable.

**Full-resolution test.** The same page-side worker (V3: one worker for all 5 columns of a page side, Opus low), given the 15 crops at full resolution (900×2170). Two runs:

| | Lines found | Names | Capital | Credit | Towns | Trade | Cost per page side | Cost per column |
|---|---|---|---|---|---|---|---|---|
| V3F run a | 100% | 100% | 100% | 100% | 100% | 99.3% | $1.23 | $0.25 |
| V3F run b | 100% | 100% | 100% | 100% | 100% | 99.3% | $1.18 | $0.24 |
| (V3 at 50% resolution, 3 runs) | 100% | 98.9% | 99.3% | 96.8–99.6% | 97.8–100% | 99.6–100% | $0.74–0.79 | $0.15–0.16 |
| (current method, V0) | 99.6% | 98.2% | 99.6% | 99.6% | 62% | 99.6% | — | $0.28 |

- **The two "trade" misses per run are one run error plus one gold error:**
  - McBride G. P. is printed "G. S., Furn. & Implts"; both runs read "Impits" (a real one-character error).
  - Funk D. L. is printed "Hotel & Res't"; the gold has "Rest't". **The gold should be corrected** (owner's call).
- So each full-resolution run made exactly **one character error in 280 lines** (in a trade abbreviation), and none in names, ratings or towns.
- Both runs agree with each other on every field of the gold columns.
- The same 5 printed entries were read correctly by both runs: Bein H 3, Lucas H 3½, and Mundt with no capital code and credit 4.

**Cost.**
- Full-resolution images raise cache writes from about 46k to about 123k per worker, so a page side costs about $1.20 instead of $0.77.
- That is still about **14% cheaper per column than the current one-worker-per-column method**, which used half-resolution crops and made rating and town errors.

**Recommendation for Dun (owner to approve):**
1. **One worker per page side** (5 columns, 15 crops), reading a column or more per turn and writing all files in one script call.
2. **Full-resolution crops**: change `crops.py` to save at 100%, or have workers read the full-resolution URLs.
3. **A town check** in `build_rows.py` and in calibration scoring.
4. **Correct the gold row for Funk D. L.** ("Res't").

This was measured on one gold page, with 2 runs at full resolution. Before the change goes to all collaborators, a second gold page (a different state and year, about 280 lines, hand-checked) would confirm it.

A rating-column OCR as a second reader (proposed in chat) may not be needed if full resolution holds at 100% on a second page. It stays the fallback if residual rating errors appear.

## 27. Twelve-test battery (2026-12-06)

Each idea from the brainstorm was tested once on real pages. Cost is API-list-price equivalent summed over every call in each
worker transcript (`agent_usage.py`). Single runs: treat differences under ~15% as noise. Outputs: `output/efficiency_test/battery/`
(`usage.csv` has every agent's usage; `report.html` is the plain-language report).

| # | Idea | Result | Cost | Accuracy |
|---|---|---|---|---|
| 1 | Dun: both sides of a spread in one worker (30 crops) | no | $2.16 vs $2.40 | ratings 100%, town 60% (3 town errors) |
| 2 | Dun: Tesseract second reader of ratings | no | CPU | agrees on 72% of lines; caught 10/12 known misreads |
| 3 | Dun: verify the 1912–24 key | error found | $0.29 | from 1912, K may take credit 3; we applied the 1910 key |
| 4 | Ads: two pages per worker | no | $2.20 vs $2.10 | same |
| 5 | Ads: at most 4 zooms | mixed | $2.29 vs $3.27 | 4 figures of a dense table left null |
| 6 | Ads: no sweep on an all-ad page | yes (1 page) | $1.95 vs $2.58 | same or better |
| 7 | Image downsampling probe | no downsampling | $0.48 | ~1,640 / 3,440 / 4,850 tokens at 1000 px / 1568 px / full |
| 8 | Ads zoom resolution | already full | CPU | zooms 125/130 at scale 1.0; tiles median 0.93 of native |
| 9 | Market heading rule on 12 other papers (24 issues) | no | $1.12 labelling | finds 6 of 9 market pages (67%; was 17/21) |
| 10 | Coordinator cost | small | $0.19/image | ~8% of worker cost |
| 11 | Cache warmth | matters | $0.34 cold vs $0.01 warm | cache lasts 5 min |
| 12 | Real usage logging | works | | `scripts/efficiency/task_usage.py` |

Notes:
- **T1.** The worker wrote a new town heading as `T|?` under the Davenport band (111 gold rows lost their town), and the
  checker let it through. `build_rows.py` now makes an unnamed new town heading a hard error (branch `claude/dun-key1912`); it fires on all
  3 T1 errors and on none of V3F, V3Fb or the two held-out pages.
- **T2.** Whole-crop OCR with the last tokens of each line parsed as ratings (`scripts/efficiency/dun_ocr_ratings.py`, `FULL=1`); a
  narrow rating strip did worse (39%). Tesseract reads ½ as %, 4 or } and drops short lines.
- **T3.** Keys read from IA `mercantileagency<year>dunr` leaf n1 for 1910, 1912–14 and 1916–20 (`battery/t3_keys/`). 1911 and 1915 are
  hidden by bookplates. All cells except K/good are the same as k1910. Branch `claude/dun-key1912` adds k1912 (1912–24) and keeps off-key codes
  as warnings only in 1911, 1915 and 1921–24. Not yet live: needs the owner's go-ahead.
- **T4.** Page 2 rereads page 1's images from cache on every call (3.3M cache-read tokens vs ~1.5M for one page).
- **T5.** The cap saves zooms on ads the tiles already show, but loses dense price tables. Untested refinement: zoom only price tables.
- **T6.** 21 column zooms covered the page; the sweep re-reads the same print at lower resolution. Confirm on 3–5 pages before changing `ads_page.md`.
- **T10.** A subagent has no Agent tool, so a coordinator can't be tested end to end as one. The dry run (all but dispatch) found three doc
  bugs (file count included `check_report.txt`; duplicate copy; who fixes errors). Fixed on `claude/dun-key1912`.
- **T11.** Identical no-image workers: one >5 min after any other wrote 66,831 tokens to cache; one right after read them. Not tested:
  simultaneous starts.
- **T12.** Transcripts live at `~/.claude/projects/<slug>/<session>.jsonl` with workers in `<session>/subagents/` (local CLI and cloud).
  `task_usage.py --since <claimed_at>` sums coordinator plus workers and prints the token total for `queue.py done --tokens`.
- **T9.** 24 issues of 12 new papers (204 pages, 11,266 blocks; `output/efficiency_test/t9/`). The heading rule (now `scripts/embeddings/heading_rule.py`)
  missed "Philadelphia Markets", "PHILADELPHIA MARKET PRICES" and a garbled "STOCK MARKET"; 6 of 150 random unscreened blocks were stock-table
  fragments. Use the rule to order pages, never to skip them. Three LoC batches (mdu_easton, vi_xubi, mdu_hagerstown) return 403 on the
  storage path `fetch_alto.py` uses; `chroniclingamerica.loc.gov/lccn/<lccn>/<date>/ed-1/seq-<n>/ocr.xml` works (`t9/fetch_seq.py`).
- **Towns (after the battery).** The main session's town index (main 1441b9d8: OCR headings, alphabetical check, each row gets the last
  heading above it) gets 271/271 towns on the gold page. With it, workers' town errors stop mattering, and T1 (both sides per worker,
  −10%, ratings 100%) deserves 2–3 more runs.

## 28. Dun: one worker per spread, replicated (2026-12-06)

The owner asked for more runs of T1 (both page sides in one worker). Images 299 and 301 (Jan 1910 Iowa) were each read by one worker
for all 30 crops (arm A) and by two per-side workers (arm B), all launched together (warm cache), the queue's brief, Opus low effort.
Outputs: `output/efficiency_test/dun_spread_replicates/`.

| Image | A: one worker, 30 crops | B: two workers, 15 crops each | Saving |
|---|---|---|---|
| 300 (T1) | $2.16 | $2.40 | 10% |
| 299 | $2.15 | $1.23 + $1.23 = $2.46 | 13% |
| 301 | $2.14 | $1.21 + $1.26 = $2.47 | 13% |

- **Ratings.** Firm lines aligned by name (`scripts/efficiency/dun_arm_compare.py`), with the finished queue transcription as a third
  reading: image 299, 1,495 paired lines, 0 rating disagreements; image 301, 1,555 paired lines, 1 disagreement, where B was wrong
  (a faint rating B read as credit 1; A and the queue read none). On the gold page (T1) A scored 100% on capital and credit.
- **Lines.** Line counts match on all but three crops, and those differ only by an overlap line at a segment edge (removed by build_rows).
- **Towns.** Both arms make town errors under city bands on image 299 (A: 2, B: 3, all caught by build_rows's town check). Towns are
  better taken from the main session's town index in any case.
- **Verdict: adopt.** About 12% cheaper with the same accuracy. The cost spread is tight (A: $2.14–2.16 over three runs).

## 29. Ads: no sweep on all-ad pages, and an OCR-text sweep (2026-12-06; owner's request via the main session)

Baseline = current `ads_page` v2.1 (Opus, medium). Reference = collaborators' finished records on `queue-state`. Cost = API-equivalent
from transcripts. Baselines were shared between the two tests. Outputs: `output/efficiency_test/ads_sweep_tests/` (`table.txt`).

**Test 1, skip step C on all-ad pages** (5 pages with ≥80% of their area in ad boxes; such pages exist only in 1870–72: the 1900–15
pages with that coverage are single full-page ads):

| Page | Base cost | No-sweep cost | Ads found (base / no-sweep, of records) | Prices matched (base / no-sweep) |
|---|---|---|---|---|
| 1872-03-06 p3 | $2.70 | $2.49 | 80 / 80 of 80 | 32 / 31 |
| 1872-03-15 p3 | $3.61 | $3.00 | 89 / 89 of 89 | 73 / 75 |
| 1872-01-01 p3 | $2.79 | $2.78 | 89 / 90 of 90 | 45 / 48 |
| 1870-09-29 p4 | $3.17 | $3.08 | 84 / 83 of 84 | 44 / **26** |
| 1872-04-03 p3 | $2.92 | $2.54 | 81 / 81 of 81 | 79 / **60** |
| **Total** | **$15.19** | **$13.89 (−9%)** | | 273 / 240 |

Verdict: **not adopted.** The saving is 9%, not the 24% of the single-page test (whose page folder already held 21 column zooms),
and on two pages the no-sweep worker recorded far fewer prices. Rule if ever wanted: ≥80% ad area by the records is only knowable after
reading; from the overview, "no news column at all".

**Test 2, replace step C with the page's LoC OCR text** (one printed line per row with position; the worker opens a tile or zoom only
where the text points to paid matter not yet recorded; transcription stays from images):

| Page | Base cost | OCR-sweep cost | Missing / extra vs records (base) | (OCR sweep) |
|---|---|---|---|---|
| 1872-04-03 p3 (all ads) | $2.92 | $2.60 | 0 / 0 | 0 / 0 |
| 1870-09-29 p4 (all ads) | $3.17 | $3.13 | 0 / 0 | 1 / 1 |
| 1871-11-17 p3 (26 reading notices) | $1.76 | $2.09 | 11 / 2 | 11 / 2 |
| 1872-04-03 p4 (128 ads, 25 RN, 72 classified) | $2.45 | $2.95 | 5 / 2 | 2 / 0 |
| 1910-04-01 p15 | $0.94 | $0.79 | 0 / 0 | 0 / 0 |
| 1905-07-01 p2 (27 classified) | $1.66 | $2.07 | 3 / 1 | 0 / 0 |
| **Total** | **$12.90** | **$13.63 (+6%)** | 19 / 5 | 14 / 3 |

By format, over these pages: reading notices are the hard part in both arms (most of the misses on 1871-11-17 are notices both arms
judged unpaid). Verdict: **not a cost lever**; slightly more complete (5 fewer missed ads of 393) at +6%. Why: v2.1 workers already read
every column at native resolution through zooms they need for transcription, so step C adds few image tokens, while the OCR text adds
~20k tokens. Side finding: for 1910-04-01 the queue's page_seq (15) is not the Chronicling America sequence of that image (0552 is seq 13
there); fetch OCR by the image file number from `iiif_base`, not by seq.

## 30. A trained rating reader for Dun (2026-12-06): catches misreads, too many false alarms yet

**Idea (owner's).** Each Dun edition is one typeface on a fixed grid, and ratings come from a closed set (capital AA…M, credit
1…4, ½, A1), so a small image classifier trained on our own transcriptions could read them for free and act as a second reader.

**Built.** Branch `claude/dun-rating-reader`: `scripts/dun/rating_check.py` (numpy, pillow, pytesseract; no torch; writes
`<W>/rating_check.txt` with the lines where the reader confidently disagrees) and `scripts/dun/rating_train.py` (cuts labelled strips,
trains a 3-layer CNN with two heads, saves `data/dun/rating_reader.npz`). Lines are found by an ink profile, matched to the transcribed
firm names through tesseract's line text, and the strip right of the trade (up to the column rule) is classified.
Training data: 26,481 strips from the 12 finished queue tasks (Jan 1905, Jan 1910; image 300 held out), on HF
`dun/rating_reader/` (104 MB).

**Results** (image 300, never seen in training):
- Agreement with the gold-quality transcription of the held-out page: 85% of lines overall; at reader confidence ≥ 0.9 it
  disagrees on 0.7% of lines.
- **It catches real misreads.** On the half-resolution runs of the gold page it flags all 3 of V3's known misreads (Lucas "K 3½"
  for H 3½, Bein "H 4" for H 3, Mundt "M 4" for 4) and Hebbeln "K 3" for K 4 in V3c, plus a run of credit-only codes V3c left out.
- **False alarms:** on V3F (100% on gold) it still flags 5 of 603 checked lines (0.8%; about 12 per image). All 5 come from
  finding the line, not from reading it: wrapped entries (rating printed on the continuation line), a column rule cut that clips the
  credit, and off-by-one alignment between similar names. 16% of lines are not checked (placement not confident).
- **Cost:** no model usage; about 1.6 s of CPU per crop (tesseract) plus milliseconds for the CNN.

**Verdict: not adopted yet.** With full-resolution workers making about 1 rating error in 3,000 lines (§28), 12 false alarms per
image would cost more in recheck workers than the errors they catch. Worth finishing: better line placement (wrapped entries,
rule detection, alignment) should cut false alarms several-fold, and then it is a free safety net for every page.

**Two traps found on the way** (both handled in the scripts):
- Several tesseract processes at once on 4 cores slow each one from 1.6 s to over 13 minutes per crop (thread oversubscription);
  `OMP_THREAD_LIMIT=1` fixes it.
- With `OMP_THREAD_LIMIT=1` in the environment, torch with 4 threads practically hangs; `rating_train.py` clears it before importing torch.

## 31. Deployed (2026-12-06, owner's approval)

- `claude/dun` fast-forwarded to 749bd0d4 (from `claude/dun-key1912`): one worker per scan image (§28), dispatch as the lean
  `scan-worker` type (main session's test: page side $1.21 → $0.83), key k1912 (K 3 allowed from 1912), unnamed new town heading
  is a hard error, doc fixes from the coordinator dry run (§27 T10).
- Usage limits on the dashboard (main c4f8a175, wording fixed in 40a92dbe): windows below 75% are reported too (e.g. 18% weekly),
  so a blank cell means Claude did not report that window, not that it is under 75%.
- Not deployed: the Dun rating reader (§30), no-sweep and OCR-text sweep for ads (§29).
