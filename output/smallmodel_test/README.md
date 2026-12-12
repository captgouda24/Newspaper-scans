# Small-model pipeline test (2026-12-07, one night)

Question: can the queue's task types be done by small open models on a rented or local GPU, with no Claude worker reading
the images, and how close does the output come to what collaborators (Opus) have already submitted?

Everything here is research on a local branch (`claude/small-model-pipeline`). Nothing was submitted to the queue, pushed,
or uploaded. The project rule "frontier models only" still stands; this output is not cleared for use.

## Short answer

| Task type | Result | Verdict |
|---|---|---|
| `dun_refbook_pages` | Two small fine-tuned readers (GLM-OCR 0.9B and OvisOCR3 0.8B), merged line by line, plus a rule for towns that follows the page layout. **Firm lines:** passes the project's calibration test; 98.0% and 98.8% of full rows equal to collaborators' on two held-out tasks; on 40 random rows from Kansas pages it had never seen, 40/40 ratings and 39/40 names were right against the scan. **Towns:** right on 98–99.6% of 14,628 rows in five tasks, judged against the scans, where the collaborators' own rows are right on about 85–86%. About $0.005 of GPU rent per task against about $4.30. | **Better than the current method on towns, close to it on firm lines, about a thousand times cheaper.** Validated on the 1905 and 1910 editions only. |
| `market_local` | OCR (GLM-OCR), then a 27B open model turning the OCR text into rows: on 119 held-out issues it finds 73% of collaborators' price rows, and 65% of the rows it writes are right. A rule-only parser does worse (61% and 45%). | Partly. Reading is good (94% of prices are in the OCR text); finding every report and deciding what counts is not solved. |
| `ads_page` | Prices only, from page OCR text: a 27B open model finds 75% of collaborators' prices with 91% right (Opus on OCR text: 89% and 83%). Full ad records on the four test pages: 87% of hand-labelled ads found, but only 39% of reference prices reproduced, and the runs are not stable. | Not doable with this design. |

## Update 2026-12-10: which card to rent, the processor bottleneck, and new editions

### Rented cards (Vast.ai, whole pipeline, real tasks from the coordinator, full pages of about 3,000 rows)

| Card and host processor | Software | One task | Rent | Rent per task |
|---|---|---|---|---|
| RTX 5060 Ti 16 GB, EPYC 7352 | vLLM (worker 0.3.5 + flags now in 0.3.6) | 1 min 33 s – 1 min 44 s | $0.08/h | $0.0022 |
| RTX 4090, Ryzen 9 5900X | vLLM (fine-tune check, crops cut elsewhere) | 33 s | $0.42/h | $0.0038 |
| RTX 4090, i5-11400F | vLLM (worker 0.3.5, hand-set shares) | 29–54 s | $0.42/h | $0.003–0.006 |
| RTX 3090, EPYC 7543 (128 threads, heavily shared) | vLLM (worker 0.3.7) | 1 min 15 s – 1 min 22 s | $0.20/h | $0.0044 |
| RTX 4090, Ryzen 9 5900X | llama.cpp, patched server (worker 0.3.6) | 1 min 23 s – 1 min 25 s | $0.42/h | $0.0097 |
| RTX 5070 Ti 16 GB, i5-14600KF | llama.cpp, stock (0.3.5) | 2 min 12 s – 2 min 17 s | $0.17/h | $0.0064 |
| RTX 4090, i5-11400F | llama.cpp, stock (0.3.5) | 2 min 31 s – 2 min 44 s | $0.42/h | $0.018 |
| RTX 3080 10 GB, Xeon E3-1231 v3 | llama.cpp, patched server | 3 min 8 s | $0.14/h | $0.0074 |
| RTX 3080 10 GB, Xeon E3-1231 v3 | llama.cpp, stock (0.3.5) | 4 min 8 s | $0.14/h | $0.0098 |
| RTX 3090, EPYC 7452 (128 threads, throttled) | llama.cpp, stock (0.3.5) | 3 min 45 s | $0.20/h | $0.012 |

- **Rent the cheapest 16 GB card and run vLLM on it.** The RTX 5060 Ti at $0.08 an hour was the cheapest per task by a
  factor of two, with the card 99% busy on an old server processor. An edition of about 660 tasks is about $1.50 and
  18 hours on one such card; several cards divide the time.
- **For speed, a 4090 with vLLM**: about three times the 5060 Ti's throughput for five times the rent.
- A 5090 was not tried. One test per configuration, different pages, hosts and times of day: read differences under
  about 20% as noise.
- vLLM needs about 5 GB a server, so three fit in 16 GB with the context halved to 4,096 tokens and the cache at 8 bits
  (the longest request is about 3,200 tokens). They do not fit in 10 or 12 GB.

### Why llama.cpp was slow, and the fix

Under llama.cpp the card sat at 19–28% busy on fast cards and task time followed the host's processor. Cause: our requests
ask for token probabilities (the review list is built from them), and llama.cpp's server then does this on its one main
thread for every generated token of every request: copy the whole vocabulary into an array, sort it, and call `expf` once
per token id. OvisOCR3's vocabulary has 248,320 entries (GLM-OCR: 59,392), so that is about 1.2 ms a token.
- `nd/worker/llama-patches/b13070-server-fast-logprobs.patch` computes the same numbers in three vectorised passes
  (0.18 ms; largest difference from the stock result 1e-5 over 16,512 checks).
- Twelve crops on the Xeon E3 host, OvisOCR3: 42.2 s stock, 24.1–26.2 s patched, 20.9 s with probabilities off.
  GLM-OCR: 23.7 s, 18.6 s, 18.7 s.
- Asking for one alternative per token instead of the default 20, and telling the sampler to keep only the top token,
  made no measurable difference; the first is in `ocr_api.py` anyway.
- The Linux installer now swaps in the patched server library (CUDA build; checksum-verified; the stock file is kept).
  Windows needs its own build of the same patch: the one on the Radeon test machine was made there and is not packaged.
- First attempt, for the record: a version that only avoided the sort but called `exp` in double precision was slower
  than stock. The exponential is the cost, not the sort.

### Two faults that only many-core rented hosts showed (fixed in worker 0.3.7)

- A 128-thread host with a limit of 1,536 processes killed the third vLLM server while it compiled a kernel, and then
  hung the stretch: the city-heading script alone had 1,028 threads, because its OCR library starts a thread per core
  for each of three networks in each of four jobs. Thread counts are now capped everywhere (model servers, run scripts,
  the OCR library). The same host then ran normally with 463 processes.
- The local API key was random URL-safe text; one that began with a dash was read as an option by `dun_run.py` and the
  stretch failed three times. Keys are hexadecimal now.

### New editions

See `nd/EDITIONS.md`. In short: with no retraining the readers reproduce 96.9–98.9% of Claude Opus's rows on four
January 1913 tasks; on January 1920 they dropped to 95.4–97.1% (rating codes about 98%), and fine-tuning both on six
Opus-labelled 1920 tasks (15 minutes on a rented 4090) brought the two held-out tasks to 97.9% and 98.5% (rating codes
99.5–99.7%) without losing anything on 1905, 1910 or 1913. The new readers are staged on the coordinator as
`ft_glm_dun_v2` and `ft_ovis_dun_v2`; `nd/server/tools/use_models.py` switches to them.

## Update, same day: Dun towns solved by page layout, two readers merged

This section supersedes "Towns are the weak point" further down, which is kept as the record of the first attempt.

### What changed
- **`dun_merge.py`**: the two fine-tuned readers are merged crop by crop. Where they differ on a firm line, the more confident reading is kept and the other is recorded in an `X|` note (these lines are the review list, about 2–4% of lines). A town heading that only the second reader saw is added: GLM-OCR tends to drop a heading that sits directly under a full-width rule, and OvisOCR3 does not.
- **`dun_city_headings.py`**: full-width city headings are found on a 16% overview of the spread (local OCR finds the large type; a sharper strip is read by GLM-OCR as released). It found all five on the test spreads (Burlington, Cedar Rapids, Council Bluffs, Davenport, Cairo) and Leavenworth on a fresh Kansas spread.
- **`dun_towns.py`**: names the town at the top of every column and at every band from the page layout, then `build_rows.py` carries it. A page is a stack of full-width blocks, each either a run of small towns read down the five columns in turn, or one city. No town index, no tesseract.

### Towns, judged against the scans
Five tasks (1910 Iowa images 295–300, 1905 Illinois images 155–156 and 197–198), 14,628 rows aligned with the collaborators' rows.

| | Rows |
|---|---|
| Pipeline and collaborator give the same town | 12,411 (84.8%) |
| They differ | 2,217, in 120 blocks |
| ... of which I checked against the page image: pipeline right | 1,970 |
| ... pipeline wrong | 52 |
| ... not checked (blocks under 8 rows, and one of 9) | 195 |

- If the agreed rows are right, the pipeline's towns are right on 98.3% of rows at worst (all unchecked rows wrong) and 99.6% at best; the collaborators' on 85.0% to 86.4%.
- What the collaborators' rows get wrong, from the scans: city blocks labelled with a neighbouring small town (the whole of Cedar Rapids on image 297 right, about 490 rows, as Center Junction, Center Point and Centerville; Clinton as Climbing Hill, 242 rows; Cairo as Camden and Campbell Hill; Oak Park as "Oakmund", 293 rows), the top of a column given the wrong carried town (Bedford on five columns of image 295), and rows left "(continued from previous page)" (Boone, 181 rows; Colfax, 38).
- What the pipeline gets wrong: one heading neither reader saw (Clarence, 27 rows) and one misread town name ("CNEIDA" for Oneida, 25 rows).
- This is my own reading of the page images, one block at a time, and I could see both answers. The town logic was also written while looking at these same spreads, so it is not a blind test. `dun_towns.py` prints an alphabetical-order alarm when a town heading goes backwards, which caught two misread headings on fresh pages.

### Firm lines with the two readers merged
| Pages | Full rows equal to the collaborator's, GLM-OCR alone | Two readers merged |
|---|---|---|
| 1910, images 299–300 (held out) | 97.3% | 98.0% |
| 1905, images 197–198 (held out) | 98.3% | 98.8% |

### Pages from a state never trained on (Kansas, 1910, images 339–341)
- 4,512 rows, no hard errors from `build_rows.py`, 2.3% of lines on the review list.
- 40 rows drawn at random, each checked by me against its line on the scan: capital and credit codes 40 of 40, trades 40 of 40, firm names 39 of 40 ("Stovenson" for Stevenson).
- On the Leavenworth page the second reader supplied three town headings (Lebanon, Leona, Le Roy) that the first had dropped under the rule; the town runs on all six page sides are in alphabetical order apart from two flagged misreadings. I did not check these towns block by block against the scans.

### Speed and cost with two readers
On one rented RTX PRO 4000 (24 GB, $0.21 an hour) serving both readers: GLM-OCR 1.3 crops a second, OvisOCR3 2.9. A 60-crop task is about 70 seconds of GPU, about $0.005.

### Speed on blazar, measured after it came back (evening of 2026-12-07)
Blazar recovered on its own once the training run died (no reboot). Timings below are the 120 held-out crops (two tasks,
6,180 reference firm lines), reading only; "full rows" is the share of collaborators' firm lines the reader reproduces
exactly (name, trade, both rating codes), from `scripts/smallmodel/dun_speed_score.py`. Raw log:
`dun/speed_blazar/results.txt`. Image variants: `scripts/smallmodel/dun_speed_prep.py`.

Why GLM-OCR is slow here: memory bandwidth. Generated tokens per second barely rise past 16 crops in flight (352 at 4,
843 at 16, about 1,050 at 50), the chip draws about 36 W while generating, and each step re-reads 64 KB of stored
context per token (OvisOCR3: 12 KB).

GLM-OCR alone:

| Variant | Seconds for 120 crops | Full rows |
|---|---|---|
| Full crops (baseline) | 215 | 97.4% |
| Each crop cut in 2 at a gap between lines | 139 | 97.1% |
| Cut in 3 | 117 | 96.3% |
| Shrunk to 85% | 156 | 97.2% |
| Shrunk to 70% | 113 | 94.8% |
| Shrunk to 55% | 89 | 82.3% |
| Cut in 2 and shrunk to 85% | 106 | 96.8% |
| 8-bit context cache (`--kv-cache-dtype fp8`), full crops | 137 | 97.3% |
| 8-bit cache, cut in 2 | 103 | 97.1% |
| 8-bit cache, cut in 2, shrunk to 85% | 78 | 96.5% |

Both readers at once (what a real run does):

| Setup | Seconds per task | OvisOCR3 full rows |
|---|---|---|
| Before: both on full crops, normal cache | 160–168 | 96.2% |
| GLM-OCR 8-bit cache and 2 pieces; OvisOCR3 full crops | 96 | 96.2% |
| GLM-OCR 8-bit cache; both on 2 pieces | 91 | 97.1% |

- The 8-bit cache needs `CUDA_HOME=/usr/local/cuda-13.0` and that folder's `bin` on `PATH` when the server starts, so it
  can build its kernel. OvisOCR3 hangs with the 8-bit cache on this machine; it stays on the normal one.
- 128 crops in flight instead of 64 gained nothing (98 s against 103 s).
- Wired into `dun_pipeline.py` (`--pieces 2`, `--second-model`, `--second-url`): one command now cuts the crops for the
  first reader, runs both readers at once, merges them and builds the rows. Pieces overlap by about eight printed lines
  (`dun_split.py`); without the overlap GLM-OCR missed the mark for a city block that began two lines below a cut, and
  town agreement on the 1910 held-out task fell from 98.5% to 88%. OvisOCR3 stays on whole crops: on a half crop with a
  full-width rule near its top it sometimes stopped after two lines.
- Whole pipeline, held-out tasks, against collaborators' rows (`dun_agree.py`), same servers:

  | Task | Crops | Full rows | Town | Hard errors |
  |---|---|---|---|---|
  | 1910, images 299–300 | whole | 98.0% | 98.5% | 0 |
  | 1910, images 299–300 | first reader on 2 pieces | 98.0% | 98.5% | 1 |
  | 1905, images 197–198 | whole | 98.8% | 85.7% | 5 |
  | 1905, images 197–198 | first reader on 2 pieces | 98.6% | 85.7% | 3 |

  (The 1905 town figure is low because the collaborator's towns are wrong there; see the town adjudication above.)
- The 8-bit cache stalled once with the default kernel (FlashInfer): 33 requests in flight, nothing generated for eight
  minutes. With `--attention-backend TRITON_ATTN` it has the same speed and accuracy (137 s and 97.4% on whole crops, 104 s
  and 97.2% on 2 pieces) and has not stalled so far.
- OvisOCR3 also runs with the 8-bit cache on the `TRITON_ATTN` kernel (it hung only with FlashInfer): 146 s against 166 s
  for 120 whole crops next to GLM-OCR, same accuracy. Both readers together: about 90 s a task.

### End to end, from download to rows (`dun_run.py`)
`scripts/smallmodel/dun_run.py` takes a stretch of consecutive spreads and does everything: crops, city headings, both
readers, merge, towns, rows, review list, carrying the town from one task into the next.

- **Downloads are no longer the limit.** `dun_crops_local.py` fetches each spread's archive file once (about 4 MB, under
  a second) and cuts the 30 crops here, instead of 31 requests to the image server at 2 to 12 seconds each. Crop
  positions match `crops.py` within 2 pixels and the held-out result is the same (98.1% full rows, 98.5% towns). 20
  spreads took 29 s. The archive server stalls on an occasional file; the script gives up after 40 s and takes the
  spread from the image server.
- **City headings:** strips are now read 16 at a time and cut from the archive file: 100 s for 20 spreads, down from
  more than 7 minutes. (A later change works on 4 spreads at once; not timed yet.)
- **Trial:** ten fresh tasks, January 1910 images 331 to 350 (Kansas, never seen in training), run from this machine
  against the readers on blazar. Outputs: `dun/e2e_kansas_1910/`.

  | | |
  |---|---|
  | Reading, merge, towns and rows | 101 s a task on average (103 to 116 s for full tasks) |
  | Crops and city headings | 13 s a task |
  | Whole thing | about 113 s a task, about 760 tasks a day on blazar |
  | Rows written | 24,852 from eight full tasks, one part-filled, one with no listings |
  | Hard errors from the project's checks | 1 to 4 a task on the eight full tasks (27 in all, 11 of them on the part-filled task) |
  | Lines on the review list | 2.2% to 4.3% on the full tasks |

  No reference exists for these pages, so this trial measures speed and the built-in checks, not accuracy. Town runs
  are alphabetical on the first task; I did not check the others. The last task (images 349 to 350) has no firm
  listings: the second reader said so, the merge took its word, and the task wrote 0 rows in 46 s.
- **Accuracy check by eye on this trial:** 40 rows drawn at random from the task of images 341 to 342, each compared
  with its line on the scan: firm name, trade and both rating codes right on all 40. Towns were not part of this check.
- **Second trial, 1905:** ten fresh tasks, January 1905 images 201 to 220 (end of Illinois, front matter, start of
  Indiana), with the 8-bit cache on both readers. Outputs: `dun/e2e_1905/` (`run_log.jsonl` is the first pass, before
  the guard below; the rows are after it).
  - Speed: 94 to 106 s for the seven full tasks, 45 to 59 s for the three with no firm listings; crops 65 s and city
    headings 126 s for the 20 spreads. About 107 s a task all in.
  - It exposed a failure the held-out tasks had not shown: GLM-OCR sometimes loops. In the middle of one normal crop it
    wrote "F|||||cont" 91 times and lost the real lines (190 hard errors on that task); on the front-matter pages both
    readers wrote junk and one task produced no rows file at all.
  - Fix, in `dun_merge.py`: a reading with a loop (one line five times in a row) or four or more nameless or malformed
    lines is dropped for that crop and the other reader's text is used alone, with a note that puts the crop on the review
    list; if both are bad the crop is written as "no listings" with a note. After rebuilding from the saved readings:
    the looped task gives 3,088 rows with 8 hard errors and 4.3% of lines flagged; the three front-matter tasks give 0
    rows; the seven full tasks have 2 to 25 hard errors each (the 25 are on the first Indiana pages, where a table of
    towns and collection cities was read as firm lines and every line was flagged). The two held-out tasks come out
    byte-for-byte the same with the guard.
  - The loop on the normal crop came from the cut: the same crop sent whole is read cleanly (56 lines, no loop), its
    top half loops every time. `dun_pipeline.py` now reads a crop again whole when its joined pieces show a loop; tested
    on that crop (0 hard errors on its column afterwards). Not yet re-run over a whole stretch.
  - Hard errors here are the project's own checks firing; each one is a line someone has to look at. I did not check
    these rows against the scans.
- At that rate blazar alone needs about 22 days for the whole queue, and about 37 hours for 1905 and 1910.

### Who is right where the pipeline and the collaborator differ (blind judges, final setup)
All 99 rows of the two held-out tasks where firm name or a rating code differs (`dun_agree.py --show`), 5,876 rows in all.
- 18 are not reading differences: the same characters split differently between name and trade (banks with their
  proprietor), or GLM-OCR writing "&amp;" for "&" (now fixed in `dun_pipeline.py` and `dun_merge.py`). Three of the 18
  are real pipeline slips that this first sort filed wrongly (a rating put in the trade field, a trade run into the name,
  one credit code 3 against 3½).
- The other 81 went to four Claude Opus judges, each shown the scan line and the two readings in random order without
  being told which was which (`dun/disagreements/resolved.json`):

  | | Rows |
  |---|---|
  | Collaborator matches the print | 39 |
  | Pipeline matches the print | 28 |
  | Cannot tell from the scan | 14 |

- Rating codes: the pipeline was wrong on 7 rows and the collaborator on 2. Three of the pipeline's seven are one
  fault: a trade that wraps to a second line, where it dropped the wrapped part and the ratings with it.
- Names: collaborator right 32, pipeline right 26, 14 undecided. Both sides make the same kinds of slip: one letter in
  worn type (u/n, O/C, e/o, v/y) and "corrections" toward the commoner spelling (the pipeline wrote Southern, Julius and
  Connelly where the print has Soutern, Julis and Connely; collaborators wrote Girard for Giraud and Marteus-type
  readings the other way).
- So on these pages the pipeline's true error is about 0.7% to 0.9% of rows and the collaborators' about 0.5% to 0.7%:
  about a third of the "disagreement" is the reference being wrong.
- Of the 39 rows where the pipeline was wrong, 16 were already on its review list; of the 28 where it was right, 2 were.
- **Human look (the owner, blind, 2026-12-08)** at the 14 undecided rows, the 4 low-confidence ones and the credit-code
  row filed wrongly (`dun/disagreements/human.json`): pipeline right on 7, collaborator on 6, neither on 1, cannot tell
  on 4. Where the judges had given a low-confidence verdict and the owner decided, the owner agreed (3 of 3). The row
  never shown ("Mill r & Beals") is a plain pipeline error.
- **Final count over the 81 rows:** collaborator right 44, pipeline right 32, neither 1, cannot tell 4. The extra
  credit-code row (Link & Nelson, 3½ against the collaborator's 3) went to the pipeline.

### Unlimited-OCR-2 (Baidu, 3.3B, MIT), tried the same evening
- As released, on the six gold crops, with the same rule parser as the other untrained readers: 71% of lines found,
  57% of firm names, 42% and 38% of the two rating codes. GLM-OCR as released got 97%, 95%, 96% and 97%; OvisOCR3 95%
  and 85% on the first two. Its output format varied from crop to crop (tagged blocks with positions on some, plain
  lines on others, "3%" for "3½" on one). Raw output: `dun/unlimited_ocr2/`.
- Speed on blazar with its own server (SGLang, the wheel shipped with the model), alone on the chip, 30 requests in
  flight: 60 whole crops in 173 s, about 1,100 generated tokens a second, and 1,835 tokens a crop because it writes a
  position box for every line. GLM-OCR with the 8-bit cache writes about 1,900 tokens a second and needs 1,060 a crop.
- So it is neither more accurate as released nor faster here. Fine-tuning might change the first (OvisOCR3 was also poor
  before fine-tuning), but with no speed advantage on this machine I did not spend the six or more hours a 3.3B
  fine-tune would take. Its headline results are for long multi-page documents, which is not this task.

### Running the readers with llama.cpp (for Windows and non-NVIDIA cards)
Both fine-tuned readers convert to llama.cpp's format (`convert_hf_to_gguf.py`, 8-bit; the GLM-OCR fine-tune needs
`num_nextn_predict_layers` set to 0 in a copy of its config because the fine-tune did not keep that head, OvisOCR3 needs
`--no-mtp`). Same 120 held-out crops, `llama-server` with 8 slots on blazar (CUDA build):

| Reader | Full rows under vLLM | Full rows under llama.cpp | Seconds for 120 whole crops (vLLM / llama.cpp) |
|---|---|---|---|
| GLM-OCR fine-tune | 97.4% | 97.4% | 137 / 317 |
| OvisOCR3 fine-tune | 96.4% | 96.3% | 146 / 283 |

Accuracy is unchanged; llama.cpp is about half as fast here. Line confidence (`logprobs`) works the same way.

### Package for volunteers: `nd/`
`nd/SPEC.md` describes it. `nd/server/` is a small coordinator (FastAPI, SQLite) that hands out chains of tasks to
invited workers and stores what they send back; `nd/worker/` is the client with one-command installers for Linux
(`install.sh`, vLLM backend) and Windows (`install.ps1`, llama.cpp Vulkan backend). Deployed 2026-12-08 at
nd.tteles.dev on the owner's own server with the 1905 and 1910 tasks loaded (1,177 tasks, 138 chains). It stores
results only; nothing goes to the project's queue from it.

Measured on volunteers' kind of hardware with worker 0.3.x (llama.cpp, three models loaded, 6 requests at a time):
- **RTX 3060 12 GB, Ubuntu 24.04** (rented): install in under 2 minutes, 5.2 GB on disk; 7.6 GB of the card used; 887
  rows in 2 min 47 s and 1,250 rows in 4 min 40 s, so a full task of about 3,000 rows takes roughly 10 minutes.
- **Radeon RX 6800 XT 16 GB, Windows 11** (Vulkan build), first reader alone on 12 half-crops: about 245 generated
  tokens a second with 6 requests at a time (166 with one, 225 with twelve), 2.5 s a half-crop, 3 GB of the card, nothing
  in shared memory. Reading in each image is the slow part (about 1.7 s for 1,380 tokens). AMD's own build (ROCm) did
  not start: it needs `hipblas.dll` from AMD's HIP SDK, which is a system-wide install.
- Found and fixed on the way: vLLM cannot hold three models in 12 GB and needs a C compiler (so llama.cpp everywhere);
  llama.cpp's Linux builds need glibc 2.38 and `libgomp1`; on Windows the first version reserved more memory than the
  card had free and spilled 6 GB into system memory (now sized from free memory: 0.19 GB spilled); the server copied
  every finished request to system memory (`--cache-ram 0`); a PowerShell variable-name clash in `install.ps1`;
  Cloudflare cached the worker archive (the site now answers `no-store`); looping crops ran to the token limit
  (replies are now streamed and cut after six identical lines: 2.5 s instead of the full limit).

Shrinking the half-crops for speed on these cards (first reader, llama.cpp, the 120 held-out crops): the image encoder is
most of the time on a consumer card and its cost falls fast with image size, so the desktop test saw 1.55 times the speed
at 80% size. It costs accuracy where it matters most:

| Half-crop size | Full rows | Capital code | Credit code |
|---|---|---|---|
| 100% | 97.3% | 99.4% | 99.4% |
| 85% | 96.6% | 98.7% | 98.8% |
| 80% | 96.1% | 98.5% | 98.6% |

Rating-code errors double, so the worker keeps full-size crops.

### What happened to blazar
Around 09:40 I started two model servers next to a training run with no memory cap. The machine ran out of memory, stopped answering SSH and then stopped answering at all. It was still down when this was written; it needs a reboot by someone with console access. Everything after that ran on rented cards. The third reader I was training there (Xiaomi-OCR-0) was lost; a retry on a rented 24 GB card needed five hours and was stopped to save credit.

## Dun Reference Books

### Method
1. `scripts/dun/crops.py` cuts each spread into 30 crops (unchanged).
2. Each crop goes to the fine-tuned model, which writes the project's pipe format (`T|`, `F|` lines) directly, margin symbol included.
3. `scripts/smallmodel/dun_pipeline.py` checks every line, runs `scripts/dun/build_rows.py` (unchanged) and lists the lines to look at again in `review.csv` (lowest model confidence, plus everything `build_rows` flags).
4. Towns come from `scripts/dun/town_index.py` and `assign_towns.py` (unchanged, no model).

Training (`scripts/smallmodel/ft_train.py`): GLM-OCR (zai-org/GLM-OCR, 0.9B, MIT licence), full fine-tune, 3 epochs, 1,294 crops with
63,383 firm lines from 25 finished tasks (1905 and 1910 editions), 2 hours on one GB10. Held out and never trained on:
the task holding the gold page (`Djan1910v167p1_0299`), one 1905 task (`Djan1905v147p1_0197`), and three spreads whose crops
failed to download before training (images 156, 296, 298).

### Gold page (280 hand-checked lines, `work/gold/dun_refbook_pages`, scored by `scripts/dun/score_gold.py`)

| Reader | Lines found | Firm name | Trade | Capital code | Credit code | Town | Passes |
|---|---|---|---|---|---|---|---|
| Pass bar | 97% | 95% | | 97% | 95% | 97% | |
| Collaborator's finished task (Opus, low effort) | 100% | 99.6% | 100% | 99.6% | 100% | 100% | yes |
| **GLM-OCR fine-tuned** | 99.6% | 98.9% | 99.3% | 99.3% | 98.6% | 100% | **yes** |
| GLM-OCR as released + rule parser | 96.8% | 95.4% | 95.7% | 96.8% | 95.7% | not run | no (narrowly) |
| OvisOCR3 as released + rule parser | 95.4% | 85.4% | 78.9% | 81.1% | 84.6% | not run | no |
| Xiaomi-OCR-0 as released + rule parser | 81.1% | 79.6% | 79.3% | 80.7% | 80.7% | not run | no |
| TurboOCR (PP-OCRv6 medium) + rule parser | 93.6% | 80.4% | 65.4% | 70.4% | 67.1% | not run | no |
| RapidOCR (PP-OCRv5) + rule parser | 95.7% | 79.6% | 60.4% | 66.8% | 62.5% | not run | no |

The rule parser (`dun_parse.py`) was written while looking at GLM-OCR's output on this page, so the "as released" rows
favour GLM-OCR and are optimistic; the fair figure for that route is the held-out table below. The PP-OCR engines read
names well but garble the half fraction in ratings ("3½" comes out as "3%2", "316", "232"), which is most credit codes.
PaddleOCR-VL-1.6 and TeleOCR did not load under the installed library version and were not scored.

### Held-out pages against collaborators' rows (`scripts/smallmodel/dun_agree.py`)

Share of the collaborator's rows; "full row" = firm name, capital code and credit code all equal.

| Pages | Rows | Matched | Firm name | Capital | Credit | Full row | Margin symbol | Lines flagged for review |
|---|---|---|---|---|---|---|---|---|
| 1910 Iowa, images 299–300 (held-out task) | 2,857 | 99.7% | 97.6% | 99.4% | 99.5% | 97.3% | 94.7% | 1.6% |
| 1905, images 197–198 (held-out task) | 3,019 | 99.8% | 98.8% | 99.3% | 99.3% | 98.3% | 97.4% | 1.9% |
| 1910 Iowa, image 296 | 1,338 | 99.6% | 99.0% | 99.6% | 99.6% | 99.0% | 99.5% | 1.3% |
| 1910 Iowa, image 298 | 1,569 | 99.9% | 99.0% | 99.9% | 99.9% | 99.0% | 95.9% | 0.7% |
| 1905, image 156 | 1,604 | 99.9% | 98.1% | 99.4% | 99.1% | 97.0% | 95.5% | 1.1% |
| *Same pages, GLM-OCR as released + rule parser* | 10,387 | 93–98% | 85–94% | 91–97% | 91–97% | 83–93% | about 30% | |

**Towns were the weak point in the first attempt (superseded by the update above).** They came from the town index step, not from the model. On the gold page that gives 100%.
On the two held-out tasks the towns agree with the collaborators' on 78% (1910) and 87% (1905) of rows. Where they differ:
- Large-city blocks and towns continued from the page before (Council Bluffs in 1910, Paris in 1905: about 600 rows). When the index cannot read a heading, the town step falls back on the town name the worker wrote at the top of each crop. A Claude worker knows it from the other crops of the spread; this model sees one crop at a time and was trained to write `?` there, so the fallback has nothing to use and the rows take the previous small town's name. This needs a fix before use, for example reading the full-width headings from a page overview.
- Index runs that lost columns because a Library of Congress download failed (Oquawka for Oregon, about 130 rows in 1905).
- Some are the reference's own: "OMEQA" for Omega (26 rows), and about 120 rows at the top of the 1910 task that the collaborator left as "(continued from previous page)" where the index names the town (Colfax).
- The 1910 held-out task was done by its collaborator before the town index existed (worker-read towns), so its reference towns are themselves less reliable.

A first fix, tried on the same night (`dun_city_headings.py`, and `dun_pipeline.py --city-headings`): the spread is fetched at
16% scale, where only the large headings are legible; GLM-OCR as released reads the city heading ("COUNCIL BLUFFS,
POTTAWATTAMIE CO., IOWA.") and a local OCR pass gives its height on the page. The pipeline then names the town at each
column top and at the band the model marks in each column, as a worker would, and `build_rows.py` carries it forward.
Towns agreeing with the collaborator's:

| Task | Model's towns + page-flow naming, no index | The same, then the town index | Note |
|---|---|---|---|
| 1910, images 299–300 (held out; the rule was written on it) | 98.4% | 95.5% | the model alone gave 45%; the 38 rows left are "(continued from previous page)" on both sides; the gold page inside it stays at 100% |
| 1910, images 295–296 | 54% | 91.7% | Burlington heading found, but the rule puts the city on the wrong side of the band on this page |
| 1910, images 297–298 | 73% | 92.7% | Cedar Rapids heading not found on the overview |
| 1905, images 155–156 | 84% | 65.7% | heading misread as "CAITRO" (Cairo); this task's reference towns are worker-read |
| 1905, images 197–198 (held out) | 86% | 86.7% | Paris is set like an ordinary town heading in 1905, so there is no band to find |

(In the last four tasks the first image was in the training set; that affects the firm lines, not the town logic.)

So: with the index and the page-flow names together, towns agree on 92–96% of rows in the three 1910 tasks. The 1905
tasks stay at 66–87%, and there part of the reference is itself unreliable. Neither route alone is good enough, the
rule was written on one task, and some index runs lost columns to failed downloads. Town assignment is the main piece
of engineering left for Dun.

- For scale: only 4 of the 27 finished tasks were built with the town index, and in those 4 the index set 63% of rows; 8% came from the worker's town name and 29% kept the worker's town outright. So more than a third of towns depend on a reader who sees the whole spread, which the small model does not.

What the disagreements are (`heldout/*/disagree.csv`): mostly one letter in a firm name ("Feote" for "Foote",
"Millr" for "Miller"). Rating codes differ on 0.3% (1910) and 0.6% (1905) of rows. The repo reports Opus against Opus at
1 rating in 3,050, so on ratings the model is roughly ten times worse than a second Opus pass: a few rows per thousand.

Who is right? I looked at the scan line for 16 disagreements drawn at random from the 1910 held-out task (not blind: I
could see both readings). Model wrong: 5 ("Carliele" for Carlisle, "Hand" for Rand, one rating put in the wrong field).
Collaborator wrong: 3 (a printed credit "3" left blank, "Weyersied" for Weyersled, "Knutu" for Knuth). Not decidable
from the scan (broken or blurred type, u against n, I against L): 8. So the model's true error rate on names is
probably nearer 1% than the 2.4% the table suggests, but 16 lines is a small sample.

Does the model know when it is wrong? Partly.
- Its own confidence (`scripts/smallmodel/dun_confidence.py`): re-reading the 10% of lines it is least sure of would catch 62% (1910) and 50% (1905) of the disagreements; the 1% least sure catches 17% and 9%.
- Reading every crop twice, the second time enlarged 1.3 times (`dun_two_reads.py`): the two readings differ on 1.4% (1910) and 0.9% (1905) of rows, and those rows hold 33% and 28% of the disagreements. About half of the flagged rows are real disagreements, so this is a cheap, precise filter, but two thirds of the errors are made the same way both times.

- A second GLM-OCR trained on only 6 tasks (below), compared line by line with the main model: they differ on 2.7% (1910) and 3.9% (1905) of rows, holding 35% and 22% of the disagreements. No better than reading twice with one model.
- **A second reader from a different model family does much better.** OvisOCR3 (0.8B, Apache-2.0) fine-tuned with the same script on the same 25 tasks (2 hours):

| | 1910 held-out task | 1905 held-out task |
|---|---|---|
| Rows where the two models differ on name, capital or credit | 4.0% | 3.7% |
| Share of all disagreements with the collaborator that fall in those rows | 75% | 74% |
| Disagreement with the collaborator on rows where both models agree | 0.62% | 0.41% |
| For comparison, the main model alone | 2.42% | 1.53% |

So a workable design is two cheap readers, with the 4% of lines where they differ sent to a frontier model or a person. What is left on the other 96% (about 0.5%) is close to the share of collaborator errors and undecidable print in the 16 lines I looked at.

On its own the fine-tuned OvisOCR3 is about as good as GLM-OCR: full rows 96.6% and 96.7% on the two held-out tasks (GLM-OCR 97.3% and 98.3%), 98.5%, 98.7% and 96.3% on the three single spreads, and on the gold page 100% of lines, 99.6% of firm names and 100% of capital and credit codes, the same as the collaborator's Opus run (towns not run for it).

### How much finished work does an edition need?

Same recipe, trained on 6 finished tasks (3 from 1905, 3 from 1910; 360 crops, 19,094 firm lines) instead of 25; about 35 minutes of training.

| Held-out pages | Full row, 25 tasks | Full row, 6 tasks | Capital / credit, 25 tasks | Capital / credit, 6 tasks |
|---|---|---|---|---|
| 1910, images 299–300 | 97.3% | 95.9% | 99.4% / 99.5% | 98.3% / 98.3% |
| 1905, images 197–198 | 98.3% | 94.9% | 99.3% / 99.3% | 96.5% / 96.4% |
| 1910, image 296 | 99.0% | 98.6% | 99.6% / 99.6% | 99.4% / 99.3% |
| 1910, image 298 | 99.0% | 98.2% | 99.9% / 99.9% | 99.6% / 99.4% |
| 1905, image 156 | 97.0% | 93.1% | 99.4% / 99.1% | 96.3% / 96.1% |

Six tasks (about $26 of Opus work at the repo's figure) already give a usable reader; 25 tasks roughly halve the remaining rating disagreements. More would probably help further, most of all on 1905.

### Other editions (no reference exists, so no score)
- **1916** (`jan1916v191p1`, image 765): 1,457 rows, 15 hard errors, 3.4% of lines flagged. A dozen lines checked by eye against the scan were right.
- **1922** (`jan1922v215p2`, image 825): 407 rows, 53 hard errors, 33% flagged. The clean listing columns read correctly, but later editions add conventions the model never saw ("(near)", "(Trade name)", "Bk town"), and it puts them in the wrong fields.
- **1901** (`jan1901v131p1`, image 507): the spread turned out to be a bank directory, which workers are told to skip. The model wrote "no listings" for all 20 crops, which is right, but it leaves 1901 firm lines untested.

So the model is validated for 1905 and 1910 only. The built-in checks do show when an edition drifts.

### Speed and cost
| | Crops per second | One task (60 crops) | All 16,476 open tasks |
|---|---|---|---|
| Opus workers (repo figure, API list prices) | | about $4.30 | about $71,000 |
| GLM-OCR on a rented RTX 3090 ($0.18–0.22/h) | 1.0 | about 1 minute, $0.003–0.004 | about 270 GPU-hours, $50–60 |
| GLM-OCR on blazar (GB10) | 0.55 | about 2 minutes | about 21 days on that one machine |

The 3090 figure was measured with the released GLM-OCR weights (same network as the fine-tuned one). Not counted: the
Library of Congress downloads (about 1,000,000 crops; the server took 2–12 s per crop and stalled on some requests) and the
town index, which took far longer than its documented 2 minutes when a download hung.

## Local market prices

### Method
1. The feeder's own locator (LoC OCR, no model) gives the regions; unchanged.
2. Each region is fetched as a taller clipping at full resolution (`market_fetch_regions.py`: 0.15 of the page added above and below), because reports often start above the region.
3. GLM-OCR reads the clipping (released weights).
4. `market_rules.py` finds market headings, decides local or distant from a big-city list, and turns price lines into rows. No language model.

### Results (`market_score.py`; "loose" = same digits and fractions in the price, same first word of the commodity)

Two ways of turning the OCR text into rows were scored: the rule parser, and an open 27B model (Qwen3.8-27B, no reasoning,
one prompt, `market_structure.py`) that writes one compact line per price. In the second route local or distant is still
decided by the city list, and any price that does not occur in the OCR text is dropped.

| Set | Route | Reference rows | Rows written | Rows found (project's exact match) | Rows found (loose) | Rows that are right (loose) |
|---|---|---|---|---|---|---|
| 51 finished issues, all 1870 | rules (tuned on these issues) | 1,579 | 1,542 | 62% | 74% | 76% |
| 51 finished issues, all 1870 | 27B model on the OCR text | 1,579 | 1,659 | 66% | 76% | 73% |
| 17 issues of the repo's earlier test, 1876–1917 | rules (frozen first) | 180 | 212 | 54% | 64% | 54% |
| 17 issues of the repo's earlier test, 1876–1917 | 27B model on the OCR text | 180 | 137 | 45% | 65% | 85% |
| **119 issues finished by collaborators overnight, 1870s–1880s** (random sample, nothing tuned on them) | rules | 2,334 | 3,138 | 56% | 61% | 45% |
| **119 issues finished by collaborators overnight, 1870s–1880s** | 27B model on the OCR text | 2,334 | 2,613 | 61% | **73%** | **65%** |

The 119-issue row is the cleanest test: a random draw of the 347 issues with regions that collaborators finished while this
ran (by Claude and GPT-6.1 sessions), 201 clippings, scored once. On it the 27B route agrees with collaborators on whether
an issue has a local report at all in 113 of 119 issues, and 79% of reference prices are found if the commodity name is ignored.

- The 27B route holds up better on unseen issues than the rules, which lose most of their precision. The prompt and the rules were written after looking at failures on the first 51 issues, so only the other two sets are clean tests.
- The OCR text itself contains 94% of the reference prices (51-issue set), so most of the loss is in finding and structuring reports, not in reading.
- Exact match is a harsh measure across pipelines: "$6,50" against "$6.50" or "35—40c" against "35-40c" count as misses.
- In the 51-issue set about 70 missed rows are one judgement: collaborators recorded St. Joseph, Mo. as local to White Cloud, Kan.; the city list calls it distant.
- In the 17-issue set, 20 of the 180 reference rows are the township assessors' valuation list that the earlier test's own README says should not have been recorded, and 25 are a South Omaha stock report in a column the located region does not cover. Without the valuation list both routes find about 72% of rows.
- Other misses: reports in the next column, price lists with no heading (rules), prose reports (rules).
- Four of the 21 held-out issues with regions could not be fetched (issue not found in the index) and are left out.
- Routes that did worse on the same clippings: the 27B model reading the clipping image directly (44% of rows on the first 9 issues; it called Cincinnati and Cleveland local) and a 9B model on the OCR text (46%).
- Cost of the 27B step: about 1,500 tokens in and 600 out per clipping; 201 clippings took 25 minutes on blazar. It dropped 40 of about 9,400 prices for not occurring in the OCR text.

### Second attempt (2026-12-08): one small model reading clippings straight into rows
The Dun recipe applied to markets: GLM-OCR fine-tuned on collaborators' finished issues to write reports and prices
directly from the clipping (`market_make_ft_data.py`, `ft_train.py`, `market_ft_read.py`).
- Training set: 1,998 clippings from 1,750 finished issues (1,498 with reports, 500 with none), none of them used in any
  earlier test; clippings scaled to 2,800 pixels tall; the prompt names the paper's town; 2 passes, 2 hours on blazar.
- Clippings now come from each page's archive file, cut here (`market_fetch_local.py`): about 1.5 s an issue against
  about 10 s through the image server.
- Result on the same 119 held-out issues (2,334 reference rows), same scorer:

  | Route | Rows written | Rows found (loose) | Rows that are right (loose) |
  |---|---|---|---|
  | OCR, then 27B model on the text (earlier) | 2,613 | 73% | 65% |
  | Fine-tuned GLM-OCR, clipping to rows | 1,425 | 38% | 62% |
  | Same, with the paper's own town forced to "local" and the model continuing from there | 2,205 | 50% | 53% |

- Why it falls short: (1) it marks the paper's own market "distant" on about one issue in six and then writes no prices;
  (2) on long two-column price tables it collapses into repeating one line (9 of 201 clippings ran to the token limit);
  on short small-town lists it does well (12 of 16, 13 of 14, 33 of 39 rows on typical issues). Reading and judging in
  one step is too much for this model with this much training.
- Not viable as it stands.

### Third attempt (2026-12-08): released GLM-OCR reads, a fine-tuned 4B text model structures
Same two steps as the first route, with the 27B model replaced by Qwen3.5-4B fine-tuned on collaborators' rows
(`market_make_text_ft.py`, `ft_text.py`, prompt `market_ft_text_prompt.md`, read with `market_structure.py`; the whole
round is `market_text_round.sh`).
- Training set: the OCR text of 3,709 clippings from about 2,900 finished issues (2,619 with reports, 1,090 with none),
  none used in any earlier test. 2 passes, 2.6 hours on blazar under a cap of half its memory; about 5% of steps were
  skipped because the example did not fit under the cap (the longest clippings).
- Same 119 held-out issues, same scorer:

  | Route | Rows written | Rows found, exact | Rows right, exact | Rows found, loose | Rows right, loose | Issues where "has a local report" agrees |
  |---|---|---|---|---|---|---|
  | OCR, then 27B model on the text | 2,613 | 61% | 54% | 73% | 65% | 113 of 119 |
  | **OCR, then fine-tuned 4B model** | 2,237 | **70%** | **73%** | **75%** | **79%** | 115 of 119 |

- Better than the 27B route on every measure, with a model about a seventh of the size. Local or distant is still decided
  by the city list, and a price that does not occur in the OCR text is dropped (50 of 2,332 here).
- Speed: 201 clippings structured in 214 s on blazar; OCR of a clipping takes about 2 s there.
- **Spot check against the scans** (two Claude Opus judges, each row shown as a bare claim without its source;
  `market/spot_check/`): of 10 rows the pipeline wrote that the collaborator does not have, 8 are printed as written and 2
  have a wrong price (a range cut to its first number; 26 for 25). Of 10 collaborator rows the pipeline lacks, 7 are
  real misses, 2 are not in the located clipping at all (so no reader of that clipping could find them) and 1 is from a
  distant market's report. If that held across the test set, about 95% of the pipeline's rows would be right and it
  would find about 80% of the rows that are both valid and visible; 20 rows is a small sample.
- Not looked at yet: which rows are still missed, how much of the remaining gap is the reference (collaborators are
  not always right, as the Dun check showed), and later decades (the test issues are 1870s and 1880s).

## Ads

Only the price side was tested, on the 12 Evening Journal pages of `output/ads_text_pass_test`.

| OCR of the whole page | Price numbers of collaborators' priced items found in the text | Item words found | Speed |
|---|---|---|---|
| GLM-OCR with its page toolkit (layout model + OCR) | 89.0% of 909 | 81.2% | about 14 s a page |
| TurboOCR (PP-OCRv6 medium), RTX 3090 | 90.9% | 84.2% | about 1 s a page |
| For comparison, from `output/nick_ocr_compare` (55 pages): RapidOCR 88.6%, LoC OCR 80.9% | | | |

Text-only price extraction, the earlier test repeated with small models: same card (`output/ads_text_pass_test/card.md`),
same scorer (`score.py`), same 12 pages. Input here is GLM-OCR page text; the extractor is Qwen3.8-27B (open weights) with
one automatic completeness round (`scripts/smallmodel/ads_text_pass.py`).

| Extractor | OCR text | Prices in collaborators' records | Found (recall) | Right (precision) | Cost per page |
|---|---|---|---|---|---|
| Opus, low effort (earlier test, round 3) | volunteer's RapidOCR | 820 | 89.1% | 82.9% | $0.186 |
| **Qwen3.8-27B, no reasoning** | GLM-OCR | 820 | **74.9%** | **90.8%** | GPU rent only: about 19,000 tokens in and 4,600 out per page |
| Two collaborators on the same page (noise floor) | page images | 56 | 98% | | |

Where the 27B model's misses are (the scorer's own categories): 128 a price shared by a list of products recorded once
instead of once per product; 66 a price in the text that it skipped; 8 "free" or "worth" phrases; 4 lost by the OCR. So
the OCR is not the limit here; following the card's rules is. Bounding boxes, ad formats, advertisers, unpriced items
and classifieds (most of an `ads_page` record) were not attempted.

### Full ad records, first attempt (same day, second session)

`scripts/smallmodel/ads_page_small.py`: the GLM-OCR toolkit cuts the page into text blocks with boxes; Qwen3.8-27B groups
the blocks into ads and writes the items; each ad's box is the union of its blocks. Scored with the project's own
`scripts/models/compare_ads_page.py` on the four pages of `work/model_tests/ads_page`.

| Run | Hand-labelled ads found | Ad records (reference 44) | Items on matched ads (reference 111) | Reference prices reproduced |
|---|---|---|---|---|
| 27B, no reasoning | 33 of 38 (87%) | 41 | 66 | 14 of 36 (39%) |
| 27B, reasoning on | 33 of 38 (87%) | 79 | 131 | 14 of 36 (39%) |
| 27B, reasoning on, picture regions also transcribed | 17 of 38 (45%) | 29 | 69 | 9 of 36 (25%) |

- Finding the ads is within reach (87%; the pilot with Claude had 97% by the same loose rule). Prices are not: 39%.
- Where the 22 missing prices are: 8 are not in the page text at all, because the layout step labels the body of a display ad as a picture and nothing reads it; 13 or 14 are in the text and the model did not record them.
- The third run shows the approach is not stable: asked to do the same job with a little more text, the model returned one ad for each of two pages.
- The reasoning-mode rerun of the 12-page price test was stopped after one page to make room for this test; no result.

Verdict for ads: not doable with this design. It would need its own layout step for display ads and an extractor that enumerates reliably, and neither is close.

## Tools tried

- **TurboOCR** (aiptimizer): tested with its largest tier (`OCR_MODEL=medium`; the release ships tiny, small and medium). Very fast (8.5 Dun crops a second on a 3090) and good on page text, but it cannot read the rating fractions, so it is not usable for Dun. Its GPU build does not run on blazar without compiling a CUDA ONNX Runtime; it also needs about an hour to build its engines on first start and ran out of memory on a 12 GB card with the medium model.
- **Clairic** (Cloudflare): not used. As described in its launch post, its lists hold single values, not rows with several fields, which is what all three tasks need. I did not run it.
- **GLM-OCR** (0.9B, MIT): the most faithful line-by-line reader of the released models on this print, and it fine-tunes well with a short script.
- **OvisOCR3** (0.8B, Apache-2.0): poor on this print as released, as good as GLM-OCR once fine-tuned, and its mistakes fall on different lines, which is what makes it useful as the second reader.
- **Qwen3.8-27B** (open weights, on blazar): the extractor for market and ads text. About 100 tokens a second on the GB10 with 16 requests at once; a 9B model was clearly worse on markets, and reasoning mode was too slow to finish there.
- **www.loc.gov** answered every scripted request with a Cloudflare challenge (403) from this machine and from blazar. Page images were found through each batch's `manifest-md5.txt` on tile.loc.gov instead (`market_fetch_regions.py`, `ads_fetch_pages.py`). The existing `fetch_page_tiles.py --zoom` and `prelocate.py` would fail here for the same reason.

## How to run the Dun pipeline

```bash
# once: Dun files from the claude/dun branch (as in work/types/dun_refbook_pages.md), numpy, pillow, tesseract
# 1. serve the fine-tuned model (vLLM 0.34; any OpenAI-compatible server works)
vllm serve /path/to/ft_glm_dun_v1 --served-model-name dun --port 8104 --max-model-len 8192
# 2. per task: crops, then the pipeline (model reading, checks, rows, towns, review list)
W=work_dun/<task_id>; for i in <images>; do python3 scripts/dun/crops.py <loc_id> $i $W/crops; done
python3 scripts/smallmodel/dun_pipeline.py --crops $W/crops --out $W --model dun --edition <edition_date> --loc-id <loc_id> \
        --state "<state_hint>" --town-index <first image - 1> <last image>
# 3. score against a finished task or the gold page
python3 scripts/smallmodel/dun_agree.py <reference rows.csv> $W/rows.csv
python3 scripts/dun/score_gold.py work/gold/dun_refbook_pages $W
```
To retrain: `dun_make_ft_data.py` (pairs from finished tasks) then `ft_train.py` (2 hours for 1,294 crops on a GB10).

## What I would do next (not done)

1. Dun, other editions: have Opus workers finish a handful of tasks in each edition family (the layout changes around 1912 and again around 1918), retrain, and repeat the held-out test per edition before trusting any of them.
2. Dun, the remaining errors: run both fine-tuned readers and send the lines where they differ (about 4%) to a frontier model or a person; measure what is left. `dun_pipeline.py --second-raw` already lists them.
2b. Dun, towns: make the town step robust (see "Towns are the weak point"). Until then the firm lines are usable and the towns are not.
3. If the owner wants this considered for the queue, the route is the one COLLABORATE.md gives for non-Claude models: record the calibration score in `models_tested.md` and let the owner decide. That needs a push, so I did not do it.
4. Markets: widen the clipping to the neighbouring column, and score the 27B route on more held-out issues from other decades (the 51 finished issues are all from 1870).
5. Ads: only worth pursuing as a price index from text; a full `ads_page` record (boxes, formats, advertisers, every item) is out of reach for this approach as tested.

## Where things are

- Scripts: `scripts/smallmodel/`.
- This folder: `dun/gold_finetuned` (pipe files, rows and review list for the gold page), `dun/heldout` (main model), `dun/heldout_ovis`, `dun/heldout_6tasks`, `dun/other_editions`, `market/` (issue files and the OCR text), `ads/`.
- Fine-tuned weights, not in the repo and not uploaded anywhere: `~/newspaper-smallmodel/ft_glm_dun_v1` (2.2 GB) and `~/newspaper-smallmodel/ft_ovis_dun_v1` (1.7 GB) on this machine; the same two plus the 6-task model under `~/sm/` on blazar.
- Crops, clippings and page images were fetched to `/tmp/sm` on this machine and are not kept; they can be fetched again.
- Blazar has been unreachable since about 09:40 on 2026-12-07 (see the update section). Left on its disk: `~/sm` (17 GB: two Python environments, crops, the three fine-tuned models), about 30 GB of downloaded model weights in the Hugging Face cache (GLM-OCR, OvisOCR3, Xiaomi-OCR-0, TeleOCR, PaddleOCR-VL-1.6, Qwen3.5-9B), and the cached layers of a TurboOCR build that failed. No process of mine is running there.
- Rented GPU time: about $2.50 of the $5.19 Vast.ai credit in all ($0.85 in the first session; the rest after blazar went down, for serving the Dun readers, an abandoned third-reader training and the ads tests).

## Limits of this test

- One night, two editions. The held-out pages are from the same two editions as the training pages.
- The Dun reference is Opus output, not hand-checked, except the 280-line gold page.
- Market rules and the prompt were tuned on the first 51 issues; the clean tests are the 17-issue and 119-issue sets. Part of the 119-issue reference was written by GPT-6.1 sessions, part by Claude.
- Costs are GPU rent only.

### Radeon RX 6000 on Windows: patched Vulkan attention kernel

Found and written by the agent on the owner's desktop (RX 6800 XT, AMD Windows driver), rebuilt reproducibly here
(`nd/worker/llama-patches/`: patch against llama.cpp b13070 and a container build script; the shader in the built
patch is byte-identical to the desktop agent's, git blob `b05ea52`). llama.cpp's stock Vulkan flash attention runs a
scalar shader on these cards (about 3 TFLOPS); the patch adds a 64x64-tile kernel, limited to RDNA2 in our build.

| Measured on the RX 6800 XT | Stock | Patched (our build) |
|---|---|---|
| Attention, masked prefill, hs64 | 2.4–2.6 TFLOPS | 11.2–11.3 TFLOPS |
| Reader A image encode per half-crop | 1110 ms | 463 ms |
| bench12 (12 half-crops, 6 slots) | 29.5 s | 19.6 s |
| Two real tasks (1910-01 pages 299–302), per task | 424 / 428 s | 296 / 300 s |

`test-backend-ops -o FLASH_ATTN_EXT`: 6089 cases, 0 failures. bench12 text identical to stock (337/337 lines). On the
two real tasks 99.4–99.5% of firm lines match stock, against 99.8% stock-vs-stock; the difference is one page-edge
crop where reader B stops 3 lines early under the patched kernel in both runs, so 15 lines there come from reader A
alone and are flagged for review. `install.ps1` swaps the file in only when a Radeon RX 6000 card is detected
(server setting `llamacpp_windows_rdna2_dll`, checksum-verified, stock file kept as `ggml-vulkan.dll.stock`).
