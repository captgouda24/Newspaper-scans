import { useEffect, useState } from 'react'
import { get } from '@/lib/api'

// The write-up comes from the server as HTML (its wording was reviewed and is kept word for word); this only styles it
// with the app's colours, so tables, figures and code work in dark mode and scroll sideways on a phone.
const PROSE = `
.nd-prose{max-width:50rem;margin:0 auto;font-size:1rem;line-height:1.6}
.nd-prose h1{font-size:1.6rem;line-height:1.2;font-weight:600;letter-spacing:-.01em;margin:.4em 0 .5em}
.nd-prose h2{font-size:1.25rem;font-weight:600;margin:2.2em 0 .5em;padding-top:.9em;border-top:1px solid var(--border);scroll-margin-top:4rem}
.nd-prose h3{font-size:1.05rem;font-weight:600;margin:1.6em 0 .3em;scroll-margin-top:4rem}
.nd-prose p,.nd-prose ul,.nd-prose ol{margin:.6em 0}
.nd-prose ul{list-style:disc;padding-left:1.3em}
.nd-prose li{margin:.3em 0}
.nd-prose a{text-decoration:underline;text-underline-offset:2px}
.nd-prose p a{display:inline-block;padding:12px 0;margin:-12px 0}
.nd-prose b{font-weight:600}
.nd-prose .mut{color:var(--muted-foreground)}
.nd-prose .lede{font-size:1.08rem}
.nd-prose .scroll{overflow-x:auto;margin:.8em 0;border:1px solid var(--border);border-radius:var(--radius)}
.nd-prose table{border-collapse:collapse;font-size:.875rem;line-height:1.4;width:100%}
.nd-prose th,.nd-prose td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--border);vertical-align:top}
.nd-prose tr:last-child td{border-bottom:0}
.nd-prose th{color:var(--muted-foreground);font-weight:500;background:var(--muted);white-space:nowrap}
.nd-prose td.n,.nd-prose th.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.nd-prose pre{background:var(--muted);padding:10px 12px;overflow-x:auto;font-size:.875rem;line-height:1.45;border-radius:var(--radius);margin:.6em 0}
.nd-prose code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.9em}
.nd-prose :not(pre)>code{background:var(--muted);padding:.05em .3em;border-radius:4px;overflow-wrap:anywhere}
.nd-prose figure{margin:1.2em 0;padding:10px;border:1px solid var(--border);border-radius:var(--radius);background:var(--card)}
.nd-prose figure img{width:100%;height:auto;display:block;background:#fff;border-radius:4px}
.nd-prose figcaption{font-size:.9rem;margin-top:8px;color:var(--muted-foreground)}
.nd-prose figcaption b{color:var(--foreground)}
.nd-prose .nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:10px;margin:1em 0}
.nd-prose .nums div{border:1px solid var(--border);background:var(--card);padding:10px 12px;border-radius:var(--radius);font-size:.875rem;color:var(--muted-foreground);line-height:1.35}
.nd-prose .nums b{display:block;font-size:1.4rem;color:var(--foreground);font-weight:600;font-variant-numeric:tabular-nums;margin-bottom:2px}
.nd-prose ol.flow{list-style:none;padding:0;counter-reset:s}
.nd-prose ol.flow li{counter-increment:s;border:1px solid var(--border);background:var(--card);border-radius:var(--radius);padding:8px 12px 8px 44px;position:relative;margin:6px 0}
.nd-prose ol.flow li::before{content:counter(s);position:absolute;left:16px;top:8px;font-weight:600;color:var(--muted-foreground)}
.nd-prose nav{display:flex;flex-wrap:wrap;gap:0 4px;font-size:.9rem;margin:1em 0}
.nd-prose nav a{display:inline-flex;align-items:center;min-height:44px;padding:0 10px 0 0;white-space:nowrap}
`

export default function Report() {
  const [html, setHtml] = useState<string | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { document.title = 'Dun Reference Books with small models: report' }, [])
  useEffect(() => {
    const ac = new AbortController()
    get<{ html: string }>('/api/v1/report', ac.signal).then((r) => setHtml(r.html)).catch((e) => { if (e.name !== 'AbortError') setErr(String(e.message)) })
    return () => ac.abort()
  }, [])
  // a link to a section (#check) only finds its heading once the body is in the page
  useEffect(() => {
    if (html && window.location.hash.length > 1) document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView()
  }, [html])
  if (err) return <p className="text-sm text-destructive">Could not load the report: {err}</p>
  if (html === null) return <p className="text-sm text-muted-foreground">Loading…</p>
  return (
    <>
      <style>{PROSE}</style>
      <article className="nd-prose pb-16" dangerouslySetInnerHTML={{ __html: html }} />
    </>
  )
}
