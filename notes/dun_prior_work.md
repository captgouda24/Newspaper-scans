# Prior quantitative work with R. G. Dun materials

This survey ran on 2026-12-05 using web search and page fetches. It has gaps: Google Scholar was not queried directly, and a few full texts were behind bot checks. "Unverified" marks claims I could not confirm from a primary page.

## Bottom line

- No published or deposited national firm-by-town panel built from the Dun Reference Book turned up, for any year.
- No OCR or machine-learning digitization of the Reference Book turned up either. Searched: NBER, openICPSR, Harvard Dataverse, GitHub, and the Dell / Carlson–Correia–Luck–Verner / Fishback / Mitchener / Jaremski lines of work.
- The closest work is a statewide firm-level Reference Book panel for Mississippi, 1929–1935.
- National Dun data exist only as aggregate failure counts.

## Works found, ordered by how close they come to a national firm × town panel

1. **Hansen & Ziebarth (2017), "Credit Relationships and Business Bankruptcy during the Great Depression," *AEJ: Macroeconomics* 9(2): 228–55.**
   - Links: https://ideas.repec.org/a/aea/aejmac/v9y2017i2p228-55.html. Companion: Hansen (2015), NBER chapter in *Enterprising America*, https://www.nber.org/chapters/c13137
   - Source: the printed Reference Book, all Mississippi firms. The January 1929 and 1931 issues are confirmed; other issues are likely.
   - Fields: name, town, business type (recoded to SIC), net-worth band, credit grade. Exit is measured as disappearance between issues, and firms are linked to bankruptcy files.
   - Sample: 20,061 firms in 1929 and 18,695 in 1931.
   - Data: openICPSR 114125 (https://www.openicpsr.org/openicpsr/project/114125/version/V1/view). It returned 403 to us, so it is unverified whether the firm-level file is included.
   - The design matches ours (firm × town × issue), but covers one state and the Depression only.
2. **Richardson, Del Angel & Gou (2024), "Business Failures by Branch of Business in the United States, 1895 to 1935," NBER WP 32928.**
   - Link: https://www.nber.org/papers/w32928. Data: ICPSR 34016, https://www.icpsr.umich.edu/web/ICPSR/studies/34016 (public).
   - Source: *Dun's Review* failure tables, not the Reference Book.
   - Coverage is national, but the data are aggregate counts and liabilities by branch of business, plus region or state. There are no firms or towns.
3. **Kyriakoudes (2002), "Lower-Order Urbanization and Territorial Monopoly in the Southern Furnishing Trade: Alabama, 1871–1890," *Social Science History* 26(1).**
   - Link: https://cambridge.org/core/journals/social-science-history/article/lowerorder-urbanization-and-territorial-monopoly-in-the-southern-furnishing-trade/E215F6F49C99145717B75AF0431783E6
   - Source: the Reference Book, 1871, 1878 and 1890 editions (from its references).
   - Unverified: sample size and fields, most likely merchant counts by town. No public data found.
4. **Brennecke (2016), FDIC CFR WP 2016-04, New Orleans 1850–60.**
   - Link: https://www.fdic.gov/analysis/cfr/working-papers/2016/2016-04.pdf
   - Source: the ledgers.
   - Sample: 37,435 reports on 4,584 firms.
   - Data: not public.
5. **González, Marshall & Naidu (2017), "Start-up Nation? Slave Wealth and Entrepreneurship in Civil War Maryland," *JEH* 77(2).**
   - Link: NBER w22483, https://www.nber.org/papers/w22483
   - Source: the Maryland ledgers.
   - Sample: 1,568 entrepreneurs whose first report falls in 1860–65. Entry and exit are measured from report dates, and firms are linked to the 1860 census.
   - Data: not checked.
6. **Hilt & O'Banion (2009), "The Limited Partnership in New York, 1822–1853," NBER w14412.**
   - Link: https://www.nber.org/papers/w14412
   - Source: the New York City ledgers.
   - Sample: a few hundred partnerships. The authors note Dun coverage is biased toward large firms.
7. **Ruef & Patterson (2009), "Credit and Classification," *ASQ* 54(3).**
   - Link: https://scholars.duke.edu/publication/742172
   - Source: Dun credit evaluations, 1870–1900.
   - Unverified: sample size and places.
8. **Flandreau & Geisler Mesevage (2014).**
   - *Scandinavian Economic History Review* 62(3): https://ideas.repec.org/a/taf/sehrxx/v62y2014i3p213-242.html
   - *Enterprise & Society* 15: https://repository.graduateinstitute.ch/record/292684/files/ES_Flandreau_2014.pdf
   - Institutional and legal history of the agencies. No firm panel.
9. **Carruthers & Cohen, sociology of 19th-century credit rating.**
   - *Genèses* 79 (2010); *Sociétés Contemporaines* 93 (2014). Listed in Carruthers's CV: https://www.russellsage.org/sites/default/files/2024-03/bruce-carruthers-cv.pdf
   - Unverified: which sources and samples they used.
10. **Narrative and qualitative works (no datasets).**
    - Madison (1974), *BHR* 48(2): https://ideas.repec.org/a/cup/buhirw/v48y1974i02p164-186_01.html
    - Olegario (2006), *A Culture of Credit*, doi 10.4159/9780674041639
    - Lipartito (2013), *BHR* 87(4), doi 10.1017/S0007680513001086
    - Sandage, *Born Losers*, which uses the ledgers qualitatively
    - Luskey, *On the Make* (https://muse.jhu.edu/book/10586). Unverified: whether its credit reports are Dun's.

## Checked, with no Dun use found

- **Checked against the paper itself:**
  - Ager, Boustan & Eriksson (AER 2021, NBER w25700)
  - Hornbeck & Rotemberg (NBER w26594; uses the Census of Manufactures)
  - Quincy ("Loans for the Little Fellow", NBER w31779; "Boomtowns" with Gray)
  - Richardson & Troost (JPE 2009; cites *Dun's Review* aggregates only)
  - Correia, Luck & Verner ("Failing Banks")
  - Carlson, Correia & Luck (JPE 2022; only a conference version was checked)
- **Not found at all:**
  - Atack, Bateman & Weiss: their work is census-based.
  - Bodenhorn.
  - Lamoreaux: appears only as an adviser thanked in papers that use Dun data.
  - Dell: no Dun or D&B digitization project.
  - Fishback, Mitchener, Jaremski, Calomiris.
- **Repository searches:** no openICPSR, Harvard Dataverse or GitHub deposit with Reference Book firm counts. The only D&B data on ICPSR are the modern Dun's Market Identifier files (ICPSR 4471, 1976–88).
