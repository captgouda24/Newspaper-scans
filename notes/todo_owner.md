# Owner's to-do list (from the analysis session, 2026-12-09)

Items waiting on the owner, most important first. Details and data are on branch `claude/analysis-panel`
(`output/analysis_panel/`, `notes/typos.md`) unless another branch is named.

## Decisions

1. **Merge `claude/gaez` to main?** Crop suitability, weather 1870-1920, potential yields, paper->county link
   (`data/gaez/link/lccn_year_measures.csv.gz`, joins every panel paper-year in KS NE IA OH MI MO). Additive only, 25 MB,
   tested. The push to main was blocked by the permission system: say "merge it" (or add a permission rule).
2. **Pre-1870 reading.** Send the main session the staged plan? (1) 5-10 years before the first railroad for ~145
   candidate towns (~6-10k issues); (2) focus states 1850-69 (8.6k); (3) other Midwest. Keep MN/IL out of early stages
   unless you approve (standing rule on the ND/MN/IL queue priority). Lists: `output/analysis_panel/prerail/`.
3. **Census crop data (GAEZ session).** Get a free IPUMS/NHGIS API key (entered via the secure credential form, never in
   chat) or an ICPSR login, or transcribe the printed census volumes instead.
4. **Kansas Board of Agriculture 1872-1920.** HathiTrust refuses scripted access: download the public-domain PDFs in a
   browser or file a HathiTrust dataset request. Extractor ready (`scripts/gaez/ks_board_crops.py` on `claude/gaez`).
5. **Land values.** Transcribe census farm $/acre by county 1850-1920 (USDA Bulletin 751) and state assessed values?
6. **Nebraska (session "Nebraska digitized newspapers: what can we fetch", branch `claude/nebraska-sources`):**
   send the drafted permission emails (`notes/nebraska_sources.md`): Advantage (key), Ord, UNL courtesy note, Wayne;
   Ord: wait for reply (recommended) or fetch 2.8 GB now; add UNL's 3 Czech titles (~1 GB)?
7. **3/8 printer-error check.** Image-check the 89 price spikes explained by a 3<->8 swap before making it a repair?
8. **Per-paper unit inference** (flour per sack vs barrel etc.): prototype in the background?
9. **Scratch cleanup** (permission system blocked deletes): 744 MB copy of queue-state results
   (`scratchpad/panel/results`), 215 MB directory MARC download (`scratchpad/universe/marc`), small leftovers. All safe
   to delete.

## Contacts to write (research access to newspapers)

Priority order: KSHS (all of Kansas 1854-1923 is scanned, on Newspapers.com, no bulk access), Advantage Archives (most
of Iowa and Nebraska local archives), CMU Clarke (Michigan), then the state historical societies for microfilm.

_Table being filled in by a background check of each organisation's own website._

## Background, for reference
- Coverage: CA has 2.5% of paper-years and 12% of county-years with a paper in 10 Midwest states
  (`output/analysis_panel/universe/README.md`).
- Harvard: HBS holds ~20 ProQuest city dailies as minable XML (Chicago Tribune 1849-1950, St. Louis Post-Dispatch, ...):
  a possible weekly Chicago/St. Louis benchmark. Rural weeklies at Harvard/MIT are reading-only (Newspapers.com,
  NewspaperArchive, Readex).
