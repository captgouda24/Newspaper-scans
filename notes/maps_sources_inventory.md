# Transport-network sources: quick inventory (maps workstream, 2026-12-05)

Written on branch `claude/maps` because `notes/infrastructure_sources.md` was not yet on `main`. When that note lands, merge the two.

**Test region:** Harrisburg, PA. It is the top provisional candidate in `data/raw/candidate_centers.txt`; the final pilot region is still pending `output/coverage/REPORT.md`.

**Labels:**
- "Verified" means fetched from this container.
- "Snippet" means only seen in a search result.

**Access from this container:**
- Reachable: archive.org, davidrumsey.com (LUNA JSON search and IIIF), annotations.allmaps.org (via curl), prd-tnm.s3.amazonaws.com, www2.census.gov, and tile.loc.gov downloads.
- loc.gov search rate-limits hard (HTTP 429 and a Cloudflare page), so search calls must be spaced out. Single item JSON calls work.
- Blocked (403): babel.hathitrust.org, catalog.hathitrust.org web pages, chroniclingamerica.loc.gov, geonames.usgs.gov. The HathiTrust volumes API worked through a web fetcher, not from a script here.

## Roads

### Maps
| Source | Years | Notes | Status |
|---|---|---|---|
| Clason, "Mileage map of the best roads of Pennsylvania" (Clason's Touring Atlas), [Rumsey 13359.019](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~368041~90135300) | 1926 (Clason road atlases ran 1923–31) | Legend gives four surface classes: concrete, hard surfaced, macadam & gravel, other thoroughfares. Mileage is printed between town circles. Covers PA, NJ, MD, DE and northern VA. 1:1,800,000; scan 8672×6398. | **Chosen for the worked example.** Downloaded; on HF. No Allmaps annotation. |
| AAA, "Pennsylvania main-traveled routes", [LoC 73693017](https://www.loc.gov/item/73693017/) | 1916–1924, annual (8 maps) | About 1:580,000. JP2 11337×7153. | Verified. **Best candidate for a yearly road series.** |
| LoC folders of PA road maps, unindexed: [1919–24](https://www.loc.gov/item/2022589287/), [1925–30](https://www.loc.gov/item/2022589288/), [1915](https://www.loc.gov/item/2022589292/) | 1915–1930 | 50 sheets in the 1919–24 folder. | Verified. Contents not yet itemized. |
| Rand McNally Auto Trails District 7 (PA, NJ, southern NY, DE, MD), [Rumsey 5028.041](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~201570~3000600) | 1924 (Auto Trails maps also exist for 1920) | Main auto roads with mileages. No surface classes in the legend. | **Has an Allmaps annotation (33 GCPs).** |
| Cram, Pennsylvania (Auto trails and commercial survey), [Rumsey 350314](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~350314~90117711) | 1920 | State highways and their numbers in red. | Thumbnail checked. |
| Hammond, Railroad & auto map of NY, NJ and PA, [LoC 2010592717](https://www.loc.gov/item/2010592717/) | ~1923 | Roads and rail on one sheet. | Verified. |
| PA State Highway Dept, 1911 Sproul Act map showing improved and unimproved highways | 1911 | Listed by the [PA State Archives](https://www.phmc.state.pa.us/BAH/dam/mg/ys/m11NumericalMapListing2.htm) (item 212). Low-resolution copies at [mapsofpa.com](https://mapsofpa.com/roadstate1.htm). Huntington Library has a ~1919 SHD map: [calisphere](https://calisphere.org/item/e9583edd2eef739cc0cfbac9bb9b111b/). | No high-resolution online scan found. |
| SHD county road map, Lancaster County, [LoC 84693086](https://www.loc.gov/item/84693086/) | 1912 | Includes township road-mileage tables. | Verified. Only county found online. |
| PennDOT historic transportation maps, [page](https://www.pa.gov/agencies/penndot/maps/historic-transportation-maps) | 1911– | PDFs listed by JavaScript. | Could not extract URLs. |
| National Highways Association, "Good Roads Everywhere" PA, [Rumsey 345971](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~345971~90113430) | 1915 | Shows **proposed** national highways only. | Not usable as network data. |
| USGS historical topos, 1:62,500 ([index CSV](https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/Metadata/historicaltopo.zip)) | 1895–1926 | 1,758 sheets within 150 mi of Harrisburg. Georeferenced GeoTIFFs (NAD27 polyconic). Reprints may not update roads. | Verified. Use for classical line geometry and hand checks. |

### Text: route guides
**Automobile Blue Book, Middle Atlantic volume (usually vol. 3).** These archive.org items have OCR text (`https://archive.org/download/<id>/<id>_djvu.txt`):

| Year | archive.org item |
|---|---|
| 1910 | [`baskes_gv1024_a92_1910_vol_3`](https://archive.org/details/baskes_gv1024_a92_1910_vol_3) |
| 1915 | [`case_gv1024_a92_1915_v_3`](https://archive.org/details/case_gv1024_a92_1915_v_3) |
| 1916 | [`baskes_gv1024_a92_1916_v_3`](https://archive.org/details/baskes_gv1024_a92_1916_v_3) |
| 1917 | [`case_gv1024_a92_1917_v_3`](https://archive.org/details/case_gv1024_a92_1917_v_3) |
| 1918 | [`automobileblueb01unkngoog`](https://archive.org/details/automobileblueb01unkngoog) |
| 1920 | [`case_gv1024_a92_1920_vol_3`](https://archive.org/details/case_gv1024_a92_1920_vol_3) |
| 1923 | [`automobilebluebo1923unse`](https://archive.org/details/automobilebluebo1923unse) |

HathiTrust has full-view copies that fill the gaps: 1906, 1908, 1912, 1914, 1921, 1922, 1924 (e.g. `pst.000052908446` for 1914 v.3). Hathi is not scriptable from here.

### County and state road statistics
- **OPR Bulletin 32,** *Public-road mileage, revenues, and expenditures in the United States in 1904* (1907): [`publicroadmileag32eldr`](https://archive.org/details/publicroadmileag32eldr). County tables; the OCR is noisy.
- **OPR Bulletin 41,** *Mileage and cost of public roads in the United States in 1909* (1912): [`mileagecostofpub41penn`](https://archive.org/details/mileagecostofpub41penn). PA county table of total and improved miles.
- **USDA Bulletin 386,** *Public road mileage and revenues in the Middle Atlantic States, 1914* (1916): [`publicroadmileag386unit`](https://archive.org/details/publicroadmileag386unit). Whether it has county detail is not yet checked.
- **USDA Bulletin 390,** *…in the United States, 1914*: [`publicroadmileag390unit`](https://archive.org/details/publicroadmileag390unit).
- **State motor-vehicle registrations 1900–1995,** FHWA MV-201: [pdf](https://www.fhwa.dot.gov/ohim/summary95/mv201.pdf).

## Steam railroads
- **Atack, US railroad GIS 1826–1911** ([downloads](https://my.vanderbilt.edu/jeremyatack/data-downloads/), [documentation](https://cdn.vanderbilt.edu/t2-my/my-prd/wp-content/uploads/sites/133/2021/02/Creating-Historical-Transportation-Shapefiles-RevisedFeb2021.pdf)).
  - The key field is `InOpBy`. After 1900 it takes essentially the values 1903 and 1911.
  - Downloaded; clipped to the region in `data/maps/atack_rr_harrisburg.gpkg`.
- **Rand McNally, Pennsylvania Eastern/Western Sections, Library Atlas 1912** ([Rumsey 2790.061](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308343~90078505)).
  - Railroads are numbered and keyed to a legend. Electric lines are drawn in red. No roads.
  - The same atlas has a "Pennsylvania Electric Lines" index page ([Rumsey 308354](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308354~90078494)).
  - Downloaded; on HF.
- **PA Dept of Internal Affairs railroad maps:**
  - 1895, [LoC 98688554](https://www.loc.gov/item/98688554/).
  - 1901, [Leventhal](https://collections.leventhalmap.org/search/commonwealth:4m90fd51h). Georeferenced, with an Allmaps annotation on the image ID.
  - 1904, 1908, 1910 and 1911 editions are catalog-only.
- **Post route maps of PA** (railroads plus mail routes and distances): Rumsey 1922 [E](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~321919~90091040) and [W](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~321920~90091038) sheets; LoC folders [1900–04](https://www.loc.gov/item/2022589308/), [1905–13](https://www.loc.gov/item/2022589309/), [1914–39](https://www.loc.gov/item/2022589310/).
- **Official Guide of the Railways:** HathiTrust full view, 1896–1930 with gaps (OCLC 6340864 and 1761061). Not scriptable from here. archive.org has only 1904 and 1910 excerpts.

## Electric interurbans
- **McGraw Electric Railway Manual / American Street Railway Investments,** archive.org OCR: e.g. [`mcgrawelectricr00jourgoog`](https://archive.org/details/mcgrawelectricr00jourgoog) (1905, which lists Harrisburg companies) and [`americanstreetr00unkngoog`](https://archive.org/details/americanstreetr00unkngoog) (1903).
- **McGraw 1913 company maps** at [UT Austin](https://maps.lib.utexas.edu/maps/mcgraw_electric.html).
- **Electric Railway Journal** volumes on archive.org, e.g. [`electricrailway351910newy`](https://archive.org/details/electricrailway351910newy).
- **Rand McNally 1912** red electric lines (above).
- **Hilton & Due:** lending-restricted only.

## Georeferencing control points found
- Allmaps annotations exist for Rumsey 5028.041 (RM Auto Trails 1924) and for the Leventhal 1901 PA railroad map.
- None was found for the Clason 1926 or RM 1912 sheets, or for any LoC PA map checked.
- Lookup method: compute `sha1(<IIIF id>)[:16]`, then GET `annotations.allmaps.org/images/<id>` or `/manifests/<id>`. Check the image ID as well as the manifest ID.

## Accuracy literature on machine map reading
- **Classical road extraction from USGS topos.** [Uhl, Leyk, Chiang & Knoblock 2022, CEUS](https://pmc.ncbi.nlm.nih.gov/articles/PMC9030764/) report precision/recall against manual labels: NY 1900 0.80/0.77; CA 1900 0.58/0.62; AL 1920 0.69/0.36. The best F1 in the paper is 0.95 (NY 1950).
- **Swiss Siegfried maps.** Jiao et al. 2021 report 96.7% completeness and 77.2% correctness (snippet).
- **Vision-language models.**
  - [MapBench](https://arxiv.org/abs/2503.14607): route-finding on map images. The path-quality score is well above optimal (GPT-4o around 2.1 against 1.0 optimal).
  - [MapEval](https://arxiv.org/abs/2501.00316): no model above 67%, and all trail humans by more than 20 points.
  - On historical maps, GPT-4V text-location error is reportedly above 300 px on 1000 px tiles ([arXiv 2312.17016](https://arxiv.org/abs/2312.17016), snippet).
  - Implication: let the model read text and symbols, and take locations from OCR boxes or the gazetteer, not from the model.

## Not found
- Any vector GIS of PA or US roads with surface type for 1900–1925.
- A 1926 US-route shapefile or NBER historical road data for this era.
- Any GIS of PA interurbans.
- High-resolution online scans of the PA State Highway Dept annual surface maps.
- Rumsey Georeferencer status for any map (the site sits behind Cloudflare).
- MapEval visual-subset numbers; mapKurator or MapText F1.
- County-level 1914 PA road mileage (not fully checked).
