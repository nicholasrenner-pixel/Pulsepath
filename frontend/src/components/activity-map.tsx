import 'leaflet/dist/leaflet.css'
import { useEffect } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { CATEGORY_LABEL, mapLink, type CommunityEvent, type Venue } from '@/api'
import { when } from '@/components/when'

// Outdoor = green, indoor = blue, not stated = gray. Events are larger dots than venues.
const COLOR = { outdoor: '#059669', indoor: '#2563eb', unknown: '#64748b' }
const setting = (indoor: boolean | null) => (indoor == null ? 'unknown' : indoor ? 'indoor' : 'outdoor')
const SETTING_LABEL = { outdoor: 'Outdoor', indoor: 'Indoor', unknown: 'Indoor/outdoor not listed' }

export default function ActivityMap({ center, events, venues, city }: {
  center: [number, number]; events: CommunityEvent[]; venues: Venue[]; city: string
}) {
  const mapped = events.filter(e => e.venue.lat != null && e.venue.lon != null)
  return (
    <div className="space-y-2">
      <div className="relative z-0 h-80 overflow-hidden rounded-xl border sm:h-96">
        <MapContainer center={center} zoom={11} scrollWheelZoom={false} className="h-full w-full">
          <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <FitTo points={[center, ...mapped.map(e => [e.venue.lat!, e.venue.lon!] as [number, number])]} />
          <CircleMarker center={center} radius={5} pathOptions={{ color: '#0f172a', fillOpacity: 1 }}>
            <Tooltip>You ({city})</Tooltip>
          </CircleMarker>
          {venues.map(v => {
            const s = setting(v.indoor)
            return (
              <CircleMarker key={`v-${v.name}-${v.lat}`} center={[v.lat, v.lon]} radius={5}
                pathOptions={{ color: COLOR[s], fillColor: COLOR[s], fillOpacity: 0.35, weight: 1 }}>
                <Popup><b>{v.name}</b><br />{SETTING_LABEL[s]} venue · {v.kind}<br />
                  <a href={mapLink(v, city).href} target="_blank" rel="noreferrer">Directions</a></Popup>
              </CircleMarker>
            )
          })}
          {mapped.map(e => {
            const s = setting(e.indoor)
            return (
              <CircleMarker key={`e-${e.id}`} center={[e.venue.lat!, e.venue.lon!]} radius={9}
                pathOptions={{ color: '#fff', weight: 2, fillColor: COLOR[s], fillOpacity: 0.95 }}>
                <Tooltip>{e.title}</Tooltip>
                <Popup>
                  <b>{e.title}</b><br />
                  {SETTING_LABEL[s]} · {CATEGORY_LABEL[e.category]}<br />
                  {when(e)}<br />
                  {e.venue.address ?? e.venue.name}<br />
                  {e.url && <><a href={e.url} target="_blank" rel="noreferrer">Event page</a> · </>}
                  <a href={mapLink(e.venue, city).href} target="_blank" rel="noreferrer">Directions</a>
                </Popup>
              </CircleMarker>
            )
          })}
        </MapContainer>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {(['outdoor', 'indoor', 'unknown'] as const).map(s => (
          <span key={s} className="flex items-center gap-1.5">
            <span className="size-3 rounded-full border-2 border-white shadow" style={{ background: COLOR[s] }} />{SETTING_LABEL[s]}
          </span>
        ))}
        <span>Large dots are events, small dots are venues. {events.length - mapped.length > 0 && `${events.length - mapped.length} event(s) had no mappable address.`}</span>
      </div>
    </div>
  )
}

/** Zoom so you and every event are visible (venues are nearby by construction). */
function FitTo({ points }: { points: [number, number][] }) {
  const map = useMap()
  const key = JSON.stringify(points)
  useEffect(() => {
    if (points.length > 1) map.fitBounds(points, { padding: [30, 30], maxZoom: 13 })
  }, [key]) // refit only when the set of points changes, not on every render
  return null
}
