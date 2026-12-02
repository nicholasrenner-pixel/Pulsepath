"""Open-Meteo geocoding + forecast, and the outdoor/indoor condition rules."""
import time
from functools import lru_cache

import httpx

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WX_URL = "https://api.open-meteo.com/v1/forecast"
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
          "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
          "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
          "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
          "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
          "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
          "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia"}
CODES = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog",
         51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
         61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
         71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Rain showers", 81: "Rain showers",
         82: "Violent rain showers", 85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm",
         96: "Thunderstorm w/ hail", 99: "Thunderstorm w/ hail"}
RAIN = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}
SNOW = {71, 73, 75, 77, 85, 86}
STORM = {95, 96, 99}

_cache: dict[tuple, tuple[float, dict]] = {}


@lru_cache(maxsize=512)
def _search(name: str) -> tuple:
    r = httpx.get(GEO_URL, params={"name": name, "count": 20, "language": "en", "format": "json"}, timeout=10)
    r.raise_for_status()
    return tuple(r.json().get("results", []))


def geocode(query: str, limit: int = 8) -> list[dict]:
    """Search places by city, "City, ST" or ZIP; partial names work from 3 letters (live autocomplete)."""
    q = query.strip()
    name, state = q, None
    if "," in q:
        name, rest = [x.strip() for x in q.split(",", 1)]
        state = STATES.get(rest.upper(), rest).lower() or None
    results = list(_search(name.lower()))
    if state:
        results = [x for x in results if (x.get("admin1") or "").lower().startswith(state)] or results
    results.sort(key=lambda x: x.get("country_code") != "US")  # stable: US first, relevance kept within groups
    out, seen = [], set()
    for x in results:
        label = ", ".join(v for v in (x["name"], x.get("admin1"), x.get("country_code")) if v)
        if label in seen:
            continue
        seen.add(label)
        out.append({"name": x["name"], "admin1": x.get("admin1"), "country": x.get("country_code"),
                    "lat": x["latitude"], "lon": x["longitude"], "label": label})
    return out[:limit]


def forecast(lat: float, lon: float) -> dict:
    key = (round(lat, 2), round(lon, 2))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 900:
        return hit[1]
    r = httpx.get(WX_URL, timeout=12, params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch",
        "current": "temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,relative_humidity_2m",
        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max,sunrise,sunset",
    })
    r.raise_for_status()
    d = r.json()
    h = d["hourly"]
    hours = [{"time": t, "temp": h["temperature_2m"][i], "feels": h["apparent_temperature"][i],
              "precip_prob": h["precipitation_probability"][i] or 0, "precip": h["precipitation"][i] or 0,
              "code": h["weather_code"][i], "wind": h["wind_speed_10m"][i]} for i, t in enumerate(h["time"])]
    for x in hours:
        x["label"] = CODES.get(x["code"], "Unknown")
        x["eval"] = evaluate(x)
    dd = d["daily"]
    days = [{"date": t, "code": dd["weather_code"][i], "label": CODES.get(dd["weather_code"][i], "Unknown"),
             "hi": dd["temperature_2m_max"][i], "lo": dd["temperature_2m_min"][i],
             "precip_prob": dd["precipitation_probability_max"][i] or 0, "wind": dd["wind_speed_10m_max"][i],
             "sunrise": dd["sunrise"][i][-5:], "sunset": dd["sunset"][i][-5:]} for i, t in enumerate(dd["time"])]
    c = d["current"]
    out = {"timezone": d.get("timezone"), "current": {
        "time": c["time"], "temp": c["temperature_2m"], "feels": c["apparent_temperature"], "precip": c["precipitation"],
        "code": c["weather_code"], "label": CODES.get(c["weather_code"], "Unknown"), "wind": c["wind_speed_10m"],
        "humidity": c["relative_humidity_2m"]}, "hourly": hours, "daily": days}
    _cache[key] = (time.time(), out)
    return out


def evaluate(h: dict) -> dict:
    """Decide whether an hour is good for outdoor exercise, with the reasons why."""
    bad, notes = [], []
    code, feels, wind, pp = h["code"], h["feels"], h["wind"], h["precip_prob"]
    if code in STORM:
        bad.append("thunderstorms in the forecast")
    elif code in SNOW:
        bad.append(f"{CODES[code].lower()} expected")
    elif code in RAIN or pp >= 50:
        bad.append(f"{pp}% chance of rain" if pp >= 50 else f"{CODES[code].lower()} expected")
    if feels < 20:
        bad.append(f"feels like {feels:.0f}°F (frostbite/ice risk)")
    elif feels > 92:
        bad.append(f"feels like {feels:.0f}°F (heat-illness risk)")
    if wind > 22:
        bad.append(f"wind gusting to {wind:.0f} mph")
    if not bad:
        if feels < 40:
            notes.append(f"cool at {feels:.0f}°F — wear layers")
        elif feels > 82:
            notes.append(f"warm at {feels:.0f}°F — hydrate and go easy")
        if 25 <= pp < 50:
            notes.append(f"{pp}% rain chance — bring a shell")
        if 15 < wind <= 22:
            notes.append(f"breezy, {wind:.0f} mph")
    ok = not bad
    reason = ("Indoor recommended: " + "; ".join(bad)) if bad else (
        f"Good outdoor conditions: {h.get('label', CODES.get(code, '')).lower()}, {h['temp']:.0f}°F" + (", " + "; ".join(notes) if notes else ""))
    return {"outdoor_ok": ok, "reasons": bad or notes, "summary": reason}
