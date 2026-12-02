import { ArrowLeft, ArrowRight, Check, MapPin, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, DAYS, type Activity, type FocusArea, type MuscleGoal, type Plan, type Profile, type Survey } from '@/api'
import { Goals } from '@/components/goals'
import { LocationCombobox, type Place } from '@/components/location-combobox'
import { ChoiceCard, ErrorBox, Field, Notice, PageHeader, Stat } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'

const DEFAULT: Survey = {
  name: '', location: '', location_label: null, lat: null, lon: null, weight_lb: 190, target_weight_lb: 170, timeline_weeks: 16,
  height_in: 68, age: 35, sex: 'female', activity_level: 'light', access: 'home_weights', activities: ['walking'], diet: 'none',
  wake_time: '06:00', sleep_time: '22:00', work_start: '09:00', work_end: '17:00', work_days: [0, 1, 2, 3, 4],
  walk_breaks: 2, walk_break_min: 10, muscle_goal: 'lose_fat', focus_areas: [], steps_goal: 8000, activity_radius_mi: 25,
}

const STEPS = [
  { title: 'Location & Day', description: 'Where you live, your work hours and the walk breaks you want.' },
  { title: 'Body & Goals', description: 'Used for your calorie target, a safe weekly pace and how you train.' },
  { title: 'Lifestyle', description: 'Equipment, favorite activities, how far you will travel and how you eat.' },
  { title: 'Fitness Goals', description: 'Races, lifts or challenges you are working toward. Optional; you can add more later.' },
  { title: 'Review Plan', description: 'Your calculated targets and training week.' },
]
const LEVELS = [['sedentary', 'Sedentary', 'Desk job, little exercise'], ['light', 'Light', '1-3 workouts/week'],
  ['moderate', 'Moderate', '3-5 workouts/week'], ['active', 'Active', '6-7 workouts/week'], ['very_active', 'Very active', 'Physical job + training']] as const
const ACCESS = [['home_weights', 'Home weights', 'Dumbbells / bands at home'], ['gym', 'Full gym', 'Barbells, machines, treadmill'],
  ['outdoors_only', 'Outdoors / bodyweight', 'No equipment']] as const
const ACTS: [Activity, string][] = [['running', 'Running'], ['walking', 'Walking / Hiking'], ['lifting', 'Lifting'], ['pickleball', 'Pickleball'], ['team_sports', 'Team sports']]
const MUSCLE: [MuscleGoal, string, string][] = [['lose_fat', 'Lose fat', 'Keep muscle while the weight comes off'],
  ['tone', 'Tone up', 'Lighter weights, 12-15 reps'], ['build_muscle', 'Build muscle', '8-12 reps, more volume'], ['strength', 'Get stronger', 'Heavy, 4-6 reps']]
const AREAS: FocusArea[] = ['arms', 'chest', 'back', 'shoulders', 'core', 'glutes', 'legs']
const DIETS = [['none', 'No restrictions'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['pescatarian', 'Pescatarian'],
  ['low_carb', 'Low carb'], ['keto', 'Keto'], ['gluten_free', 'Gluten-free'], ['dairy_free', 'Dairy-free']] as const

export default function SurveyPage({ initial, onboarding, onSaved }: { initial?: Survey; onboarding?: boolean; onSaved: (p: Profile) => void }) {
  const [s, setS] = useState<Survey>({ ...DEFAULT, ...initial })
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [preview, setPreview] = useState<Plan | null>(null)
  const set = <K extends keyof Survey>(k: K, v: Survey[K]) => setS(x => ({ ...x, [k]: v }))

  useEffect(() => {
    if (step !== 4) return
    api<Plan>('/plan/preview', { method: 'POST', body: s }).then(setPreview).catch(e => setErr(e.message))
  }, [step, s])

  const pick = (p: Place) => setS(x => ({ ...x, location: p.label, location_label: p.label, lat: p.lat, lon: p.lon }))

  const valid = [
    s.location.trim().length >= 2 && s.wake_time < s.sleep_time && (!s.work_start || (!!s.work_end && s.work_start < s.work_end && s.work_days.length > 0)),
    s.weight_lb >= 80 && s.target_weight_lb >= 80 && s.height_in >= 48 && s.age >= 16 && s.timeline_weeks >= 1
      && (s.steps_goal == null || (s.steps_goal >= 1000 && s.steps_goal <= 40000)),
    s.activities.length > 0,
    true,
    true,
  ]

  const run = async (fn: () => Promise<Profile>) => {
    setBusy(true); setErr('')
    try { onSaved(await fn()) } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const save = () => run(() => api<Profile>('/profile', { method: 'PUT', body: s }))
  const demo = () => run(async () => (await api<{ profile: Profile }>('/demo', { method: 'POST' })).profile)

  // Feet and inches keep their own text so clearing one box to retype doesn't wipe the other.
  const [height, setHeight] = useState(() => ({ ft: String(Math.floor(s.height_in / 12)), in: String(Math.round(s.height_in % 12)) }))
  const setHeightPart = (part: 'ft' | 'in', text: string) => {
    const h = { ...height, [part]: text }
    setHeight(h)
    const ft = Number(h.ft), inch = Number(h.in)
    const ok = h.ft !== '' && h.in !== '' && Number.isInteger(ft) && ft >= 4 && ft <= 8 && inch >= 0 && inch < 12
    set('height_in', ok ? ft * 12 + inch : NaN)
  }

  return (
    <div className={onboarding ? 'mx-auto max-w-3xl space-y-6 p-4 md:p-10' : 'space-y-6'}>
      {onboarding ? (
        <div className="space-y-3 text-center">
          <h1 className="text-3xl font-semibold tracking-tight">Welcome to PulsePath</h1>
          <p className="text-muted-foreground">A plan for weight loss, workouts and local activities that fits your schedule and your weather.</p>
          <Button variant="outline" size="lg" onClick={demo} disabled={busy}><Sparkles className="text-primary" />Load Demo Profile</Button>
        </div>
      ) : (
        <PageHeader title="My Survey" description="Change any answer and save to recalculate your plan." />
      )}

      <div className="space-y-2">
        <div className="flex justify-between text-sm">
          <span className="font-medium">Step {step + 1} of {STEPS.length}</span>
          <span className="text-muted-foreground">{STEPS[step].title}</span>
        </div>
        <Progress value={((step + 1) / STEPS.length) * 100} aria-label="Survey progress" className="h-1.5" />
        <ol className="hidden grid-cols-5 gap-2 sm:grid" aria-label="Survey steps">
          {STEPS.map((t, i) => (
            <li key={t.title}>
              <Button variant="ghost" size="sm" className="w-full justify-start" aria-current={i === step ? 'step' : undefined}
                disabled={!(i < step || valid.slice(0, i).every(Boolean))} onClick={() => setStep(i)}>
                <span className={i <= step ? 'text-primary' : 'text-muted-foreground'}>{i + 1}. {t.title}</span>
              </Button>
            </li>
          ))}
        </ol>
      </div>

      <Card className="overflow-visible">
        <CardHeader>
          <CardTitle className="text-base font-semibold">{STEPS[step].title}</CardTitle>
          <CardDescription>{STEPS[step].description}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {step === 0 && (
            <>
              <Field label="Your first name (optional)" htmlFor="name">
                <Input id="name" value={s.name} onChange={e => set('name', e.target.value)} />
              </Field>
              <Field label="Location" htmlFor="location" hint="Start typing a city or ZIP code and pick from the list. Used for live weather and nearby venues.">
                <LocationCombobox id="location" value={s.location} placeholder="Start typing… e.g. Fargo or 58102" onPick={pick}
                  onTextChange={t => setS(x => ({ ...x, location: t, lat: null, lon: null, location_label: null }))} />
              </Field>
              {s.lat !== null && (
                <p className="flex items-center gap-1 text-sm text-primary"><MapPin className="size-4" />{s.location_label} ({s.lat.toFixed(3)}, {s.lon?.toFixed(3)})</p>
              )}
              <div className="grid grid-cols-2 gap-4">
                <Field label="Usual wake time" htmlFor="wake"><Input id="wake" type="time" value={s.wake_time} onChange={e => set('wake_time', e.target.value)} /></Field>
                <Field label="Usual bedtime" htmlFor="sleep"><Input id="sleep" type="time" value={s.sleep_time} onChange={e => set('sleep_time', e.target.value)} /></Field>
              </div>
              <div className="space-y-3 rounded-lg border p-3">
                <Label htmlFor="has-work" className="flex cursor-pointer items-center justify-between font-normal">
                  <span><span className="font-medium">I work set hours</span><span className="block text-xs text-muted-foreground">Added to your schedule so workouts are planned around them.</span></span>
                  <Switch id="has-work" checked={!!s.work_start} onCheckedChange={c => setS(x => ({ ...x, work_start: c ? '09:00' : null, work_end: c ? '17:00' : null }))} />
                </Label>
                {s.work_start && (
                  <>
                    <div className="grid grid-cols-2 gap-4">
                      <Field label="Work starts" htmlFor="ws"><Input id="ws" type="time" value={s.work_start} onChange={e => set('work_start', e.target.value)} /></Field>
                      <Field label="Work ends" htmlFor="we"><Input id="we" type="time" value={s.work_end ?? ''} onChange={e => set('work_end', e.target.value)} /></Field>
                    </div>
                    <div className="grid gap-1.5">
                      <Label id="wd-label">Work days</Label>
                      <div className="flex flex-wrap gap-1.5" role="group" aria-labelledby="wd-label">
                        {DAYS.map((d, i) => {
                          const on = s.work_days.includes(i)
                          return <Button key={d} type="button" size="sm" variant={on ? 'default' : 'outline'} aria-pressed={on}
                            onClick={() => set('work_days', on ? s.work_days.filter(x => x !== i) : [...s.work_days, i].sort())}>{d}</Button>
                        })}
                      </div>
                    </div>
                    {s.work_start >= (s.work_end ?? '') && <p className="text-xs text-destructive">Work must end after it starts.</p>}
                  </>
                )}
              </div>
              <div className="grid grid-cols-2 gap-4">
                <Field label="Walk breaks per day" htmlFor="wb" hint={s.work_start ? 'Spaced out across your work hours.' : 'Placed in open gaps in your day.'}>
                  <Select value={String(s.walk_breaks)} onValueChange={v => set('walk_breaks', Number(v))}>
                    <SelectTrigger id="wb" className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>{[0, 1, 2, 3, 4].map(n => <SelectItem key={n} value={String(n)}>{n === 0 ? 'None' : n}</SelectItem>)}</SelectContent>
                  </Select>
                </Field>
                <Field label="Each break lasts" htmlFor="wbm">
                  <Select value={String(s.walk_break_min)} onValueChange={v => set('walk_break_min', Number(v) as Survey['walk_break_min'])} disabled={s.walk_breaks === 0}>
                    <SelectTrigger id="wbm" className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent>{[5, 10, 15].map(n => <SelectItem key={n} value={String(n)}>{n} minutes</SelectItem>)}</SelectContent>
                  </Select>
                </Field>
              </div>
            </>
          )}

          {step === 1 && (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Current weight (lb)" htmlFor="w"><Num id="w" value={s.weight_lb} onChange={v => set('weight_lb', v)} /></Field>
                <Field label="Target weight (lb)" htmlFor="tw"><Num id="tw" value={s.target_weight_lb} onChange={v => set('target_weight_lb', v)} /></Field>
                <Field label="Timeline (weeks)" htmlFor="weeks" hint="We'll cap the pace at a safe rate if needed."><Num id="weeks" value={s.timeline_weeks} onChange={v => set('timeline_weeks', v)} /></Field>
                <Field label="Height" htmlFor="ft" hint={Number.isNaN(s.height_in) ? 'Enter feet (4-8) and inches (0-11).' : undefined}>
                  <div className="flex gap-2">
                    <HeightPart id="ft" label="Height feet" suffix="ft" max={8} value={height.ft} onChange={t => setHeightPart('ft', t)} />
                    <HeightPart id="in" label="Height inches" suffix="in" max={11} value={height.in} onChange={t => setHeightPart('in', t)} />
                  </div>
                </Field>
                <Field label="Age" htmlFor="age"><Num id="age" value={s.age} onChange={v => set('age', v)} /></Field>
                <Field label="Sex (for BMR formula)" htmlFor="sex">
                  <Select value={s.sex} onValueChange={v => set('sex', v as Survey['sex'])}>
                    <SelectTrigger id="sex" className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem value="female">Female</SelectItem><SelectItem value="male">Male</SelectItem></SelectContent>
                  </Select>
                </Field>
              </div>
              <div className="grid gap-1.5">
                <Label>Baseline activity level</Label>
                <div className="grid gap-2 sm:grid-cols-3">
                  {LEVELS.map(([k, l, d]) => <ChoiceCard key={k} selected={s.activity_level === k} onClick={() => set('activity_level', k)} title={l} description={d} />)}
                </div>
              </div>
              <div className="grid gap-1.5">
                <Label>Muscle goal</Label>
                <div className="grid gap-2 sm:grid-cols-4">
                  {MUSCLE.map(([k, l, d]) => <ChoiceCard key={k} selected={s.muscle_goal === k} onClick={() => set('muscle_goal', k)} title={l} description={d} />)}
                </div>
              </div>
              <div className="grid gap-1.5">
                <Label id="fa-label">Areas to focus on (optional)</Label>
                <div className="flex flex-wrap gap-1.5" role="group" aria-labelledby="fa-label">
                  {AREAS.map(a => {
                    const on = s.focus_areas.includes(a)
                    return <Button key={a} type="button" size="sm" variant={on ? 'default' : 'outline'} aria-pressed={on} className="capitalize"
                      onClick={() => set('focus_areas', on ? s.focus_areas.filter(x => x !== a) : [...s.focus_areas, a])}>{a}</Button>
                  })}
                </div>
                <p className="text-xs text-muted-foreground">Adds an extra exercise for these areas on the days that train them.</p>
              </div>
              <Field label="Daily step goal" htmlFor="steps" hint="Most people start around 7,000-10,000.">
                <Num id="steps" value={s.steps_goal ?? NaN} onChange={v => set('steps_goal', Number.isNaN(v) ? null : v)} suffix="steps" />
              </Field>
            </>
          )}

          {step === 2 && (
            <>
              <div className="grid gap-1.5">
                <Label>Workout access</Label>
                <div className="grid gap-2 sm:grid-cols-3">
                  {ACCESS.map(([k, l, d]) => <ChoiceCard key={k} selected={s.access === k} onClick={() => set('access', k)} title={l} description={d} />)}
                </div>
              </div>
              <div className="grid gap-1.5">
                <Label>Activities you enjoy</Label>
                <div className="grid gap-2 sm:grid-cols-2">
                  {ACTS.map(([k, l]) => {
                    const on = s.activities.includes(k)
                    return (
                      <Label key={k} htmlFor={`act-${k}`} className="flex cursor-pointer items-center justify-between rounded-lg border bg-card px-3 py-2.5 font-normal hover:bg-muted">
                        {l}
                        <Switch id={`act-${k}`} checked={on} onCheckedChange={c => set('activities', c ? [...s.activities, k] : s.activities.filter(a => a !== k))} />
                      </Label>
                    )
                  })}
                </div>
                {s.activities.length === 0 && <p className="text-xs text-destructive">Pick at least one activity.</p>}
              </div>
              <Field label={`Show activities within ${s.activity_radius_mi} miles`} htmlFor="radius" hint="You can change this any time on the Community page.">
                <input id="radius" type="range" min={1} max={50} value={s.activity_radius_mi} onChange={e => set('activity_radius_mi', Number(e.target.value))}
                  className="w-full accent-primary sm:w-72" />
              </Field>
              <Field label="Dietary preference" htmlFor="diet">
                <Select value={s.diet} onValueChange={v => set('diet', v)}>
                  <SelectTrigger id="diet" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
                  <SelectContent>{DIETS.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
            </>
          )}

          {step === 3 && <Goals compact />}

          {step === 4 && (preview ? (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label="Daily calories" value={preview.calories} sub={`TDEE ${preview.tdee} · BMR ${preview.bmr}`} />
                <Stat label="Protein" value={`${preview.protein_g} g`} sub={`C ${preview.carbs_g} g · F ${preview.fat_g} g`} />
                <Stat label="Pace" value={`${preview.weekly_loss_lb} lb/wk`} sub={`${preview.to_lose_lb} lb to go`} />
                <Stat label="Goal in" value={preview.weeks_to_goal ? `${preview.weeks_to_goal} wk` : '—'} sub={`you asked for ${s.timeline_weeks}`} />
              </div>
              {preview.notes.map(n => <Notice key={n} tone="warn">{n}</Notice>)}
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-7">
                {preview.week.map(d => (
                  <div key={d.day} className="rounded-lg border p-2 text-xs">
                    <div className="font-semibold">{d.day}</div>
                    <div className="text-muted-foreground">{d.focus}</div>
                    <div className="text-muted-foreground/70">{d.duration_min} min</div>
                  </div>
                ))}
              </div>
            </>
          ) : <p className="text-sm text-muted-foreground">Calculating…</p>)}

          {err && <ErrorBox msg={err} />}
        </CardContent>
        <CardFooter className="justify-between border-t">
          <Button variant="ghost" onClick={() => setStep(step - 1)} disabled={step === 0}><ArrowLeft />Back</Button>
          {step < 4
            ? <Button onClick={() => setStep(step + 1)} disabled={!valid[step]}>Next<ArrowRight /></Button>
            : <Button onClick={save} disabled={busy}><Check />{busy ? 'Saving…' : onboarding ? 'Create my plan' : 'Save & recalculate'}</Button>}
        </CardFooter>
      </Card>
    </div>
  )
}

function HeightPart({ id, label, suffix, max, value, onChange }: { id: string; label: string; suffix: string; max: number; value: string; onChange: (t: string) => void }) {
  return (
    <div className="relative w-full">
      <Input id={id} aria-label={label} type="number" inputMode="numeric" min={0} max={max} step={1} value={value} className="pr-8"
        aria-invalid={value === '' || Number(value) > max || undefined} onChange={e => onChange(e.target.value)} />
      <span className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-sm text-muted-foreground">{suffix}</span>
    </div>
  )
}

function Num({ id, value, onChange, suffix, ...rest }: { id: string; value: number; onChange: (v: number) => void; suffix?: string; 'aria-label'?: string }) {
  return (
    <div className="relative w-full">
      <Input id={id} type="number" inputMode="decimal" value={Number.isFinite(value) ? value : ''} className={suffix ? 'pr-8' : undefined}
        onChange={e => onChange(e.target.value === '' ? NaN : Number(e.target.value))} {...rest} />
      {suffix && <span className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-sm text-muted-foreground">{suffix}</span>}
    </div>
  )
}
