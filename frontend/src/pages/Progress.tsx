import { Flag, Flame, Scale, Trash2, TrendingDown } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, isoDate, type HabitKey, type Progress as ProgressData } from '@/api'
import { Goals } from '@/components/goals'
import { ErrorBox, Field, PageHeader, Section, Spinner, Stat } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'

export default function ProgressPage() {
  const [p, setP] = useState<ProgressData | null>(null)
  const [err, setErr] = useState('')
  const [date, setDate] = useState(isoDate(new Date()))
  const [weight, setWeight] = useState('')

  const load = useCallback(() => { api<ProgressData>('/progress').then(setP).catch(e => setErr(e.message)) }, [])
  useEffect(load, [load])

  const log = async () => {
    setErr('')
    try { await api('/weights', { method: 'POST', body: { date, weight: Number(weight) } }); setWeight(''); load() }
    catch (e) { setErr((e as Error).message) }
  }
  const remove = async (d: string) => { await api(`/weights/${d}`, { method: 'DELETE' }); load() }

  if (!p) return err ? <ErrorBox msg={err} /> : <Spinner />
  const pct = p.start_weight > p.target_weight ? Math.min(100, Math.max(0, ((p.start_weight - p.current_weight) / (p.start_weight - p.target_weight)) * 100)) : 100

  return (
    <div className="space-y-6">
      <PageHeader title="Progress Log" description="Your physical goals, weigh-ins, your trend against the plan, and habit consistency." />
      <Section title="Physical goals" icon={<Flag className="size-5 text-primary" />} description="Update your latest result to move the progress bar.">
        <Goals />
      </Section>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Current" value={`${p.current_weight} lb`} sub={`started at ${p.start_weight} lb`} />
        <Stat label="Lost so far" value={`${p.lost} lb`} sub={`goal ${p.target_weight} lb`} />
        <Stat label="Plan pace" value={`${p.weekly_loss_lb} lb/wk`} />
        <Stat label="Workout streak" value={<span className="flex items-center gap-1"><Flame className="size-5 text-orange-500" />{p.streak} days</span>} />
      </div>
      <div className="space-y-1.5">
        <div className="flex justify-between text-sm"><span className="font-medium">Progress to goal</span><span className="text-muted-foreground">{pct.toFixed(0)}%</span></div>
        <Progress value={pct} className="h-2.5" aria-label="Progress to goal" />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Section className="lg:col-span-2" title="Weight trend" icon={<TrendingDown className="size-5 text-primary" />}>
          {p.weights.length < 2 ? <p className="text-sm text-muted-foreground">Log at least two weigh-ins to see your trend.</p> : <WeightChart p={p} />}
        </Section>
        <Section title="Log weigh-in" icon={<Scale className="size-5 text-primary" />}>
          <form className="grid gap-3" onSubmit={e => { e.preventDefault(); log() }}>
            <Field label="Date" htmlFor="w-date"><Input id="w-date" type="date" value={date} max={isoDate(new Date())} onChange={e => setDate(e.target.value)} required /></Field>
            <Field label="Weight (lb)" htmlFor="w-lb"><Input id="w-lb" type="number" step="0.1" min={80} max={700} value={weight} onChange={e => setWeight(e.target.value)} required /></Field>
            {err && <ErrorBox msg={err} />}
            <Button type="submit" className="w-full">Save</Button>
          </form>
          <ul className="mt-4 max-h-64 divide-y overflow-auto text-sm">
            {[...p.weights].reverse().map(w => (
              <li key={w.date} className="flex items-center justify-between py-1.5">
                <span className="text-muted-foreground">{new Date(`${w.date}T12:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}</span>
                <span className="flex items-center gap-1 font-medium">{w.weight} lb
                  <Button variant="ghost" size="icon-xs" className="text-destructive hover:text-destructive" aria-label={`Delete weigh-in ${w.date}`} onClick={() => remove(w.date)}><Trash2 /></Button>
                </span>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <Section title="Habits — last 14 days">
        {p.habit_history.length === 0 ? <p className="text-sm text-muted-foreground">Check off habits on Today's Plan to build your history.</p> : (
          <div className="overflow-x-auto">
            <table className="text-center text-xs">
              <thead>
                <tr><th />{p.habit_history.map(h => (
                  <th key={h.date} className="px-1 font-medium text-muted-foreground">
                    {new Date(`${h.date}T12:00`).toLocaleDateString(undefined, { weekday: 'narrow' })}<br />{h.date.slice(8)}
                  </th>
                ))}</tr>
              </thead>
              <tbody>
                {(['workout', 'nutrition', 'water', 'steps'] as HabitKey[]).map(k => (
                  <tr key={k}>
                    <th className="pr-3 text-left font-medium capitalize text-muted-foreground">{k}</th>
                    {p.habit_history.map(h => (
                      <td key={h.date} className="p-1"><span className={cn('block size-5 rounded', h[k] ? 'bg-primary' : 'bg-muted')} title={`${k} ${h[k] ? 'done' : 'missed'}`} /></td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}

function WeightChart({ p }: { p: ProgressData }) {
  const W = 640, H = 240, pad = { l: 40, r: 12, t: 12, b: 28 }
  const pts = p.weights.map(w => ({ t: new Date(`${w.date}T12:00`).getTime(), w: w.weight }))
  const t0 = pts[0].t, t1 = Math.max(pts.at(-1)!.t, t0 + 864e5)
  const ws = pts.map(x => x.w).concat(p.target_weight)
  const lo = Math.floor(Math.min(...ws) - 2), hi = Math.ceil(Math.max(...ws) + 2)
  const x = (t: number) => pad.l + ((t - t0) / (t1 - t0)) * (W - pad.l - pad.r)
  const y = (w: number) => pad.t + ((hi - w) / (hi - lo)) * (H - pad.t - pad.b)
  const line = pts.map((q, i) => `${i ? 'L' : 'M'}${x(q.t).toFixed(1)},${y(q.w).toFixed(1)}`).join(' ')
  const weeks = (t1 - t0) / (7 * 864e5)
  const planEnd = p.start_weight - p.weekly_loss_lb * weeks
  const ticks = Array.from({ length: 5 }, (_, i) => lo + ((hi - lo) * i) / 4)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Weight from ${pts[0].w} to ${pts.at(-1)!.w} lb`}>
      {ticks.map(t => <g key={t}><line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#e2e8f0" /><text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#64748b">{t.toFixed(0)}</text></g>)}
      <line x1={pad.l} x2={W - pad.r} y1={y(p.target_weight)} y2={y(p.target_weight)} stroke="#10b981" strokeDasharray="4 4" />
      <text x={W - pad.r} y={y(p.target_weight) - 4} textAnchor="end" fontSize="11" fill="#047857">goal {p.target_weight}</text>
      <line x1={x(t0)} y1={y(p.start_weight)} x2={x(t1)} y2={y(planEnd)} stroke="#94a3b8" strokeDasharray="2 4" />
      <path d={line} fill="none" stroke="#059669" strokeWidth="2.5" strokeLinejoin="round" />
      {pts.map(q => <circle key={q.t} cx={x(q.t)} cy={y(q.w)} r="3.5" fill="#059669"><title>{new Date(q.t).toLocaleDateString()}: {q.w} lb</title></circle>)}
      {[t0, t1].map(t => <text key={t} x={x(t)} y={H - 8} textAnchor={t === t0 ? 'start' : 'end'} fontSize="11" fill="#64748b">{new Date(t).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</text>)}
      <text x={W / 2} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">— actual · ··· plan pace</text>
    </svg>
  )
}
