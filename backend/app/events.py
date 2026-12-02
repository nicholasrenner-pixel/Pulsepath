"""Real community events: RunSignup races (no key) + Claude web search (optional, needs Anthropic credentials).

Nothing here invents events. Every event carries the URL it came from, and web-search results are
dropped unless that URL was actually returned by the search/fetch tools during the same request.
"""
import os
import re
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import httpx

UA = {"User-Agent": "PulsePath/1.0 (self-hosted fitness planner)"}
RUNSIGNUP_URL = "https://runsignup.com/Rest/races"
RUN_TYPES = {"running_race", "running_only", "trail_race", "triathlon", "walk"}
MODEL = "claude-opus-5-5"
CATEGORIES = ["pickleball", "run_club", "rec_league", "group_fitness", "race"]
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


# ---------------- RunSignup ----------------
def _start_dt(e: dict) -> datetime | None:
    """RunSignup start_time like '12/5/2026 09:00' (month/day not zero-padded)."""
    try:
        return datetime.strptime(e.get("start_time") or "", "%m/%d/%Y %H:%M")
    except ValueError:
        return None


JUNK = re.compile(r"\btest\b|deposit|payment", re.I)


def _junk(race: dict) -> bool:
    """Test listings and travel-package payment pages (races abroad booked through a local office).
    shortcut: keyword heuristic; a real distance check would need the race's true location, which RunSignup lacks."""
    text = " ".join([race["name"], (race.get("description") or "")[:300], *(e["name"] for e in race.get("events") or [])])
    return bool(JUNK.search(text))


def fetch_runsignup(zipcode: str | None, city: str, state: str | None, days: int = 60, today: date | None = None) -> list[dict]:
    today = today or date.today()
    params = {"format": "json", "start_date": today.isoformat(), "end_date": (today + timedelta(days=days)).isoformat(),
              "results_per_page": 100, "events": "T", "only_races_with_results": "F"}
    params |= {"zipcode": zipcode, "radius": 50} if zipcode else {"city": city, **({"state": state} if state else {})}
    r = httpx.get(RUNSIGNUP_URL, params=params, headers=UA, timeout=25)
    r.raise_for_status()
    out = []
    for item in r.json().get("races", []):
        race = item["race"]
        if race.get("is_private_race") == "T" or race.get("is_draft_race") == "T" or not race.get("next_date"):
            continue
        day = datetime.strptime(race["next_date"], "%m/%d/%Y").date()
        if not today <= day <= today + timedelta(days=days):
            continue
        if _junk(race):
            continue
        evs = [e for e in race.get("events") or [] if e.get("event_type") in RUN_TYPES]
        if not evs:
            continue  # ski programs, clinics, virtual races etc.
        on_day = [e for e in evs if (_start_dt(e) or datetime.min).date() == day] or evs
        first = min((_start_dt(e) for e in on_day if _start_dt(e)), default=None)
        start = first.strftime("%H:%M") if first and first.date() == day else None
        a = race.get("address") or {}
        address = ", ".join(x for x in (a.get("street"), a.get("city"), a.get("state"), a.get("zipcode")) if x)
        names = sorted({e["name"] for e in on_day})[:4]
        out.append({
            "external_id": f"runsignup:{race['race_id']}:{day.isoformat()}", "source": "runsignup", "title": race["name"],
            "category": "race", "skill": "all", "event_date": day.isoformat(), "weekday": day.weekday(),
            "start": start, "end": None, "indoor": 0 if a.get("street") else None,  # road/trail races are outdoors
            "venue_name": a.get("city") or city, "address": address or None, "intensity": "moderate",
            "description": ("Events: " + ", ".join(names)) if names else "", "host": "RunSignup listing", "url": race["url"],
        })
    return out


# ---------------- Address geocoding (Nominatim, 1 req/s, cached) ----------------
_geo_lock = threading.Lock()
_last_call = [0.0]


def _nominatim(path: str, params: dict):
    with _geo_lock:  # Nominatim usage policy: max 1 request per second, identifying User-Agent
        wait = 1.1 - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = httpx.get(f"https://nominatim.openstreetmap.org/{path}", params={"format": "jsonv2", **params}, headers=UA, timeout=15)
            r.raise_for_status()
            return r.json()
        finally:
            _last_call[0] = time.monotonic()


def postcode_for(lat: float, lon: float) -> str | None:
    try:
        return (_nominatim("reverse", {"lat": lat, "lon": lon, "zoom": 16}).get("address") or {}).get("postcode", "")[:5] or None
    except (httpx.HTTPError, ValueError):
        return None  # falls back to a city/state search


def geocode_address(con, address: str) -> tuple[float, float] | None:
    key = address.strip().lower()
    row = con.execute("SELECT lat, lon FROM geocache WHERE q = ?", (key,)).fetchone()
    if row:
        return (row["lat"], row["lon"]) if row["lat"] is not None else None
    try:
        hits = _nominatim("search", {"q": address, "limit": 1})
    except (httpx.HTTPError, ValueError):
        return None  # not cached, so a later refresh retries
    point = (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else None
    con.execute("INSERT OR REPLACE INTO geocache (q, lat, lon) VALUES (?,?,?)", (key, *(point or (None, None))))
    return point


# ---------------- Claude web search ----------------
def web_search_available() -> bool:
    """True when the Anthropic SDK can find credentials (API key, auth token or an `ant auth login` profile)."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))


_nullable = lambda t: {"type": [t, "null"]}  # noqa: E731
REPORT_TOOL = {
    "name": "report_events",
    "description": "Submit the upcoming local events you verified on web pages during this search. Call it once, at the end.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["events"],
        "properties": {"events": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["title", "category", "url", "venue_name", "address", "date", "weekday", "start", "end",
                         "setting", "skill", "intensity", "description"],
            "properties": {
                "title": {"type": "string"},
                "category": {"type": "string", "enum": CATEGORIES},
                "url": {"type": "string", "description": "The page where you saw this event."},
                "venue_name": {"type": "string"},
                "address": _nullable("string"),
                "date": {**_nullable("string"), "description": "YYYY-MM-DD for a one-time event, else null."},
                "weekday": {**_nullable("integer"), "description": "0=Mon..6=Sun for a weekly recurring event, else null."},
                "start": {**_nullable("string"), "description": "24h HH:MM as listed, or null if the page gives no time."},
                "end": _nullable("string"),
                "setting": {"type": "string", "enum": ["indoor", "outdoor", "unknown"]},
                "skill": {"type": "string", "enum": ["beginner", "intermediate", "advanced", "all"]},
                "intensity": {"type": "string", "enum": ["light", "moderate", "hard"]},
                "description": {"type": "string", "description": "One sentence from the listing."},
            },
        }}},
    },
}

PROMPT = """Find real, upcoming community fitness activities within about 50 miles of {city} that someone could join in the next {days} days \
(today is {today}): pickleball open play or meetups, running clubs and group runs, adult recreational sports leagues \
(soccer, basketball, volleyball, softball and similar) and group walks or free outdoor/indoor group fitness classes.

Use web search, and fetch pages when a search snippet lacks the schedule. Good sources are city parks & recreation \
calendars, club websites, YMCA/community-center schedules, Meetup and Eventbrite listings.

Report only events you actually saw on a page during this search, with that page's URL. Copy dates and times as listed; \
use null when the page doesn't state them rather than estimating. Set "setting" from the listing or the venue \
(a gym or community center is indoor, a park or trail is outdoor), and "unknown" if you can't tell. Skip past events, \
private or members-only events, and anything outside the area. Up to 25 events, then call report_events."""


def _norm(u: str) -> str:
    p = urlsplit(u.strip())
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"


def _seen_urls(content) -> set[str]:
    urls = set()
    for b in content:
        c = getattr(b, "content", None)
        if b.type == "web_search_tool_result" and isinstance(c, list):
            urls |= {_norm(r.url) for r in c if getattr(r, "url", None)}
        elif b.type == "web_fetch_tool_result" and getattr(c, "url", None):
            urls.add(_norm(c.url))
    return urls


def _url_ok(url: str, seen: set[str]) -> bool:
    n = _norm(url)
    return n in seen or any(s.startswith(n + "/") or n.startswith(s + "/") for s in seen)


def validate_web_events(raw: list[dict], seen: set[str], today: date, days: int) -> list[dict]:
    out = []
    for e in raw:
        if not _url_ok(e.get("url", ""), seen) or e.get("category") not in CATEGORIES:
            continue
        d = None
        if e.get("date"):
            try:
                d = date.fromisoformat(e["date"])
            except ValueError:
                continue
            if not today <= d <= today + timedelta(days=days):
                continue
        wd = e.get("weekday")
        if d is None and not (isinstance(wd, int) and 0 <= wd <= 6):
            continue  # neither a date nor a weekly day: not something we can schedule
        start = e.get("start") if e.get("start") and HHMM.match(e["start"]) else None
        end = e.get("end") if start and e.get("end") and HHMM.match(e["end"]) and e["end"] > start else None
        out.append({
            "external_id": f"web:{_norm(e['url'])}:{e['title'].strip().lower()}:{d or wd}", "source": "web",
            "title": e["title"].strip()[:120], "category": e["category"], "skill": e.get("skill", "all"),
            "event_date": d.isoformat() if d else None, "weekday": d.weekday() if d else wd, "start": start, "end": end,
            "indoor": {"indoor": 1, "outdoor": 0}.get(e.get("setting")), "venue_name": (e.get("venue_name") or "").strip()[:120],
            "address": e.get("address"), "intensity": e.get("intensity", "moderate"),
            "description": (e.get("description") or "")[:300], "host": urlsplit(e["url"]).netloc.removeprefix("www."), "url": e["url"],
        })
    return out


def find_events_web(city: str, today: date | None = None, days: int = 45, client=None) -> list[dict]:
    """One Claude request (resumed across pause_turn) with server-side web search; returns validated events."""
    import anthropic

    today = today or date.today()
    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": PROMPT.format(city=city, days=days, today=today.isoformat())}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 8},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 6}, REPORT_TOOL]
    seen: set[str] = set()
    nudged = False
    for _ in range(6):
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "medium"}, tools=tools, messages=messages)
        seen |= _seen_urls(resp.content)
        if resp.stop_reason == "refusal":
            raise RuntimeError("The model declined the event search.")
        call = next((b for b in resp.content if b.type == "tool_use" and b.name == "report_events"), None)
        if call:
            return validate_web_events(call.input.get("events", []), seen, today, days)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "pause_turn":
            continue  # server-side search loop paused; re-send to resume
        if nudged:
            break
        nudged = True
        messages.append({"role": "user", "content": "Submit what you found with report_events (an empty list is fine)."})
    raise RuntimeError("Web search finished without reporting events.")
