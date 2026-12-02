import { Beef, CalendarDays, Droplets, Dumbbell, Footprints, Salad, Target } from 'lucide-react'
import type { Profile } from '@/api'
import { Notice, PageHeader, Section, Stat, ToneBadge, type Tone } from '@/components/common'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'

const TYPE_TONE: Record<string, Tone> = { strength: 'blue', cardio: 'green', sport: 'violet', recovery: 'amber', rest: 'slate' }

export default function Nutrition({ profile }: { profile: Profile }) {
  const { plan: p, survey: s } = profile
  const macros = [
    { label: 'Protein', g: p.protein_g, kcal: p.protein_g * 4, dot: 'bg-rose-500', bar: '*:data-[slot=progress-indicator]:bg-rose-500' },
    { label: 'Carbs', g: p.carbs_g, kcal: p.carbs_g * 4, dot: 'bg-amber-400', bar: '*:data-[slot=progress-indicator]:bg-amber-400' },
    { label: 'Fat', g: p.fat_g, kcal: p.fat_g * 9, dot: 'bg-sky-500', bar: '*:data-[slot=progress-indicator]:bg-sky-500' },
  ]
  const total = macros.reduce((a, m) => a + m.kcal, 0)
  const goalDate = new Date(Date.now() + p.weeks_to_goal * 7 * 864e5)
  const today = (new Date().getDay() + 6) % 7

  return (
    <div className="space-y-6">
      <PageHeader title="Weight Loss & Nutrition"
        description={`${s.weight_lb} lb → ${s.target_weight_lb} lb · ${s.diet === 'none' ? 'no dietary restrictions' : s.diet.replace('_', ' ')}`} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Daily target" value={`${p.calories} kcal`} sub={`${p.tdee - p.calories} kcal deficit`} />
        <Stat label="Maintenance (TDEE)" value={`${p.tdee} kcal`} sub={`BMR ${p.bmr} (Mifflin-St Jeor)`} />
        <Stat label="Expected pace" value={`${p.weekly_loss_lb} lb/wk`} sub={`requested ${p.requested_weekly_loss_lb} lb/wk`} />
        <Stat label="Projected goal" value={p.weeks_to_goal ? goalDate.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : 'At goal'}
          sub={p.weeks_to_goal ? `${p.weeks_to_goal} weeks · ${p.to_lose_lb} lb` : 'maintenance calories'} />
      </div>
      {p.notes.map(n => <Notice key={n} tone="warn">{n}</Notice>)}

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Daily macros" icon={<Beef className="size-5 text-rose-500" />} description="Share of your daily calories from each macro.">
          <div className="space-y-4">
            {macros.map(m => {
              const pct = Math.round((m.kcal / total) * 100)
              return (
                <div key={m.label} className="space-y-1.5">
                  <div className="flex items-baseline justify-between text-sm">
                    <span className="flex items-center gap-1.5 font-medium"><span className={cn('size-2.5 rounded-full', m.dot)} />{m.label}</span>
                    <span><span className="font-semibold">{m.g} g</span> <span className="text-muted-foreground">· {m.kcal} kcal · {pct}%</span></span>
                  </div>
                  <Progress value={pct} className={cn('h-2', m.bar)} aria-label={`${m.label} ${pct}% of calories`} />
                </div>
              )
            })}
          </div>
          <div className="mt-5 grid grid-cols-2 gap-3 text-sm">
            <div className="flex items-center gap-2 rounded-lg bg-sky-50 p-3 text-sky-800"><Droplets className="size-4" />{p.water_oz} oz water / day</div>
            <div className="flex items-center gap-2 rounded-lg bg-emerald-50 p-3 text-emerald-800"><Footprints className="size-4" />{p.steps_goal.toLocaleString()} steps / day</div>
          </div>
        </Section>

        <Section title="Meal ideas for your plan" icon={<Salad className="size-5 text-primary" />}>
          <ul className="divide-y rounded-lg border">
            {p.meal_ideas.map(m => <li key={m} className="px-3 py-2.5 text-sm">{m}</li>)}
          </ul>
          <p className="mt-4 flex gap-2 text-sm text-muted-foreground"><Target className="mt-0.5 size-4 shrink-0 text-primary" />
            Aim for ~{Math.round(p.protein_g / 4)} g protein per meal across 4 meals/snacks to protect muscle while losing fat.</p>
        </Section>
      </div>

      <Section title="Your 7-day training split" icon={<CalendarDays className="size-5 text-primary" />}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {p.week.map((d, i) => (
            <div key={d.day} className={cn('rounded-lg border p-3', i === today && 'border-primary ring-1 ring-primary')}>
              <div className="flex items-center justify-between">
                <span className="font-semibold">{d.day}{i === today && <span className="ml-1 text-xs font-normal text-primary">today</span>}</span>
                <ToneBadge tone={TYPE_TONE[d.type] ?? 'slate'} className="capitalize">{d.type}</ToneBadge>
              </div>
              <div className="mt-1 text-sm">{d.focus}</div>
              <div className="text-xs text-muted-foreground">{d.duration_min} min · {d.intensity}</div>
              {d.exercises.length > 0 && (
                <ul className="mt-2 space-y-0.5 text-xs text-muted-foreground">
                  {d.exercises.map(e => <li key={e.name} className="flex gap-1"><Dumbbell className="mt-0.5 size-3 shrink-0" />{e.name} — {e.sets}×{e.reps}</li>)}
                </ul>
              )}
            </div>
          ))}
        </div>
      </Section>
    </div>
  )
}
