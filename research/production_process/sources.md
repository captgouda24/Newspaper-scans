# Seeing inside the factory: data sources for cross-country production-process comparison

Question: why are firms in some countries (US) more productive than in others (China, India)? The goal is to watch or read
what workers and machines actually do on the floor, ideally a bird's-eye view with every worker's activity at every moment.

Compiled 2026-12-13 from four parallel web-research passes. Items marked (unverified) were not checked against a live page.

## 1. Video and sensor datasets of industrial work

**Headline:** only Build AI's egocentric data shows real production at scale. Almost every academic dataset is staged in a lab,
often toy assembly. No open US or Chinese factory footage exists; no open real-plant overhead/CCTV footage exists.

| Rank | Dataset | Real or staged | View | Size | Where filmed | Labels | Access |
|---|---|---|---|---|---|---|---|
| 1 | Build AI Egocentric-100K (huggingface.co/datasets/builddotai/Egocentric-100K) | Real factories | Head-cam fisheye, 456x256 | 100,405 h, 2.0M clips, ~7 h/worker | Not on card; press says Indian factories | factory_id, worker_id only | Apache 2.0, gated |
| 2 | Build AI Egocentric-10K (builddotai/Egocentric-10K) | Real factories 001–085 | Head-cam 1080p | 10,000 h, 16.4 TB | Not on card (probably India) | IDs; eval set labels hand activity | Apache 2.0, gated |
| 3 | Build AI Egocentric-1M | Reportedly real | Head-cam | ~1M h | ? | ? | Only secondary blogs; existence unverified |
| 4 | World Archive Mono India Workplace sample (huggingface.co/WorldArchive/mono-india-workplace-sample) | Real (sewing, packing, weaving, auto body) | Head-cam | 9 clips, 48 min; full set commercial | India | Verb–noun actions, hand keypoints, boxes | CC BY-NC sample |
| 5 | Ego4D (ego4d-data.org) | Unscripted daily life, some trades | Head-cam | 3,670 h, 9 countries | Multi-country | Narrations | Licence agreement |
| 6 | IndEgo (FraunhoferIPK/IndEgo) | Semi-realistic industrial tasks | Aria + fixed | ~197 h + 97 h | Germany | Actions, mistakes, gaze | CC BY 4.0 |
| 7 | CarDA (arXiv 2409.17356) | Real car-door line | Multi-cam RGB-D + mocap | ? | ? | Actions, ergonomics | Release unconfirmed |
| 8 | OpenPack (open-pack.github.io) | Staged packing | Depth, IMU, scanner logs | 53.8 h | Japan | 10 ops / 16 sub-actions | Zenodo |
| — | Lab/toy: Assembly101, HA-ViD, IKEA ASM, ATTACH, InHARD, LARa, ENIGMA-51/360, MECCANO, IndustReal, OpenMarcie, HRI30 | Staged | Various | 6–513 h | Lab | Rich action labels | Mostly CC BY-NC |
| — | Delamare UWB worker tracking (IEEE DataPort 10.21227/wpxw-6v26) | Research line | UWB positions | 6 workers, 3 h | France | Positions | Free account |

Notes: Build AI footage was reportedly collected via Egolab.AI in Indian factories, with consent often obtained through
management (Scroll, The Wire, openDemocracy reporting): IRB issue. The lab datasets are useful mainly for an action
taxonomy and for training/validating an activity labeller. A real-plant overhead CCTV study exists (Midea appliance line,
arXiv 2403.09056) but data were not released.

## 2. Factory footage on the open web and in archives

| Rank | Source | Scale | Metadata | Continuous work? | Notes |
|---|---|---|---|---|---|
| 1 | Alibaba.com / 1688 / Made-in-China / Global Sources supplier factory videos | Tens of thousands of firms (estimate) | Firm name, address, product, capacity, headcount, equipment; links to registries | No, 1–3 min promo tours | Same template across China, Vietnam, India, Taiwan; good for automation, layout, staffing per line |
| 2 | "Process" YouTube channels (Mr. Process, ProcessX, Asian Process X, Factory Monster, South Asian clones) | ~20k–100k videos (estimate) | Often no firm name; country usually inferable | Long takes, no narration, still cut per step | Same product filmed in Korea/China/India/Pakistan; match via YouTube Data API |
| 3 | Chinese worker vlogs (流水线 vlog on Bilibili/Douyin/Kuaishou) and factory livestreams (工厂直播, 直播带岗) | Thousands of creators; many daily streams | City/sector, firm hidden | Yes, the only long unedited non-showcase footage | Ephemeral, anti-scraping, PIPL; some staged "factory owner" streams |
| 4 | Prelinger (Internet Archive), NARA (Ford films 1914–45), British Pathé (85k newsreels), BFI, NFB | ~9k PD films online + 85k newsreels | Date, place, industry | Edited | Supports 1950s US vs UK by industry |
| 5 | Gilbreth time-and-motion films (archive.org/details/OriginalFilm; Purdue digitizing 2026) | Small | US | Yes, continuous cycles | Gold standard for measurement, US only |
| 6 | Manufacturer/TV: Toyota virtual tour, Tesla, How It's Made (~1,600 segments, mostly Canada/US), Inside the Factory (UK), Insider | Hundreds–thousands | Good | Edited | Showcase plants only: frontier benchmark |

24/7 factory webcams: essentially none (a few Angelcam food plants).
Pitfalls: editing removes idle time, waiting and rework (where gaps live); showcase selection differs by country;
YouTube ToS forbids download, so rely on TDM exceptions, keep derived features, not video.

## 3. Written descriptions of production processes

| Rank | Source | What it gives | Access |
|---|---|---|---|
| 1 | Chinese EIA reports (环评报告书/表) | Process-flow diagram, main equipment list, raw materials, capacity, staffing and shifts (劳动定员及工作制度), per plant; possibly 100k+ plants since ~2015 (unverified) | Public PDFs scattered over provincial/city sites (e.g. mee.gov.cn); taken down after notice period: crawl soon, use Wayback |
| 1b | India PARIVESH EIAs / pre-feasibility reports; US Title V permits + statements of basis (EPA ECHO/FRS) | Same for heavy industry in India; process units and equipment in US | Public |
| 2 | Anglo-American Council on Productivity reports, 1948–52 | ~66 industry teams of British managers + unionists describing what US plants did differently (layout, handling, standardisation, manning, incentives) | No full-view scans found; physical copies (UW-Madison, Cornell Kheel, NYPL); HathiTrust search-only likely |
| 2b | Japan Productivity Center missions 1955–67 | 393 missions, 3,986 participants; 10-CD reproduction + spreadsheet at Univ. of Washington | Japanese |
| 2c | OEEC/EPA and US Technical Assistance missions | Giorcelli's Italian firms data (NBER w31959) | Scattered |
| 3 | NIESR matched-plant studies (Prais, Daly, Jones, Wagner; UK vs Germany vs NL, 1980s–90s); IMVP assembly-plant survey (Krafcik, MacDuffie); Harbour Report | Matched-plant descriptions of machinery, skills, set-up times; hours per vehicle | NIER articles; IMVP microdata confidential |
| 4 | Better Work (ILO) transparency portal; Fair Labor Association assessments; Open Supply Hub | Standardised plant-level labour compliance across countries; Open Supply Hub is a free sampling frame (API) | Public / microdata by agreement; Sedex, BSCI, QIMA audits not public |
| 5 | Trade journals: American Machinist, Iron Age, Textile World vs The Engineer | Detailed plant write-ups with layouts and machine tools | Pre-1929 full view on HathiTrust (unverified) |
| — | OSHA accident investigation narratives since 1984 | What the worker was doing on which machine | Bulk CSV (enforcedata.dol.gov) |
| — | Ethnographies: Burawoy (Manufacturing Consent; The Radiant Past, Hungary vs US machine shops), Pun Ngai, Lee Ching Kwan, Kamata | Deep, tiny samples | Books |
| — | Rostas (1948) | Mostly output-per-worker numbers | Paywalled |

## 4. Economics literature that looks inside the production process

Citations from the research agent's knowledge unless a link is given; check before citing.

**Classic cross-country:** Clark (1987, JEH, cotton mills: same machines, 4–6x differences in workers per machine);
Wolcott & Clark (1999, JEH, Indian mills); Bessen (2003, JEH, per-weaver payroll output at Lowell); Rostas (1948);
McKinsey Global Institute sector studies (Baily & Gersbach 1995 BPEA; Lewis 2004 *The Power of Productivity*): plant
visits and "productivity bridges", but the plant data were never released; Krafcik (1988) / Womack, Jones & Roos (1990) / MacDuffie
(1995) IMVP survey of ~70 assembly plants (proprietary); Harbour Report; *Made in America* (1989).

**Management:** World Management Survey (Bloom & Van Reenen 2007; data on registration); Bloom et al. (2013 QJE, India
textile RCT: weekly defects, inventory, breakdowns, 38 floor practices, photos; follow-up files at World Bank Microdata
catalog 3545); MOPS (US Census, restricted to Research Data Centers); China: Bloom et al. NBER w24760, CEP DP 1553, China
Employer-Employee Survey.

**Shop-floor microdata:** Adhvaryu, Kala & Nyshadham (Shahi Exports: hourly line output against standard allowed minutes,
the time-and-motion standard for each operation, via Good Business Lab partnership); Macchiavello, Menzel, Rabbani & Woodruff (Bangladesh lines);
Atkin et al. (2017 QJE, soccer balls; 2017 QJE, Egyptian rugs); Hamilton, Nickerson & Owan (2003); Ichniowski, Shaw &
Prennushi (1997); Bartel, Ichniowski & Shaw (2007, setup and run times in valve plants); Syverson (2004); Levitt, List & Syverson
(2013, every defect at every station); Mas & Moretti (2009); Bandiera, Prat, Hansen & Sadun (2020, 15-minute CEO time
use); Kelley, Lane & Schönholzer (2024, GPS monitoring); Bernstein (2012, observation in a Chinese factory).

**Know-how vs capital:** Giorcelli (2019 AER, US Productivity Program trips by Italian managers: public data at
openICPSR 113184); Bianchi & Giorcelli (2022 JPE, Training Within Industry); Giorcelli & Li (Sino-Soviet plant
transfers to China, the most China-relevant).

**Video/CV:** no economics paper measures worker tasks from factory video yet. Engineering analogues exist
(PLOS ONE 2022, doi 10.1371/journal.pone.0267457). Svanberg et al. (2024) "Beyond AI Exposure"; MET classroom video
(Kane & Staiger) is the closest economics precedent. Framing: Dell & Rambachan, NBER w35744.

**The gap:** no study puts complete action-level records of every worker in matched plants in different countries side by side
and breaks a gap down into idle time, walking and handling, rework, setup or changeover, line imbalance and pace.

## 5. Synthesis: where to start

1. **Build AI Egocentric-10K / 100K** (Hugging Face, gated, Apache 2.0): the only large real-production footage. Label it
   with a vision-language model using an action taxonomy from IndEgo / OpenPack / Assembly101, and measure share of time
   working, idle, waiting, searching, handling and rework, per worker and plant. Ask Build AI for plant country,
   industry and product. Mostly India, so it gives within-country, across-plant comparison first. Consent/IRB caveat.
2. **Supplier factory videos (Alibaba/1688/Made-in-China/Global Sources)** for a cross-section across countries of automation,
   layout and headcount per line, linked to firm IDs. Open Supply Hub as a sampling frame.
3. **Process YouTube channels**: the same product filmed in Korea, China, India and Pakistan; match by product keyword.
4. **Chinese EIA reports** (and India PARIVESH, US Title V) for written process flow, equipment and staffing per plant at
   scale. The files are taken down after the notice period, so crawl early.
5. **Historical:** AACP 1948–52 reports + Prelinger/NARA/Pathé film + Giorcelli's data: a US vs UK/Italy/Japan
   comparison of the 1950s where the "know-how" story is already established.
6. **Validation:** use the Gilbreth films, worker vlogs and Chinese livestreams (long unedited takes) and garment
   standard-minute data to check that machine-labelled time use matches known standards.

Main pitfalls: edited footage drops the idle time where gaps live; plants that film themselves are showcases, with
selection that differs by country; YouTube/Chinese platform terms and personal-data laws (keep derived features, not video).
