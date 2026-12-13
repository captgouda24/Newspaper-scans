# City directory inventory: shared working spec (for all scripts and agents)

Scope: IL IN IA KS MI MN MO NE ND SD OH WI OK (later maybe MT WY CO; keep state lists in one constant
`STATES` in scripts/cdi_common.py). Years 1880-1930 inclusive (a volume is in scope if its coverage
year range intersects 1880-1930).

Layout (all under city_directory_inventory/):
- scripts/            rerunnable scripts; shared helpers in scripts/cdi_common.py
- raw/<source>/       cached raw downloads (never re-fetch if cached). Large raw files (>50 MB) are
                      NOT committed: gitignored; note in README how to re-fetch, and upload to HF
                      dataset captgouda24/newspaper-ads-data under city_directory_inventory/raw/ only
                      if needed for reproducibility (metadata from HathiTrust is CC0; IA metadata is fine).
- interim/<source>_volumes.csv   per-source rows in the final volumes.csv schema
- interim/census_places.csv      census place list (see below)
- volumes.csv, coverage_matrix.csv, gazetteers.csv, sources_checked.csv, README.md   final outputs

volumes.csv columns (exact order):
state,place,county,place_list,directory_type,title,publisher,year_start,year_end,repository,
repository_id,url,access,ocr_text_available,has_classified_business_section,digitizing_source,
volume_key,match_method,confidence,notes

- state: 2-letter postal code. place: normalized place name (census spelling, e.g. "St. Louis").
  For state gazetteers place = "" and directory_type=state_gazetteer.
- place_list: "|"-separated places covered.
- directory_type: city / county / state_gazetteer / business / rural / other
  (telephone, church, plat "patrons' directory" -> other, with a flag in notes: "FLAG:telephone" etc.)
- access: free_full_view / search_only / subscription / microfilm / transcription
- ocr_text_available: Y/N/unknown ; has_classified_business_section: Y/N/unknown
- volume_key: STATE|place-slug|year_start[-year_end]|publisher-slug  (publisher-slug = first word
  of normalized publisher, e.g. "polk", or "unk"). Same physical edition -> same key across repos.
- confidence: high / medium / low
- match_method: how place/year were determined (e.g. "260a+title", "title-parse", "ia-metadata",
  "linked-to-hathi:<htid>").
- notes: free text; multiple notes joined with "; ".

sources_checked rows (append to interim/sources_checked_<source>.csv):
source,collection,query,date_checked,hit_count,searched_completely,notes

Census place list (interim/census_places.csv):
state,place,county,pop_1880,pop_1890,pop_1900,pop_1910,pop_1920,pop_1930,incorporated_flag,
variants,notes  (variants "|"-separated: old names, spellings, merged places)

HTTP etiquette: User-Agent "city-directory-inventory/0.1 (academic research; contact via
github.com/captgouda24/newspaper-scans)"; >=1 s between requests per host (HathiTrust and IA API
fine at ~1-2 req/s); cache every response under raw/; back off on 429/5xx.
Run heavy jobs with nice -n 19. Git: commit only your own paths (`git add <paths>; git commit`),
retry on index.lock, push to the current branch claude/laughing-curie-melkx5
(fetch+merge on rejection, never force).
