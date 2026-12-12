import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'

// Human check of reader disagreements: one scan line at a time, two readings in random order, the visitor says which
// one matches the print. The server never sends which reading the pipeline kept.
const FX = ['name', 'trade', 'cap', 'cred'] as const
type Field = (typeof FX)[number]
type Reading = Record<Field, string>
type Item = { id: string; r1: Reading; r2: Reading; edition: string; town: string; w: number; h: number }
const NAMES: Record<Field, string> = { name: 'Firm', trade: 'Trade', cap: 'Capital', cred: 'Credit' }
const STORE = 'nd-check-who'

const K = new URLSearchParams(window.location.search).get('k') || ''
const q = (path: string) => `${path}?k=${encodeURIComponent(K)}`

function Fields({ r, o }: { r: Reading; o: Reading }) {
  return (
    <div className="grid grid-cols-[5.2rem_1fr] gap-x-2.5 gap-y-0.5 text-base">
      {FX.map((f) => (
        <div key={f} className="contents">
          <span className="text-muted-foreground text-sm pt-0.5">{NAMES[f]}</span>
          <span className="break-words min-w-0">
            {r[f] !== o[f]
              ? <mark className="bg-amber-200 dark:bg-amber-700/60 text-inherit rounded-sm px-0.5">{r[f] || <span className="text-muted-foreground">(blank)</span>}</mark>
              : r[f] || <span className="text-muted-foreground">(blank)</span>}
          </span>
        </div>
      ))}
    </div>
  )
}

export default function Check() {
  const [who, setWho] = useState(() => { try { return localStorage.getItem(STORE) || '' } catch { return '' } })
  const [started, setStarted] = useState(false)
  const [gateMsg, setGateMsg] = useState('')
  const [items, setItems] = useState<Item[]>([])
  const [ans, setAns] = useState<Record<string, string>>({})
  const [fixes, setFixes] = useState<Record<string, Reading>>({})
  const [i, setI] = useState(0)
  const [fixOpen, setFixOpen] = useState(false)
  const [fix, setFix] = useState<Reading>({ name: '', trade: '', cap: '', cred: '' })
  const [msg, setMsg] = useState('')
  const whoRef = useRef<HTMLInputElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  useEffect(() => { document.title = 'Dun readings: which one is right?' }, [])

  const it = items[i]
  const go = (j: number) => { setI(Math.max(0, Math.min(items.length - 1, j))); setFixOpen(false) }
  const firstOpen = (list = items, a = ans) => {
    const j = list.findIndex((x) => !(x.id in a))
    setI(j < 0 ? list.length - 1 : j); setFixOpen(false)
  }

  async function start() {
    const w = who.trim()
    if (!w) { whoRef.current?.focus(); return }
    try { localStorage.setItem(STORE, w) } catch { /* private window */ }
    const r = await fetch(`${q('/api/v1/check/items')}&who=${encodeURIComponent(w)}`).catch(() => null)
    if (!r || !r.ok) { setGateMsg('This link does not work. Ask for a new one.'); return }
    const d = await r.json()
    setWho(w); setItems(d.items); setAns(d.answers); setFixes(d.corrections || {}); setStarted(true)
    firstOpen(d.items, d.answers)
  }

  async function answer(v: string, correction?: Reading) {
    if (!it) return
    const r = await fetch(q('/api/v1/check/answer'), { method: 'POST', body: JSON.stringify({ item: it.id, who, answer: v, correction }) }).catch(() => null)
    if (!r || !r.ok) { setMsg('Could not save that answer. Try again.'); return }
    setMsg('')
    setAns((a) => ({ ...a, [it.id]: v }))
    setFixes((f) => { const g = { ...f }; if (correction) g[it.id] = correction; else delete g[it.id]; return g })
    go(i < items.length - 1 ? i + 1 : i)
  }

  const fillFix = (k: 1 | 2) => { setFix({ ...(k === 1 ? it.r1 : it.r2) }); nameRef.current?.focus() }
  const openFix = () => { setFix({ ...(fixes[it.id] ?? it.r1) }); setFixOpen(true) }
  useEffect(() => { if (fixOpen) nameRef.current?.focus() }, [fixOpen])

  useEffect(() => {
    if (!started) return
    const on = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if ((e.target as HTMLElement).tagName === 'INPUT') { if (e.key === 'Escape') setFixOpen(false); return }
      const key = e.key.toLowerCase()
      if (key === '5' || key === 't') { e.preventDefault(); openFix(); return }
      const m = ({ '1': '1', '2': '2', '3': 'neither', n: 'neither', '4': 'cant', c: 'cant' } as Record<string, string>)[key]
      if (m) answer(m)
      else if (e.key === 'ArrowLeft') go(i - 1)
      else if (e.key === 'ArrowRight') go(i + 1)
    }
    document.addEventListener('keydown', on)
    return () => document.removeEventListener('keydown', on)
  })

  const btn = 'h-auto min-h-12 whitespace-normal text-base font-normal px-3.5 py-2'
  const sel = (v: string) => it && ans[it.id] === v && 'ring-3 ring-emerald-600 dark:ring-emerald-400'

  return (
    <div className="max-w-5xl mx-auto pb-16">
      <h1 className="text-xl font-semibold tracking-tight mb-1">Which reading matches the print?</h1>
      {!started ? (
        <div className="max-w-2xl space-y-3 mt-2">
          <p>Each screen shows one line of a Dun Reference Book scan, marked with a red arrow, and two readings of it. Pick the
            one that matches what is printed: firm name, trade, capital letter and credit number. Differences are highlighted.
            If neither matches, say so, or type what is printed. Small symbols left of the name do not count.</p>
          <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); start() }}>
            <Input ref={whoRef} value={who} onChange={(e) => setWho(e.target.value)} placeholder="Your name or initials" autoComplete="off"
              aria-label="Your name or initials" className="h-12 text-base flex-1 min-w-48 max-w-80" />
            <Button type="submit" className="h-12 px-5 text-base">Start</Button>
          </form>
          <p className="text-sm text-muted-foreground">{gateMsg || 'Your answers are saved as you go; you can stop and come back with the same name.'}</p>
        </div>
      ) : it ? (
        <div>
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 my-2">
            <span><b className="tabular-nums">{i + 1} of {items.length}</b> <span className="text-sm text-muted-foreground">{it.edition.slice(0, 4)} edition · {it.town}</span></span>
            <span className="text-sm text-muted-foreground">{Object.keys(ans).length} answered · {who}</span>
          </div>
          <Progress value={items.length ? (100 * Object.keys(ans).length) / items.length : 0} className="h-2" />
          <div className="overflow-x-auto border rounded-md bg-white my-3">
            <img key={it.id} src={`/api/v1/img/check/${encodeURIComponent(it.id)}.jpg`} width={it.w} height={it.h}
              alt="Scan line, marked with a red arrow" className="block w-full min-w-[680px] h-auto" />
          </div>
          <div className="grid gap-2.5">
            {([1, 2] as const).map((k) => (
              <Button key={k} variant="outline" onClick={() => answer(String(k))}
                className={cn(btn, 'w-full grid grid-cols-[2.2rem_1fr] gap-1.5 items-start justify-stretch text-left py-2.5', sel(String(k)))}>
                <b className="text-xl leading-tight font-semibold">{k}</b>
                <Fields r={k === 1 ? it.r1 : it.r2} o={k === 1 ? it.r2 : it.r1} />
              </Button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2.5 my-2.5">
            <Button variant="outline" className={cn(btn, 'flex-[1_1_9rem]', sel('neither'))} onClick={() => answer('neither')}>Neither is right (3)</Button>
            <Button variant="outline" className={cn(btn, 'flex-[1_1_9rem]', sel('cant'))} onClick={() => answer('cant')}>Cannot tell from the scan (4)</Button>
          </div>
          <div className="flex my-2.5">
            <Button variant="outline" className={cn(btn, 'flex-1', sel('typed'))} onClick={openFix}>Type the correct reading (5)</Button>
          </div>
          {fixOpen && (
            <form className="border rounded-md p-3 my-2.5 bg-card" onSubmit={(e) => {
              e.preventDefault()
              answer('typed', Object.fromEntries(FX.map((k) => [k, fix[k].trim()])) as Reading)
            }}>
              <p className="text-sm text-muted-foreground mb-2">Type what is printed. Leave a field empty if nothing is printed there. Start from:{' '}
                <button type="button" className="underline underline-offset-2 text-foreground min-h-11 px-1" onClick={() => fillFix(1)}>reading 1</button> ·{' '}
                <button type="button" className="underline underline-offset-2 text-foreground min-h-11 px-1" onClick={() => fillFix(2)}>reading 2</button></p>
              {FX.map((k) => (
                <label key={k} className="grid grid-cols-[5.2rem_1fr] gap-2.5 items-center my-1.5 text-sm text-muted-foreground">
                  {NAMES[k]}
                  <Input ref={k === 'name' ? nameRef : undefined} value={fix[k]} autoComplete="off" className="h-11 text-base text-foreground"
                    onChange={(e) => setFix({ ...fix, [k]: e.target.value })} />
                </label>
              ))}
              <div className="flex flex-wrap gap-2.5 mt-2.5">
                <Button type="submit" className={cn(btn, 'flex-[1_1_9rem]')}>Save and continue</Button>
                <Button type="button" variant="outline" className={cn(btn, 'flex-[1_1_9rem]')} onClick={() => setFixOpen(false)}>Cancel</Button>
              </div>
            </form>
          )}
          {fixes[it.id] && <p className="text-sm text-muted-foreground">Your reading: {FX.map((k) => fixes[it.id][k] || '(blank)').join(' | ')}</p>}
          <div className="flex flex-wrap gap-2.5 my-2.5">
            <Button variant="secondary" className={cn(btn, 'flex-[1_1_7rem]')} onClick={() => go(i - 1)}>← Back</Button>
            <Button variant="secondary" className={cn(btn, 'flex-[1_1_7rem]')} onClick={() => firstOpen()}>First unanswered</Button>
            <Button variant="secondary" className={cn(btn, 'flex-[1_1_7rem]')} onClick={() => go(i + 1)}>Skip →</Button>
          </div>
          {msg && <p className="text-sm text-destructive">{msg}</p>}
          <p className="text-sm text-muted-foreground">Keys: 1, 2, 3 (neither), 4 (cannot tell), 5 (type the correct reading), arrows to move.</p>
        </div>
      ) : <p className="text-muted-foreground">There are no lines to check.</p>}
    </div>
  )
}
