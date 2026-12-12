import { Fragment, useEffect, useState } from 'react'
import { get, n } from '@/lib/api'
import { cn } from '@/lib/utils'

// town, margin symbol, firm, trade, capital, credit, flag
type SampleRow = [string, string, string, string, string, string, string]
type Sample = {
  img: string; w: number; h: number; edition: string; state: string; image: number; side: string; column: number; segment: number
  rows: SampleRow[]
}

const title = (s: string) => s.toLowerCase().replace(/(^|[^a-z])([a-z])/g, (_, a, b) => a + b.toUpperCase())

function Strip({ s }: { s: Sample }) {
  const src = `/api/v1/img/samples/${encodeURIComponent(s.img)}`
  const th = 'text-left font-medium text-muted-foreground text-xs px-2 py-1.5 border-b whitespace-nowrap'
  const td = 'px-2 py-1 border-b align-top'
  let town: string | null = null
  return (
    <section className="grid md:grid-cols-[minmax(0,26rem)_minmax(0,1fr)] gap-4 items-start border-t py-5">
      <h2 className="md:col-span-2 font-semibold">
        {s.edition.slice(0, 4)}, {title(s.state)}{' '}
        <span className="font-normal text-muted-foreground">· scan {s.image}, {s.side === 'L' ? 'left' : 'right'} page, column {s.column}, part {s.segment}</span>
      </h2>
      <a href={src} className="block border rounded-md overflow-hidden bg-white max-h-[70svh] md:max-h-none overflow-y-auto">
        <img loading="lazy" width={s.w} height={s.h} src={src} alt="Scan strip" className="block w-full h-auto" />
      </a>
      <div className="overflow-x-auto border rounded-md bg-card">
        <table className="w-full text-sm leading-snug border-collapse">
          <thead><tr><th className={th}></th><th className={th}>Firm</th><th className={th}>Trade</th><th className={th}>Capital</th><th className={th}>Credit</th></tr></thead>
          <tbody>
            {s.rows.map(([t, sym, firm, trade, cap, cred, flag], i) => {
              const head = t !== town
              town = t
              return (
                <Fragment key={i}>
                  {head && <tr><td colSpan={5} className={td + ' font-semibold pt-3'}>{t}</td></tr>}
                  <tr className={cn(flag && 'bg-amber-100 dark:bg-amber-900/40')}>
                    <td className={td}>{sym}</td><td className={td}>{firm}</td><td className={td}>{trade}</td>
                    <td className={td}>{cap}</td><td className={td}>{cred}</td>
                  </tr>
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default function Samples() {
  const [d, setD] = useState<{ done: number; rows: number; samples: Sample[] } | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { document.title = 'Dun Reference Books: results so far' }, [])
  useEffect(() => {
    const ac = new AbortController()
    get<{ done: number; rows: number; samples: Sample[] }>('/api/v1/samples', ac.signal).then(setD).catch((e) => { if (e.name !== 'AbortError') setErr(String(e.message)) })
    return () => ac.abort()
  }, [])
  if (err) return <p className="text-sm text-destructive">Could not load the samples: {err}</p>
  if (!d) return <p className="text-sm text-muted-foreground">Loading…</p>
  return (
    <div className="max-w-6xl mx-auto pb-16">
      <h1 className="text-2xl font-semibold tracking-tight mb-2">Dun Reference Books, read by small local models</h1>
      <p className="my-2">Here are the results so far: {n(d.done)} tasks, {n(d.rows)} rows, from the 1905 and 1910 editions. Below are {d.samples.length}{' '}
        strips picked at random, each with the rows the pipeline wrote for it. Feel free to spot check them.</p>
      <p className="my-2 text-muted-foreground">Unreviewed first readings. Highlighted rows are ones the pipeline's own checks flagged.</p>
      {d.samples.map((s) => <Strip key={s.img} s={s} />)}
    </div>
  )
}
