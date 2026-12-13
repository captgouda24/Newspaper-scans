# Factory livestreams as production-floor footage (research notes, 2026-12-13)

From one web-research pass plus a reachability check from this container. Items marked (unverified) were not checked live.

## Reachability from the cloud container
live.bilibili.com, api.live.bilibili.com, live.douyin.com, live.kuaishou.com and youtube.com all return HTTP 200.
A Bilibili live-room keyword search (工厂, 流水线, 车间) works without login, but turns up only a handful of rooms, mostly
"factory-direct" sales hosts (quilts, jewellery, essential oils). Bilibili is not the main venue.

## What kinds of stream exist
- **源头工厂 / 产业带直播 (factory-direct, industrial cluster) on Douyin, Kuaishou, 1688 and Taobao:** dominant. A host sells in front
  of a working line or packing area; workers are background; the camera moves with the pitch.
- **厂二代 walking tours:** handheld tours of the floor.
- **直播带岗 recruitment streams:** short workshop tours (e.g. BYD and Lens Technology, Changsha), episodic.
- **无人直播 "unmanned" AI streams:** sold to factories, but they still centre a person.
- **24h 慢直播 (slow live):** in China mostly scenery or construction sites (Leishenshan hospital, 117 days). No documented 24/7
  production-line slow live found (absence unverified). Douyin punishes unattended or pre-recorded rooms: it acted on 170k+ in 2024.
- **Worker-run 流水线 streams:** none found from outside the apps; needs in-app search.

## Scale
Douyin: 23,500+ "interest industrial clusters", 1.5M+ small cluster merchants selling daily (Xinhua Dec 2025; gelonghui).
1688: over 1M source merchants, of which more than 600k are factories (unverified). No daily count of factory streams exists. Main clusters: Yiwu, Yongkang, Wuyi, Jinyun
(Zhejiang hardware); Shantou (toys, underwear); Nantong Dieshiqiao (home textiles); Qinghe (cashmere); Linyi (apparel).

## Finding and identifying streams
- **In-app search:** 工厂直播, 源头工厂, 车间, 流水线, 产线, 生产线实拍, 看厂, 直播带岗, plus cluster town names.
- **Third-party indexes:** 蝉妈妈, 飞瓜, 灰豚 (room history, sales, viewers; 飞瓜 has enterprise and region rankings). Whether they filter by company name is unverified.
- **Identifying the firm:** blue-V enterprise accounts show the certified company name; the 抖店 storefront links the business licence;
  1688 shops show the company name. This links to Qichacha or Tianyancha.

## Recording
- **ihmily/DouyinLiveRecorder** (GitHub, 11k stars): Douyin, Kuaishou, Bilibili, TikTok and 40+ platforms; FFmpeg; watches rooms
  and records automatically; cookie optional. Breaks periodically under Douyin's anti-bot controls.
- **Streamlink:** plugins for douyin and bilibili. **biliup:** a similar recorder.
- **WeChat Channels:** only via a local proxy that installs a root certificate. Fragile; avoid.
- **Replays:** Douyin replays are mostly private, so record live.

## Legal and data quality
- Platform terms forbid unauthorised downloading and scraping: research recording is grey, redistribution is not allowed.
- **PIPL Art. 27** allows processing of information lawfully made public "within a reasonable scope". Workers in a firm's sales stream were
  published by the firm, not by themselves: untested. Keep only derived, de-identified measures; don't export raw video.
- **Staging is widespread:** Xinhua checked 20 random "factory-direct" rooms and none readily showed a real factory. Looping stage conveyor
  belts sell for about RMB 1,500 and green-screen workshops are an industry. Verify each room (camera moves, real product flow,
  firm registration).

## Outside China
TikTok Shop live in Vietnam is mostly sellers, not floors. Bangladesh, Indonesia, India and Turkey: nothing documented. US, EU and Japan:
rare transparency webcams (Madeta via Angelcam; Rixcast). A cross-country comparison from organic livestreams is weak.

## Verdict and first step
Feasible inside China with heavy filtering; weak across countries. Sessions run 2–8 h, so 100 h means pooling rooms.
Pilot: find about 30 enterprise-verified rooms whose camera is fixed on workstations (Yiwu, Yongkang, Shantou, Nantong),
then record a week with DouyinLiveRecorder at nice 19 to measure the real fixed-camera hours per room.
