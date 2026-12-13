# Data sources to write about

A running list of data sources the owner wants to come back to and write about. One entry per source: what it is,
why it is interesting, where our notes on it are, and its status. Add new entries at the top.

---

## US high-school openings, 1870s–1944 (Commissioner of Education high-school censuses)

- **Added:** 2026-12-12
- **What:** The Bureau of Education's school-by-school lists of every public and private high school, printed in the
  *Report of the Commissioner of Education* (roughly annually 1873–1905, plus 1912), with the accredited-school
  bulletins (1911–1944) and *Patterson's American Educational Directory* (founding years) as complements. All are
  public-domain scans on the Internet Archive.
- **Why it's interesting:** Doxey, Karger and Nencka, "High Schools and the Uneven Rise in American Opportunity"
  (NBER WP 35068 / IZA DP 18580, 2026; reject-and-resubmit at the QJE), hand-digitized these into a town-level
  panel of first high-school years and found large effects on women's labour-force participation and widened
  class and race gaps. Their panel is **not public**. These are clean printed tables, so an LLM transcription
  pipeline like ours could rebuild the dataset cheaply; a write-up could cover that the source exists, is open,
  and is now easy to digitize, plus the real difficulties (non-response makes "first listed" a late opening date,
  cross-year school matching, changing definitions of "high school").
- **Notes and files:** `notes/doxey_karger_nencka_highschools.md`;
  `data/doxey_karger_nencka_highschools/primary_sources_internet_archive.csv` (198 IA items, volumes not yet
  mapped to years).
- **Status:** not started. A suggested pilot (1903 table, one state, checked against *Patterson's* 1906) was
  deferred.
