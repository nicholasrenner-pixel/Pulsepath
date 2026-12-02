import { CheckCircle2, Dumbbell, History, Plus, Star, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, isoDate, type Workout, type WorkoutLog } from '@/api'
import { ErrorBox, Field, Notice, PageHeader, Section, Spinner, ToneBadge, type Tone } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { cn } from '@/lib/utils'

const TYPES: [string, string, Tone][] = [['strength', 'Strength', 'blue'], ['cardio', 'Cardio', 'green'], ['sport', 'Sport', 'amber'],
  ['recovery', 'Recovery', 'violet'], ['other', 'Other', 'slate']]
const typeOf = (t: string) => TYPES.find(x => x[0] === t) ?? TYPES[4]

export default function WorkoutsPage() {
  const [data, setData] = useState<{ workouts: Workout[]; log: WorkoutLog[] } | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const load = useCallback(() => { api<{ workouts: Workout[]; log: WorkoutLog[] }>('/workouts').then(setData).catch(e => setErr(e.message)) }, [])
  useEffect(load, [load])

  const call = async (fn: () => Promise<unknown>, done?: string) => {
    setErr('')
    try { await fn(); if (done) setMsg(done); load() } catch (e) { setErr((e as Error).message) }
  }
  const rate = (w: Workout, r: number) => call(() => api(`/workouts/${w.id}/rating`, { method: 'PUT', body: { rating: w.rating === r ? null : r } }))

  return (
    <div className="space-y-6">
      <PageHeader title="Workouts" description="Suggested workouts for your plan and ones you add. Rate them, and your favorites rise to the top."
        action={<AddWorkoutDialog onAdded={name => call(async () => {}, `Added "${name}".`)} />} />
      {msg && <Notice tone="success" icon={<CheckCircle2 />}>{msg}</Notice>}
      {err && <ErrorBox msg={err} />}
      {!data ? <Spinner /> : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Section title="Your rating list" icon={<Star className="size-5 text-amber-500" />} className="lg:col-span-2"
            description="Best-rated first. Tap a star to rate; tap it again to clear.">
            <ol className="divide-y">
              {data.workouts.map((w, i) => {
                const [, label, tone] = typeOf(w.type)
                return (
                  <li key={w.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center">
                    <span className="w-6 text-sm tabular-nums text-muted-foreground">{i + 1}.</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium">{w.name}</span>
                        <ToneBadge tone={tone}>{label}</ToneBadge>
                        <span className="text-xs text-muted-foreground">{w.duration_min} min</span>
                        {w.source === 'user' ? <ToneBadge tone="violet">Yours</ToneBadge> : <ToneBadge>Suggested</ToneBadge>}
                      </div>
                      {w.description && <p className="text-xs text-muted-foreground">{w.description}</p>}
                      {w.times_done > 0 && <p className="text-xs text-muted-foreground">Done {w.times_done}× · last {w.last_done}</p>}
                    </div>
                    <div className="flex items-center gap-2">
                      <Stars value={w.rating} label={w.name} onRate={r => rate(w, r)} />
                      <LogDialog w={w} onLogged={() => call(async () => {}, `Logged ${w.name}. Today's workout habit is checked off.`)} />
                      {w.source === 'user' && (
                        <Button variant="ghost" size="icon-sm" className="text-destructive hover:text-destructive" aria-label={`Delete ${w.name}`}
                          onClick={() => call(() => api(`/workouts/${w.id}`, { method: 'DELETE' }))}><Trash2 /></Button>
                      )}
                    </div>
                  </li>
                )
              })}
            </ol>
          </Section>
          <Section title="Recent workouts" icon={<History className="size-5 text-primary" />} className="self-start">
            {data.log.length === 0 ? <p className="text-sm text-muted-foreground">Nothing logged yet. Press Log on a workout after you finish it.</p> : (
              <ul className="divide-y">
                {data.log.map(l => (
                  <li key={l.id} className="flex items-start justify-between gap-2 py-2 text-sm">
                    <div className="min-w-0">
                      <div className="font-medium">{l.name}</div>
                      <div className="text-xs text-muted-foreground">
                        {new Date(`${l.date}T12:00`).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })} · {l.duration_min} min
                        {l.rating && ` · ${'★'.repeat(l.rating)}`}
                      </div>
                      {l.notes && <div className="text-xs text-muted-foreground">{l.notes}</div>}
                    </div>
                    <Button variant="ghost" size="icon-sm" aria-label={`Remove log entry ${l.name}`}
                      onClick={() => call(() => api(`/workout-log/${l.id}`, { method: 'DELETE' }))}><Trash2 /></Button>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
      )}
    </div>
  )
}

function Stars({ value, label, onRate }: { value: number | null; label: string; onRate: (r: number) => void }) {
  return (
    <div className="flex" role="group" aria-label={`Rate ${label}`}>
      {[1, 2, 3, 4, 5].map(n => (
        <button key={n} type="button" onClick={() => onRate(n)} aria-label={`${n} star${n > 1 ? 's' : ''}`} aria-pressed={value === n}
          className="rounded p-0.5 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
          <Star className={cn('size-5', value != null && n <= value ? 'fill-amber-400 text-amber-400' : 'text-muted-foreground/40')} />
        </button>
      ))}
    </div>
  )
}

function LogDialog({ w, onLogged }: { w: Workout; onLogged: () => void }) {
  const [open, setOpen] = useState(false)
  const [v, setV] = useState({ date: isoDate(new Date()), minutes: String(w.duration_min), rating: w.rating, notes: '' })
  const [err, setErr] = useState('')
  const save = async () => {
    setErr('')
    try {
      await api(`/workouts/${w.id}/log`, { method: 'POST', body: { date: v.date, duration_min: Number(v.minutes) || null, rating: v.rating, notes: v.notes } })
      setOpen(false); onLogged()
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Dialog open={open} onOpenChange={o => { setOpen(o); setErr('') }}>
      <DialogTrigger asChild><Button size="sm" variant="outline"><CheckCircle2 />Log</Button></DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form className="grid gap-4" onSubmit={e => { e.preventDefault(); save() }}>
          <DialogHeader>
            <DialogTitle>Log {w.name}</DialogTitle>
            <DialogDescription>Saves it to your history and checks off that day's workout habit.</DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Date" htmlFor="log-date"><Input id="log-date" type="date" required max={isoDate(new Date())} value={v.date} onChange={e => setV({ ...v, date: e.target.value })} /></Field>
            <Field label="Minutes" htmlFor="log-min"><Input id="log-min" type="number" min={1} max={600} value={v.minutes} onChange={e => setV({ ...v, minutes: e.target.value })} /></Field>
          </div>
          <div className="grid gap-1.5">
            <span className="text-sm font-medium">How was it?</span>
            <Stars value={v.rating} label={w.name} onRate={r => setV({ ...v, rating: v.rating === r ? null : r })} />
          </div>
          <Field label="Notes (optional)" htmlFor="log-notes"><Input id="log-notes" maxLength={300} value={v.notes} onChange={e => setV({ ...v, notes: e.target.value })} placeholder="Felt strong, add weight next time" /></Field>
          {err && <ErrorBox msg={err} />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">Save</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function AddWorkoutDialog({ onAdded }: { onAdded: (name: string) => void }) {
  const blank = { name: '', type: 'strength', duration_min: '30', description: '' }
  const [open, setOpen] = useState(false)
  const [v, setV] = useState(blank)
  const [err, setErr] = useState('')
  const save = async () => {
    setErr('')
    try {
      await api('/workouts', { method: 'POST', body: { ...v, duration_min: Number(v.duration_min) } })
      setOpen(false); setV(blank); onAdded(v.name)
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Dialog open={open} onOpenChange={o => { setOpen(o); setErr('') }}>
      <DialogTrigger asChild><Button><Plus />Add a workout</Button></DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form className="grid gap-4" onSubmit={e => { e.preventDefault(); save() }}>
          <DialogHeader>
            <DialogTitle>Add your own workout</DialogTitle>
            <DialogDescription>It joins your rating list next to the suggested ones.</DialogDescription>
          </DialogHeader>
          <Field label="Name" htmlFor="wo-name"><Input id="wo-name" required minLength={3} maxLength={80} value={v.name} onChange={e => setV({ ...v, name: e.target.value })} placeholder="Hill repeats" autoFocus /></Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Type" htmlFor="wo-type">
              <Select value={v.type} onValueChange={t => setV({ ...v, type: t })}>
                <SelectTrigger id="wo-type" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{TYPES.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Minutes" htmlFor="wo-min"><Input id="wo-min" type="number" min={5} max={300} required value={v.duration_min} onChange={e => setV({ ...v, duration_min: e.target.value })} /></Field>
          </div>
          <Field label="What it involves (optional)" htmlFor="wo-desc">
            <Input id="wo-desc" maxLength={500} value={v.description} onChange={e => setV({ ...v, description: e.target.value })} placeholder="6 x 60 s uphill, walk down to recover" />
          </Field>
          {err && <ErrorBox msg={err} />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit"><Dumbbell />Add workout</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
