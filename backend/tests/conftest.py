from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import community, db, events, main, weather


def fake_forecast(bad_hours=()):
    """7 days of mild weather; hours listed in bad_hours (ints) are rainy."""
    hours = []
    for dd in range(7):
        d = (date.today() + timedelta(days=dd)).isoformat()
        for h in range(24):
            x = {"time": f"{d}T{h:02d}:00", "temp": 60, "feels": 60, "precip_prob": 80 if h in bad_hours else 5,
                 "precip": 0.1 if h in bad_hours else 0, "code": 63 if h in bad_hours else 1, "wind": 6}
            x["label"] = weather.CODES[x["code"]]
            x["eval"] = weather.evaluate(x)
            hours.append(x)
    days = [{"date": (date.today() + timedelta(days=i)).isoformat(), "code": 1, "label": "Mostly clear", "hi": 65, "lo": 50,
             "precip_prob": 5, "wind": 8, "sunrise": "07:00", "sunset": "17:00"} for i in range(7)]
    return {"timezone": "America/Chicago", "current": {"time": "", "temp": 60, "feels": 60, "precip": 0, "code": 1,
            "label": "Mostly clear", "wind": 6, "humidity": 50}, "hourly": hours, "daily": days}


SURVEY = {"name": "Test", "location": "Fargo, ND", "location_label": "Fargo, North Dakota, US", "lat": 46.877, "lon": -96.79,
          "weight_lb": 200, "target_weight_lb": 180, "timeline_weeks": 20, "height_in": 70, "age": 35, "sex": "male",
          "activity_level": "moderate", "access": "gym", "activities": ["running", "lifting"], "diet": "none",
          "wake_time": "06:00", "sleep_time": "22:00"}


def _race(n, days, start):
    d = date.today() + timedelta(days=days)
    return {"external_id": f"runsignup:{n}:{d}", "source": "runsignup", "title": f"Race {n}", "category": "race",
            "skill": "all", "event_date": d.isoformat(), "weekday": d.weekday(), "start": start, "end": None, "indoor": 0,
            "venue_name": "Fargo", "address": f"{n} Main St, Fargo, ND", "intensity": "moderate", "description": "Events: 5K",
            "host": "RunSignup listing", "url": f"https://runsignup.com/Race/ND/Fargo/Race{n}"}


RACES = [_race(1, 3, "09:00"), _race(2, 10, None)]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(weather, "forecast", lambda lat, lon: fake_forecast())
    monkeypatch.setattr(weather, "geocode", lambda q: [{"name": "Fargo", "admin1": "North Dakota", "country": "US",
                                                       "lat": 46.877, "lon": -96.79, "label": "Fargo, North Dakota, US"}])

    def no_network(*a, **k):
        raise RuntimeError("offline in tests")
    monkeypatch.setattr(community, "fetch_osm", no_network)
    monkeypatch.setattr(events, "postcode_for", lambda lat, lon: "58102")
    monkeypatch.setattr(events, "fetch_runsignup", lambda *a, **k: [dict(e) for e in RACES])
    monkeypatch.setattr(events, "web_search_available", lambda: False)
    monkeypatch.setattr(events, "geocode_address", lambda con, q: (46.87, -96.78) if "Island" in q or "Main" in q else None)
    with TestClient(main.app) as c:
        yield c
