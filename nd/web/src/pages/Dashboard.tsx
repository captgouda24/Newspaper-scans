import { useEffect, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { ago, clock, n, type Progress } from '@/lib/api'

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-lg border bg-card px-3.5 py-2.5">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-2xl font-semibold tabular-nums leading-tight mt-0.5">{value}</div>
      {sub && <div className="text-xs text-muted-foreground mt-0.5 tabular-nums">{sub}</div>}
    </div>
  )
}

function Bar({ done, total }: { done: number; total: number }) {
  const pct = total ? (100 * done) / total : 0
  return (
    <div className="flex items-center gap-2 min-w-40" title={`${done} of ${total} tasks`}>
      <div className="h-2 flex-1 rounded-full bg-secondary overflow-hidden">
        <div className="h-full bg-primary rounded-full transition-all duration-700" style={{ width: `${pct}%` }} />
      </div>
      <span className="tabular-nums text-xs w-11 text-right">{pct.toFixed(pct > 0 && pct < 100 ? 1 : 0)}%</span>
    </div>
  )
}

const head = 'h-8 text-xs whitespace-nowrap'
const cell = 'py-1.5 whitespace-nowrap tabular-nums'

export default function Dashboard({ data }: { data: Progress | null }) {
  const [now, setNow] = useState(Date.now() / 1000)
  useEffect(() => { const t = setInterval(() => setNow(Date.now() / 1000), 5000); return () => clearInterval(t) }, [])
  if (!data) return <p className="text-sm text-muted-foreground">Loading…</p>
  const d = data
  const pct = d.tasks ? (100 * d.done) / d.tasks : 0
  const eta = d.done >= d.tasks ? 'finished' : d.eta_hours == null ? 'no work in the last hour' : d.eta_hours < 1 ? `${Math.round(d.eta_hours * 60)} min left` : `${d.eta_hours.toFixed(1)} h left`
  const queued = d.queue.queued?.tasks ?? 0, leased = d.queue.leased?.tasks ?? 0
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2.5">
        <Tile label="Tasks done" value={`${n(d.done)} / ${n(d.tasks)}`} sub={`${pct.toFixed(1)}% · ${n(leased)} running · ${n(queued)} queued`} />
        <Tile label="Rows extracted" value={n(d.rows)} sub={d.done ? `${n(Math.round(d.rows / d.done))} per task` : undefined} />
        <Tile label="Tasks in the last hour" value={n(d.tasks_last_hour)} sub={eta} />
        <Tile label="Failing a rating check" value={d.rows ? `${((1000 * d.hard) / d.rows).toFixed(1)} / 1,000` : '0'} sub={`${n(d.hard)} rows`} />
        <Tile label="Lines flagged for review" value={d.rows ? `${((100 * d.review) / d.rows).toFixed(1)}%` : '0%'} sub={`${n(d.review)} lines`} />
        <Tile label="GPU time used" value={`${(d.gpu_seconds / 3600).toFixed(1)} h`} sub={d.done ? `${Math.round(d.gpu_seconds / d.done)} s per task` : undefined} />
      </div>

      <Card className="py-3 gap-2">
        <CardHeader className="px-4"><CardTitle className="text-sm">Volumes</CardTitle></CardHeader>
        <CardContent className="px-4 overflow-x-auto">
          <Table>
            <TableHeader><TableRow>
              {['Edition', 'Volume', 'Progress', 'Tasks', 'Rows', 'Rating check fails / 1,000', 'Flagged', 'GPU h', ''].map((h, i) =>
                <TableHead key={i} className={head + (i > 2 && i < 8 ? ' text-right' : '')}>{h}</TableHead>)}
            </TableRow></TableHeader>
            <TableBody>
              {d.volumes.map((v) => (
                <TableRow key={v.loc}>
                  <TableCell className={cell}>{v.edition}</TableCell>
                  <TableCell className={cell + ' font-mono text-xs'}>{v.loc}</TableCell>
                  <TableCell className={cell}><Bar done={v.done} total={v.tasks} /></TableCell>
                  <TableCell className={cell + ' text-right'}>{n(v.done)} / {n(v.tasks)}</TableCell>
                  <TableCell className={cell + ' text-right'}>{n(v.rows)}</TableCell>
                  <TableCell className={cell + ' text-right'}>{v.rows ? ((1000 * v.hard) / v.rows).toFixed(1) : ''}</TableCell>
                  <TableCell className={cell + ' text-right'}>{v.rows ? ((100 * v.review) / v.rows).toFixed(1) + '%' : ''}</TableCell>
                  <TableCell className={cell + ' text-right'}>{(v.seconds / 3600).toFixed(1)}</TableCell>
                  <TableCell className={cell + ' text-right'}><a className="underline underline-offset-2 text-sm inline-block py-3 md:py-1 px-1" href={`#/browse/${v.loc}`}>browse</a></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="space-y-4">
        <Card className="py-3 gap-2">
          <CardHeader className="px-4"><CardTitle className="text-sm">Workers seen in the last day</CardTitle></CardHeader>
          <CardContent className="px-4 overflow-x-auto">
            <Table>
              <TableHeader><TableRow>
                {['Card', 'Now', 'Tasks / h', 'Version', 'Seen'].map((h) => <TableHead key={h} className={head}>{h}</TableHead>)}
              </TableRow></TableHeader>
              <TableBody>
                {d.workers.length === 0 && <TableRow><TableCell colSpan={5} className="text-muted-foreground text-sm">No worker has checked in today.</TableCell></TableRow>}
                {d.workers.map((w) => (
                  <TableRow key={w.id}>
                    <TableCell className={cell}>{w.gpu}</TableCell>
                    <TableCell className={cell}>
                      {w.stretch
                        ? <span><Badge variant="secondary" className="mr-1.5">working</Badge>task {Math.min((w.tasks_done ?? 0) + 1, w.stretch_tasks ?? 1)} of {w.stretch_tasks} · {w.loc} {w.first_image}–{w.last_image}</span>
                        : <Badge variant="outline">{w.active ? 'idle' : 'offline'}</Badge>}
                    </TableCell>
                    <TableCell className={cell}>{w.tasks_hour || ''}</TableCell>
                    <TableCell className={cell + ' font-mono text-xs'}>{w.version ?? ''}</TableCell>
                    <TableCell className={cell + ' text-muted-foreground'}>{ago(w.last_seen, now)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card className="py-3 gap-2">
          <CardHeader className="px-4"><CardTitle className="text-sm">Latest results received</CardTitle></CardHeader>
          <CardContent className="px-4 overflow-x-auto">
            <Table>
              <TableHeader><TableRow>
                {['At', 'Volume', 'Scans', 'Tasks', 'Rows', 'Check fails', 's / task', 'Card', 'Version'].map((h, i) =>
                  <TableHead key={h} className={head + (i > 2 && i < 7 ? ' text-right' : '')}>{h}</TableHead>)}
              </TableRow></TableHeader>
              <TableBody>
                {d.recent.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className={cell} title={ago(r.at, now)}>{clock(r.at)}</TableCell>
                    <TableCell className={cell + ' font-mono text-xs'}><a className="underline underline-offset-2 inline-block py-3 md:py-0" href={`#/browse/${r.loc}/D${r.loc}_${String(r.first_image).padStart(4, '0')}`}>{r.loc}</a></TableCell>
                    <TableCell className={cell}>{r.first_image}–{r.last_image}</TableCell>
                    <TableCell className={cell + ' text-right'}>{r.tasks}</TableCell>
                    <TableCell className={cell + ' text-right'}>{n(r.rows)}</TableCell>
                    <TableCell className={cell + ' text-right'}>{n(r.hard)}</TableCell>
                    <TableCell className={cell + ' text-right'}>{r.tasks ? Math.round(r.seconds / r.tasks) : ''}</TableCell>
                    <TableCell className={cell}>{r.gpu}</TableCell>
                    <TableCell className={cell + ' font-mono text-xs'}>{r.version ?? ''}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
