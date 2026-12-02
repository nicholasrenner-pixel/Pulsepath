import { CalendarCheck, Check, CircleHelp, ExternalLink, Globe, Home, MapPin, Navigation, Plus, RefreshCw, TreePine, Users } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { api, CATEGORY_LABEL, DAYS, mapLink, type Category, type CommunityEvent, type Profile, type Venue } from '@/api'
import { when } from '@/components/when'
import { ErrorBox, Field, Notice, PageHeader, Section, Spinner, ToneBadge, type Tone } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'

const CAT_TONE: Record<Category, Tone> = { pickleball: 'green', run_club: 'blue', rec_league: 'violet', group_fitness: 'amber', race: 'rose' }
const KIND_LABEL: Record<string, string> = { park: 'Park', trail: 'Trail / Reserve', court: 'Courts', field: 'Field', track: 'Track', center: 'Rec / Fitness Center' }
const SKILLS: [string, string][] = [['beginner', 'Beginner'], ['intermediate', 'Intermediate'], ['advanced', 'Advanced']]
const ActivityMap = lazy(() => import('@/components/activity-map')) // Leaflet is ~150 kB; load it only on this page
const ALL = 'all' // Radix Select can't use '' as a value, so 'all' means "no filter"

type Filters = { category: string; skill: string; weekday: string; indoor: string }
type VenueResp = { venues: Venue[]; refreshing: boolean; note: string | null }
type EventResp = { events: CommunityEvent[]; refreshing: boolean; notes: string[]; web_search: boolean; fetched_at: string | null }

export default function Community({ profile }: { profile: Profile }) {
  const city = profile.survey.location_label ?? profile.survey.location
  const [resp, setResp] = useState<EventResp | null>(null)
  const [radius, setRadius] = useState(profile.survey.activity_radius_mi ?? 25)
  // events whose location couldn't be mapped have no distance; keep them rather than hide real listings
  const events = resp?.events.filter(e => e.venue.distance_km == null || e.venue.distance_km * 0.621 <= radius) ?? null
  const hidden = (resp?.events.length ?? 0) - (events?.length ?? 0)
  const [venues, setVenues] = useState<VenueResp | null>(null)
  const [f, setF] = useState<Filters>({ category: ALL, skill: ALL, weekday: ALL, indoor: ALL })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const load = useCallback(() => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== ALL))
    api<EventResp>(`/community/events?${q}`).then(setResp).catch(e => setErr(e.message))
  }, [f])
  const loadVenues = useCallback(() => { api<VenueResp>('/community/venues').then(setVenues).catch(e => setErr(e.message)) }, [])
  useEffect(load, [load])
  useEffect(loadVenues, [loadVenues])
  // venue and event lookups run in the background after a location change: poll while they're running
  useEffect(() => {
    if (!venues?.refreshing && !resp?.refreshing) return
    const t = setTimeout(() => { loadVenues(); load() }, 4000)
    return () => clearTimeout(t)
  }, [venues, resp, loadVenues, load])

  const join = async (e: CommunityEvent) => {
    setErr('')
    try {
      if (e.joined) {
        await api(`/community/events/${e.id}/join`, { method: 'DELETE' })
        setMsg(`Left ${e.title}; removed from your schedule.`)
      } else {
        const r = await api<{ date: string; note: string }>(`/community/events/${e.id}/join`, { method: 'POST' })
        setMsg(`Added ${e.title} to ${new Date(`${r.date}T12:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}. ${r.note}`)
      }
      load()
    } catch (x) { setErr((x as Error).message) }
  }
  const refresh = async () => {
    try { setVenues(await api<VenueResp>('/community/venues/refresh', { method: 'POST' })) } catch (x) { setErr((x as Error).message) }
  }
  const refreshEvents = async () => {
    try { await api('/community/events/refresh', { method: 'POST' }); load() } catch (x) { setErr((x as Error).message) }
  }

  const filter = (k: keyof Filters, label: string, opts: [string, string][]) => (
    <Select value={f[k]} onValueChange={v => setF({ ...f, [k]: v })}>
      <SelectTrigger className="w-full" aria-label={`Filter by ${label.toLowerCase()}`}><SelectValue /></SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{label}: all</SelectItem>
        {opts.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
      </SelectContent>
    </Select>
  )

  return (
    <div className="space-y-6">
      <PageHeader title="Community Events"
        description="Real events near you, each linked to the page it came from, plus meetups posted here. Joining adds the event to your schedule and adjusts that day's workout."
        action={<NewEventDialog onCreated={e => { setMsg(`Posted "${e.title}".`); load() }} />} />

      {msg && <Notice tone="success" icon={<CalendarCheck />}>{msg}</Notice>}
      {err && <ErrorBox msg={err} />}

      {profile.survey.lat != null && profile.survey.lon != null && (
        <Suspense fallback={<div className="h-80 animate-pulse rounded-xl border bg-muted sm:h-96" />}>
          <ActivityMap center={[profile.survey.lat, profile.survey.lon]} events={events ?? []} venues={venues?.venues ?? []} city={city} />
        </Suspense>
      )}

      {resp && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
          <span>
            {resp.refreshing ? 'Searching for real events near you…'
              : `Sources: RunSignup race listings${resp.web_search ? ', web search (Claude)' : ''}, and meetups posted here.`}
            {resp.fetched_at && !resp.refreshing && ` Updated ${new Date(resp.fetched_at).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}.`}
          </span>
          <Button variant="outline" size="sm" onClick={refreshEvents} disabled={resp.refreshing}>
            <RefreshCw className={cn(resp.refreshing && 'animate-spin')} />Refresh events
          </Button>
        </div>
      )}
      {resp?.notes.map(n => <Notice key={n} tone="info">{n}</Notice>)}

      <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-card px-3 py-2">
        <label htmlFor="radius" className="text-sm font-medium">Within {radius} miles</label>
        <input id="radius" type="range" min={1} max={50} value={radius} onChange={e => setRadius(Number(e.target.value))} className="min-w-40 flex-1 accent-primary" />
        {hidden > 0 && <span className="text-xs text-muted-foreground">{hidden} farther event{hidden > 1 ? 's' : ''} hidden</span>}
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {filter('category', 'Category', Object.entries(CATEGORY_LABEL))}
        {filter('skill', 'Skill', SKILLS)}
        {filter('weekday', 'Day', DAYS.map((d, i) => [String(i), d]))}
        {filter('indoor', 'Setting', [['false', 'Outdoor'], ['true', 'Indoor']])}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          {!events ? <Spinner /> : events.length === 0 ? <p className="text-sm text-muted-foreground">{resp?.refreshing ? 'Searching…' : 'No events match these filters.'}</p> : events.map(e => (
            <Card key={e.id} className={cn(e.joined && 'ring-2 ring-primary')}>
              <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <ToneBadge tone={CAT_TONE[e.category]}>{CATEGORY_LABEL[e.category]}</ToneBadge>
                    <ToneBadge className="capitalize">{e.skill === 'all' ? 'All levels' : e.skill}</ToneBadge>
                    {e.indoor == null ? <ToneBadge><CircleHelp />Indoor/outdoor not listed</ToneBadge>
                      : e.indoor ? <ToneBadge tone="blue"><Home />Indoor</ToneBadge> : <ToneBadge tone="green"><TreePine />Outdoor</ToneBadge>}
                    <ToneBadge className="capitalize" tone={e.intensity === 'hard' ? 'rose' : e.intensity === 'moderate' ? 'amber' : 'slate'}>{e.intensity}</ToneBadge>
                    {e.source === 'user' ? <ToneBadge tone="violet">Posted by {e.host}</ToneBadge> : <ToneBadge><Globe />{e.host}</ToneBadge>}
                  </div>
                  <h3 className="text-base font-semibold">{e.title}</h3>
                  <p className="text-sm text-muted-foreground">{when(e)}</p>
                  <p className="flex flex-wrap items-center gap-1 text-sm text-muted-foreground">
                    <MapPin className="size-3.5 shrink-0" />{e.venue.address ?? e.venue.name}
                    {e.venue.distance_km != null && <span className="text-muted-foreground/70"> · {(e.venue.distance_km * 0.621).toFixed(1)} mi</span>}
                    <MapLink p={e.venue} city={city} />
                    {e.url && (
                      <Button asChild variant="link" size="xs" className="h-auto px-1">
                        <a href={e.url} target="_blank" rel="noreferrer" aria-label={`Event page for ${e.title} (opens in a new tab)`}><ExternalLink />Event page</a>
                      </Button>
                    )}
                  </p>
                  {e.description && <p className="text-sm text-muted-foreground">{e.description}</p>}
                </div>
                <div className="flex shrink-0 items-center justify-between gap-3 sm:flex-col sm:items-end">
                  <span className="flex items-center gap-1 text-xs text-muted-foreground"><Users className="size-3.5" />{e.attendees} going</span>
                  <Button variant={e.joined ? 'outline' : 'default'} onClick={() => join(e)} disabled={!e.joined && !e.start}
                    title={!e.start ? 'No start time listed; check the event page' : undefined}>
                    {e.joined ? <><Check />Joined · Leave</> : <><CalendarCheck />Join / Add to My Schedule</>}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <Section title="Nearby venues" icon={<MapPin className="size-5 text-primary" />} className="self-start"
          description={!venues ? undefined : venues.refreshing ? 'Looking up real venues on OpenStreetMap…'
            : venues.venues.length ? 'Live from OpenStreetMap (Overpass API).' : (venues.note ?? 'No venues loaded yet.')}
          action={
            <Button variant="ghost" size="icon-sm" onClick={refresh} disabled={venues?.refreshing} aria-label="Refresh venues from OpenStreetMap">
              <RefreshCw className={cn(venues?.refreshing && 'animate-spin')} />
            </Button>
          }>
          {!venues ? <Spinner /> : (
            <ul className="divide-y">
              {venues.venues.slice(0, 14).map(v => (
                <li key={`${v.name}-${v.lat}`} className="flex items-start justify-between gap-2 py-2 text-sm">
                  <div className="min-w-0">
                    <div className="truncate font-medium">{v.name}</div>
                    <div className="text-xs text-muted-foreground">{KIND_LABEL[v.kind] ?? v.kind} · {v.indoor ? 'Indoor' : 'Outdoor'}</div>
                  </div>
                  <div className="flex shrink-0 flex-col items-end text-xs text-muted-foreground">
                    {v.distance_km != null && `${(v.distance_km * 0.621).toFixed(1)} mi`}
                    <MapLink p={v} city={city} className="px-0" />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  )
}

function MapLink({ p, city, className }: { p: Parameters<typeof mapLink>[0]; city: string; className?: string }) {
  const link = mapLink(p, city)
  return (
    <Button asChild variant="link" size="xs" className={cn('h-auto px-1', className)}>
      <a href={link.href} target="_blank" rel="noreferrer" aria-label={`${link.label}: ${p.name} (opens in a new tab)`}>
        {link.label === 'Directions' ? <Navigation /> : <ExternalLink />}{link.label}
      </a>
    </Button>
  )
}

const BLANK = { title: '', category: 'pickleball' as Category, skill: 'all', weekday: '5', start: '09:00', end: '10:30', indoor: false,
  venue_name: '', address: '', intensity: 'moderate', description: '', host: '' }

function NewEventDialog({ onCreated }: { onCreated: (e: CommunityEvent) => void }) {
  const [open, setOpen] = useState(false)
  const [v, setV] = useState(BLANK)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = <K extends keyof typeof BLANK>(k: K, x: (typeof BLANK)[K]) => setV({ ...v, [k]: x })

  const submit = async () => {
    setBusy(true); setErr('')
    try {
      onCreated(await api<CommunityEvent>('/community/events', { method: 'POST', body: { ...v, weekday: Number(v.weekday), host: v.host || 'You', address: v.address || null } }))
      setOpen(false); setV(BLANK)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <Dialog open={open} onOpenChange={o => { setOpen(o); setErr('') }}>
      <DialogTrigger asChild><Button><Plus />Post a meetup</Button></DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <form className="grid gap-4" onSubmit={e => { e.preventDefault(); submit() }}>
          <DialogHeader>
            <DialogTitle>Post a local meetup</DialogTitle>
            <DialogDescription>It repeats weekly and shows up on the board for everyone nearby.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Title" htmlFor="ev-title" className="sm:col-span-2">
              <Input id="ev-title" required minLength={3} maxLength={80} value={v.title} onChange={e => set('title', e.target.value)} placeholder="Sunday Morning Pickleball" autoFocus />
            </Field>
            <Field label="Venue / meeting spot" htmlFor="ev-venue" className="sm:col-span-2">
              <Input id="ev-venue" required minLength={2} maxLength={100} value={v.venue_name} onChange={e => set('venue_name', e.target.value)} placeholder="Island Park Courts" />
            </Field>
            <Field label="Address (optional, puts it on the map)" htmlFor="ev-addr" className="sm:col-span-2">
              <Input id="ev-addr" maxLength={200} value={v.address} onChange={e => set('address', e.target.value)} placeholder="1 Island Park Dr, Fargo, ND" />
            </Field>
            <Field label="Category" htmlFor="ev-cat">
              <Select value={v.category} onValueChange={x => set('category', x as Category)}>
                <SelectTrigger id="ev-cat" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{Object.entries(CATEGORY_LABEL).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Skill level" htmlFor="ev-skill">
              <Select value={v.skill} onValueChange={x => set('skill', x)}>
                <SelectTrigger id="ev-skill" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All levels</SelectItem>
                  {SKILLS.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Day (repeats weekly)" htmlFor="ev-day">
              <Select value={v.weekday} onValueChange={x => set('weekday', x)}>
                <SelectTrigger id="ev-day" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{DAYS.map((d, i) => <SelectItem key={d} value={String(i)}>{d}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Intensity" htmlFor="ev-int">
              <Select value={v.intensity} onValueChange={x => set('intensity', x)}>
                <SelectTrigger id="ev-int" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="light">Light</SelectItem><SelectItem value="moderate">Moderate</SelectItem><SelectItem value="hard">Hard</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field label="Start" htmlFor="ev-start"><Input id="ev-start" type="time" value={v.start} onChange={e => set('start', e.target.value)} required /></Field>
            <Field label="End" htmlFor="ev-end"><Input id="ev-end" type="time" value={v.end} onChange={e => set('end', e.target.value)} required /></Field>
            <Field label="Host name" htmlFor="ev-host"><Input id="ev-host" maxLength={60} value={v.host} onChange={e => set('host', e.target.value)} placeholder="You" /></Field>
            <div className="flex items-end">
              <Label htmlFor="ev-indoor" className="flex h-8 w-full cursor-pointer items-center justify-between rounded-lg border px-2.5 font-normal">
                Indoor event <Switch id="ev-indoor" checked={v.indoor} onCheckedChange={c => set('indoor', c)} />
              </Label>
            </div>
            <Field label="Description" htmlFor="ev-desc" className="sm:col-span-2">
              <textarea id="ev-desc" rows={2} maxLength={500} value={v.description} onChange={e => set('description', e.target.value)}
                className="w-full rounded-lg border border-input bg-transparent px-2.5 py-1.5 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" />
            </Field>
          </div>
          {err && <ErrorBox msg={err} />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? 'Posting…' : 'Post meetup'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
