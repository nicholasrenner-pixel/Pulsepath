import { fmt12, type CommunityEvent } from '@/api'

/** "Every Tuesday (next Dec 8) · 6:00 PM–8:00 PM" or "Sat, Dec 5 · 9:00 AM" */
export function when(e: CommunityEvent): string {
  const d = new Date(`${e.next_date}T12:00`)
  const day = e.recurring
    ? `Every ${d.toLocaleDateString(undefined, { weekday: 'long' })} (next ${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })})`
    : d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
  const time = e.start ? ` · ${fmt12(e.start)}${e.end ? `–${fmt12(e.end)}` : ''}` : ' · time not listed'
  return day + time
}
