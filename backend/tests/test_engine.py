"""Unit tests: survey math, weather rules, schedule slot detection."""
from datetime import date

import pytest

from app.plan import compute_plan
from app.schedule import build_day, find_open_windows, to_min
from app.weather import evaluate

from .conftest import SURVEY, fake_forecast


# ---- survey / plan math ----
def test_mifflin_st_jeor_bmr_matches_reference():
    # 80 kg, 180 cm, 30 y male -> 10*80 + 6.25*180 - 5*30 + 5 = 1780
    p = compute_plan({**SURVEY, "weight_lb": 80 / 0.453592, "height_in": 180 / 2.54, "age": 30, "activity_level": "sedentary",
                      "target_weight_lb": 170})
    assert p["bmr"] == 1780
    assert p["tdee"] == round(1780 * 1.2)


def test_female_bmr_offset():
    m = compute_plan(SURVEY)["bmr"]
    f = compute_plan({**SURVEY, "sex": "female"})["bmr"]
    assert m - f == 166


def test_pace_is_capped_and_floor_enforced():
    p = compute_plan({**SURVEY, "weight_lb": 150, "target_weight_lb": 120, "timeline_weeks": 4, "sex": "female",
                      "activity_level": "sedentary", "height_in": 62, "age": 50})
    assert p["requested_weekly_loss_lb"] == 7.5
    assert p["calories"] == 1200          # female floor
    assert p["weekly_loss_lb"] <= 1.5     # 1% of bodyweight cap
    assert p["notes"]


def test_normal_plan_deficit_and_macros_add_up():
    p = compute_plan(SURVEY)  # 20 lb over 20 weeks = 1 lb/week = 500 kcal/day
    assert p["calories"] == p["tdee"] - 500
    assert p["weekly_loss_lb"] == pytest.approx(1.0, abs=0.01)
    assert p["weeks_to_goal"] == pytest.approx(20, abs=0.2)
    assert p["protein_g"] == 162  # 0.9 g per lb of goal weight
    kcal = p["protein_g"] * 4 + p["carbs_g"] * 4 + p["fat_g"] * 9
    assert abs(kcal - p["calories"]) < 15


def test_no_deficit_when_already_at_goal():
    p = compute_plan({**SURVEY, "target_weight_lb": 210})
    assert p["calories"] == p["tdee"] and p["weekly_loss_lb"] == 0


def test_keto_caps_carbs():
    assert compute_plan({**SURVEY, "diet": "keto"})["carbs_g"] == 30


def test_week_split_respects_access_and_level():
    week = compute_plan({**SURVEY, "access": "outdoors_only", "activity_level": "sedentary", "activities": ["walking"]})["week"]
    assert len(week) == 7
    assert sum(d["type"] in ("strength", "cardio", "sport") for d in week) == 3
    lifts = [e["name"] for d in week if d["type"] == "strength" for e in d["exercises"]]
    assert lifts and not any("Barbell" in n or "DB" in n for n in lifts)
    gym = compute_plan(SURVEY)["week"]
    assert any("Barbell" in e["name"] for d in gym for e in d["exercises"])


# ---- weather logic ----
def wx(**kw):
    return {"temp": 60, "feels": 60, "precip_prob": 0, "code": 1, "wind": 5, "label": "Clear"} | kw


@pytest.mark.parametrize("h,ok,word", [
    (wx(), True, "Good"),
    (wx(precip_prob=70, code=63), False, "rain"),
    (wx(code=73), False, "snow"),
    (wx(code=95), False, "thunder"),
    (wx(feels=5, temp=15), False, "frostbite"),
    (wx(feels=100, temp=95), False, "heat"),
    (wx(wind=30), False, "wind"),
    (wx(feels=35), True, "layers"),
])
def test_weather_rules(h, ok, word):
    e = evaluate(h)
    assert e["outdoor_ok"] is ok
    assert word.lower() in e["summary"].lower()


# ---- schedule slot detection ----
def test_open_windows_with_buffers_and_merging():
    ev = [(to_min("09:00"), to_min("17:00")), (to_min("12:00"), to_min("13:00")), (to_min("18:30"), to_min("19:30"))]
    w = find_open_windows(ev, to_min("06:00"), to_min("21:30"))
    assert w == [(360, 530), (1030, 1100), (1180, 1290)]  # 6:00-8:50, 17:10-18:20, 19:40-21:30


def test_open_windows_drops_short_gaps_and_handles_empty_day():
    assert find_open_windows([(480, 600), (615, 700)], 480, 700) == []
    assert find_open_windows([], 360, 1320) == [(360, 1320)]


def _hours(bad=()):
    return [h for h in fake_forecast(bad)["hourly"]][:24]


CARDIO = {"day": "Tue", "type": "cardio", "focus": "Zone 2 Run", "duration_min": 35, "intensity": "moderate", "exercises": []}


def test_outdoor_run_slotted_in_good_weather():
    r = build_day(CARDIO, [(1030, 1100)], _hours(), "gym", ["running"], False, [], {})
    main = r["recommendations"][0]
    assert main["mode"] == "outdoor" and main["label"] == "35-min Outdoor Run at 5:10 PM"


def test_rain_pivots_to_indoor_and_explains():
    r = build_day(CARDIO, [(1030, 1100)], _hours(bad={17}), "gym", ["running"], False, [], {})
    main = r["recommendations"][0]
    assert main["mode"] == "indoor" and main["auto_mode"] == "indoor"
    assert "rain" in main["weather_reason"] and "Treadmill" in main["title"]


def test_engine_prefers_dry_window():
    r = build_day(CARDIO, [(360, 420), (1030, 1100)], _hours(bad={6}), "gym", ["running"], False, [], {})
    main = next(x for x in r["recommendations"] if x["slot"] == "main")
    assert main["start"] == "17:10" and main["mode"] == "outdoor"


def test_manual_swap_override():
    r = build_day(CARDIO, [(1030, 1100)], _hours(), "gym", ["running"], False, [], {"main": "indoor"})
    main = r["recommendations"][0]
    assert main["mode"] == "indoor" and main["swapped"] is True


def test_strength_stays_indoor_with_exercises():
    s = {"day": "Mon", "type": "strength", "focus": "Upper Body Strength", "duration_min": 45, "intensity": "moderate",
         "exercises": []}
    main = build_day(s, [(360, 530)], _hours(), "gym", ["lifting"], False, [], {})["recommendations"][0]
    assert main["mode"] == "indoor" and main["label"] == "45-min Upper Body Lift at 6:00 AM"
    assert len(main["exercises"]) == 5 and {"name", "sets", "reps"} <= main["exercises"][0].keys()


def test_hard_community_event_prevents_overtraining():
    r = build_day(CARDIO, [(360, 530)], _hours(), "gym", ["running"], False,
                  [{"title": "Saturday Long Run", "start": "07:30", "intensity": "hard"}], {})
    assert r["session"]["effective_type"] == "recovery"
    assert r["adjustments"] and "overtraining" in r["adjustments"][0]
    assert r["recommendations"][0]["duration_min"] == 20


def test_no_window_gives_fallback_message():
    r = build_day(CARDIO, [], _hours(), "gym", ["running"], False, [], {})
    assert r["recommendations"] == [] and "No open window" in r["adjustments"][0]


def test_walk_breaks_follow_weather_even_on_strength_days():
    s = {"day": "Mon", "type": "strength", "focus": "Upper Body Strength", "duration_min": 45, "intensity": "moderate", "exercises": []}
    recs = build_day(s, [(360, 530), (1030, 1100)], _hours(bad={6, 7, 8}), "gym", ["lifting"], False, [], {})["recommendations"]
    walk = next(r for r in recs if r["kind"] == "movement")
    assert walk["mode"] == "outdoor" and walk["title"] == "10-min Walk Break"


# ---- OpenStreetMap parsing (recorded Overpass response shape) ----
class _Resp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def test_fetch_osm_parses_and_classifies(monkeypatch):
    from app import community
    els = [
        {"type": "way", "center": {"lat": 46.88, "lon": -96.79}, "tags": {"leisure": "park", "name": "Island Park"}},
        {"type": "node", "lat": 46.87, "lon": -96.78, "tags": {"leisure": "pitch", "sport": "tennis;pickleball"}},
        {"type": "way", "center": {"lat": 46.86, "lon": -96.80}, "tags": {"leisure": "sports_centre", "name": "Fargo Rec Center"}},
        {"type": "way", "center": {"lat": 46.89, "lon": -96.80}, "tags": {"leisure": "pitch", "sport": "soccer", "name": "North Field"}},
        {"type": "way", "center": {"lat": 46.89, "lon": -96.80}, "tags": {"leisure": "pitch", "sport": "golf"}},
        {"type": "way", "tags": {"leisure": "park", "name": "No Coords"}},
        {"type": "way", "center": {"lat": 46.88, "lon": -96.79}, "tags": {"leisure": "park", "name": "Island Park"}},
    ]
    monkeypatch.setattr(community.httpx, "post", lambda *a, **k: _Resp({"elements": els}))
    v = community.fetch_osm(46.877, -96.79)
    assert {(x["name"], x["kind"]) for x in v} == {("Island Park", "park"), ("Tennis Courts", "court"),
                                                   ("Fargo Rec Center", "center"), ("North Field", "field")}
    assert all(x["source"] == "osm" for x in v) and v == sorted(v, key=lambda x: x["distance_km"])


def test_fetch_osm_raises_when_all_mirrors_fail(monkeypatch):
    import httpx
    from app import community

    def boom(*a, **k):
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(community.httpx, "post", boom)
    with pytest.raises(RuntimeError):
        community.fetch_osm(46.877, -96.79)


# ---- geocoding / autocomplete ----
def test_geocode_us_first_state_prefix_and_dedupe(monkeypatch):
    from app import weather
    raw = [{"name": "Minneapolis", "admin1": "Kansas", "country_code": "US", "latitude": 39.1, "longitude": -97.7},
           {"name": "Minna", "admin1": "Niger State", "country_code": "NG", "latitude": 9.6, "longitude": 6.5},
           {"name": "Minneapolis", "admin1": "Minnesota", "country_code": "US", "latitude": 44.98, "longitude": -93.26},
           {"name": "Minneapolis", "admin1": "Minnesota", "country_code": "US", "latitude": 44.98, "longitude": -93.27}]
    monkeypatch.setattr(weather, "_search", lambda name: tuple(raw))
    labels = [r["label"] for r in weather.geocode("Minn")]
    assert labels == ["Minneapolis, Kansas, US", "Minneapolis, Minnesota, US", "Minna, Niger State, NG"]
    assert [r["label"] for r in weather.geocode("Minneapolis, Minnes")] == ["Minneapolis, Minnesota, US"]
    assert [r["label"] for r in weather.geocode("Minneapolis, MN")] == ["Minneapolis, Minnesota, US"]


def test_web_events_need_a_url_the_search_returned():
    from app.events import validate_web_events
    today = date(2026, 12, 2)
    base = {"title": "Open Play", "category": "pickleball", "venue_name": "Rec Center", "address": None, "date": None,
            "weekday": 1, "start": "18:00", "end": "20:00", "setting": "indoor", "skill": "all", "intensity": "moderate",
            "description": "Weekly open play."}
    seen = {"example.org/pickleball"}
    got = validate_web_events([
        {**base, "url": "https://www.example.org/pickleball/"},               # kept (normalised match)
        {**base, "url": "https://made-up.example/never-searched"},             # dropped: not in search results
        {**base, "url": "https://example.org/pickleball", "date": "2026-11-01", "weekday": None},  # dropped: past
        {**base, "url": "https://example.org/pickleball", "weekday": None},    # dropped: no date or weekday
        {**base, "url": "https://example.org/pickleball", "start": "6pm", "end": "8pm", "setting": "unknown"},
    ], seen, today, 45)
    assert len(got) == 2 and got[0]["indoor"] == 1 and got[0]["weekday"] == 1
    assert got[1]["start"] is None and got[1]["end"] is None and got[1]["indoor"] is None


def test_runsignup_junk_filter():
    from app.events import _junk
    assert _junk({"name": "Over Test", "events": []})
    assert _junk({"name": "White Continent Marathon", "events": [{"name": "WCM - Deposit"}]})
    assert not _junk({"name": "Testament Trail 10K", "events": [{"name": "10K"}]})
    assert not _junk({"name": "Candy Cane Course", "description": "<p>Festive 5K</p>", "events": [{"name": "5K"}]})


def test_find_events_web_resumes_pause_turn_and_validates():
    from types import SimpleNamespace as NS
    from app.events import find_events_web
    search = NS(type="web_search_tool_result", content=[NS(url="https://parks.example.gov/run-club")])
    report = NS(type="tool_use", name="report_events", input={"events": [
        {"title": "Tuesday Run Club", "category": "run_club", "url": "https://parks.example.gov/run-club", "venue_name": "Lake Park",
         "address": None, "date": None, "weekday": 1, "start": "18:00", "end": None, "setting": "outdoor", "skill": "all",
         "intensity": "moderate", "description": "Free 5K group run."},
        {"title": "Invented Meetup", "category": "pickleball", "url": "https://nowhere.example/x", "venue_name": "?", "address": None,
         "date": None, "weekday": 2, "start": None, "end": None, "setting": "unknown", "skill": "all", "intensity": "light",
         "description": ""}]})
    replies = iter([NS(stop_reason="pause_turn", content=[search]), NS(stop_reason="tool_use", content=[report])])
    calls = []
    client = NS(beta=NS(messages=NS(create=lambda **k: calls.append(k) or next(replies))))
    got = find_events_web("Fargo, ND", today=date(2026, 12, 2), client=client)
    assert [e["title"] for e in got] == ["Tuesday Run Club"] and got[0]["indoor"] == 0
    assert len(calls) == 2 and calls[1]["messages"][-1]["role"] == "assistant"  # resumed without an extra user turn
    assert calls[0]["model"] == "claude-opus-5-5"


def test_muscle_goal_changes_reps_and_focus_areas_add_exercises():
    from app.plan import strength_exercises
    base = strength_exercises("gym", "Upper Body")
    strong = strength_exercises("gym", "Upper Body", "strength", ["arms", "legs", "core"])
    assert base[0]["reps"] == "6-8" and strong[0] == {"name": "Barbell Bench Press", "sets": 5, "reps": "4-6"}
    names = [e["name"] for e in strong]
    assert "EZ-Bar Curl" in names and "Hanging Knee Raise" in names and "Leg Curl" not in names  # legs aren't trained on upper day
    plan = compute_plan({**SURVEY, "muscle_goal": "build_muscle", "focus_areas": ["glutes"], "steps_goal": 12000})
    assert plan["steps_goal"] == 12000
    lower = next(d for d in plan["week"] if "Lower Body" in d["focus"])
    assert lower["focus"] == "Lower Body Muscle" and lower["exercises"][-1]["name"] == "Hip Thrust"


def test_gear_follows_weather_and_activity():
    from app.schedule import gear
    cold = {"feels": 15, "precip_prob": 60, "wind": 20}
    g = gear("Outdoor Run", "cardio", "outdoor", 6 * 60, cold)
    assert {"Thermal base layer", "Insulated gloves", "Waterproof rain shell", "Running shoes", "Reflective vest or a light (low light)"} <= set(g)
    hot = gear("Pickleball", "sport", "outdoor", 12 * 60, {"feels": 88, "precip_prob": 0, "wind": 3})
    assert "Sunscreen and a hat" in hot and "Pickleball paddle and balls" in hot and "Thermal base layer" not in hot
    inside = gear("Upper Body Lift", "strength", "indoor", 12 * 60, cold)
    assert "Mat" in inside and "Thermal base layer" not in inside


def test_walk_breaks_land_inside_work_hours():
    s = {"day": "Mon", "type": "strength", "focus": "Upper Body Strength", "duration_min": 45, "intensity": "moderate",
         "exercises": [{"name": "Plan Press", "sets": 5, "reps": "4-6"}]}
    windows = find_open_windows([(9 * 60, 17 * 60)], 6 * 60, 22 * 60)
    day = build_day(s, windows, [], "gym", [], False, [], {}, {"count": 3, "minutes": 15, "work": (9 * 60, 17 * 60)})
    moves = [r for r in day["recommendations"] if r["kind"] == "movement"]
    assert [m["start"] for m in moves] == ["11:00", "13:00", "15:00"] and all(m["duration_min"] == 15 for m in moves)
    main = next(r for r in day["recommendations"] if r["slot"] == "main")
    assert main["exercises"][0]["name"] == "Plan Press" and main["gear"]  # plan exercises used, gear listed
    none = build_day(s, windows, [], "gym", [], False, [], {}, {"count": 0, "minutes": 10, "work": None})
    assert not [r for r in none["recommendations"] if r["kind"] == "movement"]
