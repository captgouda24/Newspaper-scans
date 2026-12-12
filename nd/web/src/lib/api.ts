export type Volume = { edition: string; loc: string; tasks: number; done: number; rows: number; hard: number; review: number; seconds: number }
export type Worker = {
  id: number; gpu: string; version: string | null; last_seen: number | null; active: boolean; stretch: number | null
  tasks_done: number | null; stretch_tasks: number | null; loc: string | null; edition: string | null
  first_image: number | null; last_image: number | null; tasks_hour: number
}
export type Submission = {
  id: number; at: number; loc: string; edition: string; rows: number; hard: number; review: number; seconds: number
  tasks: number; gpu: string; version: string | null; first_image: number; last_image: number
}
export type Progress = {
  at: number; tasks: number; done: number; rows: number; hard: number; review: number; gpu_seconds: number
  tasks_last_hour: number; eta_hours: number | null
  queue: Record<string, { stretches: number; tasks: number }>
  volumes: Volume[]; workers: Worker[]; recent: Submission[]
}
export type Task = { task: string; first_image: number; last_image: number; rows: number; hard: number; review: number; state: string | null; at: number }
export type Rows = { task: string; edition: string; loc: string; version: string | null; trace: boolean; columns: string[]; rows: string[][] }
export type Reading = { line: string; p: number | null } | null
export type Strip = {
  exact: boolean; iiif: string; box: number[] | null; cut: string | null
  a: Reading; b: Reading; kept: Reading; lines: number | null
  pipeline: Record<string, unknown> | null; notes: { line: string; reason: string }[]; version: string | null
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal })
  if (!r.ok) throw new Error(`${r.status} ${path}`)
  return r.json() as Promise<T>
}

export const n = (v: number | null | undefined) => (v ?? 0).toLocaleString('en-US')
export const ago = (t: number | null, now: number) => {
  if (!t) return 'never'
  const s = Math.max(0, now - t)
  return s < 90 ? `${Math.round(s)} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago`
}
export const clock = (t: number) => new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
