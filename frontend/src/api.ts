export type Activity = 'running' | 'walking' | 'lifting' | 'pickleball' | 'team_sports'
export type Category = 'pickleball' | 'run_club' | 'rec_league' | 'group_fitness' | 'race'

export interface Survey {
  name: string
  location: string
  location_label: string | null
  lat: number | null
  lon: number | null
  weight_lb: number
  target_weight_lb: number
  timeline_weeks: number
  height_in: number
  age: number
  sex: 'male' | 'female'
  activity_level: 'sedentary' | 'light' | 'moderate' | 'active' | 'very_active'
  access: 'home_weights' | 'gym' | 'outdoors_only'
  activities: Activity[]
  diet: string
  wake_time: string
  sleep_time: string
}

export interface Exercise { name: string; sets: number; reps: string }
export interface DayPlan { day: string; type: string; focus: string; duration_min: number; intensity: string; exercises: Exercise[] }

export interface Plan {
  bmr: number; tdee: number; calories: number; protein_g: number; carbs_g: number; fat_g: number
  weekly_loss_lb: number; requested_weekly_loss_lb: number; weeks_to_goal: number; to_lose_lb: number
  water_oz: number; steps_goal: number; notes: string[]; meal_ideas: string[]; week: DayPlan[]
}

export interface Profile { survey: Survey; plan: Plan; updated_at?: string }

export interface ScheduleEvent { id: number; date: string | null; weekday: number | null; title: string; start: string; end: string; kind: string; event_id: number | null; intensity?: string | null }

export interface WxSnap { temp: number; feels: number; precip_prob: number; wind: number; label: string }

export interface Rec {
  slot: string; kind: 'workout' | 'movement'; session_type: string; start: string; end: string; duration_min: number
  mode: 'indoor' | 'outdoor'; auto_mode: 'indoor' | 'outdoor'; swapped: boolean; title: string; label: string
  weather_reason: string; weather: WxSnap | null; details: string; exercises: Exercise[]
}

export type HabitKey = 'workout' | 'nutrition' | 'water' | 'steps'

export interface Today {
  date: string; weekday: string; events: ScheduleEvent[]
  windows: { start: string; end: string; minutes: number }[]
  session: DayPlan & { effective_type: string; effective_focus: string }
  recommendations: Rec[]; adjustments: string[]
  habits: Record<HabitKey, boolean>; streak: number
  targets: { calories: number; protein_g: number; water_oz: number; steps_goal: number }
  weather: {
    current: { temp: number; feels: number; label: string; wind: number; humidity: number; code: number } | null
    day: { hi: number; lo: number; label: string; precip_prob: number; wind: number; sunrise: string; sunset: string; code: number } | null
    location: string; error: string | null
  }
}

export interface Forecast {
  location: string
  daily: { date: string; code: number; label: string; hi: number; lo: number; precip_prob: number; wind: number }[]
  hourly: { time: string; temp: number; feels: number; precip_prob: number; wind: number; code: number; label: string; eval: { outdoor_ok: boolean; summary: string } }[]
}

export interface Venue { name: string; kind: string; lat: number; lon: number; source: string; distance_km: number | null; indoor: boolean }

export interface CommunityEvent {
  id: number; title: string; category: Category; skill: string; weekday: number; start: string | null; end: string | null
  indoor: boolean | null; intensity: string; description: string; host: string; attendees: number
  source: 'runsignup' | 'web' | 'user'; url: string | null; recurring: boolean
  venue: { name: string; address: string | null; lat: number | null; lon: number | null; distance_km: number | null }
  joined: boolean; joined_date: string | null; next_date: string
}

export interface Progress {
  weights: { date: string; weight: number }[]; start_weight: number; current_weight: number; target_weight: number
  lost: number; weekly_loss_lb: number; streak: number
  habit_history: ({ date: string } & Record<HabitKey, boolean>)[]
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: opts.method ?? 'GET',
    headers: opts.body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const d = (data as { detail?: unknown }).detail
    const msg = Array.isArray(d) ? d.map((x: { msg?: string; loc?: string[] }) => `${x.loc?.at(-1) ?? ''}: ${x.msg}`).join('; ') : d
    throw new Error(typeof msg === 'string' && msg ? msg : `Request failed (${res.status})`)
  }
  return data as T
}

export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export const CATEGORY_LABEL: Record<Category, string> = {
  pickleball: 'Pickleball', run_club: 'Run Club', rec_league: 'Rec League', group_fitness: 'Group Walk / Fitness', race: 'Race / Fun Run',
}

export function fmt12(hhmm: string): string {
  const [h, m] = hhmm.split(':').map(Number)
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`
}

export function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** Google Maps directions to a point, or a map search for an address/place name when we have no coordinates. */
export function mapLink(p: { lat: number | null; lon: number | null; name: string; address?: string | null }, city: string): { href: string; label: string } {
  if (p.lat != null && p.lon != null) return { href: `https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lon}`, label: 'Directions' }
  return { href: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(p.address ?? `${p.name}, ${city}`)}`, label: 'Find on map' }
}
