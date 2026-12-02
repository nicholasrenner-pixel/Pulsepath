import { Activity, CalendarCheck, CalendarDays, Dumbbell, LineChart, MapPin, Salad, UserRound, Users } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, type Profile } from '@/api'
import { ErrorBox, Spinner } from '@/components/common'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import CalendarPage from '@/pages/Calendar'
import Community from '@/pages/Community'
import Nutrition from '@/pages/Nutrition'
import ProgressPage from '@/pages/Progress'
import SurveyPage from '@/pages/Survey'
import TodayPage from '@/pages/Today'
import WorkoutsPage from '@/pages/Workouts'

const TABS = [
  { id: 'today', label: "Today's Plan", short: 'Today', icon: CalendarCheck },
  { id: 'calendar', label: 'Calendar', short: 'Calendar', icon: CalendarDays },
  { id: 'workouts', label: 'Workouts', short: 'Workouts', icon: Dumbbell },
  { id: 'nutrition', label: 'Nutrition', short: 'Nutrition', icon: Salad },
  { id: 'community', label: 'Community', short: 'Community', icon: Users },
  { id: 'progress', label: 'Progress', short: 'Progress', icon: LineChart },
  { id: 'survey', label: 'My Survey', short: 'Survey', icon: UserRound },
] as const
type Tab = (typeof TABS)[number]['id']

const readHash = (): Tab => {
  const h = window.location.hash.replace('#/', '')
  return TABS.find(t => t.id === h)?.id ?? 'today'
}

export default function App() {
  const [profile, setProfile] = useState<Profile | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<Tab>(readHash)

  const load = useCallback(() => {
    api<{ profile: Profile | null }>('/profile').then(r => setProfile(r.profile)).catch(e => setError(e.message))
  }, [])
  useEffect(load, [load])
  useEffect(() => {
    const onHash = () => setTab(readHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const go = (t: string) => { window.location.hash = `/${t}` }

  if (error) return <div className="mx-auto max-w-md p-8"><ErrorBox msg={`Can't reach the PulsePath API: ${error}. Is the backend running on port 8000?`} /></div>
  if (profile === undefined) return <Spinner label="Starting PulsePath…" />
  if (profile === null) return <SurveyPage onboarding onSaved={p => { setProfile(p); go('today') }} />

  const saved = (p: Profile) => { setProfile(p); go('today') }
  return (
    <Tabs value={tab} onValueChange={go} className="min-h-screen gap-0">
      <header className="sticky top-0 z-20 border-b bg-card/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 pt-3 md:px-8">
          <Brand />
          <div className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
            <MapPin className="size-3.5 shrink-0" />
            <span className="truncate">{profile.survey.name && `${profile.survey.name} · `}{profile.survey.location_label ?? profile.survey.location}</span>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto max-w-6xl px-1 md:px-6">
          <TabsList variant="line" className="grid h-14 w-full grid-cols-7 sm:flex sm:h-11 sm:w-max">
            {TABS.map(t => (
              <TabsTrigger key={t.id} value={t.id} className="h-full min-w-0 flex-col gap-0.5 px-0.5 text-[10px] sm:flex-row sm:gap-1.5 sm:px-3 sm:text-sm">
                <t.icon /><span className="hidden lg:inline">{t.label}</span><span className="lg:hidden">{t.short}</span>
              </TabsTrigger>
            ))}
          </TabsList>
        </nav>
      </header>

      <main className="mx-auto w-full max-w-6xl p-4 md:p-8">
        <TabsContent value="today"><TodayPage profile={profile} /></TabsContent>
        <TabsContent value="calendar"><CalendarPage /></TabsContent>
        <TabsContent value="workouts"><WorkoutsPage /></TabsContent>
        <TabsContent value="nutrition"><Nutrition profile={profile} /></TabsContent>
        <TabsContent value="community"><Community profile={profile} /></TabsContent>
        <TabsContent value="progress"><ProgressPage /></TabsContent>
        <TabsContent value="survey"><SurveyPage initial={profile.survey} onSaved={saved} /></TabsContent>
      </main>
    </Tabs>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-2 text-lg font-semibold tracking-tight">
      <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground"><Activity className="size-5" /></span>
      PulsePath
    </div>
  )
}
