import { CalendarDays, ChevronLeft, ChevronRight, Download, Dumbbell, Footprints, Home, Sun, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, fmt12, isoDate, type DayPlan, type Rec, type ScheduleEvent } from '@/api'
import { ErrorBox, Notice, PageHeader, Spinner } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { cn } from '@/lib/utils'

interface CalDay {
  date: string; weekday: string; events: ScheduleEvent[]; session: DayPlan & { effective_type: string }
  recommendations: Rec[]; weather: { hi: number; lo: number; label: string } | null
}
type Item = { key: string; start: string; end: string; title: string; kind: 'commitment' | 'community' | 'workout' | 'movement'; mode?: 'indoor' | 'outdoor' }

const STYLE: Record<Item['kind'], string> = {
  commitment: 'border-slate-300 bg-slate-100 text-slate-700',
  community: 'border-violet-300 bg-violet-100 text-violet-800',
  workout: 'border-emerald-300 bg-emerald-100 text-emerald-800',
  movement: 'border-sky-200 bg-sky-50 text-sky-800',
}
const LEGEND: [Item['kind'], string][] = [['commitment', 'Your schedule'], ['community', 'Community event'], ['workout', 'Planned workout'], ['movement', 'Movement break']]

const mondayOf = (d: Date) => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x }
const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }

function itemsFor(d: CalDay): Item[] {
  const items: Item[] = d.events.map(e => ({ key: `e${e.id}`, start: e.start, end: e.end, title: e.title, kind: e.kind === 'community' ? 'community' : 'commitment' }))
  items.push(...d.recommendations.map(r => ({ key: `r${r.slot}`, start: r.start, end: r.end, title: r.title, kind: r.kind, mode: r.mode })))
  return items.sort((a, b) => a.start.localeCompare(b.start))
}

export default function CalendarPage() {
  const [week, setWeek] = useState(() => mondayOf(new Date()))
  const [days, setDays] = useState<CalDay[] | null>(null)
  const [err, setErr] = useState('')
  const today = isoDate(new Date())

  useEffect(() => {
    setDays(null)
    api<{ days: CalDay[] }>(`/calendar?start=${isoDate(week)}&days=7`).then(r => setDays(r.days)).catch(e => setErr(e.message))
  }, [week])

  const range = `${week.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} – ${addDays(week, 6).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}`

  return (
    <div className="space-y-6">
      <PageHeader title="Calendar" description="Your commitments, community events you joined, and the workouts PulsePath fit around them."
        action={
          <Button asChild variant="outline">
            <a href="/api/calendar.ics?days=28" download="pulsepath.ics"><Download />Export to calendar</a>
          </Button>
        } />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon" aria-label="Previous week" onClick={() => setWeek(addDays(week, -7))}><ChevronLeft /></Button>
          <Button variant="outline" onClick={() => setWeek(mondayOf(new Date()))}>This week</Button>
          <Button variant="outline" size="icon" aria-label="Next week" onClick={() => setWeek(addDays(week, 7))}><ChevronRight /></Button>
          <h2 className="ml-2 text-base font-semibold" aria-live="polite">{range}</h2>
        </div>
        <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
          {LEGEND.map(([k, l]) => <span key={k} className="flex items-center gap-1.5"><span className={cn('size-3 rounded border', STYLE[k])} />{l}</span>)}
        </div>
      </div>

      {err && <ErrorBox msg={err} />}
      {!days ? <Spinner label="Loading your week…" /> : (
        <div className="grid gap-3 md:grid-cols-7">
          {days.map(d => {
            const items = itemsFor(d)
            const date = new Date(`${d.date}T12:00`)
            return (
              <Card key={d.date} size="sm" className={cn('gap-2', d.date === today && 'ring-2 ring-primary')}>
                <CardContent className="space-y-2">
                  <div className="flex items-baseline justify-between gap-2 md:block">
                    <div>
                      <div className="text-xs font-medium uppercase text-muted-foreground">{d.weekday.slice(0, 3)}</div>
                      <div className="text-lg font-semibold leading-tight">{date.getDate()}</div>
                    </div>
                    <div className="text-xs text-muted-foreground">
                      <span className="capitalize">{d.session.effective_type}</span>
                      {d.weather && <> · {Math.round(d.weather.hi)}°/{Math.round(d.weather.lo)}°</>}
                    </div>
                  </div>
                  {items.length === 0 ? <p className="text-xs text-muted-foreground">Nothing scheduled</p> : (
                    <ul className="space-y-1.5">
                      {items.map(it => (
                        <li key={it.key} className={cn('rounded-md border px-2 py-1 text-xs', STYLE[it.kind])}>
                          <div className="flex items-center gap-1 font-medium tabular-nums">
                            {it.kind === 'community' ? <Users className="size-3" /> : it.kind === 'workout' ? <Dumbbell className="size-3" />
                              : it.kind === 'movement' ? <Footprints className="size-3" /> : <CalendarDays className="size-3" />}
                            {fmt12(it.start)}–{fmt12(it.end)}
                          </div>
                          <div className="break-words">{it.title}</div>
                          {it.mode && <div className="flex items-center gap-1 opacity-80">{it.mode === 'indoor' ? <Home className="size-3" /> : <Sun className="size-3" />}{it.mode === 'indoor' ? 'Indoor' : 'Outdoor'}</div>}
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}

      <Notice tone="info" icon={<Download />}>
        <b>Connect to your calendar:</b> Export to calendar downloads the next 4 weeks as an .ics file. Import it in Google Calendar
        (Settings → Import &amp; export), Apple Calendar (File → Import) or Outlook (Add calendar → Upload from file). Export again after your plan changes.
        Weather-based workout times for days more than a week out use the typical plan, not a forecast.
      </Notice>
    </div>
  )
}
