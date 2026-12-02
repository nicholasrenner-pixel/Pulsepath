"""API tests: profile/survey, today flow, schedule, habits, weights, community RSVP + creation."""
from datetime import date, timedelta

from .conftest import SURVEY


def test_empty_db_has_no_made_up_events(client):
    assert client.get("/api/health").json()["ok"]
    assert client.get("/api/profile").json() == {"profile": None}
    assert client.get("/api/community/events").json()["events"] == []
    assert client.get("/api/today").status_code == 404


def test_survey_geocodes_and_computes_plan(client):
    body = {**SURVEY, "lat": None, "lon": None, "location_label": None}
    r = client.put("/api/profile", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["survey"]["location_label"] == "Fargo, North Dakota, US"
    assert data["plan"]["calories"] > 1500 and len(data["plan"]["week"]) == 7
    # retake / tweak recalculates
    r2 = client.put("/api/profile", json={**SURVEY, "activity_level": "very_active"}).json()
    assert r2["plan"]["tdee"] > data["plan"]["tdee"]


def test_survey_validation(client):
    assert client.put("/api/profile", json={**SURVEY, "weight_lb": 20}).status_code == 422
    assert client.put("/api/profile", json={**SURVEY, "wake_time": "21:00"}).status_code == 422


def test_today_flow_and_schedule(client):
    client.put("/api/profile", json=SURVEY)
    d = date.today().isoformat()
    assert client.post("/api/schedule", json={"title": "Work", "start": "09:00", "end": "17:00", "weekdays": [0, 1, 2, 3, 4, 5, 6]}).status_code == 201
    sid = client.post("/api/schedule", json={"title": "Dinner", "start": "18:30", "end": "19:30", "date": d}).json()["ids"][0]
    assert client.post("/api/schedule", json={"title": "Bad", "start": "10:00", "end": "09:00", "date": d}).status_code == 422
    t = client.get("/api/today").json()
    assert [e["title"] for e in t["events"]] == ["Work", "Dinner"]
    assert t["windows"][0] == {"start": "06:00", "end": "08:50", "minutes": 170}
    assert t["recommendations"] and all(r["start"] >= "06:00" for r in t["recommendations"])
    assert t["weather"]["day"]["hi"] == 65
    # swap toggle
    main = next(r for r in t["recommendations"] if r["slot"] == "main")
    flip = "indoor" if main["mode"] == "outdoor" else "outdoor"
    client.put("/api/today/override", json={"date": d, "slot": "main", "mode": flip})
    assert next(r for r in client.get("/api/today").json()["recommendations"] if r["slot"] == "main")["mode"] == flip
    assert client.delete(f"/api/schedule/{sid}").json()["ok"]
    assert client.delete(f"/api/schedule/{sid}").status_code == 404


def test_habits_streak_and_weights(client):
    client.put("/api/profile", json=SURVEY)
    for i in range(3):
        d = (date.today() - timedelta(days=i)).isoformat()
        r = client.put("/api/habits", json={"date": d, "key": "workout", "done": True})
    assert r.json()["streak"] == 3
    client.post("/api/weights", json={"date": "2026-01-01", "weight": 200})
    client.post("/api/weights", json={"date": "2026-01-15", "weight": 197.5})
    p = client.get("/api/progress").json()
    assert p["lost"] == 2.5 and p["streak"] == 3 and len(p["weights"]) == 2
    assert client.post("/api/weights", json={"date": "2026-01-16", "weight": 5}).status_code == 422


def test_real_events_load_with_source_links_and_map_points(client):
    client.put("/api/profile", json=SURVEY)
    first = client.get("/api/community/events").json()  # triggers the background fetch
    got = client.get("/api/community/events").json()
    assert first["notes"] or got["notes"]  # says web search is off
    assert [e["title"] for e in got["events"]] == ["Race 1", "Race 2"]
    e = got["events"][0]
    assert e["url"].startswith("https://runsignup.com/") and e["indoor"] is False and e["recurring"] is False
    assert e["venue"]["lat"] == 46.87 and e["venue"]["distance_km"] is not None
    # refetching updates in place (same ids), no duplicates
    client.post("/api/community/events/refresh")
    again = client.get("/api/community/events").json()["events"]
    assert [x["id"] for x in again] == [x["id"] for x in got["events"]]


def test_rsvp_injects_schedule_and_adjusts_workout(client):
    client.put("/api/profile", json=SURVEY)
    client.get("/api/community/events")
    events = client.get("/api/community/events", params={"category": "race"}).json()["events"]
    ev, no_time = events
    assert client.post(f"/api/community/events/{no_time['id']}/join").status_code == 409
    r = client.post(f"/api/community/events/{ev['id']}/join").json()
    assert r["ok"] and r["date"] == ev["next_date"] and "1 hour" in r["note"]
    assert client.post(f"/api/community/events/{ev['id']}/join").status_code == 409
    day = client.get("/api/today", params={"date": r["date"]}).json()
    assert any(e["kind"] == "community" and e["title"] == ev["title"] and e["end"] == "10:00" for e in day["events"])
    if day["session"]["type"] != "rest":
        assert day["session"]["effective_type"] == "recovery" and day["adjustments"]
    joined = client.get("/api/community/events", params={"joined": True}).json()["events"]
    assert [e["id"] for e in joined] == [ev["id"]] and joined[0]["attendees"] == ev["attendees"] + 1
    assert client.delete(f"/api/community/events/{ev['id']}/join").json()["ok"]
    day = client.get("/api/today", params={"date": r["date"]}).json()
    assert not any(e["kind"] == "community" for e in day["events"])


def test_create_meetup_and_filters(client):
    client.put("/api/profile", json=SURVEY)
    body = {"title": "Riverfront Pickleball Social", "category": "pickleball", "skill": "beginner", "weekday": 2,
            "start": "17:30", "end": "19:00", "indoor": False, "venue_name": "Island Park Courts", "intensity": "moderate"}
    e = client.post("/api/community/events", json=body).json()
    assert e["venue"]["name"] == "Island Park Courts" and e["attendees"] == 1 and e["source"] == "user"
    assert e["venue"]["lat"] == 46.87 and e["recurring"]
    got = client.get("/api/community/events", params={"category": "pickleball", "weekday": 2, "indoor": False}).json()["events"]
    assert e["id"] in [x["id"] for x in got]
    assert client.post("/api/community/events", json={**body, "category": "chess"}).status_code == 422


def test_venues_offline_are_empty_not_invented(client):
    client.put("/api/profile", json=SURVEY)
    v = client.get("/api/community/venues").json()
    assert v["venues"] == [] and v["note"]


def test_demo_profile(client):
    p = client.post("/api/demo").json()["profile"]
    assert p["survey"]["name"] == "Alex" and p["plan"]["calories"] >= 1500
    t = client.get("/api/today").json()
    assert t["events"] and t["recommendations"] and t["streak"] >= 5
    assert len(client.get("/api/progress").json()["weights"]) == 15
    assert client.get("/api/community/events", params={"joined": True}).json()["events"] == []


def test_calendar_week_and_ics_export(client):
    client.put("/api/profile", json=SURVEY)
    start = date.today()
    client.post("/api/schedule", json={"title": "Dentist; checkup, yearly", "start": "10:00", "end": "11:00", "date": start.isoformat()})
    days = client.get("/api/calendar", params={"start": start.isoformat(), "days": 7}).json()["days"]
    assert [d["date"] for d in days] == [(start + timedelta(days=i)).isoformat() for i in range(7)]
    assert any(e["title"].startswith("Dentist") for e in days[0]["events"])
    assert any(d["recommendations"] for d in days)  # planned workouts are placed on the calendar
    r = client.get("/api/calendar.ics", params={"days": 7})
    assert r.headers["content-type"].startswith("text/calendar") and "attachment" in r.headers["content-disposition"]
    body = r.text
    assert body.startswith("BEGIN:VCALENDAR\r\n") and body.endswith("END:VCALENDAR\r\n")
    assert f"DTSTART:{start.strftime('%Y%m%d')}T100000" in body and "SUMMARY:Dentist\; checkup\, yearly" in body
    assert body.count("BEGIN:VEVENT") == body.count("END:VEVENT") > 1
    assert client.get("/api/calendar", params={"days": 99}).status_code == 422
