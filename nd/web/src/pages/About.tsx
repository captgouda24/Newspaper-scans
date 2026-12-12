import type { ReactNode } from 'react'

// What this site is, how the pipeline works step by step, what is stored, and what is still open.
// Written on 2026-12-10; the figures are from that day.

const H2 = ({ children }: { children: ReactNode }) => <h2 className="text-lg font-semibold mt-9 mb-2 pt-5 border-t">{children}</h2>
const Code = ({ children }: { children: ReactNode }) => <code className="font-mono text-[1em] bg-muted px-1 rounded">{children}</code>
const UL = ({ children }: { children: ReactNode }) => <ul className="list-disc pl-5 space-y-1.5 my-2">{children}</ul>

function Step({ n, title, file, gpu, children, stored }: { n: string; title: string; file?: string; gpu?: boolean; children: ReactNode; stored?: ReactNode }) {
  return (
    <div className={'rounded-lg border bg-card px-3.5 py-3 ' + (gpu ? 'border-primary/60' : '')}>
      <h3 className="font-semibold flex flex-wrap items-baseline gap-x-2">
        <span className="font-mono text-sm text-muted-foreground">{n}</span>{title}
        {gpu && <span className="text-sm font-normal border border-primary/60 rounded-full px-2">GPU</span>}
        {file && <span className="font-mono text-sm font-normal text-muted-foreground ml-auto">{file}</span>}
      </h3>
      <div className="mt-1 text-[0.95rem]">{children}</div>
      {stored && <div className="mt-2 pt-2 border-t border-dashed text-sm text-muted-foreground"><b className="text-foreground font-semibold">Stored: </b>{stored}</div>}
    </div>
  )
}
const Arrow = () => (
  <div className="h-6 flex justify-center items-center text-muted-foreground" aria-hidden="true">
    <svg width="14" height="20" viewBox="0 0 14 20"><path d="M7 0v16M2 11l5 6 5-6" fill="none" stroke="currentColor" strokeWidth="1.5" /></svg>
  </div>
)

export default function About() {
  return (
    <article className="max-w-[50rem] mx-auto leading-relaxed pb-10">
      <h1 className="text-2xl font-semibold tracking-tight mt-2">About this site</h1>
      <p className="mt-2 text-[1.05rem]">
        Two small fine-tuned models read the Dun Reference Books, line by line, on ordinary graphics cards. This site hands out
        the work, stores the results and lets you look at them. It is research: the rows are unreviewed first readings.
      </p>

      <H2>What is here</H2>
      <UL>
        <li><a className="underline underline-offset-2 inline-block py-3 -my-3" href="/#/">Dashboard</a>: live totals, progress per volume, the cards at work and the latest results. Volunteers are shown by their card only.</li>
        <li><a className="underline underline-offset-2 inline-block py-3 -my-3" href="/#/browse">Browse rows</a>: pick a volume and a task, filter the rows, and click a row to see the strip of the scan it was read from, with what each reader wrote and which reading was kept.</li>
        <li><a className="underline underline-offset-2 inline-block py-3 -my-3" href="/report">Report</a>: how the readers were trained and checked, what it costs, what did not work.</li>
        <li><a className="underline underline-offset-2 inline-block py-3 -my-3" href="/results">Samples</a>: random strips next to their rows, for spot checks.</li>
      </UL>

      <H2>The pipeline, step by step</H2>
      <p className="text-sm text-muted-foreground mb-3">Outlined steps run on the GPU, the rest on the CPU. "Stored" is what is kept for each step.</p>
      <Step n="0" title="The coordinator hands out a stretch">
        Up to 5 tasks in book order from one volume. A task is 2 scans (4 printed pages). The town the previous stretch ended in comes with it.
      </Step>
      <Arrow />
      <Step n="1" title="Cut each scan into strips" file="dun_crops_local.py" stored="per strip, its pixel box on the full scan and whether the columns were fitted or equal.">
        <UL>
          <li>Download the scan from the Library of Congress and find the text box of the left and right page.</li>
          <li>Find the 5 columns by fitting six lines to the gutters. If the fit is poor, fall back to five equal parts.</li>
          <li>Cut every column into 3 parts that overlap a little: 30 strips a scan, 60 a task.</li>
        </UL>
      </Step>
      <Arrow />
      <div className="grid sm:grid-cols-3 gap-2.5">
        <Step n="2a" title="Reader A" gpu>Fine-tuned GLM-OCR. Reads each strip as two halves, text rejoined. A half that loops is read again whole.</Step>
        <Step n="2b" title="Reader B" gpu>Fine-tuned OvisOCR3. Reads each strip whole, at the same time as A.</Step>
        <Step n="2c" title="City headings" gpu>A text detector finds wide headings across the page; the stock GLM-OCR reads them. Once per stretch.</Step>
      </div>
      <div className="mt-2.5">
        <Step n="" title="" stored="per strip, every line each reader wrote, with its lowest token probability.">
          Both readers write one line per printed line: <Code>T|town|county|…</Code> for a town heading,{' '}
          <Code>F|mark|firm|trade|capital|credit|notes</Code> for a firm, <Code>X|…</Code> for a problem.
        </Step>
      </div>
      <Arrow />
      <Step n="3" title="Merge the two readings, strip by strip" file="dun_merge.py"
        stored="per strip, the kept lines and the rule set used. Every disagreement also goes on the review list with the other reading.">
        <UL>
          <li>Firm lines are paired by firm name. Same name, capital and credit: A's line is kept.</li>
          <li>They differ: a rule decides if one applies, in this order. (1) Rating fields that hold no rating code lose. (2) Same text cut into fields differently: the fuller split wins. (3) A trade that breaks off with no ratings loses to the longer one.</li>
          <li>No rule applies: the more confident reader's line is kept.</li>
          <li>A line only one reader has is kept if its confidence is at least 0.5.</li>
          <li>A reading that loops is dropped and the other reader is used alone.</li>
          <li>Town headings: A's, plus any real heading only B read.</li>
        </UL>
        <p className="mt-1">The rules only choose between the two readings. They never change the text.</p>
      </Step>
      <Arrow />
      <div className="grid sm:grid-cols-2 gap-2.5">
        <Step n="4" title="Format check" file="dun_pipeline.py">Lines outside the format become problem notes. Firm lines with low confidence or an invalid rating go on the review list.</Step>
        <Step n="5" title="Towns" file="dun_towns.py">Column tops and heading bands are named from the city headings (2c), the strip positions (1) and the town carried in.</Step>
      </div>
      <Arrow />
      <Step n="6" title="Build the rows" file="scripts/dun/build_rows.py"
        stored={<>per task, <Code>rows.csv</Code>, <Code>check_report.txt</Code>, <Code>review.csv</Code>, the town carried out, and <Code>trace.json.gz</Code> with everything marked "stored" above.</>}>
        <UL>
          <li>The project's own script, unchanged: one row per firm line, with the town above it.</li>
          <li>Rows read twice in the overlap of two strips are joined.</li>
          <li>Ratings are decoded with the edition's key (worth range, credit grade); codes the key does not allow are hard errors.</li>
        </UL>
      </Step>
      <Arrow />
      <Step n="7" title="Send to the coordinator" file="nd_worker.py">
        One upload per stretch. The coordinator checks the files, stores them, records the worker version, the card and the reader
        files used, and queues the next stretch with the new carried town.
      </Step>

      <H2>What is recorded for every task</H2>
      <p>Since worker 0.4.0 each task uploads a trace of about 100 KB:</p>
      <UL>
        <li>the pixel box of every strip and how its columns were cut;</li>
        <li>every line each reader wrote, with its confidence;</li>
        <li>the merged lines and the rule set used;</li>
        <li>the town carried in.</li>
      </UL>
      <p>
        Each result also records the worker version, the card and the checksums of the reader files. With the trace, a task's rows can be
        rebuilt with no GPU (<Code>nd/server/tools/rebuild_task.py</Code>), so a change to the merge rules or the row checks can be applied
        to everything already read. On a test task the rebuilt rows were byte-identical.
      </p>
      <p className="mt-2">
        Tasks read before 2026-12-10 have no trace: all of the 1905 edition and most of 1910. For those the row browser shows the whole
        scan, not the strip.
      </p>

      <H2>Rented cards</H2>
      <UL>
        <li>A 16 GB card is enough. On a rented RTX 5060 Ti a task took about 100 to 130 seconds.</li>
        <li>The same task read on that card and on the project's own machine gave 99.84% identical rows on name and ratings.</li>
        <li>The test hour was billed $0.60 including the model downloads; the card was listed at $0.10 an hour and charged $0.156 with disk and network.</li>
        <li>A rented card starts from a ready-made image with everything inside: about 4 minutes to download and unpack it, 2 more until the three model servers are ready (they start together). With the install script it used to take 14 to 25 minutes.</li>
        <li>The image's layers are downloaded straight from Cloudflare R2, at about 200 MB/s per card, so many cards can start at once. Logins and the list of layers stay on the project's own private registry.</li>
        <li>PyTorch's built-in attention is used for the image encoder, because vLLM's own crashed on some drivers. Measured on the same 60 strips, three runs each: 99.2 s against 98.9 s a task, no real difference.</li>
        <li><Code>nd/tools/vast_workers.sh fleet &lt;n&gt;</Code> rents the n cheapest cards and starts a worker on each.</li>
      </UL>

      <H2>New readers for later editions</H2>
      <p>
        Each further edition gets a newly fine-tuned reader version. Publishing one is a single step on the coordinator
        (<Code>use_models.py</Code>). Workers from 0.5.0 check in between stretches, download the new readers, verify the checksums,
        restart their model servers and carry on, with no reinstall. The steps are in <Code>nd/EDITIONS.md</Code>.
      </p>
      <p className="mt-2">This switch-over passed its automated tests but has not yet been exercised on a real card or on Windows.</p>

      <H2>How it is built</H2>
      <UL>
        <li>One Bun app serves this site, its JSON API, the worker protocol, the downloads and the admin pages. The pages are React with shadcn/ui.</li>
        <li>The data is a SQLite database and a folder of result files. The earlier Python coordinator can read and write the same data; it is stopped.</li>
        <li>Results are written to disk as they arrive and unpacked in pieces, so a large upload does not hold up the dashboard or other workers.</li>
        <li>Finished tasks can be queued to be read again with a newer setup (<Code>reread</Code>); the earlier reading is kept beside the new one.</li>
      </UL>

      <H2>Still to decide</H2>
      <UL>
        <li><b className="font-semibold">Whether to re-read the rest of 1905 and 1910.</b> Since 2026-12-10 the readers are version 3, which fixes the 1920 margin symbols (99% against 91% with version 1). About 30% of 1905 is being read again with the current setup to compare.</li>
      </UL>

      <H2>Later, once everything is transcribed</H2>
      <UL>
        <li><b className="font-semibold">Use neighbouring editions to settle names.</b> Most firms appear in several editions under the same town, so a disputed name in 1910 can be checked against 1905 and 1913. This can run over the finished rows, with no new reading.</li>
        <li><b className="font-semibold">A tie-breaker for the lines no rule settles</b> (about 2% of lines, mostly names): a third reader, or Opus on only those lines. Both readings and their confidence are stored for every such line, so this needs no re-reading either.</li>
        <li><b className="font-semibold">Tried and dropped: merging field by field.</b> Taking the name from one reader and the ratings from the other did not beat the whole-line pick on held-out lines, and made one fully checked task worse (15 more wrong names in 3,019 rows).</li>
        <li><b className="font-semibold">Separate checks for towns and margin symbols.</b> Town agreement on held-out tasks was 85 to 97%, well below the other fields.</li>
      </UL>
    </article>
  )
}
