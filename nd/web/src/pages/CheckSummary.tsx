import { useEffect, useState, type ReactNode } from 'react'
import { get } from '@/lib/api'

// How often the pipeline and each Opus pass picked what the reviewers say is right. Numbers come from the server; the
// wording is check_page.summary's.
type Bar = { name: string; note: string; c: number; width: string; pct: string }
type Summary = {
  graded: null | {
    n: number; reviewers: number; cant: number; bars: Bar[]; gap: number
    kinds: { label: string; n: number; cells: string[] }[] | null
    wrong: { n: number; other: number; opus: number } | null
  }
  all: { lines: number; items: number; rules: { settle: number; changed: number } | null; both: number; table: [string, number, number][] }
  reviewers: { who: string; n: number; rows: [string, number][] }[]
  csv: string
}

const s = (k: number, one = '', many = 's') => (k === 1 ? one : many)

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  const c = (j: number) => 'py-1.5 pr-4 border-b text-left' + (j ? ' text-right tabular-nums' : '')
  return (
    <div className="overflow-x-auto my-2">
      <table className="border-collapse text-sm">
        <thead><tr>{head.map((h, j) => <th key={j} className={c(j) + ' font-medium text-muted-foreground'}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((x, j) => <td key={j} className={c(j)}>{x}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

function Fold({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="border-t mt-3 pt-1">
      <summary className="cursor-pointer py-2.5 min-h-11 font-medium">{title}</summary>
      <div className="pb-2">{children}</div>
    </details>
  )
}

export default function CheckSummary() {
  const [d, setD] = useState<Summary | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { document.title = 'Dun readings check: results' }, [])
  useEffect(() => {
    const ac = new AbortController()
    const k = new URLSearchParams(window.location.search).get('k') || ''
    get<Summary>(`/api/v1/check/summary?k=${encodeURIComponent(k)}`, ac.signal).then(setD).catch((e) => { if (e.name !== 'AbortError') setErr(String(e.message)) })
    return () => ac.abort()
  }, [])
  if (err) return <p className="text-sm text-destructive">Could not load the results: {err}</p>
  if (!d) return <p className="text-sm text-muted-foreground">Loading…</p>
  const g = d.graded, h2 = 'text-base font-semibold mt-7 mb-1'
  return (
    <div className="max-w-4xl mx-auto pb-16">
      <h1 className="text-xl font-semibold tracking-tight mb-2">Pipeline against Opus on disputed lines</h1>
      {g ? <>
        <p className="text-[1.05rem] max-w-2xl">How often each one agrees with the people who graded the lines. {g.n} graded lines so far,
          from {g.reviewers} reviewer{s(g.reviewers)}{g.cant ? `; ${g.cant} more were left as "cannot tell"` : ''}.</p>
        <div className="my-4 max-w-3xl">
          {g.bars.map((b) => (
            <div key={b.name} className="grid grid-cols-[1fr_auto] [grid-template-areas:'lab_val'_'track_track'] sm:grid-cols-[15rem_1fr_10rem] sm:[grid-template-areas:'lab_track_val'] items-end sm:items-center gap-x-3.5 gap-y-1 my-4">
              <div className="[grid-area:lab] font-semibold">{b.name}<small className="block font-normal text-sm text-muted-foreground">{b.note}</small></div>
              <div className="[grid-area:track] h-5.5 bg-muted rounded overflow-hidden" title={`${b.c} of ${g.n}`}>
                <div className="h-full bg-primary rounded-r" style={{ width: `${b.width}%` }} />
              </div>
              <div className="[grid-area:val] tabular-nums whitespace-nowrap"><b className="text-2xl">{b.pct}%</b><span className="text-sm text-muted-foreground ml-1.5">{b.c} of {g.n}</span></div>
            </div>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">These are only lines where the pipeline's two readers disagree, about 4% of a book: the hard ones.{' '}
          {g.gap > 0 ? `Opus is ahead by ${g.gap} line${s(g.gap)} of ${g.n}.` : g.gap < 0 ? `The pipeline is ahead by ${-g.gap} of ${g.n}.` : 'The two are level.'}
          {g.n < 150 ? ' Too few lines to read much into small gaps.' : ''}</p>
        {g.kinds && <>
          <h2 className={h2}>By how the pipeline picked</h2>
          <Table head={['', 'Lines graded', ...g.bars.map((b) => b.name)]} rows={g.kinds.map((r) => [r.label, r.n, ...r.cells])} />
        </>}
        {g.wrong && <>
          <h2 className={h2}>Where the pipeline was wrong ({g.wrong.n} lines)</h2>
          <p>On {g.wrong.other} the right reading was the one it set aside; on {g.wrong.n - g.wrong.other} neither reading was right.
            Opus reading unaided got {g.wrong.opus} of these {g.wrong.n} right.</p>
        </>}
      </> : <p className="text-[1.05rem] max-w-2xl">No lines graded yet.</p>}

      <div className="mt-6">
        <Fold title={`Opus against the pipeline on all ${d.all.lines} lines, without a person`}>
          <p className="my-2">{d.all.items} lines where the two readers disagree, drawn at random from the 1905 and 1910 run.</p>
          {d.all.rules && <p className="my-2">"Kept" is the reading the pipeline keeps now. Picking rules added after the set was drawn settle{' '}
            {d.all.rules.settle} of these lines and changed the kept reading on {d.all.rules.changed}.</p>}
          <Table head={['Opus says the right reading is', 'Reading the line unaided', 'Choosing between the two']} rows={d.all.table} />
          <p className="my-2">The two Opus passes give the same verdict on {d.all.both} of {d.all.lines} lines.</p>
        </Fold>
        {d.reviewers.map((r) => (
          <Fold key={r.who} title={`Reviewer: ${r.who} (${r.n} lines answered)`}>
            <Table head={['', 'Lines']} rows={r.rows} />
          </Fold>
        ))}
      </div>
      <p className="mt-6">
        <a href={d.csv} download className="inline-flex items-center min-h-11 px-4 py-2.5 border rounded-lg bg-secondary hover:bg-muted font-medium">Download all answers as CSV</a>
      </p>
    </div>
  )
}
