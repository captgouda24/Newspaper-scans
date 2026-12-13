# Other sources of historical US faces linked to names: feasibility check

Checked 2026-12-13. This covers metadata and access only: no bulk images were downloaded. Seven sample
images were viewed to confirm the layout (3 pages from M1490 roll 1030 and the two sides of one
Leavenworth mug-shot card), then deleted.
Probe scripts: `scripts/yearbooks/sources/` (all requests 1.5–2 s apart, ~350 requests in total).

## Summary

| Source | Digitized and free online? | Faces | Name-level index as data | Access route | Main blocker |
|---|---|---|---|---|---|
| **US passport applications 1915–Mar 1925 (NARA M1490)** | **Yes, the whole series** is in the NARA catalog: NAID 301671960, 2,742 file units (one per roll), about 2.3M JPG pages for 1906–25 and about 2.1M for 1915–25 | About 0.9–1.0M applications, each with a photo (estimate below) | **No.** The free indexes are images only (NARA M1848 index cards). The name index exists only on FamilySearch (login, no bulk use) and Ancestry/MyHeritage (paid) | Image URLs follow a fixed pattern on NARA's public CDN. The metadata comes from the catalog or the AWS open-data export | We must index the names, birth dates and places ourselves (OCR/HTR of typed and handwritten forms). The photo is a small part of a microfilm page |
| **Leavenworth inmate case files (NARA KC)** | **Partly.** Series NAID 571125 has 26,283 file units described. **21,647 mug-shot "Photograph of …" items** are online, plus 931 complete files | About 21.6k inmates with a front and profile mug shot (inmate numbers about 1 to about 23,000, roughly 1895 to the mid-1920s) | **Yes (name and number only).** NARA's HTML index has 40,144 rows (inmate number, last name, first name; numbers 1–40,470; 1895–1931) | NARA catalog/AWS export metadata and public image URLs | No birth year, offence or county in the index. Those are in the case-file pages (931 digitized files) or must come from census linking |
| **Atlanta inmate case files (NARA Atlanta)** | **Barely.** Series NAID 607937 has 14,006 files (inmates received before 1921). Only 62 items (GIFs) are online | Mug shots are in the paper files and in the photo series NAID 100565261, neither of which is digitized | **Yes, and rich.** The NARA HTML index has 14,007 rows: name, inmate number, race, age, court, crime | Name index only. The faces need on-site scanning or a NARA order | No digitized photos |
| **McNeil Island (NARA Seattle)** | **The photo series is fully online**: NAID 608846, 16 file units, about 5,300 images, inmates #100–4,334, 1875–1923 | About 2.6k photo cards (front and left profile, with the description on the back) | No online index ("index available at the Region"). Registers M1619 are on Ancestry ($). Index cards NAID 24330417 are not digitized | NARA catalog | Small. Name, number, age and offence must be read from the back of each card |
| **Alcatraz (NARA San Francisco)** | **No.** NAID 622809 has 1,576 case files (about 1,550 men, 1934–63). Only 4 notorious-inmate files are online (e.g. Machine Gun Kelly, 1,410 pp) | Photos NAID 6051631 are not digitized | Online file-unit titles only for those 4 files | — | Too small, and not digitized |

## Access mechanics (applies to all NARA sources)

- **Official API v2** (`https://catalog.archives.gov/api/v2`) **needs an API key** (`x-api-key`). Anyone can request
  one; I did not sign up. Default quota: 10,000 queries a month. Higher tiers are granted at NARA's discretion.
  NARA's API terms **prohibit "scraping or downloading all data through the API"**. For bulk use they point to the
  **National Archives Catalog dataset on the AWS Registry of Open Data**. Without a key, `/api/v2/...` returned
  only the web app's HTML shell from here.
- **AWS open data** `s3://nara-national-archives-catalog` (public, no auth; HTTPS listing works). Contents:
  `descriptions/record-groups/rg_NNN/rg_NNN-*.jsonl`, the full description records including `digitalObjects`
  (filename, URL, size), plus full zips (`zip/nac_export_descriptions_2026-09-14.zip`, 217 GB).
  - RG 129 (Bureau of Prisons): 400 jsonl files, **0.34 GB**. It holds every Leavenworth, Atlanta and McNeil
    description and image URL, so one cheap pass gives the full prison enumeration.
  - RG 64 (NARA, where the M1490 digitization is filed): 400 files, **180 GB**, which is too big to scan for one
    series. For M1490 the catalog front end (2,742 requests) or the URL pattern below is enough.
- **Catalog web front end JSON** (`https://catalog.archives.gov/proxy/records/search?...`). This is the
  catalog website's own backend, used by the probe scripts. It needs no key, and it answered only `limit=1` (larger
  pages came back as the HTML shell) and only up to 10,000 results per query ("MAX_RESULTS"). It was fine for a
  few hundred metadata look-ups. For real enumeration, use the AWS export or a keyed API, not this.
- **Images** are served openly at `https://catalog.archives.gov/medialz/...` (S3 behind CloudFront, no auth). A
  HEAD request returns size and type. All of these are federal records with `useRestriction: Unrestricted` (public
  domain).

## A. US passport applications, 1906 – Mar 31, 1925 (NARA M1490)

### NARA catalog (the key finding: everything is free)
- The digitized series is **NAID 301671960**, "Passport Applications" (microfilm publication M1490), filed under
  RG 64. It represents the original series NAID 583830 (RG 59) and is described as 2,742 file units, all
  `availableOnline`, object type JPG. Each file unit is one roll (2,740 rolls; a few are split "(1 of 2)"). Titles
  look like `"January 7-9, 1920: Certificate No.: 156500-156875"`.
- Image URL pattern:
  `https://catalog.archives.gov/medialz/dc-metro/rg-064/301671960/M1490/M1490-RRRR/M1490-RRRR-NNNN.jpg`.
  RRRR is the 4-digit roll number and NNNN the frame. Frames are full-resolution greyscale microfilm scans, about
  4520×3650 px for a two-page spread. You can look up a roll's file unit with the search `q="M1490-0250"`.
- Size: a systematic sample of every 30th roll (91 rolls) averaged **847 images a roll**. That gives about **2.3M
  images** for the whole series and about **2.1M for rolls 235–2742 (1915 – Mar 1925)**, at roughly 0.5–1 MB each
  (about 1.5–2 TB for 1915–25).
- Sample, from frames 6 and 7 of roll 1030 (Jan 1920): the application ("Form for Native Citizen") is a two-page
  spread. Page 1 holds the oath and data, and page 2 holds the **"Description of Applicant"**, the identifying
  witness, the mailing address and **the signed photograph**, glued at lower right and signed across. The photo
  occupies about 600–700 px a side at full resolution: head and shoulders, frontal, contrasty microfilm greyscale.
  Supporting affidavits and letters follow on later frames, so there are about 2 images per application in 1919–25
  and more in 1917–18.

### Photo-era volume by year (estimate)
Built from the every-30th-roll sample: rolls per year (boundaries ±15 rolls) × the mean certificate span per roll
(certificate span is about the number of applications).

| Year | Approx. rolls | Approx. certificates a roll | Approx. applications (with photo) |
|---|---|---|---|
| 1915 | 235–295 (60) | 400 | ~24k |
| 1916 | 295–355 (60) | 550 | ~33k |
| 1917 | 355–445 (90) | 300 | ~27k |
| 1918 | 445–655 (210) | 236 | ~50k |
| 1919 | 655–1015 (360) | 282 | ~100k |
| 1920 | 1015–1435 (420) | 376 | ~158k |
| 1921 | 1435–1795 (360) | 376 | ~135k |
| 1922 | 1795–2155 (360) | 376 | ~135k |
| 1923 | 2155–2395 (240) | 484 | ~116k |
| 1924 | 2395–2680 (285) | 433 | ~123k |
| 1925 (Jan–Mar) | 2680–2742 (62) | 550 | ~34k |
| **Total** | | | **~0.9–1.0M** |

Photos were required from **21 Dec 1914** (archives.gov/research/passport), so essentially every application from
1915 on has one. Some 1914 ones do too. Some applications are extensions or amendments, and there are repeat
applicants (business travellers, 1919–20 re-applications), so expect fewer unique people than applications.
Certificate numbering restarts at times (for example in 1918 and 1925), so these figures are rough. An exact
count would need one metadata request per roll (2,742) plus page-level parsing.

### Form content, 1914–1925 (seen on the 1920 sample, native-citizen form)
- Name; state, county or city of application; **date and place of birth**; **father's name, birthplace and
  residence**, his emigration port and date, years of US residence and naturalization (court and date). Naturalized
  applicants have their own form with ship and arrival and the naturalization certificate. Married women's forms
  carry the husband's details.
- Periods of residence abroad; **permanent residence (city, state)**; **occupation**; previous passport; countries
  to visit and purpose; port and date of departure and ship.
- **Description of applicant: Age, Stature (ft/in), Forehead, Eyes, Nose, Mouth, Chin, Hair, Complexion, Face,
  Distinguishing marks.**
- Identifying witness (name, occupation, address), the mailing address for the passport, a list of documentary
  evidence, and often a birth affidavit or certificate and letters from employers.

This is a rich linkage set: birth date, birthplace, father's name and birthplace, and residence and occupation
around 1920 give strong keys to the 1900–1940 censuses and to death records.

### Indexes
- **NARA M1848 "Index to Passport Applications, 1850–52, 1860–80, 1881, 1906–23"** is series NAID 684021569: 61
  rolls, all online as TIFF and PDF (about 4–5k frames a roll). Rolls 30–52 cover 1906–23. These are **card images,
  not data** (name, then certificate and volume number), so they would themselves need OCR.
- **FamilySearch "United States, Passport Applications, 1795-1925"** is **collection id 2185145** (images of M1490
  and M1372, plus a name index that FamilySearch says is still being added to). I could not get the record count:
  the collection page is a single-page app, and its JSON service (`/service/search/hr/v2/collections/2185145`)
  answered **401 (login required)**. robots.txt disallows `/ark:/61903/1:` and `/ark:/61903/2:` (the record and
  image pages) and `/search/all-collections/results/`. For scale, MyHeritage lists 1,894,809 records for its copy
  of the same 1795–1925 collection. Ancestry has it as dbid 1174 (paid; the NARA–Ancestry partnership).
- **FamilySearch terms of use** (Terms of Use, updated 2023-09-01, https://www.familysearch.org/en/legal/terms):
  - Licences and Restrictions: you "may view, download, and print materials from this site only for your personal,
    noncommercial use", and "You may not transmit or distribute content from this site to other sites."
  - Code of Conduct: unless you have prior written permission, you "will not use any software, technology, or
    device to perform a bulk download, to scrape content, or to otherwise harvest" content from the site. Also:
    "You agree not to circumvent any of the controls or usage rules we have implemented."

  **So FamilySearch is not an option for bulk index or image access without a written agreement.** The images are
  free from NARA anyway. Only the index is missing, and getting it would need a FamilySearch data-sharing agreement
  or our own transcription.

### Other free hosts
- Internet Archive: collection `passportapplications` (694 items, "Passport applications, 1795-1905 [microform]",
  microfilm contributed by Allen County Public Library) is **M1372 only, pre-1906, with no photos**. There is
  **no M1490 mirror** (searches for `M1490` or "passport applications" with dates 1906–1925 find only a couple of
  single user uploads).

### Blockers and next steps for A
1. Indexing. We would build our own index from the images: typed forms after about 1917 are good OCR candidates
   (fixed layout), and earlier ones are often handwritten. Alternatively, OCR the M1848 index cards for
   name → certificate number.
2. Photo extraction: find the glued photo on the "Description" page with face detection. The photo is the only
   halftone on that page.
3. Scale: about 2.1M pages and about 1.5–2 TB for 1915–25. Process a roll at a time and keep only face crops and
   form OCR (fits the disk rules).
4. Metadata enumeration: 2,742 front-end requests, a keyed API, or the RG 64 AWS export (180 GB). The fixed URL
   pattern plus a HEAD probe per roll for the last frame would also work.

## B. Federal penitentiary inmate case files (RG 129, Bureau of Prisons)

### Leavenworth (NARA Kansas City), series NAID 571125 "Inmate Case Files", 1895–1957
- About 2,560 linear feet. **26,283 file units described** ("Inmate File of <name>", `variantControlNumbers` =
  inmate number), plus **21,647 item-level descriptions**. Most of the items are **"Photograph of <name>"** (with
  the inmate number), and a few are "Intake Sheet …". Of these descriptions, **22,572 are available online**:
  21,641 photo or other items plus **931 complete case files** (21–107 pages each).
- Mug-shot items are 2 JPGs each (`571125_<inmate#>-<Name>_001.jpg` and `_002.jpg`), about 1344×925 px. Sample
  #15440 George Floyd: **one print with the profile (number tag on chest) on the left and the front view on the
  right**, plus the back with the number and name handwritten. High quality, sepia photo-print scans.
- Inmate numbers covered: photo items run from about #1 to about #23,000. Probes found photos for #500, 2072, 3503,
  9286, 15440, 16746, 18483, 20089, 22011 and 23000, but none for #23,500 and up. Described file units reach about
  #25,100. Probes at #28,138 and #33,673 found nothing. Dates are not on the item records. Inmate numbers ran
  1895 to the mid-1920s (the HTML index to #40,470 ends in 1931). The series is described as about 68,937 files,
  1895–1952.
- Scope note: the "Record Sheet" gives name, registration number, alias, crime, sentence, fines, dates, occupation,
  **age**, parole eligibility and violations. Files also include rap sheet, commitment order, fingerprints,
  **Bertillon measurements**, correspondence log and medical records. Birthplace, birth year and county are in the
  file pages (only the 931 digitized files), not in the catalog metadata.
- **Name index as data**: NARA KC "Name Index to Leavenworth Federal Penitentiary Inmate Case Files, 1895–1931"
  (https://www.archives.gov/kansas-city/finding-aids/leavenworth-penitentiary, 14 HTML pages): **40,144 rows,
  columns Inmate Number, Last Name, First Name**, numbers 1–40,470. It parses cleanly
  (`scripts/yearbooks/sources/nara_prison_name_index_count.py`). It has no birth year, offence or county.
- Enumeration: the catalog front end caps at 10,000 results per query, so split by number range or (better) read
  the RG 129 AWS jsonl (0.34 GB), which lists every item and file unit with its image URLs.

### Atlanta (NARA Atlanta), series NAID 607937 "Inmate Case Files", 1880–1922 (inmates received before 1921)
- 322 linear feet, **14,006 file units described**, but **only 62 digital objects online** (GIF items from a few
  exhibit files, e.g. inmate 4175). The scope note says most files contain a **mug shot with front and profile
  views**, a fingerprint card, physical description, citizenship, **birthplace, education, parents' birthplaces**,
  and the age at leaving home.
- Separate photo series **NAID 100565261 "Prisoner Identification Photographs"** (front and side profile cards with
  name, number, offence, sentence, places of arrest and conviction, date, age, physical characteristics,
  fingerprints): **not digitized**.
- **Name index as data**: https://www.archives.gov/atlanta/finding-aids/atlanta-penitentiary/ (9 HTML pages):
  **14,007 rows, columns LAST NAME, FIRST NAME, INMATE NUMBER, RACE, AGE, COURT, CRIME**, numbers 1–14,035. This
  is the richest of the indexes, but it has no faces online.
- Also **NAID 6087807 "Index to Prisoners"**: 263 file units, 262 online (index-card JPG and PDF, cards before and
  after 1938; later cards add race, residence, crime and sentence). The cards are images and would need OCR.

### McNeil Island (NARA Seattle)
- **NAID 608846 "Prisoner Identification Photographs"**: **all 16 file units online**, about 5,300 JPGs. The file
  units are by inmate-number range with dates (#100–1699 for 1875–1906 has 812 images; then about 150 inmates and
  about 290 images per unit up to **#4194–4334 for 1922–23**; units #3611–3754 are not in the catalog). Each card
  is a **front and left-profile** photo. The back gives name, number, offence, sentence, places of arrest and
  conviction, sentence date, **age** and physical characteristics. Roughly 2.6k inmates.
- NAID 608858 "Prisoner Case Files": 1 file unit online (Robert Stroud). NAID 608034 "Records of Prisoners
  Received" (M1619, 1887–1951) is on Ancestry ($) only. NAID 24330417 "Inmate Index Cards" (1881–1981) and
  NAID 4576617 "Index to Prisoners" are not digitized. There is no online name index as data.

### Alcatraz (NARA San Francisco)
- **NAID 622809** "Comprehensive Case Files of Former Inmates…": 1,576 file units (about 1,550 men, 1934–63), of
  which **only 4 are online**. The file-unit scope notes there carry birth date, birthplace, father's and mother's
  names and death date and place, so the metadata model is excellent, but the size is tiny. Photos (NAID 6051631)
  and rap sheets (NAID 6050562) are not digitized.
- Not worth pursuing for a large face dataset.

## Bottom line
1. **M1490 passports are the big opportunity**: about 1M faces from 1915–25, all free and public domain on NARA's
   CDN, each tied to birth date and place, father, residence, occupation and a physical description. The cost is
   that we must OCR and index the forms ourselves. FamilySearch's index is off-limits for bulk use under its terms,
   and Ancestry/MyHeritage are paid.
2. **Leavenworth gives about 21.6k high-quality mug shots** (front and profile) with name and inmate number, and a
   free 40k-row name and number index. That is linkable to the census, but with weaker keys (name plus approximate
   age, which only the 931 digitized files give).
3. Atlanta has a rich index but no digitized faces. McNeil Island has a small digitized photo set (about 2.6k).
   Alcatraz is essentially undigitized.

## Status

- 2026-12-13: the owner emailed NARA (API key / access for M1490). Awaiting reply. Until then, image enumeration can use the public AWS catalog export (`s3://nara-national-archives-catalog`, no key) or the per-roll URL pattern above.
