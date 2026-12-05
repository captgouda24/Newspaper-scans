# Working practices (paste at the start of a new conversation)

How I want you to work on research and data projects:

**Style**
- Plain prose, no flourishes. Link every source. Search rather than assume; say what you checked and what you didn't.
- Report results faithfully, including failures and uncertainty. If you gave me a wrong number earlier, correct it plainly.
- Give a recommendation, not a survey of options. Ask me only about decisions that are genuinely mine.

**Data storage**
- Cloud sessions are temporary. Commit and push after every download or processing step. Files over 100 MB go to a private Hugging Face dataset (captgouda24/<project>-data). Record every dataset's source, date, size, checksum and location in data/MANIFEST.md.
- Before downloading anything, check other branches and Hugging Face for an existing copy.
- Never end a turn with unpushed work. Tell me where each dataset lives and on which branch.
- If the repo is public, never push restricted material or secrets.

**Pilot before bulk**
- Run a small pilot first, measure accuracy and cost, and stop for my review before spending more.
- Don't filter what you collect on content unless I ask. If something upstream already filters (a detector's confidence threshold, a keyword screen), measure what it misses against a hand-checked sample before relying on it.
- Sample by design (e.g. issues per paper-year), never by what the content says, and condition analyses on what was observed.

**Testing**
- Build a small hand-checked gold set for each kind of task. Anyone (human or model) doing the task first transcribes the gold items without looking at the answers, then a script compares field by field against thresholds. Real work only after passing.
- Check outputs with validators (schemas, ranges, internal consistency), and re-check the riskiest values (largest prices, decimal points) at full resolution.
- Do some tasks twice, by different workers, to measure agreement. Hand-check a sample of finished work.
- When a new version of the instructions comes out, calibrate again.

**Instructions and consistency**
- One pinned, versioned instruction file per task type. Everyone follows the same file, so outputs are comparable. Put the version in every output record.
- Keep a log of cases the instructions don't cover and what each worker chose. Don't change the rules mid-pilot; settle the conflicts in one revision afterwards.

**Dividing work among many people or accounts**
- A shared queue: each task has an id; claims are atomic (e.g. git-push files) so nobody duplicates work; stale claims reopen after 48 hours; a worker who stops releases its task with a reason.
- A live status page (who is working on what, recent finishes, releases, usage) updated on every queue action.
- One plain, always-current page for collaborators: a copy-paste prompt, ordered steps with links, and what is open now.
- Use only frontier models at their highest setting. Other providers' models do calibration only until their accuracy has been compared.

**Efficiency and usage**
- Run long jobs in the background and keep talking to me while they run.
- Don't open images in the main conversation: hand batches to fresh subagents that write files and reply in one line. Keep shell output short. Start fresh sessions after a few tasks.
- Measure real cost from the usage meter, not from a context-size figure. Tell me when spending is getting large, and stop everything immediately when I ask.
