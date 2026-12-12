import { useEffect, useState } from 'react'
import About from '@/pages/About'
import Browse from '@/pages/Browse'
import Check from '@/pages/Check'
import CheckSummary from '@/pages/CheckSummary'
import Dashboard from '@/pages/Dashboard'
import Report from '@/pages/Report'
import Samples from '@/pages/Samples'
import { cn } from '@/lib/utils'
import type { Progress } from '@/lib/api'

function useHash() {
  const [hash, setHash] = useState(window.location.hash.replace(/^#/, '') || '/')
  useEffect(() => {
    const on = () => setHash(window.location.hash.replace(/^#/, '') || '/')
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return hash
}

// One event stream for the whole app: the server sends the full progress object whenever something changed.
function useProgress() {
  const [data, setData] = useState<Progress | null>(null)
  useEffect(() => {
    const es = new EventSource('/api/v1/events')
    es.addEventListener('progress', (e) => setData(JSON.parse((e as MessageEvent).data)))
    return () => es.close()
  }, [])
  return data
}

export default function App() {
  const hash = useHash()
  const data = useProgress()
  // /report, /results and /check are real paths (their links are shared); the dashboard and browser use the hash
  const path = window.location.pathname.replace(/\/+$/, '')
  const PATHS: Record<string, string> = { '/report': 'report', '/results': 'results', '/check': 'check', '/check/summary': 'summary' }
  const page = PATHS[path] ?? (hash.startsWith('/browse') ? 'browse' : hash.startsWith('/about') ? 'about' : 'dashboard')
  const link = (href: string, label: string, on: boolean) => (
    <a href={href} className={cn('px-2.5 py-1.5 rounded-md text-sm min-h-11 md:min-h-9 inline-flex items-center whitespace-nowrap',
      on ? 'bg-secondary text-foreground font-medium' : 'text-muted-foreground hover:text-foreground')}
      >{label}</a>
  )
  return (
    <div className="min-h-svh bg-background text-foreground">
      <header className="border-b sticky top-0 z-20 bg-background/95 backdrop-blur">
        <div className="mx-auto max-w-[1500px] px-4 h-12 flex items-center gap-1 overflow-x-auto">
          <span className="font-semibold tracking-tight mr-3 whitespace-nowrap">nd <span className="text-muted-foreground font-normal hidden sm:inline">· Dun Reference Books</span></span>
          {link('/#/', 'Dashboard', page === 'dashboard')}
          {link('/#/browse', 'Browse rows', page === 'browse')}
          {link('/report', 'Report', page === 'report')}
          {link('/results', 'Samples', page === 'results')}
          <a href="/#/about" aria-label="About this site and how the pipeline works" title="About this site"
            className={cn('ml-auto shrink-0 size-11 md:size-8 rounded-full border inline-flex items-center justify-center text-sm font-semibold',
              page === 'about' ? 'bg-secondary text-foreground' : 'text-muted-foreground hover:text-foreground')}>?</a>
        </div>
      </header>
      <main className="mx-auto max-w-[1500px] px-4 py-4">
        {page === 'about' ? <About /> : page === 'report' ? <Report /> : page === 'results' ? <Samples /> : page === 'check' ? <Check /> : page === 'summary' ? <CheckSummary />
          : page === 'browse' ? <Browse hash={hash} progress={data} /> : <Dashboard data={data} />}
      </main>
    </div>
  )
}
