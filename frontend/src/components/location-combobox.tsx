import { LoaderCircle, MapPin } from 'lucide-react'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { api } from '@/api'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

export type Place = { label: string; lat: number; lon: number }

/** Location input that suggests matching cities/ZIPs as you type (ARIA combobox pattern). */
export function LocationCombobox({ id, value, onTextChange, onPick, placeholder }: {
  id: string; value: string; onTextChange: (text: string) => void; onPick: (p: Place) => void; placeholder?: string
}) {
  const listId = useId()
  const [items, setItems] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [status, setStatus] = useState<'idle' | 'loading' | 'empty' | 'error'>('idle')
  const latest = useRef(0)
  const typed = useRef(false) // only search on user typing, not when a value is set programmatically

  useEffect(() => {
    const q = value.trim()
    if (!typed.current || q.length < 2) { setItems([]); setStatus('idle'); return }
    const n = ++latest.current
    setStatus('loading')
    const t = setTimeout(() => {
      api<{ results: Place[] }>(`/geocode?q=${encodeURIComponent(q)}`)
        .then(r => {
          if (n !== latest.current) return // a newer keystroke already fired
          setItems(r.results); setActive(-1); setStatus(r.results.length ? 'idle' : 'empty')
        })
        .catch(() => { if (n === latest.current) { setItems([]); setStatus('error') } })
    }, 250)
    return () => clearTimeout(t)
  }, [value])

  const choose = (p: Place) => {
    typed.current = false
    onPick(p); setOpen(false); setItems([]); setStatus('idle')
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown' && items.length) { e.preventDefault(); setOpen(true); setActive(a => (a + 1) % items.length) }
    else if (e.key === 'ArrowUp' && items.length) { e.preventDefault(); setActive(a => (a - 1 + items.length) % items.length) }
    else if (e.key === 'Enter' && open && items.length) { e.preventDefault(); choose(items[active] ?? items[0]) }
    else if (e.key === 'Escape') setOpen(false)
  }

  const showList = open && value.trim().length >= 2 && (items.length > 0 || status !== 'idle')
  return (
    <div className="relative">
      <Input id={id} role="combobox" autoComplete="off" aria-autocomplete="list" aria-expanded={showList} aria-controls={listId}
        aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
        value={value} placeholder={placeholder}
        onChange={e => { typed.current = true; onTextChange(e.target.value); setOpen(true) }}
        onFocus={() => items.length && setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={onKeyDown} />
      {status === 'loading' && <LoaderCircle className="absolute top-1/2 right-2.5 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />}
      {showList && (
        <ul id={listId} role="listbox" aria-label="Location suggestions"
          className="absolute z-50 mt-1 max-h-72 w-full overflow-auto rounded-lg bg-popover p-1 text-sm text-popover-foreground shadow-md ring-1 ring-foreground/10">
          {items.map((p, i) => (
            <li key={`${p.lat},${p.lon}`} id={`${listId}-${i}`} role="option" aria-selected={i === active}
              onMouseDown={e => { e.preventDefault(); choose(p) }} onMouseEnter={() => setActive(i)}
              className={cn('flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5', i === active && 'bg-accent text-accent-foreground')}>
              <MapPin className="size-3.5 shrink-0 text-muted-foreground" />{p.label}
            </li>
          ))}
          {status === 'loading' && items.length === 0 && <li className="px-2 py-1.5 text-muted-foreground">Searching…</li>}
          {status === 'empty' && <li className="px-2 py-1.5 text-muted-foreground">No matches yet — keep typing, or try a ZIP code.</li>}
          {status === 'error' && <li className="px-2 py-1.5 text-destructive">Location search is unavailable right now.</li>}
        </ul>
      )}
    </div>
  )
}
