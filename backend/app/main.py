"""PulsePath API."""
import json
import random
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from . import community, db, events, weather
from .plan import GOAL_LABEL, compute_plan, strength_exercises
from .schedule import build_day, find_open_windows, to_hhmm, to_min

Day = date  # alias: models have a field named "date" that shadows the type
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
HABITS = ["workout", "nutrition", "water", "steps"]
Category = Literal["pickleball", "run_club", "rec_league", "group_fitness", "race"]


@asynccontextmanager
async def lifespan(_app):
    db.init()
    yield


app = FastAPI(title="PulsePath API", version="1.0.0", lifespan=lifespan)


# ---------- models ----------
class Survey(BaseModel):
    name: str = Field("", max_length=60)
    location: str = Field(..., min_length=2, max_length=100)
    location_label: str | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    weight_lb: float = Field(..., ge=80, le=700)
    target_weight_lb: float = Field(..., ge=80, le=700)
    timeline_weeks: int = Field(..., ge=1, le=104)
    height_in: float = Field(..., ge=48, le=96)
    age: int = Field(..., ge=16, le=100)
    sex: Literal["male", "female"]
    activity_level: Literal["sedentary", "light", "moderate", "active", "very_active"]
    access: Literal["home_weights", "gym", "outdoors_only"]
    activities: list[Literal["running", "walking", "lifting", "pickleball", "team_sports"]] = []
    diet: Literal["none", "vegetarian", "vegan", "pescatarian", "low_carb", "keto", "gluten_free", "dairy_free"] = "none"
    wake_time: str = Field("06:00", pattern=HHMM)
    sleep_time: str = Field("22:00", pattern=HHMM)
    work_start: str | None = Field(None, pattern=HHMM)  # None = no set work hours
    work_end: str | None = Field(None, pattern=HHMM)
    work_days: list[int] = [0, 1, 2, 3, 4]
    walk_breaks: int = Field(2, ge=0, le=4)
    walk_break_min: Literal[5, 10, 15] = 10
    muscle_goal: Literal["lose_fat", "tone", "build_muscle", "strength"] = "lose_fat"
    focus_areas: list[Literal["arms", "chest", "back", "shoulders", "core", "glutes", "legs"]] = []
    steps_goal: int | None = Field(None, ge=1000, le=40000)
    activity_radius_mi: int = Field(25, ge=1, le=50)

    @model_validator(mode="after")
    def _times(self):
        if to_min(self.sleep_time) - to_min(self.wake_time) < 6 * 60:
            raise ValueError("sleep_time must be at least 6 hours after wake_time")
        if (self.work_start is None) != (self.work_end is None):
            raise ValueError("give both work_start and work_end, or neither")
        if self.work_start and to_min(self.work_end) <= to_min(self.work_start):
            raise ValueError("work_end must be after work_start")
        if any(d < 0 or d > 6 for d in self.work_days):
            raise ValueError("work_days must be 0 (Mon) .. 6 (Sun)")
        self.work_days = sorted(set(self.work_days))
        self.focus_areas = list(dict.fromkeys(self.focus_areas))
        return self


class ScheduleIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=80)
    start: str = Field(..., pattern=HHMM)
    end: str = Field(..., pattern=HHMM)
    date: Day | None = None
    weekdays: list[int] = []

    @field_validator("weekdays")
    @classmethod
    def _wd(cls, v):
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("weekdays must be 0 (Mon) .. 6 (Sun)")
        return sorted(set(v))

    @model_validator(mode="after")
    def _check(self):
        if to_min(self.end) <= to_min(self.start):
            raise ValueError("end must be after start")
        if not self.date and not self.weekdays:
            raise ValueError("give a date or at least one weekday")
        return self


class OverrideIn(BaseModel):
    date: Day
    slot: str = Field(..., max_length=10)
    mode: Literal["indoor", "outdoor", "auto"]


class HabitIn(BaseModel):
    date: Day
    key: Literal["workout", "nutrition", "water", "steps"]
    done: bool


class WeightIn(BaseModel):
    date: Day
    weight: float = Field(..., ge=80, le=700)


class EventIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=80)
    category: Category
    skill: Literal["beginner", "intermediate", "advanced", "all"] = "all"
    weekday: int = Field(..., ge=0, le=6)
    start: str = Field(..., pattern=HHMM)
    end: str = Field(..., pattern=HHMM)
    indoor: bool = False
    venue_name: str = Field(..., min_length=2, max_length=100)
    address: str | None = Field(None, max_length=200)
    intensity: Literal["light", "moderate", "hard"] = "moderate"
    description: str = Field("", max_length=500)
    host: str = Field("You", max_length=60)

    @model_validator(mode="after")
    def _check(self):
        if to_min(self.end) <= to_min(self.start):
            raise ValueError("end must be after start")
        return self


# ---------- helpers ----------
def get_profile(con) -> dict | None:
    row = con.execute("SELECT survey, plan, updated_at FROM profile WHERE id = 1").fetchone()
    return {"survey": json.loads(row["survey"]), "plan": json.loads(row["plan"]), "updated_at": row["updated_at"]} if row else None


def require_profile(con) -> dict:
    p = get_profile(con)
    if not p:
        raise HTTPException(404, "No profile yet — complete the survey or load the demo profile.")
    return p


def next_date(weekday: int, today: date | None = None) -> date:
    today = today or date.today()
    return today + timedelta(days=(weekday - today.weekday()) % 7)


def events_for(con, d: date) -> list[dict]:
    rows = con.execute("""SELECT s.*, c.intensity FROM schedule_events s LEFT JOIN community_events c ON c.id = s.event_id
                          WHERE s.date = ? OR (s.date IS NULL AND s.weekday = ?) ORDER BY s.start""",
                       (d.isoformat(), d.weekday())).fetchall()
    return [dict(r) for r in rows]


def streak(con, today: date) -> int:
    done = {r[0] for r in con.execute("SELECT date FROM habits WHERE key = 'workout' AND done = 1")}
    d = today if today.isoformat() in done else today - timedelta(days=1)
    n = 0
    while d.isoformat() in done:
        n += 1
        d -= timedelta(days=1)
    return n


def city_of(survey: dict) -> str:
    return (survey.get("location_label") or survey["location"]).split(",")[0].strip()


def event_rows(con, survey: dict | None, today: date | None = None) -> list[dict]:
    """Upcoming events with their next occurrence; one-time events in the past are hidden unless joined."""
    today = today or date.today()
    rsvp = {r["event_id"]: r["date"] for r in con.execute("SELECT * FROM rsvps")}
    out = []
    for r in con.execute("SELECT * FROM community_events"):
        e = dict(r)
        if e["event_date"]:
            nd = date.fromisoformat(e["event_date"])
            if nd < today and e["id"] not in rsvp:
                continue
        elif e["weekday"] is not None:
            nd = next_date(e["weekday"], today)
        else:
            continue
        dist = (community.km(survey["lat"], survey["lon"], e["lat"], e["lon"])
                if survey and e["lat"] is not None else None)
        e.update(next_date=nd.isoformat(), weekday=nd.weekday(), recurring=not e["event_date"],
                 indoor=None if e["indoor"] is None else bool(e["indoor"]), joined=e["id"] in rsvp,
                 joined_date=rsvp.get(e["id"]),
                 venue={"name": e["venue_name"], "address": e["address"], "lat": e["lat"], "lon": e["lon"],
                        "distance_km": round(dist, 1) if dist is not None else None})
        out.append(e)
    return sorted(out, key=lambda e: (e["next_date"], e["start"] or "99"))


_refreshing = {"active": False, "error": None}


def refresh_venues(lat: float, lon: float) -> None:
    """Background: load real OpenStreetMap venues near the user."""
    _refreshing.update(active=True, error=None)
    try:
        found = community.fetch_osm(lat, lon)
        if len(found) >= 3:
            with db.tx() as con:
                con.execute("DELETE FROM venues")
                con.executemany("INSERT INTO venues (name, kind, lat, lon, source, sport, distance_km) VALUES (?,?,?,?,?,?,?)",
                                [(v["name"], v["kind"], v["lat"], v["lon"], v["source"], v["sport"], v["distance_km"]) for v in found])
        else:
            _refreshing["error"] = "OpenStreetMap returned too few venues near you."
    except Exception as e:  # network/overpass failures must never break the app
        _refreshing["error"] = f"OpenStreetMap is busy ({type(e).__name__}); try Refresh in a minute."
    finally:
        _refreshing["active"] = False


_events_status = {"active": False, "notes": [], "sources": [], "fetched_at": None}
STATE_ABBR = {v.lower(): k for k, v in weather.STATES.items()}


def loc_key(survey: dict) -> str:
    return f"{survey['lat']:.3f},{survey['lon']:.3f}"


def refresh_events(survey: dict) -> None:
    """Background: pull real events (RunSignup + optional Claude web search), geocode them, upsert by source id."""
    _events_status.update(active=True, notes=[], sources=[])
    found, notes, ok_sources = [], [], []
    label = survey.get("location_label") or survey["location"]
    parts = [x.strip() for x in label.split(",")]
    state = STATE_ABBR.get(parts[1].lower(), parts[1]) if len(parts) > 2 else None
    try:
        zipcode = events.postcode_for(survey["lat"], survey["lon"])
        found += events.fetch_runsignup(zipcode, city_of(survey), state)
        ok_sources.append("runsignup")
    except Exception as e:  # a source being down must not break the page
        notes.append(f"RunSignup unavailable ({type(e).__name__}).")
    if events.web_search_available():
        try:
            found += events.find_events_web(label)
            ok_sources.append("web")
        except Exception as e:
            notes.append(f"Web search failed ({type(e).__name__}: {str(e)[:120]}).")
    else:
        notes.append("Web search is off. Set ANTHROPIC_API_KEY to also find pickleball, run clubs, rec leagues and group walks.")
    try:
        for ev in found:
            with db.tx() as con:  # one short transaction per lookup: geocoding sleeps to respect Nominatim's rate limit
                q = ev["address"] or f"{ev['venue_name']}, {label}"
                # shortcut: if the full address isn't found, pin the town (drop the street/park part)
                pt = events.geocode_address(con, q) or (events.geocode_address(con, q.split(",", 1)[1]) if "," in q else None)
            ev["lat"], ev["lon"] = pt or (None, None)
        cols = ["external_id", "source", "title", "category", "skill", "event_date", "weekday", "start", "end", "indoor",
                "venue_name", "address", "lat", "lon", "intensity", "description", "host", "url"]
        now = datetime.now().isoformat(timespec="seconds")
        with db.tx() as con:
            con.executemany(
                f"""INSERT INTO community_events ({", ".join(f'"{c}"' for c in cols)}, fetched_at)
                    VALUES ({", ".join("?" * len(cols))}, ?) ON CONFLICT(external_id) DO UPDATE SET
                    {", ".join(f'"{c}" = excluded."{c}"' for c in cols[1:])}, fetched_at = excluded.fetched_at""",
                [[ev[c] for c in cols] + [now] for ev in found])
            for src in ok_sources:  # drop listings a source no longer returns (unless the user joined them)
                con.execute(f"""DELETE FROM community_events WHERE source = ? AND fetched_at < ?
                                AND id NOT IN (SELECT event_id FROM rsvps)""", (src, now))
            con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('events_loc', ?)", (loc_key(survey),))
            con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('events_fetched_at', ?)", (now,))
    finally:
        _events_status.update(active=False, notes=notes, sources=ok_sources)


def maybe_refresh_events(con, bg: BackgroundTasks, force: bool = False) -> None:
    p = get_profile(con)
    if not p or _events_status["active"]:
        return
    row = con.execute("SELECT value FROM meta WHERE key = 'events_loc'").fetchone()
    if force or not row or row["value"] != loc_key(p["survey"]):
        _events_status["active"] = True
        bg.add_task(refresh_events, p["survey"])


def save_profile(con, survey: dict, bg: BackgroundTasks) -> dict:
    if survey.get("lat") is None or survey.get("lon") is None:
        try:
            hits = weather.geocode(survey["location"])
        except httpx.HTTPError:
            raise HTTPException(502, "Location lookup failed — check your connection and try again.")
        if not hits:
            raise HTTPException(422, f"Couldn't find '{survey['location']}'. Try 'City, ST' or a ZIP code.")
        survey.update(lat=hits[0]["lat"], lon=hits[0]["lon"], location_label=hits[0]["label"])
    old = get_profile(con)
    plan = compute_plan(survey)
    con.execute("DELETE FROM schedule_events WHERE kind = 'work'")  # the survey owns these rows
    if survey.get("work_start"):
        con.executemany('INSERT INTO schedule_events (weekday, title, start, "end", kind) VALUES (?,?,?,?,?)',
                        [(wd, "Work", survey["work_start"], survey["work_end"], "work") for wd in survey.get("work_days", [])])
    con.execute("INSERT OR REPLACE INTO profile (id, survey, plan, updated_at) VALUES (1, ?, ?, ?)",
                (json.dumps(survey), json.dumps(plan), datetime.now().isoformat(timespec="seconds")))
    if not old or (round(old["survey"]["lat"], 3), round(old["survey"]["lon"], 3)) != (round(survey["lat"], 3), round(survey["lon"], 3)):
        con.execute("DELETE FROM venues")
        bg.add_task(refresh_venues, survey["lat"], survey["lon"])
        con.execute("""DELETE FROM community_events WHERE source != 'user' AND id NOT IN (SELECT event_id FROM rsvps)""")
        con.execute("DELETE FROM meta WHERE key = 'events_loc'")
    return {"survey": survey, "plan": plan}


def safe_forecast(survey: dict):
    try:
        return weather.forecast(survey["lat"], survey["lon"]), None
    except (httpx.HTTPError, KeyError, ValueError) as e:
        return None, f"Live weather unavailable ({type(e).__name__})."


# ---------- routes ----------
@app.get("/api/health")
def health():
    return {"ok": True, "time": datetime.now().isoformat(timespec="seconds")}


@app.get("/api/geocode")
def geocode(q: str = Query(..., min_length=2, max_length=100)):
    try:
        return {"results": weather.geocode(q)}
    except httpx.HTTPError:
        raise HTTPException(502, "Geocoding service unavailable.")


@app.get("/api/profile")
def read_profile():
    with db.tx() as con:
        return {"profile": get_profile(con)}


@app.put("/api/profile")
def put_profile(s: Survey, bg: BackgroundTasks):
    with db.tx() as con:
        return save_profile(con, s.model_dump(), bg)


@app.post("/api/plan/preview")
def preview_plan(s: Survey):
    return compute_plan(s.model_dump())


@app.get("/api/weather")
def get_weather():
    with db.tx() as con:
        p = require_profile(con)
    wx, err = safe_forecast(p["survey"])
    if not wx:
        raise HTTPException(503, err)
    return {"location": p["survey"].get("location_label") or p["survey"]["location"], **wx}


@app.get("/api/today")
def today(d: date | None = Query(None, alias="date")):
    d = d or date.today()
    with db.tx() as con:
        p = require_profile(con)
        s, plan = p["survey"], p["plan"]
        events = events_for(con, d)
        overrides = {r["slot"]: r["mode"] for r in con.execute("SELECT slot, mode FROM overrides WHERE date = ?", (d.isoformat(),))
                     if r["mode"] != "auto"}
        habits = {k: False for k in HABITS} | {r["key"]: bool(r["done"]) for r in
                                               con.execute("SELECT key, done FROM habits WHERE date = ?", (d.isoformat(),))}
        st = streak(con, date.today())
    wx, err = safe_forecast(s)
    hours = [h for h in wx["hourly"] if h["time"].startswith(d.isoformat())] if wx else []
    windows = find_open_windows([(to_min(e["start"]), to_min(e["end"])) for e in events], to_min(s["wake_time"]), to_min(s["sleep_time"]) - 30)
    joined = [{"title": e["title"], "start": e["start"], "intensity": e["intensity"]} for e in events if e["kind"] == "community"]
    works_today = s.get("work_start") and d.weekday() in s.get("work_days", [])
    walk = {"count": s.get("walk_breaks", 2), "minutes": s.get("walk_break_min", 10),
            "work": (to_min(s["work_start"]), to_min(s["work_end"])) if works_today else None}
    day = build_day(plan["week"][d.weekday()], windows, hours, s["access"], s["activities"], d.weekday() >= 5, joined,
                    overrides, walk)
    daily = next((x for x in wx["daily"] if x["date"] == d.isoformat()), None) if wx else None
    return {"date": d.isoformat(), "weekday": d.strftime("%A"), "events": events,
            "windows": [{"start": f"{a // 60:02d}:{a % 60:02d}", "end": f"{b // 60:02d}:{b % 60:02d}", "minutes": b - a} for a, b in windows],
            **day, "habits": habits, "streak": st, "targets": {k: plan[k] for k in ("calories", "protein_g", "water_oz", "steps_goal")},
            "weather": {"current": wx["current"] if wx and d == date.today() else None, "day": daily,
                        "location": s.get("location_label") or s["location"], "error": err}}


def calendar_days(start: date, days: int) -> list[dict]:
    """Each day's commitments, joined events and the timed workouts PulsePath planned around them."""
    out = []
    for i in range(days):
        t = today(start + timedelta(days=i))
        out.append({"date": t["date"], "weekday": t["weekday"], "events": t["events"], "session": t["session"],
                     "recommendations": t["recommendations"], "weather": t["weather"]["day"]})
    return out


@app.get("/api/calendar")
def calendar(start: date | None = None, days: int = Query(7, ge=1, le=42)):
    return {"days": calendar_days(start or date.today(), days)}


def _ics_text(v: str) -> str:
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@app.get("/api/calendar.ics")
def calendar_ics(days: int = Query(28, ge=1, le=90)):
    """iCalendar file of the next N days (floating local times), for import into Google/Apple/Outlook."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PulsePath//Schedule//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:PulsePath"]
    for d in calendar_days(date.today(), days):
        ymd = d["date"].replace("-", "")
        items = [(f"ev{e['id']}", e["title"], e["start"], e["end"], e["kind"]) for e in d["events"]]
        items += [(f"wk{r['slot']}", r["title"], r["start"], r["end"], f"{r['mode']} workout") for r in d["recommendations"]]
        for uid, title, start, end, kind in items:
            lines += ["BEGIN:VEVENT", f"UID:{ymd}-{uid}@pulsepath", f"DTSTAMP:{stamp}",
                      f"DTSTART:{ymd}T{start.replace(':', '')}00", f"DTEND:{ymd}T{end.replace(':', '')}00",
                      f"SUMMARY:{_ics_text(title)}", f"CATEGORIES:{_ics_text(kind)}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar",
                    headers={"Content-Disposition": 'attachment; filename="pulsepath.ics"'})


@app.put("/api/today/override")
def set_override(o: OverrideIn):
    with db.tx() as con:
        con.execute("INSERT OR REPLACE INTO overrides (date, slot, mode) VALUES (?,?,?)", (o.date.isoformat(), o.slot, o.mode))
    return {"ok": True}


@app.get("/api/schedule")
def list_schedule(d: date | None = Query(None, alias="date")):
    with db.tx() as con:
        templates = [dict(r) for r in con.execute("SELECT * FROM schedule_events WHERE date IS NULL ORDER BY weekday, start")]
        return {"templates": templates, "events": events_for(con, d) if d else []}


@app.post("/api/schedule", status_code=201)
def add_schedule(e: ScheduleIn):
    with db.tx() as con:
        ids = []
        if e.date:
            ids.append(con.execute('INSERT INTO schedule_events (date, title, start, "end") VALUES (?,?,?,?)',
                                   (e.date.isoformat(), e.title, e.start, e.end)).lastrowid)
        for wd in e.weekdays if not e.date else []:
            ids.append(con.execute('INSERT INTO schedule_events (weekday, title, start, "end") VALUES (?,?,?,?)',
                                   (wd, e.title, e.start, e.end)).lastrowid)
    return {"ids": ids}


@app.delete("/api/schedule/{sid}")
def delete_schedule(sid: int):
    with db.tx() as con:
        row = con.execute("SELECT * FROM schedule_events WHERE id = ?", (sid,)).fetchone()
        if not row:
            raise HTTPException(404, "Schedule item not found")
        if row["event_id"]:
            _leave(con, row["event_id"])
        con.execute("DELETE FROM schedule_events WHERE id = ?", (sid,))
    return {"ok": True}


@app.put("/api/habits")
def set_habit(h: HabitIn):
    with db.tx() as con:
        con.execute("INSERT OR REPLACE INTO habits (date, key, done) VALUES (?,?,?)", (h.date.isoformat(), h.key, int(h.done)))
        return {"ok": True, "streak": streak(con, date.today())}


@app.get("/api/progress")
def progress():
    with db.tx() as con:
        p = require_profile(con)
        weights = [dict(r) for r in con.execute("SELECT date, weight FROM weights ORDER BY date")]
        since = (date.today() - timedelta(days=13)).isoformat()
        hist: dict[str, dict] = {}
        for r in con.execute("SELECT date, key, done FROM habits WHERE date >= ? ORDER BY date", (since,)):
            hist.setdefault(r["date"], {k: False for k in HABITS})[r["key"]] = bool(r["done"])
        st = streak(con, date.today())
    s, plan = p["survey"], p["plan"]
    start = weights[0]["weight"] if weights else s["weight_lb"]
    current = weights[-1]["weight"] if weights else s["weight_lb"]
    return {"weights": weights, "start_weight": start, "current_weight": current, "target_weight": s["target_weight_lb"],
            "lost": round(start - current, 1), "weekly_loss_lb": plan["weekly_loss_lb"], "streak": st,
            "habit_history": [{"date": k, **v} for k, v in sorted(hist.items())]}


@app.post("/api/weights", status_code=201)
def add_weight(w: WeightIn):
    with db.tx() as con:
        con.execute("INSERT OR REPLACE INTO weights (date, weight) VALUES (?,?)", (w.date.isoformat(), w.weight))
    return {"ok": True}


@app.delete("/api/weights/{d}")
def delete_weight(d: date):
    with db.tx() as con:
        con.execute("DELETE FROM weights WHERE date = ?", (d.isoformat(),))
    return {"ok": True}


@app.get("/api/community/venues")
def venues():
    with db.tx() as con:
        stored = [dict(r) for r in con.execute("SELECT * FROM venues ORDER BY distance_km")]
    for v in stored:
        v["indoor"] = v["kind"] in community.INDOOR_KINDS
    return {"venues": stored, "refreshing": _refreshing["active"], "note": _refreshing["error"]}


@app.post("/api/community/venues/refresh")
def venues_refresh(bg: BackgroundTasks):
    with db.tx() as con:
        p = require_profile(con)
    if not _refreshing["active"]:
        _refreshing.update(active=True, error=None)
        bg.add_task(refresh_venues, p["survey"]["lat"], p["survey"]["lon"])
    return venues()


def _events_payload(rows: list[dict]) -> dict:
    with db.tx() as con:
        fetched = con.execute("SELECT value FROM meta WHERE key = 'events_fetched_at'").fetchone()
    return {"events": rows, "refreshing": _events_status["active"], "notes": _events_status["notes"],
            "web_search": events.web_search_available(), "fetched_at": fetched["value"] if fetched else None}


@app.get("/api/community/events")
def list_events(bg: BackgroundTasks, category: Category | None = None, skill: str | None = None,
                weekday: int | None = Query(None, ge=0, le=6), indoor: bool | None = None, joined: bool | None = None):
    with db.tx() as con:
        maybe_refresh_events(con, bg)
        p = get_profile(con)
        rows = event_rows(con, p["survey"] if p else None)
    return _events_payload([e for e in rows if (category is None or e["category"] == category)
                            and (skill is None or e["skill"] in (skill, "all") or skill == "all")
                            and (weekday is None or e["weekday"] == weekday)
                            and (indoor is None or e["indoor"] == indoor)
                            and (joined is None or e["joined"] == joined)])


@app.post("/api/community/events/refresh")
def events_refresh(bg: BackgroundTasks):
    with db.tx() as con:
        require_profile(con)
        maybe_refresh_events(con, bg, force=True)
        rows = event_rows(con, get_profile(con)["survey"])
    return _events_payload(rows)


@app.post("/api/community/events", status_code=201)
def create_event(e: EventIn):
    with db.tx() as con:
        p = get_profile(con)
        where = e.address or (f"{e.venue_name}, {p['survey'].get('location_label') or p['survey']['location']}" if p else None)
        pt = events.geocode_address(con, where) if where else None
        eid = con.execute("""INSERT INTO community_events (title, category, skill, weekday, start, "end", indoor, venue_name,
                             address, lat, lon, intensity, description, host, attendees, source)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,'user')""",
                          (e.title, e.category, e.skill, e.weekday, e.start, e.end, int(e.indoor), e.venue_name, e.address,
                           *(pt or (None, None)), e.intensity, e.description, e.host or "You")).lastrowid
        return next(x for x in event_rows(con, p["survey"] if p else None) if x["id"] == eid)


@app.post("/api/community/events/{eid}/join")
def join_event(eid: int):
    with db.tx() as con:
        ev = con.execute("SELECT * FROM community_events WHERE id = ?", (eid,)).fetchone()
        if not ev:
            raise HTTPException(404, "Event not found")
        if con.execute("SELECT 1 FROM rsvps WHERE event_id = ?", (eid,)).fetchone():
            raise HTTPException(409, "Already joined")
        if not ev["start"]:
            raise HTTPException(409, "This listing doesn't give a start time. Check the source page, then add it under Today.")
        d = ev["event_date"] or next_date(ev["weekday"]).isoformat()
        end = ev["end"] or to_hhmm(min(to_min(ev["start"]) + 60, 23 * 60 + 59))
        sid = con.execute('INSERT INTO schedule_events (date, title, start, "end", kind, event_id) VALUES (?,?,?,?,?,?)',
                          (d, ev["title"], ev["start"], end, "community", eid)).lastrowid
        con.execute("INSERT INTO rsvps (event_id, date, schedule_id) VALUES (?,?,?)", (eid, d, sid))
        con.execute("UPDATE community_events SET attendees = attendees + 1 WHERE id = ?", (eid,))
    note = ("Counted as that day's training — the planned workout becomes light mobility."
            if ev["intensity"] in ("moderate", "hard") else "Light session — that day's workout is kept.")
    if not ev["end"]:
        note += " The listing has no end time, so 1 hour is blocked."
    return {"ok": True, "date": d, "schedule_id": sid, "note": note}


def _leave(con, eid: int) -> bool:
    r = con.execute("SELECT * FROM rsvps WHERE event_id = ?", (eid,)).fetchone()
    if not r:
        return False
    con.execute("DELETE FROM rsvps WHERE event_id = ?", (eid,))
    con.execute("DELETE FROM schedule_events WHERE id = ?", (r["schedule_id"],))
    con.execute("UPDATE community_events SET attendees = MAX(0, attendees - 1) WHERE id = ?", (eid,))
    return True


@app.delete("/api/community/events/{eid}/join")
def leave_event(eid: int):
    with db.tx() as con:
        if not _leave(con, eid):
            raise HTTPException(404, "Not joined")
    return {"ok": True}


@app.post("/api/demo")
def load_demo(bg: BackgroundTasks):
    """Reset to a populated demo profile (Minneapolis, MN)."""
    survey = Survey(name="Alex", location="Minneapolis, MN", location_label="Minneapolis, Minnesota, US", lat=44.98, lon=-93.2638,
                    weight_lb=212, target_weight_lb=185, timeline_weeks=20, height_in=70, age=34, sex="male",
                    activity_level="light", access="home_weights", activities=["running", "lifting", "pickleball"],
                    diet="none", wake_time="06:00", sleep_time="22:30", work_start="09:00", work_end="17:00",
                    muscle_goal="build_muscle", focus_areas=["core", "back"], steps_goal=9000).model_dump()
    today_ = date.today()
    rng = random.Random(7)
    with db.tx() as con:
        for t in ("schedule_events", "habits", "weights", "overrides", "rsvps", "profile", "goals", "workout_log", "workouts"):
            con.execute(f"DELETE FROM {t}")
        con.execute("DELETE FROM community_events WHERE source = 'user'")
        save_profile(con, survey, bg)
        rows = [(wd, "Commute", "08:15", "09:00") for wd in range(5)]
        rows += [(1, "Kids' soccer practice", "17:30", "18:45"), (3, "Kids' soccer practice", "17:30", "18:45"),
                 (5, "Errands", "11:00", "12:30"), (6, "Family brunch", "10:00", "11:30")]
        con.executemany('INSERT INTO schedule_events (weekday, title, start, "end") VALUES (?,?,?,?)', rows)
        con.execute('INSERT INTO schedule_events (date, title, start, "end") VALUES (?,?,?,?)',
                    (today_.isoformat(), "Dinner with family", "18:30", "19:30"))
        for i in range(42, -1, -3):
            d = today_ - timedelta(days=i)
            con.execute("INSERT INTO weights (date, weight) VALUES (?,?)", (d.isoformat(), round(212 - (42 - i) * 0.17 + rng.uniform(-0.8, 0.8), 1)))
        for i in range(1, 14):
            d = (today_ - timedelta(days=i)).isoformat()
            for k in HABITS:
                con.execute("INSERT INTO habits (date, key, done) VALUES (?,?,?)", (d, k, int(i <= 5 or rng.random() < 0.7)))
    return read_profile()


# ---------- workouts: suggestions, your own, ratings and a log ----------
class WorkoutIn(BaseModel):
    name: str = Field(..., min_length=3, max_length=80)
    type: Literal["strength", "cardio", "sport", "recovery", "other"] = "other"
    duration_min: int = Field(30, ge=5, le=300)
    description: str = Field("", max_length=500)


class RatingIn(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)


class LogIn(BaseModel):
    date: Day
    duration_min: int | None = Field(None, ge=1, le=600)
    rating: int | None = Field(None, ge=1, le=5)
    notes: str = Field("", max_length=300)


def suggested_workouts(survey: dict) -> list[tuple]:
    """(name, type, minutes, description) built from the same templates the daily plan uses."""
    access, prefs, goal = survey["access"], survey.get("activities", []), survey.get("muscle_goal", "lose_fat")
    out = []
    for focus in ("Upper Body", "Lower Body", "Full Body"):
        ex = strength_exercises(access, focus, goal, survey.get("focus_areas", []))
        out.append((f"{focus} {GOAL_LABEL[goal]}", "strength", 45, ", ".join(f"{e['name']} {e['sets']}x{e['reps']}" for e in ex)))
    out.append(("Park Bodyweight Circuit", "strength", 30, "Push-ups, walking lunges, step-ups and planks at a park."))
    if "running" in prefs:
        out += [("Zone 2 Run", "cardio", 35, "Easy, conversational pace."),
                ("Run Intervals", "cardio", 30, "Warm up 10 min, 6 x 1 min fast / 2 min easy, cool down.")]
    out += [("Brisk Walk", "cardio", 35, "Steady pace you can still talk at."),
            ("Indoor Cardio HIIT", "cardio", 20, "Jumping jacks, high knees, burpees, skater hops; 30 s rest between moves.")]
    if access == "gym":
        out.append(("Treadmill / Bike Intervals", "cardio", 30, "8 rounds of 1 min hard, 2 min easy."))
    if "pickleball" in prefs:
        out.append(("Pickleball Open Play", "sport", 60, "Drop-in games at a nearby court."))
    if "walking" in prefs or not prefs:
        out.append(("Trail Hike", "sport", 60, "Steady hike on a local trail."))
    out.append(("Mobility Flow", "recovery", 20, "Cat-cow, world's greatest stretch, 90/90 hip switches, thoracic rotations."))
    return out


@app.get("/api/workouts")
def list_workouts():
    with db.tx() as con:
        p = get_profile(con)
        if p:
            fresh = suggested_workouts(p["survey"])
            names = [w[0] for w in fresh]
            # suggestions from an older survey answer go away unless you rated or logged them
            con.execute(f"""DELETE FROM workouts WHERE source = 'suggested' AND rating IS NULL AND name NOT IN ({",".join("?" * len(names))})
                            AND id NOT IN (SELECT workout_id FROM workout_log WHERE workout_id IS NOT NULL)""", names)
            con.executemany("INSERT OR IGNORE INTO workouts (name, type, duration_min, description, source) VALUES (?,?,?,?,'suggested')", fresh)
        rows = [dict(r) for r in con.execute("""SELECT w.*, COUNT(l.id) AS times_done, MAX(l.date) AS last_done
                    FROM workouts w LEFT JOIN workout_log l ON l.workout_id = w.id GROUP BY w.id
                    ORDER BY w.rating IS NULL, w.rating DESC, times_done DESC, w.name""")]
        log = [dict(r) for r in con.execute("SELECT * FROM workout_log ORDER BY date DESC, id DESC LIMIT 30")]
    return {"workouts": rows, "log": log}


@app.post("/api/workouts", status_code=201)
def add_workout(w: WorkoutIn):
    with db.tx() as con:
        if con.execute("SELECT 1 FROM workouts WHERE name = ? COLLATE NOCASE", (w.name.strip(),)).fetchone():
            raise HTTPException(409, f"You already have a workout called '{w.name.strip()}'.")
        wid = con.execute("INSERT INTO workouts (name, type, duration_min, description, source) VALUES (?,?,?,?,'user')",
                          (w.name.strip(), w.type, w.duration_min, w.description)).lastrowid
    return {"id": wid}


@app.put("/api/workouts/{wid}/rating")
def rate_workout(wid: int, r: RatingIn):
    with db.tx() as con:
        if not con.execute("UPDATE workouts SET rating = ? WHERE id = ?", (r.rating, wid)).rowcount:
            raise HTTPException(404, "Workout not found")
    return {"ok": True}


@app.delete("/api/workouts/{wid}")
def delete_workout(wid: int):
    with db.tx() as con:
        row = con.execute("SELECT source FROM workouts WHERE id = ?", (wid,)).fetchone()
        if not row:
            raise HTTPException(404, "Workout not found")
        if row["source"] != "user":
            raise HTTPException(409, "Suggested workouts can't be deleted; rate them low to push them down the list.")
        con.execute("UPDATE workout_log SET workout_id = NULL WHERE workout_id = ?", (wid,))
        con.execute("DELETE FROM workouts WHERE id = ?", (wid,))
    return {"ok": True}


@app.post("/api/workouts/{wid}/log", status_code=201)
def log_workout(wid: int, l: LogIn):
    with db.tx() as con:
        w = con.execute("SELECT * FROM workouts WHERE id = ?", (wid,)).fetchone()
        if not w:
            raise HTTPException(404, "Workout not found")
        lid = con.execute("INSERT INTO workout_log (date, workout_id, name, duration_min, rating, notes) VALUES (?,?,?,?,?,?)",
                          (l.date.isoformat(), wid, w["name"], l.duration_min or w["duration_min"], l.rating, l.notes)).lastrowid
        if l.rating:
            con.execute("UPDATE workouts SET rating = ? WHERE id = ?", (l.rating, wid))
        con.execute("INSERT OR REPLACE INTO habits (date, key, done) VALUES (?, 'workout', 1)", (l.date.isoformat(),))
    return {"id": lid}


@app.delete("/api/workout-log/{lid}")
def delete_log(lid: int):
    with db.tx() as con:
        if not con.execute("DELETE FROM workout_log WHERE id = ?", (lid,)).rowcount:
            raise HTTPException(404, "Log entry not found")
    return {"ok": True}


# ---------- physical goals ----------
class GoalIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=100)
    kind: Literal["endurance", "strength", "skill", "other"] = "other"
    target_date: Day
    unit: str | None = Field(None, max_length=12)
    start_value: float | None = None
    target_value: float | None = None
    current_value: float | None = None
    lower_is_better: bool = False

    @model_validator(mode="after")
    def _check(self):
        if (self.start_value is None) != (self.target_value is None):
            raise ValueError("give both a starting value and a target value, or neither")
        if self.start_value is not None and self.start_value == self.target_value:
            raise ValueError("target value must differ from the starting value")
        return self


def goal_view(g: dict, today_: date) -> dict:
    created, due = date.fromisoformat(g["created"]), date.fromisoformat(g["target_date"])
    g["lower_is_better"] = bool(g["lower_is_better"])
    g["days_left"] = (due - today_).days
    g["progress_pct"] = g["week_target"] = None
    if g["start_value"] is not None:
        cur = g["current_value"] if g["current_value"] is not None else g["start_value"]
        span = g["target_value"] - g["start_value"]
        g["progress_pct"] = round(max(0.0, min(1.0, (cur - g["start_value"]) / span)) * 100)
        # on a straight line from start to target, where you should be by the end of this week
        total = max(1, (due - created).days)
        frac = min(1.0, max(0.0, ((today_ + timedelta(days=6 - today_.weekday())) - created).days / total))
        g["week_target"] = round(g["start_value"] + span * frac, 1)
    return g


@app.get("/api/goals")
def list_goals():
    with db.tx() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM goals ORDER BY target_date")]
    return {"goals": [goal_view(g, date.today()) for g in rows]}


@app.post("/api/goals", status_code=201)
def add_goal(g: GoalIn):
    with db.tx() as con:
        gid = con.execute("""INSERT INTO goals (title, kind, unit, start_value, target_value, current_value, lower_is_better,
                             target_date, created) VALUES (?,?,?,?,?,?,?,?,?)""",
                          (g.title.strip(), g.kind, g.unit, g.start_value, g.target_value, g.current_value,
                           int(g.lower_is_better), g.target_date.isoformat(), date.today().isoformat())).lastrowid
    return {"id": gid}


@app.put("/api/goals/{gid}")
def update_goal(gid: int, g: GoalIn):
    with db.tx() as con:
        if not con.execute("""UPDATE goals SET title=?, kind=?, unit=?, start_value=?, target_value=?, current_value=?,
                              lower_is_better=?, target_date=? WHERE id=?""",
                           (g.title.strip(), g.kind, g.unit, g.start_value, g.target_value, g.current_value,
                            int(g.lower_is_better), g.target_date.isoformat(), gid)).rowcount:
            raise HTTPException(404, "Goal not found")
    return {"ok": True}


@app.delete("/api/goals/{gid}")
def delete_goal(gid: int):
    with db.tx() as con:
        if not con.execute("DELETE FROM goals WHERE id = ?", (gid,)).rowcount:
            raise HTTPException(404, "Goal not found")
    return {"ok": True}


# Serve the built frontend (production mode) when it exists.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
