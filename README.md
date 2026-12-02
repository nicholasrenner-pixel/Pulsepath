# PulsePath

A planner that builds your weight-loss plan, workouts, and local community activities around your goals, your daily schedule, where you live, and the live weather.

- **Goal & weight-loss survey.** A 4-step survey calculates BMR (Mifflin-St Jeor), TDEE, a safe calorie target, macros, your expected weekly loss, and a 7-day training split. The plan never goes above 1% of bodyweight or 2 lb a week, or below 1200/1500 kcal.
- **Today's Flow.** Add commitments (one-off or as weekly templates, with quick-add presets). PulsePath finds your open time windows and fits workouts into them, like "35-min Outdoor Run at 5:10 PM". It also adds 10-minute walk breaks, daily habit check-offs, and a streak counter.
- **Weather engine.** Live Open-Meteo hourly forecasts are checked against rules for rain, snow, storms, cold, heat, and wind. Each workout is set to outdoor or indoor, with the reason from the forecast, and a **Swap** button lets you flip it.
- **Community hub.** Real events near you, each linked to its source page, on an interactive map that marks them indoor or outdoor. Races come from RunSignup; with an Anthropic API key, Claude web search also finds pickleball, run clubs, adult rec leagues, and group walks. You can filter by category, skill, day, and indoor/outdoor. **Join / Add to My Schedule** puts the event on your calendar. A moderate or hard event replaces that day's workout with light mobility so you don't overtrain. You can also post your own meetups.
- **Progress log.** Record weigh-ins, see a trend chart against your plan pace and goal, and view a 14-day habit grid.

Stack: React 19 + Vite + TypeScript + Tailwind v4 + shadcn/ui (Radix, in `frontend/src/components/ui`) + lucide-react · FastAPI + SQLite (stdlib `sqlite3`) · Open-Meteo (geocoding + forecast) · OpenStreetMap (Overpass venues, Nominatim address lookup, map tiles via Leaflet) · RunSignup races. Optional: `ANTHROPIC_API_KEY` for Claude web search of local events.

## Requirements
- Python 3.10+
- Node.js 20.19+ (or 22.12+)

## Run it (one command)

**Windows (PowerShell)**
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

**macOS / Linux**
```bash
./start.sh
```

On first run the script creates `backend/.venv`, installs the Python and npm dependencies, and starts:
- the web app at **http://localhost:5173**
- the API at http://localhost:8000 (interactive docs at http://localhost:8000/docs)

Press **Ctrl+C** to stop both. To try it right away, click **Load Demo Profile** on the welcome screen (Minneapolis, MN, with a filled-in schedule, weigh-ins, habits, and a joined run club).

The SQLite database (`backend/pulsepath.db`) and its tables are created automatically on first start. Nothing is seeded: community events are fetched for your location in the background.

## Tests and build
```bash
# backend tests (plan math, weather rules, slot detection, RSVPs, API)
cd backend && .venv/Scripts/python -m pytest      # Windows
cd backend && .venv/bin/python -m pytest          # macOS/Linux

# frontend type-check + production build
cd frontend && npm run build
```
Once `frontend/dist` exists, the FastAPI server also serves the built app itself, so `uvicorn app.main:app` alone runs everything at http://localhost:8000.

## How it works
| Piece | File |
|---|---|
| Calories, macros, pace, 7-day split | `backend/app/plan.py` |
| Geocoding, forecast (15-min cache), outdoor/indoor rules | `backend/app/weather.py` |
| Open-window detection, workout slotting, overtraining adjustment | `backend/app/schedule.py` |
| Overpass venues | `backend/app/community.py` |
| Real events: RunSignup, Claude web search, geocoding | `backend/app/events.py` |
| REST endpoints | `backend/app/main.py` |
| UI pages | `frontend/src/pages/*.tsx` |

**Location** accepts `City, ST` or a ZIP code.

**Venues:** after you set a location, PulsePath looks up real parks, courts, tracks, trails, and rec centers on OpenStreetMap in the background. The public Overpass servers are often overloaded. When none of them answer, the venue list stays empty and the page says so. Use the refresh button on the Community page to try again.

**Community events:** nothing is made up. Each listing links to the page it came from.
- Without a key: upcoming races and fun runs within 25 miles from RunSignup's public API (test listings and travel-package pages are filtered out), plus meetups you post.
- With a key, set before starting (`$env:ANTHROPIC_API_KEY="sk-ant-..."` in PowerShell, `export ANTHROPIC_API_KEY=...` on macOS/Linux): one Claude (`claude-opus-5-5`) web-search request per location refresh also finds pickleball open play, run clubs, rec leagues, and group walks. An event is kept only if its URL was actually returned by the search during that request, and dates and times are never guessed. It runs only when your location changes or you press Refresh events, and costs roughly $0.10–0.50 per run (up to 8 searches at $10 per 1,000, plus tokens).
- Addresses are placed on the map through OpenStreetMap Nominatim (1 request/second, cached). If an address can't be found, the pin goes to the town.
- Indoor/outdoor comes from the listing or the venue type. When it isn't stated, the event is shown as "not listed".

## Notes
- PulsePath is a single-user app with one local profile and no login. Add authentication before deploying it for several users.
- The plan is general fitness guidance, not medical advice.
