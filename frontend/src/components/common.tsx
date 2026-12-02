// App-level building blocks composed from shadcn/ui primitives, so every page shares one layout.
import { CloudLightning, CloudRain, CloudSnow, Cloud, CloudFog, Sun, CloudSun, LoaderCircle, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'

/** Page title block used at the top of every tab. */
export function PageHeader({ title, description, action }: { title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {action}
    </div>
  )
}

/** Card with a standard icon + title header. */
export function Section({ title, icon, description, action, children, className, contentClassName }: {
  title?: ReactNode; icon?: ReactNode; description?: ReactNode; action?: ReactNode; children: ReactNode
  className?: string; contentClassName?: string
}) {
  return (
    <Card className={className}>
      {title && (
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">{icon}{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
          {action && <CardAction>{action}</CardAction>}
        </CardHeader>
      )}
      <CardContent className={contentClassName}>{children}</CardContent>
    </Card>
  )
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <Card size="sm">
      <CardContent>
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</div>
        <div className="mt-1 text-xl font-semibold">{value}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  )
}

/** Label + control + optional hint. */
export function Field({ label, htmlFor, hint, children, className }: { label: string; htmlFor?: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <div className={cn('grid gap-1.5', className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return <div className="flex items-center gap-2 p-6 text-sm text-muted-foreground" role="status"><LoaderCircle className="size-5 animate-spin" />{label}</div>
}

export function ErrorBox({ msg }: { msg: string }) {
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
      <TriangleAlert className="mt-0.5 size-4 shrink-0" />{msg}
    </div>
  )
}

export function Notice({ children, tone = 'info', icon }: { children: ReactNode; tone?: 'info' | 'warn' | 'success'; icon?: ReactNode }) {
  const t = { info: 'bg-sky-50 text-sky-800 border-sky-200', warn: 'bg-amber-50 text-amber-800 border-amber-200', success: 'bg-emerald-50 text-emerald-800 border-emerald-200' }[tone]
  return <div role="status" className={cn('flex items-start gap-2 rounded-lg border px-3 py-2 text-sm [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0', t)}>{icon}{children}</div>
}

export type Tone = 'slate' | 'green' | 'blue' | 'amber' | 'rose' | 'violet'
const TONES: Record<Tone, string> = {
  slate: 'bg-slate-100 text-slate-700', green: 'bg-emerald-100 text-emerald-800', blue: 'bg-sky-100 text-sky-800',
  amber: 'bg-amber-100 text-amber-800', rose: 'bg-rose-100 text-rose-800', violet: 'bg-violet-100 text-violet-800',
}

/** shadcn Badge with a semantic color. */
export function ToneBadge({ tone = 'slate', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <Badge variant="secondary" className={cn(TONES[tone], className)}>{children}</Badge>
}

export function WxIcon({ code, className = 'size-5' }: { code: number; className?: string }) {
  if (code >= 95) return <CloudLightning className={className} />
  if ([71, 73, 75, 77, 85, 86].includes(code)) return <CloudSnow className={className} />
  if (code >= 51) return <CloudRain className={className} />
  if (code >= 45) return <CloudFog className={className} />
  if (code === 3) return <Cloud className={className} />
  if (code >= 1) return <CloudSun className={className} />
  return <Sun className={className} />
}

/** Selectable card used for single-choice survey questions. */
export function ChoiceCard({ selected, onClick, title, description }: { selected: boolean; onClick: () => void; title: string; description: string }) {
  return (
    <button type="button" aria-pressed={selected} onClick={onClick}
      className={cn('rounded-xl border p-3 text-left transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        selected ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border bg-card hover:bg-muted')}>
      <div className="text-sm font-medium">{title}</div>
      <div className="text-xs text-muted-foreground">{description}</div>
    </button>
  )
}
