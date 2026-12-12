# Doxey, Karger and Nencka high-school panel: not public (2026-12-12)

The dataset behind Alison Doxey, Ezra Karger and Peter Nencka, "High Schools and the Uneven Rise in American
Opportunity" (NBER WP 35068; IZA DP 18580, April 2026) is **not publicly available** as of 2026-12-12. The paper
has no data availability statement and no replication link. The authors' sites list no data for it, and nothing
turned up on openICPSR, Harvard Dataverse, Zenodo or GitHub. The paper is a reject-and-resubmit at the QJE
(peternencka.com), so a replication package will probably appear if it is published. See
`notes/doxey_karger_nencka_highschools.md` for what the panel is built from and how to ask for it.

This folder therefore holds no copy of their data. It holds only:

| File | What it is |
|---|---|
| `primary_sources_internet_archive.csv` | 198 Internet Archive items for the public-domain primary sources the authors hand-digitized: U.S. Bureau of Education annual *Report of the Commissioner of Education* volumes dated 1870–1919 (177; includes ERIC rescans), the Bureau's *Accredited Secondary Schools in the United States* bulletins and North Central Association accredited-school lists (19), and two *Patterson's American Educational Directory* volumes (1904, 1917). Columns: role, ia_publication_date, ia_identifier, title, volume, url. Made from the Internet Archive advanced-search API on 2026-12-12 by `scripts/highschools/ia_primary_sources.py`. The list is a title search, so it may include some volumes without high-school tables and miss some that have them. Which volume holds which year's high-school table is **not** checked. |

Licence: the list is our own (CC-BY-4.0, like our other outputs). The listed scans are U.S. government works or
pre-1929 publications, so they are public domain in the U.S.

Citation for the paper: Doxey, Alison, Ezra Karger, and Peter Nencka. 2026. "High Schools and the Uneven Rise in
American Opportunity." NBER Working Paper 35068 / IZA Discussion Paper 18580.
