# Working on the Newspaper-scans queue

> **Start here.** Clone the repository, then from its folder run `python3 scripts/doctor.py --who "Your Name"` (Windows: `py scripts\doctor.py --who "Your Name"`). Fix each `FAILED` line as it says and run it again until its last line is `READY`; it then prints the command to start with. The work right now is local market prices (`market_local`). **Best place to run it: a Claude Code cloud session** (see "Run it in a cloud session" below). Claude users: `python3 scripts/lanes.py --who "Your Name" --engine claude --auto --every-week --lanes 20` from a terminal (recommended: it reads with the project's central reader settings, Sonnet single-shot, and scales the lane count to use your whole week), or the feeder loop in "What the session does" below inside one Claude Code chat (that loop reads with the chat's own model, not the central Sonnet single-shot reader). Codex and Gemini users: follow `AGENTS.md`. Don't pick Dun or ads tasks unless the owner asks.

**Start the run unless doctor prints `NOT READY`.** Warnings are not reasons to stop. Retry transient git/network errors yourself; don't stop to ask the owner. Automatic deletion of regenerable caches under `work/` is expected and allowed. Only blockers print `NOT READY`: Python older than 3.9, no git checkout or no fetch from GitHub, no write access to the queue branch, no `--who`, a model the queue refuses, or a reader CLI (`codex` / `claude`) whose login has expired (the doctor makes one tiny test call to check). Everything else is a `WARN` line and the doctor still prints `READY` with the command to start. That includes no usage meter (Claude/Gemini: start with `--no-meter` and a budget; Codex runs unmetered anyway), a busy queue branch ("rejected", "non-fast-forward", "remote contains newer commits"), low disk, a slow network and a missing optional tool. A push that loses a race to someone else's is contention: the scripts fetch, rebase and retry by themselves.

**`LOGIN EXPIRED`** (from the doctor, `lanes.py` or a reader log): the `codex` or `claude` command's sign-in is dead ("Your access token could not be refreshed", "Please sign in again", "Invalid API key", "Please run /login"). Don't retry: every reader would fail the same way. The run has already stopped and released its claimed issues. Tell the human the one command to sign in again, Codex: `codex logout && codex login` (no browser on that computer: `codex logout && codex login --device-auth`); Claude: `claude /login` (no browser: `claude setup-token`). Then start again with the command the line prints.

## Run it in a cloud session (recommended)

A Claude Code cloud session at [claude.ai/code](https://claude.ai/code) is the fastest and most predictable place to run the
local-market work: a fresh machine with 4 CPUs and 16 GB, steady internet, no laptop going to sleep, and the same setup
for everyone, so problems are easy to diagnose. Measured 2026-12-08: one cloud session ran about 250–350 issues an hour;
laptops on the dashboard ran 40–130.

**Once, set up the environment** (claude.ai/code → the environment menu → edit, or a new environment):
- Network access: limited, package managers allowed, and these allowed hosts: `www.loc.gov`, `tile.loc.gov`,
  `chroniclingamerica.loc.gov`, `huggingface.co`, `us.aws.cdn.hf.co`, `github.com`. Without `us.aws.cdn.hf.co` the
  Hugging Face downloads hang (the pre-located OCR in the repo still works); without `chroniclingamerica.loc.gov` bulk
  OCR downloads fail. **Nebraska portal issues** (`ML_adv...`, `ML_unl...`: papers from sites outside Chronicling
  America) have their page images only on Hugging Face: a machine that cannot reach `huggingface.co` and
  `us.aws.cdn.hf.co` (or lacks the Python package `huggingface_hub`: `pip install huggingface_hub`) is given none of
  them. The feeder checks this itself when it starts and every hour after (feeder log: `PORTAL ISSUES NOT CLAIMED`)
  and reads Chronicling America issues as usual. No other Hugging Face host is needed (the scripts download without
  `cas-server.xethub.hf.co`).
- Repository: `captgouda24/Newspaper-scans`, and GitHub connected (claude.ai Settings → Connectors) so it can push.

**Then each time, open a new session on that environment and send one prompt:**

> Run `python3 scripts/doctor.py --who "Your Name"` and fix anything it reports until it prints READY. Then start
> `python3 scripts/lanes.py --who "Your Name" --engine claude --auto --every-week` in the background, detached (setsid nohup),
> and keep checking it every 20 minutes: report issues per hour, restart it if it stopped, and tell me if anything fails.

Codex Cloud (chatgpt.com/codex) is different: lanes.py can't run there; follow AGENTS.md, "Codex Cloud".

No `--lanes` here: `--auto` sizes the lane count itself, from what the machine's memory and cores allow (a cloud
machine's 16 GB holds about 32 Claude readers at about 200 MB each) and the week's pace; don't run other heavy jobs
(bulk downloads) in the same session. Keep the chat open while it works; for overnight runs see "Keep it running while
you're away" below.

This guide is for collaborators who give some of their weekly Claude usage to the project. Each person runs tasks in **their own** Claude Code session, on their own account. A shared queue makes sure two people never work on the same task.

## One-time setup (for the human)
1. The repository is public, so anyone can read it. To claim and push work you need write access: fill in the [access request form](https://github.com/captgouda24/Newspaper-scans/issues/new?template=request-access.yml) (your GitHub username; no need to message the owner) and the owner will add you as a collaborator, then accept the invitation to `captgouda24/Newspaper-scans` (by email, or at github.com/captgouda24/Newspaper-scans/invitations).
2. In Claude, connect GitHub (claude.ai Settings → Connectors) so your cloud sessions can push to the repo.
3. Your computer or cloud environment needs network access to `www.loc.gov`, `tile.loc.gov`, `chroniclingamerica.loc.gov`, `huggingface.co`, `us.aws.cdn.hf.co` and `github.com` (the two Hugging Face hosts carry the page images of the Nebraska portal issues; without them your machine simply gets none of those). If the doctor reports one blocked, add those hosts to your environment's allowed hosts (cloud) or try another network (some VPNs and office networks get a bot-check page from loc.gov).
4. Run `python3 scripts/doctor.py --who "Your Name"` until it prints `READY`. Use the same `--who` every time; it is how your work is counted on the dashboard.

## What is open now
The owner sets the order: **local market prices first, then Dun Reference Books, then newspaper ads.** `claim` and the feeder follow it automatically. The owner's latest notice is printed on every claim and finish (`notice_for_claude.md` on the queue branch); it overrides anything older.
1. **Local market prices (`market_local`)**: the work now. One task is one issue of a small-town paper (every year up to 1922, the years around each town's railroad arrival first, then Kansas, Nebraska, Iowa, Ohio, Michigan; one issue per paper per month, one per week in those five states' paper-decades that print local markets): find its market reports, if any ("Local Markets", "Corrected weekly by...", a nearby or regional town's market) and transcribe their prices, each tagged with its market place as printed. Wire reports from the big terminal markets (Chicago, New York, St. Louis and the like, unless the paper is within 50 miles of them) are noted, not transcribed. Follow `work/types/market_local.md`. No calibration test needed. Use the feeder (or `lanes.py`, or `feeder.py solo` for non-Claude agents), never `claim` by hand: it claims, pre-locates and finishes empty issues for you.
   **Railroad dates (`rail_town`, `rail_segment`)** ride along automatically (2026-12-13): the feeder claims up to 3 at a time, at most every 10 minutes, for Claude readers, and hands them out before the next market issue. One task is a few cropped paragraphs of Poor's Manual or one page of the Railroad Gazette's construction record (`work/types/rail_town.md`). Nothing to do: the reader gets its own prompt and `finish` checks it.
2. **Dun Reference Books (`dun_refbook_pages`)** and **newspaper ads (`ads_page`)**: only when the owner asks. Each needs the calibration test ("Testing" below) before the first task; each task's params include a `setup` command to run first.
The old all-markets type (`market_tables`) is held.

## What the session does (for Claude)
*This in-chat feeder loop reads with the chat's own model and effort, not the project's central reader settings (Sonnet single-shot, `scripts/reader_settings.json`). The recommended path is `scripts/lanes.py` from a terminal ("Keep it running while you're away" below); use this loop only where lanes.py cannot run.*

0. **First, before anything else, ask the human how much of their usage to spend**, and wait for the answer. Ask in one short message, with these choices:
   - **A little:** one task, then stop (good for a first try).
   - **A set amount:** a share of their usage meter (for example "10% of my allowance"), or until a time they name. Count budgets in usage, not tasks: task types differ in cost a hundredfold (a local-market issue often costs nothing; a Dun task costs much more), so "3 tasks" may use no measurable usage at all.
   - **This session's allowance:** keep going until the 5-hour usage limit is reached, then stop.
   - **As much as they can spare:** keep going until the limit, and also help them set up the hourly scheduled run (see "Keep it running while you're away") so work resumes after each reset. Ask whether to cap it at a number of tasks per day.
   Also ask them to read off their usage meter (Claude settings, Usage) now, so you can note it. Repeat their choice back in one line, stick to it, and write it in the `--notes` of each task (e.g. "budget: 10% of usage, meter 49% at start"). If they don't answer, do one task and stop. Never spend more than they chose; if you're unsure whether another task fits, stop and ask.
1. Clone `captgouda24/Newspaper-scans` (branch `main`) and read this file.
2. Run `python3 scripts/doctor.py --who "<collaborator name>"`. If its last line is not `READY`, fix what the `FAILED` lines say that you can fix yourself (it already updates the checkout by itself), run it again, and tell the human the lines that need them (for example write access, or a network setting). Stop until it prints `READY`.
3. **Local markets (the top priority): use the feeder** (`work/types/market_local.md`, "Steps"). Start `python3 scripts/markets/feeder.py run --who "<collaborator name>" --budget <points of their 5-hour meter, or window>` in the background and follow its `next` / `finish` loop. It sets the number of readers running at once from the usage meter (more when usage is behind the budget's pace, fewer when ahead) and the clock, and stops at the budget. Only if the owner asked for Dun or ads: `python3 scripts/queue.py claim --who "<collaborator name>" --type <type> --batch 5` and work every task of the batch at the same time ("Work in parallel" below). Steps 4-7 are for those claims; the feeder does them itself for local markets.
   - If it prints `CALIBRATION NEEDED` for a task type, calibrate first (see "Testing" below), then claim again.
   - If it prints `NO WORK OPEN`, tell the human and stop. That is normal: bulk work opens only after the pilot has been validated.
   - Otherwise it prints JSON `{"tasks": [...]}`; each entry has the task id, its parameters, the instruction file to follow (`work/types/<type>.md`) and the results folder name.
   - If the parameters include a `"setup"` command, run it from the repository root before reading the instruction file. Don't commit the files it fetches.
4. Follow that instruction file exactly. Don't change prompts, schemas or models, because everyone's output must be comparable. Write outputs to a local folder.
5. Run `python3 scripts/queue.py done --who "<name>" --id <task_id> --results <folder> --items <number of items processed> --tokens <total> --notes "<problems, if any>"`.
   `--tokens` is the sum of the token counts your subagents reported when they finished (each subagent's result shows one). It is how the project measures cost per task.
   This pushes the results to the `queue-state` branch.
6. When every task of the batch is done, go back to step 3. Keep going until there is no work, the human says stop, or usage is running low.
7. If you have to stop partway through a task, run `python3 scripts/queue.py release --who "<name>" --id <task_id> --notes "<why>"` so someone else can pick it up. Never leave a task claimed and abandoned. A claim is reopened automatically 12 hours after it was made if it was never worked on (no checkpoint or heartbeat), or 48 hours after its last checkpoint, but releasing is faster.

## Keep it running while you're away (overnight, weekends)
**Fastest: many readers at once, on your own computer.** From the repository folder, in a terminal:
```
python3 scripts/lanes.py --who "Your Name" --engine claude --auto --every-week --lanes 20
```
This is the recommended way to read: it runs headless Claude readers side by side (starting at 20; `--auto --every-week` moves the count so your weekly allowance is used by its reset, and goes on after each weekly reset), with the project's central reader settings, fed by one feeder, with no permission prompts. It pauses at the usage limit and goes on after the reset. Add `--until 07:30` to stop at a time. One machine feeds about 5 issues to read a minute (measured 2026-12-10, a 16 GB cloud session; the claim rounds and the Haiku page screen are the limit), which keeps only a handful of Claude readers busy at once: more lanes than that only wait.

**Last night before your reset (spend what's left).** Say it is Thursday night, your weekly meter has 80% left and
it resets Friday morning, 12 hours away. Open cloud sessions (claude.ai/code, the environment above) and send each the
same prompt with the same name; each session is its own machine and feeder, and the dashboard counts them all under
your name:

> Run `python3 scripts/doctor.py --who "Your Name"` and fix anything it reports until it prints READY. Then start
> `python3 scripts/lanes.py --who "Your Name" --engine claude --sprint` in the background, detached (setsid nohup),
> and every 20 minutes report the `--sprint:` lines of `work/lanes/<today>.log` and the issues read; restart it if
> it stopped.

- **What `--sprint` does:** starts at the most lanes the machine's memory allows (about 37 on a 16 GB cloud session,
  with room for the page screen), doubles them every 10 minutes while the weekly meter is behind the pace that reaches
  97% by the reset and the lanes are the limit, and never lowers them for pace. It gives its feeder 3 claim rounds and
  24 page-screen calls at once instead of 2 and 12, because the feed, not the lane count, is what limits a machine.
  It still stops at 97% of the week and pauses at a full 5-hour window, and it does not go on into the next week.
- **How many sessions:** measured 2026-12-10 on a 4-CPU, 16 GB cloud session with 32 lanes (before `--sprint`):
  about 290 issues read an hour once running (plus about 100 empty ones the feeder finishes itself), and the first
  issue only 5 minutes after the start. A lane's model call takes about 20 seconds an issue, so on average only about
  2 lanes were calling the model and 5 were alive; the feeder had no issue ready 60% of the time. Each claim round
  (claim about 3-4 minutes, then pre-locating 48 issues about 10 minutes) waited for the one before it to end, and the
  Haiku screen used only half its 12 slots, which is why `--sprint` runs 3 rounds at once (expect roughly 350-450 an
  hour; not yet measured on a clean session). On the dashboard, other volunteers' busiest sessions read 250-350 an
  hour with 16 lanes. The project's cost per read issue is about $0.07 at API prices
  (Sonnet reading $0.05, Haiku screen of about 1.4 claimed issues $0.02). Every 10 minutes the log line
  `--sprint: ... the feed is the limit here ... about N sessions like this one` says how many sessions your meter
  needs; open that many (a session more does no harm: each stops at 97%). A rough guide, before the 5-hour cap
  below: a Claude Pro week was about $60 of reading at API prices (0.14% of the week an issue at $0.08-0.09,
  2026-12-08); if Max 5x and Max 20x weeks are 5 and 20 times that, 80% of a Max 5x week is about 3,500 issues (one
  session, at about 300 an hour) and 80% of a Max 20x week about 14,000 (about 1,150 an hour: 3-4 sessions).
- **The 5-hour window caps a sprint.** On the plans measured (volunteers' meters, 2026-12-08/09) a full 5-hour window
  was 12-15% of the week, so 12 hours (at most 3 windows) spend about 30-40% of a week whatever the number of
  machines. Plans whose 5-hour window is a larger share of the week (Max 20x) get further. Start early, and keep the
  sessions running across each window reset (lanes.py waits for it by itself).
- Several sessions under one `--who` are safe: each machine claims, finishes and releases only its own issues,
  `--stop` stops only the machine it runs on, and one lanes.py per name per checkout is allowed.

**It updates itself.** Every 10 minutes `lanes.py` (and a feeder started on its own) pulls `main`; when the project's scripts or instructions changed, it lets the running readers finish and submit their issue, keeps the issues it has already claimed and screened for the restarted process (nothing is released), and restarts itself with the same command (log: `updated to <commit>`). Nothing to do on your side, but keep the checkout unedited: a machine with local changes to the scripts is not updated (and the queue refuses it work). **Which model and effort the readers use is set centrally** in `scripts/reader_settings.json` and overrides `--model`/`--effort` (the log says so); add `--pin` only if the owner asked you to keep your own.

**A large Codex plan: use the whole week.** For a big OpenAI plan (Pro tier or larger), on your own computer, from the repository folder (after `python3 scripts/doctor.py --who "Your Name" --engine codex` says READY, Codex is installed and you are logged in). Put only your name in `--who`: `lanes.py` reads with the project's central Codex model and setting (`scripts/reader_settings.json`, now GPT-6.1 Terra at xhigh, single-shot) and records your issues in the queue under your name with that model, e.g. `Your Name (GPT-6.1 Terra, xhigh)`:
```
# Linux / Mac (runs detached: the terminal may be closed). On a Mac write `nohup caffeinate -is python3 ...` to keep it awake.
nohup python3 scripts/lanes.py --who "Your Name" --engine codex --auto --every-week --lanes 40 > /dev/null 2>&1 &
# Windows (Command Prompt; leave the window open, minimized; set Power & sleep to "never" while plugged in)
start "lanes" /b py scripts\lanes.py --who "Your Name" --engine codex --auto --every-week --lanes 40
# to stop it gently, from any terminal (Windows: py scripts\lanes.py ...)
python3 scripts/lanes.py --who "Your Name" --stop
```
What it does, with nobody watching:
- **Lane count, `--auto`:** starts at 40 lanes. With a meter (Claude, or Codex with `--meter`; Codex runs unmetered by default, see below), every 30 minutes it compares the weekly meter's burn rate with the pace that would reach 97% (`--week-stop-at`) exactly at the weekly reset (percent left / hours left), and moves the count towards it: at most x1.5 or x2/3 a step. It never goes above `--max-lanes` (default: what the computer's memory and cores allow, about 250 MB a lane: about 50 lanes on a 16 GB laptop, 120 on 32 GB, 250 on 64 GB) and starts no lane while memory is short. It raises the count only while the lanes are the limit; when the feed of ready issues is the limit, more lanes would only wait. On repeated errors it drops by a third.
- **Limits (metered runs):** a full 5-hour window (if your plan has one) pauses new lanes until it resets. At 97% of the week it lets running readers finish, releases unread issues and, with `--every-week`, sleeps until the weekly reset and starts again. Without `--every-week` it exits.
- **No exits on a hiccup:** if no work is open, it looks again every 30 minutes. If the feeder crashes, it restarts it (up to 5 times an hour).
- **Feed:** issues already prepared in bulk (`market_local/bulk_regions` on Hugging Face, made on the project's machines) are claimed first and need no Library of Congress lookup. Only their zooms touch loc.gov, within its published image-service limit, so in principle one computer feeds about 30-60 issues to read a minute; measured with the Haiku page screen and the queue's claim rounds (2026-12-10), a cloud session fed about 5 a minute. Issues not prepared yet need one lookup each at 15 a minute, which feeds about 9 to read a minute (about 40 Codex lanes busy).
- **Measured on one Codex account (2026-12-07/08):** 25 lanes read up to 360 issues an hour, using 2.5-3 points of that plan's weekly meter an hour (about 0.008 points an issue). That plan's week is about 12,000 read issues, used up in about 35 hours at that pace. A plan k times larger needs about 1.25 x k issues read a minute, all week. Issues not prepared yet cover up to about 7x; beyond that the week is used up only while prepared issues last. The log says when the feed, not the lane count, is the limit (`work/lanes/<date>.log`, lines starting `--auto:`).

**Codex runs unmetered** (since 2026-12-09; the Codex meter kept stopping runs falsely): no meter is read, no
`--week-stop-at` or percentage stop applies, and `--auto` keeps its lane count (it drops only on errors). When Codex's
own usage limit is hit, the readers release their issue and lanes.py pauses new lanes (15, 30, then 60 minutes) and
tries again. `--max-issues N`, `--hours H` and `--until` still cap the run. `--meter` (or `QUEUE_CODEX_METER=1`)
turns the metered behaviour back on.

**No meter, no blind run (Claude, or Codex with `--meter`).** lanes.py stops at the limits above only when it can
read the plan meter. If the meter stays unreadable for 30 minutes, it stops instead of running without a limit. Where
the meter can't be read (the doctor says so), give the budget yourself: `--no-meter --max-issues N`, `--no-meter --hours H` or `--no-meter
--until 07:30`. `--max-issues` and `--hours` also cap a metered run.

Check it with `tail work/lanes/$(date +%F).log` (Windows: open the newest file in `work\lanes\`). Send the owner the `--auto:` lines if the weekly meter is far from 97% near the reset.

**Easiest: the overnight runner on your own computer.** In a terminal, from the repository folder, after installing Claude Code and logging in once:
```
python3 scripts/overnight.py --who "Your Name" --until 07:30
```
It runs local-market work with no permission prompts (only the commands in `.claude/headless-settings.json` are allowed; pushes to main and deletions are refused). It uses each 5-hour window up to 99% and sleeps until the window resets, then starts again by itself. It stops for the week at 99.5% of the weekly limit, and stops at the time you give. It keeps the computer awake; leave it plugged in. Ctrl-C stops it and releases unread issues. Logs are in `work/overnight/`.

In the cloud instead:

A session stops when it hits the 5-hour usage limit, and nothing restarts it when the limit resets. To use your usage while you sleep, set up an **hourly scheduled run** (Claude calls it a routine). Each run starts a fresh session, picks up your unfinished task where the last one stopped, and keeps going. A run that fires while you're still over the limit is simply rejected, and the next hour's run goes ahead, so at most about an hour is lost after each reset.

**Set it up once (for the human), at [claude.ai/code/routines](https://claude.ai/code/routines):**
1. New routine. Repository: `captgouda24/Newspaper-scans`. Model: the one the collaborator page says to use. Use the same environment as your normal sessions (network access to www.loc.gov, tile.loc.gov and huggingface.co).
2. Trigger: schedule, **every hour**.
3. Prompt (put your name in place of YOUR NAME):
```
I'm a collaborator on the Newspaper-scans project. My name is YOUR NAME. This is an unattended scheduled run: nobody is watching, so don't ask questions; decide sensibly and note doubts in the task notes.
1. Run: python3 scripts/doctor.py --who "YOUR NAME". If its last line is not READY, stop and report the FAILED lines.
2. Read COLLABORATE.md and follow "What the session does" from step 3 (local market prices, with the feeder), with budget "window" (use this 5-hour window). Don't ask me for a budget.
3. Keep going until the feeder prints FINISHED or usage runs out; then run feeder.py stop --who "YOUR NAME".
Push only to the queue-state branch through scripts/queue.py; never push to main. Don't use paid APIs.
```
4. Save it. To stop, pause or delete the routine on the same page. Turn it off if you want your usage for something else.

**Notes.** Runs push to the `queue-state` branch only because the prompt and the queue script tell them to. If your runs report that a push to `queue-state` was refused, tell the project owner. If you'd rather work in a terminal on your own computer, an interactive `claude` session left open waits for the limit to reset and then carries on by itself (the "auto-continue at usage limit" setting, on by default for subscriptions). It stops if the terminal is closed or a permission prompt comes up, so use a permission mode that doesn't ask.

**For Claude on Dun or ads tasks (every session, scheduled or not):** run `queue.py checkpoint` after each finished page or batch. It saves your partial output to the queue branch and refreshes your claim. If the session is cut off, the next run resumes from that point instead of starting the task over. A claim with no checkpoint for 12 hours after it was made, or 48 hours after its last checkpoint, reopens for others. For unattended Dun or ads runs the owner asked for, claim with `queue.py claim --who "YOUR NAME" --unattended --batch 5 --daily-limit N`: it resumes your unfinished tasks first, prints `BUSY` if another run of yours is active and `DAILY LIMIT REACHED` at N tasks a day; stop on either.

## Which model
Use only frontier models, from any provider: the most capable model available. No small, fast or cheap variants ("mini", "flash", "lite", "nano", Haiku). If the session can see which model it is running, put it in the `--notes` of each task.

**Effort setting (Claude).** Run the most capable Claude model (Opus) at **medium** effort for `ads_page`, for the main session and for worker subagents. In Claude Code, choose the effort level in `/model`. In a test on 20 ads, medium was as accurate as high and max and used about 45% fewer tokens than max (`notes/efficiency.md`, section 3). Higher effort costs more and does not read more accurately. Other models: use their highest reasoning setting until they have been tested.

## If you are not Claude (OpenAI, Google or another model)
**How to work: follow `AGENTS.md`** (Codex and Gemini CLI read it automatically). **For local market prices, that is all you need: skip the rest of this section.** Your tool can't start Claude subagents, so use the feeder's single-agent mode (`feeder.py solo`). For local market prices there is no test to run first: work real issues, and Claude sessions re-read a share of them blind to check the model (`scripts/models/compare_checks.py`). The rules below apply to the other task types.

The rest of this section is for the other task types. Output from other models must be tested for accuracy and comparability before it is used. Put the exact model and setting in `--who` (e.g. `"Jane Doe (Gemini 3 Pro, high)"` or `"Jane Doe (GPT-6.1 Terra, xhigh)"`). Use only a frontier model at its highest setting, except for OpenAI models on local market prices: use **GPT-6.1 Terra at xhigh** (GPT-6.1 Sol at medium is still accepted; not GPT-6.2 Astra or ultra), which the queue enforces.

**Check `models_tested.md` on the `queue-state` branch first** (in your queue worktree, `~/.newspaper-queue/models_tested.md`, after `git -C ~/.newspaper-queue pull`; or [on GitHub](https://github.com/captgouda24/Newspaper-scans/blob/queue-state/models_tested.md)). It lists every non-Claude model that has been tested or is being tested, and what it is cleared for.
- **If your model is not listed, you are its first user, and your job is to test it.** Add a row for it with status `testing`, your name and today's date, then commit and push it from the queue worktree (`git -C ~/.newspaper-queue commit -am "models: testing <model>" && git -C ~/.newspaper-queue push origin HEAD:queue-state`; pull with rebase and retry if the push is rejected). Never push to `main`. Then run the accuracy test below and nothing else. Report the printed results to the human and stop.
- **If it is listed as `testing` by someone else**, don't test it again and don't claim tasks: tell the human and stop, unless the row is more than 7 days old.
- **If it is listed as cleared** for a task type, you may claim that type like anyone else. If it is listed as `not cleared`, don't use it.

**The accuracy test** (for the first user of a model; the same items a Claude session has done, so results can be compared):
1. **Newspaper ads (`ads_page`).** Do the four test pages in `work/model_tests/ads_page/params.json` exactly as an ordinary `ads_page` task, following `work/types/ads_page.md`, with output in a local folder (e.g. `/tmp/modeltest/out`). Don't look at `output/ads_page_test/` or `output/ads_recall/` before you finish; those hold the answers. Validate with `python3 -I scripts/ads/validate_page.py work/model_tests/ads_page/params.json /tmp/modeltest/out`, then score with `python3 -I scripts/models/compare_ads_page.py /tmp/modeltest/out`. It prints recall of hand-labelled ads, the number of ad records, items and priced items against the reference, and the share of reference prices reproduced. (The reference was made under an earlier version that recorded fewer unpriced items, so a model may find more items than the reference; that is fine. Fewer ads, or missing prices, is not.)
2. **Local market prices (`market_local`):** no test; checked on real work (above).
3. **Every other type that has a calibration set** (`python3 scripts/queue.py calibrate --who "<name (model)>" --type <type>`, then `calibrate-score`). This records the score on the queue branch.
4. In your report to the human give: the model and setting, each score as printed, how long it took, and the usage it took (tokens or the usage meter before and after).
5. Update your row in `models_tested.md` on `queue-state` with the scores and status `tested, awaiting owner`, and push it. The project owner decides whether the model is cleared, cleared with checks (some of its tasks redone by Claude), or not cleared, and records that in the same file.

Don't claim real tasks with a model until its row says it is cleared for that task type.

## Work in parallel (the biggest speed-up)
*For Dun and ads tasks. For local market prices the feeder (or `lanes.py`) already works in parallel: skip this section and "Working efficiently".*
A finished two-page task has been taking 3–15 minutes of wall-clock time and only about 1% of a 5-hour usage allowance. Working one task at a time, a session runs out of hours long before it runs out of usage. So keep many workers busy at once:
- **Claim a batch:** `claim --batch 5`. In unattended runs `--unattended --batch 5` first resumes all your unfinished tasks, then tops up with new ones.
- **Fetch all the pages** of the batch, one task after another (`fetch_page_tiles.py` for each task's params; keep to one fetch at a time, so the Library of Congress servers see about one request a second from you). Start workers for a task as soon as its fetch finishes; don't wait for the whole batch.
- **Start every worker as a `scan-worker`** (`subagent_type: "scan-worker"` in the Agent call). The type is defined in `.claude/agents/scan-worker.md` and carries only the Read, Write and Bash tools. A general-purpose worker carries about 60k tokens of tool definitions it never uses and re-reads them on every turn; a scan-worker carries about 7k. Tested 2026-12-06 (`output/lean_worker_test/` on branch `claude/lean-worker`): a Dun page side cost 31% less with the same accuracy, and on ads the saving is about $0.50 per page. If the Agent tool says the type is not found, your session started before the file existed or outside the repo: start a new session from the repo folder. Use `general-purpose` only if that is impossible, and say so in your task notes.
- **One worker subagent per page, all at once.** Start them with parallel Agent calls in a single turn: 10 pages means 10 workers running together. Each worker gets the instruction file, its page folder and its output folder, writes its files, and replies in one line. If a page is dense (many ads, classified columns), split it: one worker per group of columns.
- **The coordinator only coordinates.** While workers run, it fetches the next task's pages. When a task's workers have all replied, it validates that task, runs `checkpoint`, and then `done`, with each task's own notes and token totals.
- **Then claim the next batch.** Parallel work uses your allowance faster, not more per page: keep to the budget the human chose in step 0, and size the last batch to fit it.

## Working efficiently (saves your usage)
Images are the main cost, and every image left in a long conversation is re-sent on each later step. So:
- **Coordinator plus workers.** The main session never opens images itself. It claims the task, fetches the images, then hands each small batch (a column of crops, a few ads, or one page's tiles) to a fresh subagent with the instruction file. The worker writes its output files and replies in one line. The main session validates and submits.
- **Don't read outputs back** into the main session; run the validator and read only its summary.
- **Batch your tool calls.** Each tool call re-sends the whole conversation. Open several images in one turn (parallel reads), and write a page's records with one script call rather than one call per file.
- **Keep shell output short** (`| tail -3`, no printing whole files or JSON).
- **Start a fresh session after 3–4 batches.** Release nothing; just finish the current batch first.
- **Record usage.** Note your usage meter (the percentage shown in Claude's settings) before and after each task, and put both in `--notes` ("usage 41%->44%"). This is how the project measures real cost per task.
A task type's instruction file may give a more specific version of this; follow it.

## Testing: transcribe known items first, then compare
Each task type gets a calibration set: a small batch whose correct answers were checked by hand, kept in `work/gold/<type>/`.
1. Run `python3 scripts/queue.py calibrate --who "<name>" --type <type>`. It prints a work folder and a parameter file, just like a claim.
2. If the calibration parameters include a `"setup"` command, run it from the repository root first (it fetches that type's instruction file and scripts; don't commit them). Then do the calibration batch exactly as you would a real task, following `work/types/<type>.md` and any `note` in the parameters.
   - Don't look at the answers in `work/gold/<type>/answers/`. Looking defeats the test.
3. Run `python3 scripts/queue.py calibrate-score --who "<name>" --type <type> --results <your output folder>`.
   - It compares your output with the known answers field by field and prints the accuracy.
   - It records pass or fail on the queue branch.
4. **If it passes,** claim real tasks.
   - The queue won't give real tasks of that type to anyone who hasn't passed, unless the type has no calibration set yet.
5. **If it fails,** stop. Tell the human which fields were wrong. Don't retry until the owner has looked: a failure usually means the instructions are unclear, which is worth fixing for everyone.

After calibration, quality is checked in three ways:
- **Hidden duplicates.** A few tasks are done by two different people, without either knowing which. Disagreements are flagged for review.
- **Owner spot checks.** The owner hand-checks a sample of finished tasks of each type against the page images.
- **Recalibration.** When the instructions for a type change version, calibration is repeated.

## Optional: fetch Advantage Archives pages (adv_fetch)
A machine can also fetch newspaper pages from the Advantage Archives sites for the queue (no model, no usage; network,
disk and a Hugging Face account). Reading tasks never need this or any Hugging Face token.
1. Make a free account at huggingface.co and a token with the **write** role (Settings, Access Tokens). It only writes to
   your own dataset: never ask for, or use, a token of the project's account.
2. `pip install huggingface_hub`, then `hf auth login` (older versions: `huggingface-cli login`; or set `HF_TOKEN`).
3. From the repository folder: `python3 scripts/portal/adv_fetch.py work --who "<your name>" --hours 8`
Shards go to your own public dataset `<your HF user>/newspaper-scans-shards` (made on first use); the done record lists
each file's sha256 and the project's GitHub Actions copies them into its dataset after checking. At most 5 machines
fetch at once (everyone together, ~1.7 requests/s to the server); if the server shows strain, everyone pauses
automatically. Without a write token the command stops before claiming anything.

## Rules
- The repository is public. Everything pushed (code, notes, results) can be seen by anyone. Don't push anything whose terms of use forbid redistribution, and never push secrets.
- No paid APIs. All model work happens inside your own Claude session.
- Never push to `main` or to anyone else's results. `queue.py` handles all writes, and it writes only to the `queue-state` branch.
- Results are small text files (JSON or CSV). Never commit page images; re-download them from the Library of Congress when needed.
- **What the scripts delete.** Only regenerable caches under `work/` in this checkout: page images and OCR of issues the queue has already accepted (`work/queue-tasks/`, `scripts/disk_guard.py`), reader logs older than 2 days (`work/lanes/`), and their own temporary files. Never results, data, the repository's files or anything else of yours. To turn even that off (for example if your agent is told never to delete files), add `--keep-cache` to `lanes.py` or `feeder.py run`, or set `MARKET_KEEP_CACHE=1`. The disk then fills quickly (a 32-lane run once filled 30 GB in a few hours), and below 4 GB free the feeder stops claiming, so watch the free space. `python3 scripts/disk_guard.py` frees it later.
- When unsure, record the problem in `--notes` rather than guessing. Notes are read before the data is merged.

## How the queue avoids duplicate work
Each claim is a file `claims/<task_id>.json` pushed to the `queue-state` branch. If two people claim the same task at the same moment, git rejects the second push. The script then picks a different task, so nobody wastes effort on the same task. `STATUS.md` on that branch shows progress by task type and by collaborator.
