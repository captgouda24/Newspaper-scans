# Newspaper archive outreach: to-do checklist (2026-12-08)

This checklist comes from the survey in [`state_newspaper_archives.md`](state_newspaper_archives.md). Tick boxes
as you go and note the date and the reply. Contacts marked ✔ were seen on an official or directory page on
2026-12-08. Contacts marked ? are unconfirmed: check the linked page before sending.

## A. Emails asking for data or permission (owner sends)

### Kansas, Nebraska, Iowa (do first)
- [ ] **State Historical Society of Iowa (SHSI).** It owns the digital images Advantage made from its film (2017
  deal). Ask for page images plus any OCR of 1870–1920 Iowa papers, or written approval for Advantage to deliver
  them.
  - ✔ history.research@das.iowa.gov ([page](https://history.iowa.gov/contact-us); the address moved from @iowa.gov
    in May 2026), phone 515-281-6200.
- [ ] **Advantage Archives** (Cedar Rapids). Copy it on the SHSI request, and ask what a delivery would take
  (format, cost, whether the PDFs carry OCR text).
  - ? larry@advantagearchives.com (sales; [MNHS directory](https://www.mnhs.org/preservation/directory/2995), may be
    out of date), phone 855-303-2727. The address info@AdvantageArchives.com could not be confirmed.
- [ ] **Kansas Historical Society (KSHS).** The Kansas papers on Newspapers.com, 1854–1923. Ask whether research
  data access, a Newspapers.com research licence, or a copy of the KSHS digital files is possible; otherwise ask
  about microfilm loans.
  - ✔ KSHS.reference@ks.gov, 785-272-8681 ext. 117 ([page](https://www.kansashistory.gov/p/ask-a-research-question/10096)).
  - Interlibrary loan: kshs.ill@ks.gov.
  - Name to ask for: the State Archives Division director.
- [ ] **History Nebraska.** Ask for help with the Advantage library sites (Cass County, Adams Community Archives,
  Seward) and about its Newspapers.com titles.
  - ? Contact form on [history.nebraska.gov](https://history.nebraska.gov/collections/nebraska-newspapers-online).
- [ ] **Nebraska Advantage rights holders.** Write to the three big sites directly, or through History Nebraska:
  Cass County, the Adams/Gage "hometown" archive, and Seward Memorial Library.
  - ? Find the contacts on each site's home page.

### Plains and West
- [ ] **UNT: Portal to Texas History and Gateway to Oklahoma History.** Tell them about a sampled,
  rate-limited research fetch (1 request per 3 s, the monthly sample only). Say plainly that the work is
  LLM-assisted, because robots.txt blocks `ClaudeBot`, and ask whether they are fine with it or prefer a bulk
  export.
  - ✔ Newspapers: Ana Krahmer, ana.krahmer@unt.edu, 940-565-3367 ([contact](https://texashistory.unt.edu/about/portal/contact/)).
  - The API page names Mark Phillips for machine access (no email given); ask Ana Krahmer to forward.
  - Oklahoma: copy the Oklahoma Historical Society.
- [ ] **State Historical Society of North Dakota.** Its whole collection (1.4M+ pages) is an Advantage site. Same
  ask as SHSI.
  - ? Contact via [history.nd.gov](https://history.nd.gov/archives/whatnewspapers.html).
- [ ] **Colorado State Library** (Colorado Historic Newspapers). Their terms require written permission.
  - ? Contact via [coloradohistoricnewspapers.org](https://www.coloradohistoricnewspapers.org).
- [ ] **University of Utah, Marriott Library** (Utah Digital Newspapers). Ask about an API or a bulk export.
  - ? Contact via [newspapers.lib.utah.edu](https://newspapers.lib.utah.edu).

### Great Lakes and Minnesota
- [ ] **Illinois Digital Newspaper Collections.** Ask for bulk or whitelisted access.
  - ? idnc@library.illinois.edu (seen only in a search result).
- [ ] **Minnesota Historical Society** (Digital Newspaper Hub; robots.txt disallows everything).
  - ? newspapers@mnhs.org.
- [ ] **Indiana State Library** (Hoosier State Chronicles).
  - ? dpleiss@library.in.gov.
- [ ] **Central Michigan University, Clarke Library** (Digital Michigan Newspapers).
  - ? DigMichNews@cmich.edu.

### Cross-state
- [ ] **Internet Archive.** Ask what status the hidden `newspaperarchive` collection has for research use
  (188 Midwest and Texas dailies).
  - ? info@archive.org.

## B. Courtesy notes (open sources, no permission needed, but good form)
- [ ] **Ohio History Connection** (Ohio Memory): tell them we will use the CONTENTdm API at 1 request per second or
  slower.
- [ ] **UNL Nebraska Newspapers** and **University of Oregon** (Historic Oregon Newspapers): tell them we will fetch
  page by page from Open ONI, not from `/data/`.

## C. Pipeline work (sessions can do these now, without waiting for replies)
- [ ] Add UNL Nebraska as a source: the CA fetcher with a new base URL, skipping LCCNs CA already has (about 6 new
  towns).
- [ ] Build an Ohio Memory adapter: CONTENTdm API, IIIF images, OCR from the `full` field (about 20 Ohio towns not
  in CA).
- [ ] Build a UNT/OHS adapter (Texas and Oklahoma), but only run it after the UNT reply.
- [ ] Add Oregon (Open ONI), low priority.
- [ ] Check each site's terms before uploading **page images** from any non-LoC source to the public HF dataset
  (`DATA_STORAGE.md`). Price transcriptions are our own output.

## D. Email template (adapt per recipient)

> Subject: Research access to digitized [State] newspapers, 1870–1920
>
> Dear [Name],
>
> I am [name, position, institution]. I lead a research project measuring local farm prices across US towns,
> 1870–1920, using the "local markets" columns of small-town newspapers. So far we use Chronicling America; your
> collection covers many towns it lacks ([examples]).
>
> We would like to read about one issue per paper per month for 1870–1920 (public-domain material only). We
> extract only the price tables, and we will cite your collection in all outputs. Could you tell us whether:
> (1) you could provide page images and OCR text for these years as a bulk transfer (we can supply drives or
> cover costs), or
> (2) you would permit a slow, rate-limited automated fetch (we would follow any limits you set)?
>
> The reading is assisted by AI models; nothing is used to train models. Happy to talk by phone.
>
> Best regards, [signature]

Log the replies here (date, who, answer).
