import {
  ArrowLeftRight, Briefcase, CalendarPlus, CalendarRange, ChevronDown, ChevronLeft, ChevronRight, Droplets, Dumbbell, Flame,
  Footprints, Home, Info, Plus, Repeat, Sun, Trash2, TreePine, Users, Utensils, Shirt, Wind } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, DAYS, fmt12, isoDate, type Forecast, type HabitKey, type Profile, type Rec, type ScheduleEvent, type Today } from '@/api'
import { ErrorBox, Field, Notice, PageHeader, Section, Spinner, ToneBadge, WxIcon } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'

const PRESETS = [
  { title: 'Work', start: '09:00', end: '17:00', weekdays: [0, 1, 2, 3, 4] },
  { title: 'Commute', start: '08:15', end: '09:00', weekdays: [0, 1, 2, 3, 4] },
  { title: 'Lunch', start: '12:00', end: '12:45' },
  { title: 'Errands', start: '12:00', end: '13:00' },
  { title: 'School pickup', start: '15:00', end: '15:45' },
  { title: 'Dinner', start: '18:30', end: '19:30' },
]

const HABITS: { key: HabitKey; label: string; icon: typeof Dumbbell }[] = [
  { key: 'workout', label: 'Workout completed', icon: Dumbbell },
  { key: 'nutrition', label: 'Hit calories & protein', icon: Utensils },
  { key: 'water', label: 'Water goal', icon: Droplets },
  { key: 'steps', label: 'Step goal', icon: Footprints },
]

export default function TodayPage({ profile }: { profile: Profile }) {
  const [day, setDay] = useState(() => isoDate(new Date()))
  const [data, setData] = useState<Today | null>(null)
  const [fc, setFc] = useState<Forecast | null>(null)
  const [err, setErr] = useState('')

  const load = useCallback(() => {
    api<Today>(`/today?date=${day}`).then(d => { setData(d); setErr('') }).catch(e => setErr(e.message))
  }, [day])
  useEffect(load, [load])
  useEffect(() => { api<Forecast>('/weather').then(setFc).catch(() => setFc(null)) }, [profile])

  const shift = (n: number) => { const d = new Date(`${day}T12:00`); d.setDate(d.getDate() + n); setDay(isoDate(d)) }
  const isToday = day === isoDate(new Date())

  if (err) return <ErrorBox msg={err} />
  if (!data) return <Spinner />

  const toggleHabit = async (key: HabitKey, done: boolean) => {
    setData({ ...data, habits: { ...data.habits, [key]: done } })
    const r = await api<{ streak: number }>('/habits', { method: 'PUT', body: { date: day, key, done } }).catch(e => { setErr(e.message); return null })
    if (r) setData(d => d && { ...d, streak: r.streak })
  }
  const swap = async (rec: Rec) => {
    const mode = rec.mode === 'outdoor' ? 'indoor' : 'outdoor'
    await api('/today/override', { method: 'PUT', body: { date: day, slot: rec.slot, mode: mode === rec.auto_mode ? 'auto' : mode } })
    load()
  }
  const removeEvent = async (id: number) => { await api(`/schedule/${id}`, { method: 'DELETE' }); load() }

  const flow = [
    ...data.events.map(e => ({ t: e.start, kind: 'event' as const, e })),
    ...data.recommendations.map(r => ({ t: r.start, kind: 'rec' as const, r })),
  ].sort((a, b) => a.t.localeCompare(b.t))
  const main = data.recommendations.find(r => r.slot === 'main')
  const changed = data.session.effective_focus !== data.session.focus

  return (
    <div className="space-y-6">
      <PageHeader
        title={new Date(`${day}T12:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}
        description={<>
          {isToday ? `Today${profile.survey.name ? `, ${profile.survey.name}` : ''} · ` : ''}Planned: <span className="font-medium text-foreground">{data.session.focus}</span>
          {changed && <> → <span className="font-medium text-primary">{data.session.effective_focus}</span></>}
        </>}
        action={
          <div className="flex items-center gap-1">
            <Button variant="outline" size="icon" aria-label="Previous day" onClick={() => shift(-1)}><ChevronLeft /></Button>
            {!isToday && <Button variant="outline" onClick={() => setDay(isoDate(new Date()))}>Today</Button>}
            <Button variant="outline" size="icon" aria-label="Next day" onClick={() => shift(1)}><ChevronRight /></Button>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <WeatherCard data={data} />
        <Section className="lg:col-span-2" title="Up next" icon={<Flame className="size-5 text-orange-500" />}>
          {main ? (
            <div className="space-y-3">
              <div>
                <p className="text-xl font-semibold">{main.label}</p>
                <p className="mt-1 text-sm text-muted-foreground">{main.weather_reason}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <ModeBadge r={main} />
                <ToneBadge>{data.windows.length} open windows today</ToneBadge>
                <ToneBadge tone="violet">{data.targets.calories} kcal · {data.targets.protein_g} g protein</ToneBadge>
              </div>
            </div>
          ) : <p className="text-sm text-muted-foreground">No workout slot fits today.</p>}
          {data.adjustments.length > 0 && (
            <div className="mt-3 space-y-2">{data.adjustments.map(a => <Notice key={a} icon={<Info />}>{a}</Notice>)}</div>
          )}
        </Section>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Section className="lg:col-span-2" title="Today's Flow" icon={<CalendarPlus className="size-5 text-primary" />}
          description="Your commitments with workouts fitted into the open windows."
          action={<AddCommitmentDialog day={day} onAdded={load} />}>
          {flow.length === 0 && <p className="text-sm text-muted-foreground">Nothing scheduled.</p>}
          <ol className="relative space-y-3 border-l-2 border-border pl-5">
            {flow.map(item => item.kind === 'event'
              ? <EventRow key={`e${item.e.id}`} e={item.e} onDelete={() => removeEvent(item.e.id)} />
              : <RecRow key={`r${item.r.slot}`} r={item.r} onSwap={() => swap(item.r)} />)}
          </ol>
        </Section>

        <div className="space-y-6">
          <Section title="Daily check-offs" action={<ToneBadge tone="amber"><Flame />{data.streak}-day streak</ToneBadge>}>
            <ul className="divide-y">
              {HABITS.map(h => (
                <li key={h.key} className="flex items-center gap-3 py-2.5">
                  <h.icon className="size-4 text-muted-foreground" />
                  <Label htmlFor={`habit-${h.key}`} className={cn('flex-1 cursor-pointer font-normal', data.habits[h.key] && 'text-muted-foreground line-through')}>
                    {h.label}
                  </Label>
                  <span className="text-xs text-muted-foreground">
                    {h.key === 'water' ? `${data.targets.water_oz} oz` : h.key === 'steps' ? data.targets.steps_goal.toLocaleString() : h.key === 'nutrition' ? `${data.targets.calories} kcal` : ''}
                  </span>
                  <Switch id={`habit-${h.key}`} checked={data.habits[h.key]} onCheckedChange={c => toggleHabit(h.key, c)} />
                </li>
              ))}
            </ul>
          </Section>

          <Section title="Quick add" icon={<Plus className="size-5 text-primary" />} description="One tap to block time on this day or every weekday."
            action={<TemplatesDialog onChange={load} />}>
            <div className="flex flex-wrap gap-1.5">
              {PRESETS.map(p => (
                <Button key={p.title} variant="outline" size="sm" title={p.weekdays ? 'Adds a Mon–Fri weekly template' : 'Adds to this day only'}
                  onClick={async () => {
                    try { await api('/schedule', { method: 'POST', body: p.weekdays ? p : { ...p, date: day } }); load() } catch (e) { setErr((e as Error).message) }
                  }}>
                  <Plus />{p.title} {fmt12(p.start)}{p.weekdays && ' (M–F)'}
                </Button>
              ))}
            </div>
          </Section>
        </div>
      </div>

      {fc && (
        <Section title={`7-day outlook · ${fc.location}`} icon={<Sun className="size-5 text-amber-500" />}>
          <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
            {fc.daily.map(d => (
              <button key={d.date} onClick={() => setDay(d.date)} aria-pressed={d.date === day}
                className={cn('rounded-lg border p-2 text-center text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
                  d.date === day ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'hover:bg-muted')}>
                <div className="font-medium">{new Date(`${d.date}T12:00`).toLocaleDateString(undefined, { weekday: 'short' })}</div>
                <WxIcon code={d.code} className="mx-auto my-1 size-6 text-muted-foreground" />
                <div>{Math.round(d.hi)}° <span className="text-muted-foreground">{Math.round(d.lo)}°</span></div>
                <div className="text-xs text-sky-600">{d.precip_prob}%</div>
              </button>
            ))}
          </div>
        </Section>
      )}
    </div>
  )
}

function WeatherCard({ data }: { data: Today }) {
  const w = data.weather
  return (
    <Section title={w.location.split(',')[0]} icon={<Sun className="size-5 text-amber-500" />}>
      {w.error && <p className="text-sm text-amber-700">{w.error}</p>}
      {w.current ? (
        <div className="flex items-center gap-4">
          <WxIcon code={w.current.code} className="size-12 text-sky-600" />
          <div>
            <div className="text-3xl font-semibold">{Math.round(w.current.temp)}°F</div>
            <div className="text-sm text-muted-foreground">{w.current.label} · feels {Math.round(w.current.feels)}°</div>
          </div>
        </div>
      ) : w.day && (
        <div className="flex items-center gap-4">
          <WxIcon code={w.day.code} className="size-12 text-sky-600" />
          <div>
            <div className="text-3xl font-semibold">{Math.round(w.day.hi)}° / {Math.round(w.day.lo)}°</div>
            <div className="text-sm text-muted-foreground">{w.day.label}</div>
          </div>
        </div>
      )}
      {w.day && (
        <div className="mt-4 grid grid-cols-3 gap-2 text-center text-xs text-muted-foreground">
          <div className="rounded-lg bg-muted p-2"><Droplets className="mx-auto mb-1 size-4 text-sky-500" />{w.day.precip_prob}% rain</div>
          <div className="rounded-lg bg-muted p-2"><Wind className="mx-auto mb-1 size-4" />{Math.round(w.day.wind)} mph</div>
          <div className="rounded-lg bg-muted p-2"><Sun className="mx-auto mb-1 size-4 text-amber-500" />{fmt12(w.day.sunrise)}</div>
        </div>
      )}
    </Section>
  )
}

function ModeBadge({ r }: { r: Rec }) {
  return r.mode === 'outdoor'
    ? <ToneBadge tone="green"><TreePine />Outdoor{r.swapped && ' (your pick)'}</ToneBadge>
    : <ToneBadge tone="blue"><Home />Indoor{r.swapped && ' (your pick)'}</ToneBadge>
}

function EventRow({ e, onDelete }: { e: ScheduleEvent; onDelete: () => void }) {
  const community = e.kind === 'community'
  return (
    <li className="relative">
      <span className={cn('absolute top-3 -left-[27px] size-3 rounded-full ring-4 ring-card', community ? 'bg-violet-500' : 'bg-muted-foreground/40')} />
      <div className={cn('flex items-center gap-3 rounded-lg border px-3 py-2', community ? 'border-violet-200 bg-violet-50' : 'bg-muted/50')}>
        {community ? <Users className="size-4 text-violet-600" /> : <Briefcase className="size-4 text-muted-foreground" />}
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{e.title}</div>
          <div className="text-xs text-muted-foreground">{fmt12(e.start)} – {fmt12(e.end)}{e.date === null && ' · repeats weekly'}{community && ' · community meetup'}</div>
        </div>
        <Button variant="ghost" size="icon-sm" className="text-destructive hover:text-destructive" aria-label={`Remove ${e.title}`} onClick={onDelete}><Trash2 /></Button>
      </div>
    </li>
  )
}

function RecRow({ r, onSwap }: { r: Rec; onSwap: () => void }) {
  const [open, setOpen] = useState(false)
  const workout = r.kind === 'workout'
  return (
    <li className="relative">
      <span className={cn('absolute top-3 -left-[27px] size-3 rounded-full ring-4 ring-card', workout ? 'bg-primary' : 'bg-primary/30')} />
      <div className={cn('rounded-lg border p-3', workout ? 'border-primary/40 bg-primary/5' : 'bg-card')}>
        <div className="flex flex-wrap items-start gap-2">
          <div className="min-w-[12rem] flex-1">
            <div className={cn('font-medium', workout ? 'text-base' : 'text-sm')}>{r.label}</div>
            <div className="mt-0.5 text-xs text-muted-foreground">{r.weather_reason}</div>
          </div>
          <ModeBadge r={r} />
          <Button variant="outline" size="xs" onClick={onSwap} title="Swap indoor / outdoor"><ArrowLeftRight />Swap</Button>
        </div>
        {r.gear?.length > 0 && (
          <p className="mt-2 flex flex-wrap items-center gap-1 text-xs" aria-label="What to wear and bring">
            <Shirt className="size-3.5 text-muted-foreground" /><span className="text-muted-foreground">Wear &amp; bring:</span>
            {r.gear.map(g => <span key={g} className="rounded-full border bg-background px-2 py-0.5">{g}</span>)}
          </p>
        )}
        {workout && (r.exercises.length > 0 || r.details) && (
          <>
            <Button variant="link" size="xs" className="mt-1 h-auto px-0" onClick={() => setOpen(!open)} aria-expanded={open}>
              <ChevronDown className={cn('transition-transform', open && 'rotate-180')} />{r.exercises.length ? `${r.exercises.length} exercises` : 'Details'}
            </Button>
            {open && (
              <div className="mt-2 text-sm">
                <p className="mb-2 text-muted-foreground">{r.details}</p>
                {r.exercises.length > 0 && (
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs text-muted-foreground"><tr><th className="py-1 font-medium">Exercise</th><th className="font-medium">Sets</th><th className="font-medium">Reps</th></tr></thead>
                    <tbody>{r.exercises.map(x => <tr key={x.name} className="border-t"><td className="py-1">{x.name}</td><td>{x.sets}</td><td>{x.reps}</td></tr>)}</tbody>
                  </table>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </li>
  )
}

function AddCommitmentDialog({ day, onAdded }: { day: string; onAdded: () => void }) {
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [start, setStart] = useState('12:00')
  const [end, setEnd] = useState('13:00')
  const [repeat, setRepeat] = useState<number[]>([])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setBusy(true); setErr('')
    try {
      await api('/schedule', { method: 'POST', body: repeat.length ? { title, start, end, weekdays: repeat } : { title, start, end, date: day } })
      onAdded(); setOpen(false); setTitle(''); setRepeat([])
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <Dialog open={open} onOpenChange={o => { setOpen(o); setErr('') }}>
      <DialogTrigger asChild><Button size="sm"><Plus />Add commitment</Button></DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form className="grid gap-4" onSubmit={e => { e.preventDefault(); submit() }}>
          <DialogHeader>
            <DialogTitle>Add a commitment</DialogTitle>
            <DialogDescription>
              Block time on {new Date(`${day}T12:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}, or pick weekdays to repeat it every week.
            </DialogDescription>
          </DialogHeader>
          <Field label="What is it?" htmlFor="c-title">
            <Input id="c-title" placeholder="e.g. Dentist" value={title} onChange={e => setTitle(e.target.value)} required maxLength={80} autoFocus />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start" htmlFor="c-start"><Input id="c-start" type="time" value={start} onChange={e => setStart(e.target.value)} required /></Field>
            <Field label="End" htmlFor="c-end"><Input id="c-end" type="time" value={end} onChange={e => setEnd(e.target.value)} required /></Field>
          </div>
          <fieldset className="grid gap-1.5">
            <legend className="mb-1.5 flex items-center gap-1 text-sm font-medium"><Repeat className="size-3.5" />Repeat weekly on</legend>
            <div className="grid grid-cols-7 gap-1">
              {DAYS.map((d, i) => (
                <Button key={d} type="button" size="sm" variant={repeat.includes(i) ? 'default' : 'outline'} aria-pressed={repeat.includes(i)}
                  aria-label={d} onClick={() => setRepeat(r => r.includes(i) ? r.filter(x => x !== i) : [...r, i])}>{d[0]}</Button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">Leave empty to add it to this day only.</p>
          </fieldset>
          {err && <ErrorBox msg={err} />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy || !title.trim()}>{busy ? 'Adding…' : 'Add'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function TemplatesDialog({ onChange }: { onChange: () => void }) {
  const [open, setOpen] = useState(false)
  const [templates, setTemplates] = useState<ScheduleEvent[]>([])
  const load = useCallback(() => { api<{ templates: ScheduleEvent[] }>('/schedule').then(r => setTemplates(r.templates)).catch(() => {}) }, [])
  useEffect(() => { if (open) load() }, [open, load])
  const del = async (id: number) => { await api(`/schedule/${id}`, { method: 'DELETE' }); load(); onChange() }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="ghost" size="sm"><CalendarRange />Weekly</Button></DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Weekly templates</DialogTitle>
          <DialogDescription>Commitments that repeat every week. Removing one updates every future day.</DialogDescription>
        </DialogHeader>
        {templates.length === 0 ? <p className="text-sm text-muted-foreground">No weekly templates yet.</p> : (
          <ul className="max-h-80 divide-y overflow-auto rounded-lg border">
            {templates.map(t => (
              <li key={t.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="w-9 text-xs font-medium text-muted-foreground">{DAYS[t.weekday ?? 0]}</span>
                <span className="flex-1 truncate">{t.title}</span>
                <span className="text-xs text-muted-foreground">{fmt12(t.start)}–{fmt12(t.end)}</span>
                <Button variant="ghost" size="icon-xs" className="text-destructive hover:text-destructive" aria-label={`Delete ${t.title} on ${DAYS[t.weekday ?? 0]}`} onClick={() => del(t.id)}>
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  )
}
