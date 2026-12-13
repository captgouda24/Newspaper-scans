# Doxey, Karger and Nencka (2026): the high-school panel

Paper: Alison Doxey (Koetting), Ezra Karger and Peter Nencka, "High Schools and the Uneven Rise in American
Opportunity", NBER WP 35068 (https://www.nber.org/papers/w35068) and IZA DP 18580 (April 2026,
https://docs.iza.org/dp18580.pdf). Peter Nencka (Miami University, nenckap@miamioh.edu) is the corresponding author.
Checked 2026-12-12.

## What the data is (paper, Section 3.1 and Figure 1 notes)

A panel of U.S. high schools from the 1800s to the mid-1900s: about **360,000 school-by-year observations**,
collapsed to **23,694 places** (towns and cities) with latitude/longitude, the earliest founding year of a public
and of any (public or private) high school, and enrollment where reported. The authors combined four sources and
hand-digitized all of them except the last:

1. **Bureau of Education censuses of all public and private high schools**, every 1–2 years from 1873 to 1905 and
   in 1912 (the next one was in 1951). They give students, teachers, length of course and, in some later ones
   (for example 1903), the founding year. These are the school-by-school tables in the annual *Report of the
   Commissioner of Education*. The 1889–1905 censuses, which are annual, are the key data.
2. **Lists of accredited high schools** published by the Bureau of Education every 2–6 years, 1911–1944 (the
   *Accredited Secondary Schools in the United States* bulletins). They prove a school existed but give no
   founding date.
3. **Patterson's American Educational Directory**, academic years 1906, 1908, 1912, 1913, 1914, 1920 and 1924.
   These give school names by county and establishment dates, but are less complete.
4. **NCES Private School Universe Survey**, 1989 and 1995. These give founding dates of long-lived private
   schools and are already machine-readable.

Processing: town names were cleaned (one-letter spelling variants that appear only once in the panel), geocoded
with the Google Maps API, and collapsed to place-year. The main analysis uses towns whose first high school
opened before 1909 (treated) or not before 1950 (never treated). Towns with a high school before 1850 are
"always treated".

Linked people: full-count censuses 1850–1940 (Ruggles et al. 2024, IPUMS). The authors used the restricted
version with names, but say the main results replicate with the public IPUMS full count. Child-to-adult links
come from the **Census Tree** (Buckles et al. 2025), which adjudicates links from the Census Linking Project
(Abramitzky et al.) and the IPUMS MLP, among others. The IPUMS MLP is used for some women's links. Funding:
Institute of Education Sciences and the University of Chicago.

## Is it public? No (2026-12-12)

- The paper has no data availability statement, replication package or URL.
- Nencka's site (peternencka.com) lists the paper as "reject and resubmit, QJE" and links only its PDF
  (assets/high_schools.pdf). Karger's site (ezrakarger.com) mentions the libraries-and-high-schools project but
  gives no data.
- Searches found nothing on openICPSR or Harvard Dataverse for Doxey, nor for the paper title (Dataverse's search
  also indexes openICPSR deposits). Zenodo and GitHub gave nothing either.
- The authors' sibling deposits contain **no high-school panel**:
  - Berkes and Nencka, Carnegie libraries: Dataverse doi:10.7910/DVN/TYVVY2 (CC0). Its readme does not mention
    schools.
  - Ager, Eriksson, Karger, Nencka and Thomasson, 1918 school closures: doi:10.7910/DVN/WG9KVF (CC0). City school
    closure data only.
  - Gilpin, Karger and Nencka, public libraries: openICPSR E190961 (modern library data).
  - Berkes, Karger and Nencka, Census Place Project: openICPSR 179401 and github.com/ezrakarger/census_place_project.
    This is the place geocoder for census place names and could be used to geocode a re-digitized high-school list.
- Not in this repo (all branches) or in the HF dataset `captgouda24/newspaper-ads-data` before this note.

## How to get it

- **Ask the authors.** Peter Nencka (corresponding author, nenckap@miamioh.edu), Ezra Karger (karger@uchicago.edu).
  Ask for the place-level panel of first high-school openings, at least the version with place name, state,
  coordinates and first public/any high-school year. This is for the owner to do; no one has emailed them.
- **Wait for the journal version.** If the QJE publishes it, a replication package should appear on the QJE
  Dataverse. It may leave out restricted census parts, but the hand-digitized high-school panel is from public
  sources, so it should be included.
- **Rebuild it from the primary sources**, which are public domain and scanned. See
  `data/doxey_karger_nencka_highschools/primary_sources_internet_archive.csv` (198 Internet Archive items:
  Commissioner of Education reports 1870–1919 including ERIC rescans, the accredited secondary schools bulletins
  1913–1929, and Patterson's 1904 and 1917). HathiTrust has the full Commissioner report series too. Its catalog
  refused automated access from here, so check it in a browser. The ~1889–1905 annual school-by-school high-school
  tables are the part that matters. They are very large lists (thousands of schools a year), which makes them a
  good fit for the reading pipeline.
