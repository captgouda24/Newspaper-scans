import { useEffect, useMemo, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { get, n, type Progress, type Rows, type Strip, type Task } from '@/lib/api'
import { cn } from '@/lib/utils'

const COLS = ['image', 'side', 'column', 'segment', 'town', 'margin_trade_symbol', 'firm_name', 'line_of_trade', 'capital_rating_code',
  'credit_rating_code', 'check_flag', 'state', 'county', 'notes', 'worth_low_usd', 'worth_high_usd', 'credit_grade'] as const
type Row = Record<(typeof COLS)[number], string> & { i: number }
const PAGE = 300

function StripPanel({ task, row, onClose }: { task: string; row: Row; onClose: () => void }) {
  const [s, setS] = useState<Strip | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    const ac = new AbortController()
    setS(null); setErr('')
    const q = new URLSearchParams({ task, image: row.image, side: row.side, column: row.column, segment: row.segment, firm: row.firm_name })
    get<Strip>(`/api/v1/strip?${q}`, ac.signal).then(setS).catch((e) => { if (e.name !== 'AbortError') setErr(String(e.message)) })
    return () => ac.abort()
  }, [task, row])
  const reading = (label: string, r: Strip['a']) => {
    const f = r ? r.line.split('|') : []
    return (
      <tr className="border-t align-top">
        <td className="py-1 pr-2 text-muted-foreground whitespace-nowrap">{label}</td>
        {r ? <>
          <td className="py-1 pr-2">{f[1]}</td><td className="py-1 pr-2">{f[2]}</td><td className="py-1 pr-2">{f[3]}</td>
          <td className="py-1 pr-2">{f[4]}</td><td className="py-1 pr-2">{f[5]}</td>
          <td className="py-1 text-right tabular-nums text-muted-foreground">{r.p == null ? '' : r.p.toFixed(2)}</td>
        </> : <td colSpan={6} className="py-1 text-muted-foreground">no line with this name</td>}
      </tr>
    )
  }
  return (
    <aside className="border rounded-lg bg-card flex flex-col min-h-0 lg:h-[calc(100svh-7.5rem)] lg:sticky lg:top-16">
      <div className="flex items-center gap-2 px-3 py-2 border-b">
        <div className="min-w-0">
          <div className="font-medium text-sm truncate">{row.firm_name || '(no name)'}</div>
          <div className="text-xs text-muted-foreground truncate">{row.town}, {row.state} · scan {row.image} {row.side === 'L' ? 'left' : 'right'} page · column {row.column} · part {row.segment}</div>
        </div>
        <Button variant="ghost" size="sm" className="ml-auto min-h-9" onClick={onClose}>Close</Button>
      </div>
      {err && <p className="p-3 text-sm text-destructive">Could not load the strip: {err}</p>}
      {!s && !err && <p className="p-3 text-sm text-muted-foreground">Loading…</p>}
      {s && <>
        <div className="px-3 py-1.5 border-b text-xs flex flex-wrap items-center gap-1.5">
          {s.exact && <Badge variant="secondary">exact strip the readers saw</Badge>}
          {s.cut && <Badge variant="outline">columns {s.cut === 'fitted' ? 'fitted to gutters' : 'in equal parts'}</Badge>}
          {s.version && <span className="text-muted-foreground">worker {s.version}</span>}
          <a className="underline underline-offset-2 ml-auto" href={s.exact ? s.iiif : s.iiif.replace('/pct:25/', '/pct:50/')} target="_blank" rel="noreferrer">{s.exact ? 'open image' : 'open the whole scan'}</a>
        </div>
        {!s.exact && <p className="px-3 py-2 text-xs text-muted-foreground border-b">This task was read before the worker stored where each strip was cut, so the whole scan is shown. The line is on the {row.side === 'L' ? 'left' : 'right'} page, column {row.column}, part {row.segment} of 3 from the top.</p>}
        <div className="overflow-auto bg-white flex-1 min-h-64 max-h-[60svh] lg:max-h-none">
          <img src={s.iiif} alt={s.exact ? `Scan strip containing ${row.firm_name}` : `Whole scan ${row.image}`} className="block w-full h-auto" />
        </div>
        <div className="px-3 py-2 border-t text-xs overflow-x-auto">
          {s.exact ? (
            <table className="w-full">
              <thead><tr className="text-muted-foreground text-left">
                <th className="font-normal pr-2"></th><th className="font-normal pr-2">Mark</th><th className="font-normal pr-2">Firm</th>
                <th className="font-normal pr-2">Trade</th><th className="font-normal pr-2">Cap.</th><th className="font-normal pr-2">Cred.</th>
                <th className="font-normal text-right" title="Lowest token probability on the line">Conf.</th>
              </tr></thead>
              <tbody>{reading('Reader A', s.a)}{reading('Reader B', s.b)}{reading('Kept', s.kept)}</tbody>
            </table>
          ) : <p className="text-muted-foreground">The two readers' own text was not stored for this task.</p>}
          {s.notes.length > 0 && (
            <details className="mt-1.5">
              <summary className="cursor-pointer py-1 text-muted-foreground">{s.notes.length} review note{s.notes.length === 1 ? '' : 's'} on this strip</summary>
              <ul className="mt-1 space-y-1">{s.notes.map((x, i) => <li key={i} className="break-words"><span className="text-muted-foreground">{x.line}</span> {x.reason}</li>)}</ul>
            </details>
          )}
        </div>
      </>}
    </aside>
  )
}

export default function Browse({ hash, progress }: { hash: string; progress: Progress | null }) {
  const [, , locArg, taskArg] = hash.split('/')
  const vols = progress?.volumes ?? []
  const loc = locArg || vols[0]?.loc || ''
  const [tasks, setTasks] = useState<Task[]>([])
  const [tq, setTq] = useState('')
  const [data, setData] = useState<Rows | null>(null)
  const [q, setQ] = useState('')
  const [flagged, setFlagged] = useState(false)
  const [shown, setShown] = useState(PAGE)
  const [sel, setSel] = useState<Row | null>(null)
  const [err, setErr] = useState('')
  const done = vols.find((v) => v.loc === loc)?.done

  useEffect(() => {
    if (!loc) return
    const ac = new AbortController()
    get<{ tasks: Task[] }>(`/api/v1/tasks?loc=${encodeURIComponent(loc)}`, ac.signal).then((r) => setTasks(r.tasks)).catch(() => {})
    return () => ac.abort()
  }, [loc, done])
  const task = taskArg || ''
  useEffect(() => {
    setData(null); setSel(null); setShown(PAGE); setErr('')
    if (!task) return
    const ac = new AbortController()
    get<Rows>(`/api/v1/rows?task=${encodeURIComponent(task)}`, ac.signal).then(setData).catch((e) => { if (e.name !== 'AbortError') setErr(String(e.message)) })
    return () => ac.abort()
  }, [task])

  const rows = useMemo<Row[]>(() => {
    if (!data) return []
    const ix = COLS.map((c) => data.columns.indexOf(c))
    return data.rows.map((r, i) => Object.fromEntries([['i', i], ...COLS.map((c, k) => [c, r[ix[k]] ?? ''])]) as Row)
  }, [data])
  const match = useMemo(() => {
    const s = q.trim().toLowerCase()
    return rows.filter((r) => (!flagged || r.check_flag) && (!s || r.firm_name.toLowerCase().includes(s) || r.town.toLowerCase().includes(s) || r.line_of_trade.toLowerCase().includes(s)))
  }, [rows, q, flagged])
  const taskMatch = useMemo(() => {
    const s = tq.trim().toLowerCase()
    return tasks.filter((t) => !s || String(t.first_image).includes(s) || String(t.last_image).includes(s) || (t.state ?? '').toLowerCase().includes(s))
  }, [tasks, tq])

  if (!progress) return <p className="text-sm text-muted-foreground">Loading…</p>
  const th = 'text-left font-normal text-muted-foreground text-xs px-2 py-1.5 whitespace-nowrap sticky top-0 bg-card border-b'
  const td = 'px-2 py-1 whitespace-nowrap'
  return (
    <div className={cn('grid gap-3 items-start', sel ? 'lg:grid-cols-[15rem_minmax(0,1fr)_minmax(22rem,30rem)]' : 'lg:grid-cols-[15rem_minmax(0,1fr)]')}>
      <div className="border rounded-lg bg-card lg:h-[calc(100svh-7.5rem)] lg:sticky lg:top-16 flex flex-col min-h-0">
        <div className="p-2 space-y-2 border-b">
          <select aria-label="Volume" className="w-full h-10 rounded-md border bg-background px-2 text-base md:text-sm" value={loc}
            onChange={(e) => { window.location.hash = `#/browse/${e.target.value}` }}>
            {vols.map((v) => <option key={v.loc} value={v.loc}>{v.edition} · {v.loc} ({v.done}/{v.tasks})</option>)}
          </select>
          <Input aria-label="Find a task by scan number or state" placeholder="Scan number or state" value={tq} onChange={(e) => setTq(e.target.value)} className="h-10 text-base md:text-sm" />
        </div>
        <div className="overflow-auto max-h-56 lg:max-h-none flex-1">
          {taskMatch.length === 0 && <p className="p-3 text-sm text-muted-foreground">No finished tasks{tq ? ' match' : ' in this volume yet'}.</p>}
          {taskMatch.map((t) => (
            <a key={t.task} href={`#/browse/${loc}/${t.task}`}
              className={cn('flex items-baseline gap-2 px-3 py-2 text-sm border-b last:border-0 hover:bg-secondary/60', t.task === task && 'bg-secondary font-medium')}>
              <span className="tabular-nums">{t.first_image}–{t.last_image}</span>
              <span className="text-xs text-muted-foreground truncate">{t.state ?? ''}</span>
              <span className="ml-auto text-xs tabular-nums text-muted-foreground">{n(t.rows)}</span>
            </a>
          ))}
        </div>
      </div>

      <div className="border rounded-lg bg-card min-w-0">
        {!task && <p className="p-4 text-sm text-muted-foreground">Pick a task on the left: a task is two scans (four printed pages) of the book. Then click a row to see the strip of the scan it was read from.</p>}
        {err && <p className="p-4 text-sm text-destructive">Could not load the rows: {err}</p>}
        {task && !data && !err && <p className="p-4 text-sm text-muted-foreground">Loading…</p>}
        {data && <>
          <div className="flex flex-wrap items-center gap-2 p-2 border-b">
            <span className="text-sm font-medium font-mono">{data.task}</span>
            <span className="text-xs text-muted-foreground tabular-nums">{n(match.length)} of {n(rows.length)} rows</span>
            {!data.trace && <Badge variant="outline">no stored strip positions</Badge>}
            <label className="ml-auto flex items-center gap-1.5 text-sm min-h-10 cursor-pointer">
              <input type="checkbox" className="size-4" checked={flagged} onChange={(e) => { setFlagged(e.target.checked); setShown(PAGE) }} /> failing a check
            </label>
            <Input aria-label="Filter rows" placeholder="Filter by firm, town or trade" value={q} onChange={(e) => { setQ(e.target.value); setShown(PAGE) }} className="h-10 w-full sm:w-64 text-base md:text-sm" />
          </div>
          <div className="overflow-auto lg:max-h-[calc(100svh-11.5rem)]">
            <table className="w-full text-sm border-collapse">
              <thead><tr>
                {['Scan', 'Col.', 'Town', 'Mark', 'Firm', 'Trade', 'Cap.', 'Cred.', 'Worth, $', 'Check'].filter((h) => !sel || (h !== 'Worth, $' && h !== 'Col.')).map((h) => <th key={h} className={th}>{h}</th>)}
              </tr></thead>
              <tbody>
                {match.slice(0, shown).map((r) => (
                  <tr key={r.i} tabIndex={0} onClick={() => setSel(r)} onKeyDown={(e) => { if (e.key === 'Enter') setSel(r) }}
                    className={cn('border-b last:border-0 cursor-pointer hover:bg-secondary/60 focus-visible:outline-2', sel?.i === r.i && 'bg-secondary')}>
                    <td className={td + ' tabular-nums text-muted-foreground'}>{r.image}{r.side}</td>
                    {!sel && <td className={td + ' tabular-nums text-muted-foreground'}>{r.column}.{r.segment}</td>}
                    <td className={td + (sel ? ' max-w-28' : ' max-w-40') + ' truncate'}>{r.town}</td>
                    <td className={td}>{r.margin_trade_symbol}</td>
                    <td className={td + (sel ? ' max-w-48' : ' max-w-72') + ' truncate font-medium'}>{r.firm_name}</td>
                    <td className={td + (sel ? ' max-w-36' : ' max-w-56') + ' truncate'}>{r.line_of_trade}</td>
                    <td className={td}>{r.capital_rating_code}</td>
                    <td className={td}>{r.credit_rating_code}</td>
                    {!sel && <td className={td + ' tabular-nums text-muted-foreground'}>{r.worth_low_usd ? `${n(Number(r.worth_low_usd))}–${n(Number(r.worth_high_usd))}` : ''}</td>}
                    <td className={td}>{r.check_flag && <Badge variant="destructive" className="font-normal">{r.check_flag.replace(/_/g, ' ')}</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {match.length > shown && <div className="p-2"><Button variant="outline" className="w-full min-h-11" onClick={() => setShown(shown + 1000)}>Show more ({n(match.length - shown)} left)</Button></div>}
          </div>
        </>}
      </div>

      {sel && task && <StripPanel task={task} row={sel} onClose={() => setSel(null)} />}
    </div>
  )
}
