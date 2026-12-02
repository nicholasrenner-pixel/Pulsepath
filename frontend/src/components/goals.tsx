import { Flag, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, isoDate, type Goal } from '@/api'
import { ErrorBox, Field } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'

type Draft = { title: string; kind: Goal['kind']; unit: string; start: string; target: string; current: string; lower: boolean; date: string; tracked: boolean }

const inWeeks = (n: number) => isoDate(new Date(Date.now() + n * 7 * 864e5))
const PRESETS: { label: string; d: Partial<Draft> }[] = [
  { label: 'Half marathon time', d: { title: 'Run a half marathon in under 2:00', kind: 'endurance', unit: 'min', start: '150', target: '120', lower: true, date: inWeeks(16) } },
  { label: '5K time', d: { title: 'Run a 5K in under 30 minutes', kind: 'endurance', unit: 'min', start: '36', target: '30', lower: true, date: inWeeks(10) } },
  { label: 'Run without stopping', d: { title: 'Run 6.2 miles without stopping', kind: 'endurance', unit: 'mi', start: '1', target: '6.2', date: inWeeks(12) } },
  { label: 'Pull-ups', d: { title: 'Do 10 strict pull-ups', kind: 'strength', unit: 'reps', start: '0', target: '10', date: inWeeks(12) } },
  { label: 'Bench press', d: { title: 'Bench press 185 lb', kind: 'strength', unit: 'lb', start: '135', target: '185', date: inWeeks(16) } },
  { label: 'Plank hold', d: { title: 'Hold a 3-minute plank', kind: 'strength', unit: 'sec', start: '60', target: '180', date: inWeeks(8) } },
  { label: 'Something else', d: { title: '', kind: 'skill', tracked: false } },
]
const BLANK: Draft = { title: '', kind: 'endurance', unit: '', start: '', target: '', current: '', lower: false, date: inWeeks(12), tracked: true }
const KIND_LABEL: Record<Goal['kind'], string> = { endurance: 'Endurance', strength: 'Strength', skill: 'Skill / challenge', other: 'Other' }
const num = (s: string) => (s.trim() === '' ? null : Number(s))
const fmt = (v: number | null, unit: string | null) => (v == null ? '—' : `${Number.isInteger(v) ? v : v.toFixed(1)}${unit ? ` ${unit}` : ''}`)

/** Physical goals with progress tracking. */
export function Goals({ compact }: { compact?: boolean }) {
  const [goals, setGoals] = useState<Goal[] | null>(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => { api<{ goals: Goal[] }>('/goals').then(r => setGoals(r.goals)).catch(e => setErr(e.message)) }, [])
  useEffect(load, [load])

  const update = async (g: Goal, current: number | null) => {
    setErr('')
    try {
      await api(`/goals/${g.id}`, { method: 'PUT', body: { ...g, current_value: current } }); load()
    } catch (e) { setErr((e as Error).message) }
  }
  const remove = async (g: Goal) => { await api(`/goals/${g.id}`, { method: 'DELETE' }).catch(e => setErr(e.message)); load() }

  return (
    <div className="space-y-3">
      {err && <ErrorBox msg={err} />}
      {goals?.length === 0 && <p className="text-sm text-muted-foreground">No goals yet. Add one, like a race time, a lift, or a hike you want to finish.</p>}
      <ul className="space-y-3">
        {goals?.map(g => <GoalRow key={g.id} g={g} compact={compact} onUpdate={v => update(g, v)} onDelete={() => remove(g)} />)}
      </ul>
      <GoalDialog onSaved={load} />
    </div>
  )
}

function GoalRow({ g, compact, onUpdate, onDelete }: { g: Goal; compact?: boolean; onUpdate: (v: number | null) => void; onDelete: () => void }) {
  const [val, setVal] = useState(g.current_value != null ? String(g.current_value) : '')
  const due = new Date(`${g.target_date}T12:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
  const tracked = g.target_value != null
  return (
    <li className="rounded-lg border p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 font-medium"><Flag className="size-4 shrink-0 text-primary" />{g.title}</div>
          <div className="text-xs text-muted-foreground">
            {KIND_LABEL[g.kind]} · by {due} · {g.days_left >= 0 ? `${g.days_left} days left` : `${-g.days_left} days past`}
          </div>
        </div>
        <Button variant="ghost" size="icon-sm" className="text-destructive hover:text-destructive" aria-label={`Delete goal ${g.title}`} onClick={onDelete}><Trash2 /></Button>
      </div>
      {tracked && (
        <div className="mt-2 space-y-1.5">
          <Progress value={g.progress_pct ?? 0} aria-label={`${g.title} progress`} className="h-2" />
          <div className="flex flex-wrap justify-between gap-x-3 text-xs text-muted-foreground">
            <span>Now {fmt(g.current_value ?? g.start_value, g.unit)} → goal {fmt(g.target_value, g.unit)} ({g.progress_pct}%)</span>
            {g.days_left >= 0 && g.progress_pct !== 100 && <span>This week aim for {fmt(g.week_target, g.unit)}</span>}
          </div>
          {!compact && (
            <form className="flex items-center gap-2" onSubmit={e => { e.preventDefault(); onUpdate(num(val)) }}>
              <Label htmlFor={`g-${g.id}`} className="text-xs font-normal text-muted-foreground">Latest result</Label>
              <Input id={`g-${g.id}`} type="number" step="any" value={val} onChange={e => setVal(e.target.value)} className="h-7 w-24" />
              <span className="text-xs text-muted-foreground">{g.unit}</span>
              <Button size="xs" variant="outline" type="submit">Update</Button>
            </form>
          )}
        </div>
      )}
    </li>
  )
}

function GoalDialog({ onSaved }: { onSaved: () => void }) {
  const [open, setOpen] = useState(false)
  const [d, setD] = useState<Draft>(BLANK)
  const [err, setErr] = useState('')
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD(x => ({ ...x, [k]: v }))

  const save = async () => {
    setErr('')
    try {
      await api('/goals', {
        method: 'POST', body: {
          title: d.title, kind: d.kind, target_date: d.date, unit: d.tracked ? d.unit || null : null, lower_is_better: d.lower,
          start_value: d.tracked ? num(d.start) : null, target_value: d.tracked ? num(d.target) : null, current_value: d.tracked ? num(d.current) : null,
        },
      })
      setOpen(false); setD(BLANK); onSaved()
    } catch (e) { setErr((e as Error).message) }
  }

  return (
    <Dialog open={open} onOpenChange={o => { setOpen(o); setErr('') }}>
      <DialogTrigger asChild><Button variant="outline"><Plus />Add a goal</Button></DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <form className="grid gap-4" onSubmit={e => { e.preventDefault(); save() }}>
          <DialogHeader>
            <DialogTitle>Add a physical goal</DialogTitle>
            <DialogDescription>Pick a starting point or write your own. Add numbers if you want progress tracking.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map(p => <Button key={p.label} type="button" size="xs" variant="secondary" onClick={() => setD({ ...BLANK, ...p.d })}>{p.label}</Button>)}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Goal" htmlFor="goal-title" className="sm:col-span-2">
              <Input id="goal-title" required minLength={3} maxLength={100} value={d.title} onChange={e => set('title', e.target.value)} placeholder="Hike Half Dome this summer" />
            </Field>
            <Field label="Type" htmlFor="goal-kind">
              <Select value={d.kind} onValueChange={v => set('kind', v as Goal['kind'])}>
                <SelectTrigger id="goal-kind" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(KIND_LABEL).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Target date" htmlFor="goal-date"><Input id="goal-date" type="date" required min={isoDate(new Date())} value={d.date} onChange={e => set('date', e.target.value)} /></Field>
            <Label htmlFor="goal-tracked" className="flex cursor-pointer items-center justify-between rounded-lg border px-3 py-2 font-normal sm:col-span-2">
              Track it with a number (time, reps, weight, distance)
              <Switch id="goal-tracked" checked={d.tracked} onCheckedChange={c => set('tracked', c)} />
            </Label>
            {d.tracked && (
              <>
                <Field label="Unit" htmlFor="goal-unit" hint="e.g. min, lb, reps, mi, sec"><Input id="goal-unit" maxLength={12} value={d.unit} onChange={e => set('unit', e.target.value)} /></Field>
                <Field label="Where you are now" htmlFor="goal-start"><Input id="goal-start" type="number" step="any" required value={d.start} onChange={e => set('start', e.target.value)} /></Field>
                <Field label="Target" htmlFor="goal-target"><Input id="goal-target" type="number" step="any" required value={d.target} onChange={e => set('target', e.target.value)} /></Field>
                <Label htmlFor="goal-lower" className="flex cursor-pointer items-center justify-between self-end rounded-lg border px-3 py-2 font-normal">
                  Lower is better (times)
                  <Switch id="goal-lower" checked={d.lower} onCheckedChange={c => set('lower', c)} />
                </Label>
              </>
            )}
          </div>
          {err && <ErrorBox msg={err} />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">Save goal</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
