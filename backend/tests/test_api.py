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
    assert f"DTSTART:{start.strftime('%Y%m%d')}T100000" in body and r"SUMMARY:Dentist\; checkup\, yearly" in body
    assert body.count("BEGIN:VEVENT") == body.count("END:VEVENT") > 1
    assert client.get("/api/calendar", params={"days": 99}).status_code == 422


def test_work_hours_from_survey_become_schedule_blocks(client):
    work = {**SURVEY, "work_start": "08:00", "work_end": "16:30", "work_days": [0, 2, 4]}
    assert client.put("/api/profile", json=work).status_code == 200
    rows = client.get("/api/schedule").json()["templates"]
    assert [(r["weekday"], r["start"], r["end"]) for r in rows if r["kind"] == "work"] == [(0, "08:00", "16:30"), (2, "08:00", "16:30"), (4, "08:00", "16:30")]
    client.put("/api/profile", json={**work, "work_start": None, "work_end": None})
    assert not [r for r in client.get("/api/schedule").json()["templates"] if r["kind"] == "work"]
    assert client.put("/api/profile", json={**work, "work_end": "07:00"}).status_code == 422


def test_workouts_suggest_rate_add_and_log(client):
    client.put("/api/profile", json=SURVEY)
    ws = client.get("/api/workouts").json()["workouts"]
    assert any(w["name"] == "Zone 2 Run" and w["source"] == "suggested" for w in ws)
    mine = client.post("/api/workouts", json={"name": "Hill Repeats", "type": "cardio", "duration_min": 40}).json()["id"]
    assert client.post("/api/workouts", json={"name": "hill repeats"}).status_code == 409
    run = next(w["id"] for w in ws if w["name"] == "Zone 2 Run")
    client.put(f"/api/workouts/{run}/rating", json={"rating": 3})
    d = date.today().isoformat()
    assert client.post(f"/api/workouts/{mine}/log", json={"date": d, "rating": 5}).status_code == 201
    got = client.get("/api/workouts").json()
    assert [w["name"] for w in got["workouts"][:2]] == ["Hill Repeats", "Zone 2 Run"]  # rating list: best first
    assert got["workouts"][0]["times_done"] == 1 and got["log"][0]["name"] == "Hill Repeats"
    assert client.get("/api/today").json()["habits"]["workout"] is True
    assert client.put(f"/api/workouts/{run}/rating", json={"rating": 6}).status_code == 422
    assert client.delete(f"/api/workouts/{run}").status_code == 409
    assert client.delete(f"/api/workouts/{mine}").json()["ok"]


def test_goals_progress_and_weekly_target(client):
    due = (date.today() + timedelta(days=70)).isoformat()
    body = {"title": "Half marathon under 2:00", "kind": "endurance", "unit": "min", "start_value": 150,
            "target_value": 120, "current_value": 141, "lower_is_better": True, "target_date": due}
    gid = client.post("/api/goals", json=body).json()["id"]
    g = client.get("/api/goals").json()["goals"][0]
    assert g["progress_pct"] == 30 and g["days_left"] == 70 and 120 < g["week_target"] <= 150
    client.put(f"/api/goals/{gid}", json={**body, "current_value": 118})
    assert client.get("/api/goals").json()["goals"][0]["progress_pct"] == 100
    client.post("/api/goals", json={"title": "Hike Mount Rainier", "kind": "skill", "target_date": due})
    assert client.get("/api/goals").json()["goals"][1]["progress_pct"] is None
    assert client.post("/api/goals", json={**body, "target_value": None}).status_code == 422
    assert client.delete(f"/api/goals/{gid}").json()["ok"]


def test_suggestions_follow_survey_changes_but_keep_rated(client):
    client.put("/api/profile", json=SURVEY)
    ws = client.get("/api/workouts").json()["workouts"]
    upper = next(w for w in ws if w["name"] == "Upper Body Strength")
    lower = next(w for w in ws if w["name"] == "Lower Body Strength")
    client.put(f"/api/workouts/{upper['id']}/rating", json={"rating": 4})
    client.put("/api/profile", json={**SURVEY, "muscle_goal": "build_muscle"})
    names = [w["name"] for w in client.get("/api/workouts").json()["workouts"]]
    assert "Upper Body Muscle" in names and "Upper Body Strength" in names and lower["name"] not in names
