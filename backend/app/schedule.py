"""Open-window detection and weather-aware, time-matched activity slotting."""
from .plan import STRENGTH


def to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def to_hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def fmt12(m: int) -> str:
    h, mm = divmod(m, 60)
    return f"{(h % 12) or 12}:{mm:02d} {'AM' if h < 12 else 'PM'}"


def find_open_windows(events: list[tuple[int, int]], day_start: int, day_end: int,
                      buffer: int = 10, min_len: int = 15) -> list[tuple[int, int]]:
    """Gaps between busy blocks (minutes since midnight), with a transition buffer around each event."""
    busy = sorted((max(day_start, s - buffer), min(day_end, e + buffer)) for s, e in events if e > s)
    merged: list[list[int]] = []
    for s, e in busy:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    out, cur = [], day_start
    for s, e in merged:
        if s - cur >= min_len:
            out.append((cur, s))
        cur = max(cur, e)
    if day_end - cur >= min_len:
        out.append((cur, day_end))
    return out


def _activity(kind: str, focus: str, mode: str, access: str, prefs: list[str], weekend: bool):
    """Returns (title, exercises, details) for a session kind in a given mode."""
    lift_focus = next((f for f in ("Upper Body", "Lower Body", "Full Body") if f in focus), "Full Body")
    if kind == "strength":
        if mode == "outdoor":
            ex = STRENGTH["outdoors_only"][lift_focus]
            return f"Park Bodyweight {lift_focus} Circuit", ex, "Find a bench or bar at a nearby park."
        equip = access if access != "outdoors_only" else "outdoors_only"
        name = f"{lift_focus} Lift" if access != "outdoors_only" else f"Home Bodyweight {lift_focus}"
        return name, STRENGTH[equip][lift_focus], "Rest 60-90 s between sets; last set 1-2 reps from failure."
    if kind == "cardio":
        if mode == "outdoor":
            if weekend and "walking" in prefs:
                return "Trail Hike", [], "Steady pace on a local trail."
            return ("Outdoor Run" if "running" in prefs else "Brisk Outdoor Walk"), [], "Conversational (zone 2) effort."
        if access == "gym":
            return "Treadmill / Bike Intervals", [("Warm-up easy", 1, "5 min"), ("Hard : easy", 8, "1 min : 2 min"), ("Cool-down", 1, "5 min")], "Indoor cardio at the gym."
        return "Indoor Cardio HIIT", [("Jumping Jacks", 3, "45 s"), ("High Knees", 3, "30 s"), ("Burpees", 3, "10"), ("Skater Hops", 3, "30 s")], "Rest 30 s between moves."
    if kind == "sport":
        if mode == "outdoor":
            return (focus if focus.startswith(("Pickleball", "Rec", "Trail", "Long")) else "Outdoor Court Session"), [], "Head to a nearby court or park."
        return "Indoor HIIT Circuit", [("Kettlebell/DB Swing", 4, "15"), ("Push-Ups", 4, "12"), ("Squat Jumps", 4, "12"), ("Plank", 4, "40 s")], "4 rounds, 60 s rest between rounds."
    if kind == "recovery":
        if mode == "outdoor":
            return "Easy Walk + Stretch", [], "Relaxed pace, then 5 min of stretching."
        return "Mobility Flow", [("Cat-Cow", 2, "10"), ("World's Greatest Stretch", 2, "5/side"), ("90/90 Hip Switch", 2, "8/side"), ("Thoracic Rotations", 2, "8/side")], "Slow, controlled breathing."
    if mode == "outdoor":
        return "Easy Walk", [], "Rest day — just keep moving lightly."
    return "Gentle Mobility", [("Child's Pose", 2, "45 s"), ("Hip Flexor Stretch", 2, "30 s/side"), ("Foam Roll", 1, "5 min")], "Rest day — light movement only."


OUTDOOR_NATURAL = {"cardio", "sport", "recovery", "rest"}


def gear(title: str, kind: str, mode: str, start: int, wx: dict | None) -> list[str]:
    """What to wear and bring, from the forecast for the session's hours and the activity."""
    t = title.lower()
    items = ["Water bottle"]
    if mode == "outdoor":
        if wx is None:
            items.append("Check the weather and dress in layers you can remove")
        else:
            f = wx["feels"]
            if f < 20:
                items += ["Thermal base layer", "Insulated jacket", "Warm hat", "Insulated gloves", "Neck gaiter or face cover"]
            elif f < 40:
                items += ["Long-sleeve base layer", "Light insulated jacket", "Hat and gloves"]
            elif f < 55:
                items += ["Long sleeves or a light layer you can remove"]
            elif f < 75:
                items += ["T-shirt and shorts"]
            else:
                items += ["Light, breathable clothes", "Sunscreen and a hat", "Extra water or electrolytes"]
            if wx["precip_prob"] >= 40:
                items.append("Waterproof rain shell")
            if wx["wind"] > 15 and f >= 20:
                items.append("Windbreaker")
        if start < 7 * 60 or start >= 18 * 60:  # shortcut: fixed hours, not today's actual sunrise/sunset
            items.append("Reflective vest or a light (low light)")
    if "run" in t:
        items.append("Running shoes")
    elif "pickleball" in t or "court" in t:
        items += ["Pickleball paddle and balls", "Court shoes"]
    elif "hike" in t or "trail" in t:
        items.append("Trail shoes")
    elif "walk" in t or kind in ("recovery", "rest", "movement"):
        items.append("Comfortable walking shoes")
    if kind == "strength" or "hiit" in t or "circuit" in t:
        items += ["Towel", "Training shoes"]
        if mode == "indoor" or "park" in t:
            items.append("Mat")
    return items


def _window_weather(hours_by_hhmm: dict, start: int, end: int):
    """Worst-case evaluation across the hours a session covers (None if no forecast)."""
    evals = [hours_by_hhmm[h] for h in range(start // 60, (end - 1) // 60 + 1) if h in hours_by_hhmm]
    if not evals:
        return None
    bad = [e for e in evals if not e["eval"]["outdoor_ok"]]
    return (bad or evals)[0]


def build_day(session: dict, windows: list[tuple[int, int]], hours: list[dict], access: str, prefs: list[str],
              weekend: bool, community: list[dict], overrides: dict[str, str], walk: dict | None = None) -> dict:
    """Slot today's main session + movement snacks into open windows.

    hours: forecast hours for this date (each with 'time' ISO and 'eval').
    community: joined community events today [{title, start, intensity}].
    overrides: slot id -> 'indoor' | 'outdoor'.
    walk: {"count": 0-4, "minutes": int, "work": (start_min, end_min) or None}. Walk breaks go inside work hours
          on work days (evenly spaced), otherwise into open windows.
    """
    walk = walk or {"count": 2, "minutes": 10, "work": None}
    by_hour = {int(h["time"][11:13]): h for h in hours}
    kind, focus, planned = session["type"], session["focus"], session["duration_min"]
    adjustments = []
    hard = [c for c in community if c.get("intensity") in ("moderate", "hard")]
    if hard and kind != "rest":
        c = hard[0]
        adjustments.append(f"You joined {c['title']} at {fmt12(to_min(c['start']))}, which covers today's training load — "
                           f"swapped the planned {focus} for light mobility to avoid overtraining.")
        kind, focus, planned = "recovery", "Mobility + Easy Walk", 20
    elif community and kind in ("cardio", "sport"):
        c = community[0]
        adjustments.append(f"{c['title']} adds easy movement today, so the {focus} is shortened.")
        planned = max(20, planned - 15)

    def pick_mode(start, end, slot, prefers_out):
        wx = _window_weather(by_hour, start, end)
        if wx is None:
            auto, reason = ("outdoor" if prefers_out else "indoor"), "Forecast unavailable — using your default."
        elif not prefers_out:
            auto, reason = "indoor", (f"Strength work indoors with your {access.replace('_', ' ')} setup "
                                      f"(outside: {wx['label'].lower()}, {wx['temp']:.0f}°F).")
        else:
            auto = "outdoor" if wx["eval"]["outdoor_ok"] else "indoor"
            reason = wx["eval"]["summary"] + "."
        mode = overrides.get(slot, auto)
        return mode, auto, reason, wx

    recs, used = [], None
    need = min(planned, 20)
    fits = [w for w in windows if w[1] - w[0] >= need]
    if fits:
        def score(w):
            dur = min(planned, w[1] - w[0])
            wx = _window_weather(by_hour, w[0], w[0] + dur)
            good = 1 if (wx is None or wx["eval"]["outdoor_ok"] or kind not in OUTDOOR_NATURAL) else 0
            full = 1 if w[1] - w[0] >= planned else 0
            civil = 1 if 6 * 60 <= w[0] <= 20 * 60 else 0
            return (good, full, civil, -w[0])
        used = max(fits, key=score)
        start = -(-used[0] // 5) * 5
        dur = max(need, min(planned, used[1] - start) // 5 * 5)
        mode, auto, reason, wx = pick_mode(start, start + dur, "main", kind in OUTDOOR_NATURAL or access == "outdoors_only")
        title, ex, details = _activity(kind, focus, mode, access, prefs, weekend)
        if kind == "strength" == session["type"] and mode == "indoor" and session.get("exercises"):
            ex = session["exercises"]  # the plan's exercises carry the muscle goal and focus areas
        label_mode = "" if title.startswith(("Outdoor", "Indoor", "Park", "Home", "Treadmill", "Trail")) else (
            "Outdoor " if mode == "outdoor" and kind != "strength" else "")
        recs.append({"slot": "main", "kind": "workout", "session_type": kind, "start": to_hhmm(start),
                     "end": to_hhmm(start + dur), "duration_min": dur, "mode": mode, "auto_mode": auto,
                     "swapped": mode != auto, "title": f"{dur}-min {label_mode}{title}",
                     "label": f"{dur}-min {label_mode}{title} at {fmt12(start)}", "weather_reason": reason,
                     "weather": ({k: wx[k] for k in ("temp", "feels", "precip_prob", "wind", "label")} if wx else None),
                     "details": details, "exercises": [e if isinstance(e, dict) else dict(zip(("name", "sets", "reps"), e)) for e in ex],
                     "gear": gear(title, kind, mode, start, wx)})
    else:
        adjustments.append("No open window of 20+ minutes today — try two 10-minute walks instead.")

    n, mins = walk["count"], walk["minutes"]
    if walk.get("work"):
        ws, we = walk["work"]
        starts = [ws + (we - ws) * k // (n + 1) // 5 * 5 for k in range(1, n + 1)]
        where = "Break from work"
    else:
        snacks = sorted((w for w in windows if w is not used and w[1] - w[0] >= mins + 5),
                        key=lambda w: abs((w[0] + w[1]) / 2 - 12.5 * 60))[:n]
        starts = [-(-w[0] // 5) * 5 for w in sorted(snacks)]
        where = None
    for i, start in enumerate(starts, 1):
        mode, auto, reason, wx = pick_mode(start, start + mins, f"move{i}", True)
        title = "Walk Break" if mode == "outdoor" else "Stairs + Desk Mobility"
        recs.append({"slot": f"move{i}", "kind": "movement", "session_type": "movement", "start": to_hhmm(start),
                     "end": to_hhmm(start + mins), "duration_min": mins, "mode": mode, "auto_mode": auto, "swapped": mode != auto,
                     "title": f"{mins}-min {title}", "label": f"{mins}-min {title} at {fmt12(start)}", "weather_reason": reason,
                     "weather": ({k: wx[k] for k in ("temp", "feels", "precip_prob", "wind", "label")} if wx else None),
                     "details": f"{where + '. ' if where else ''}Adds ~{mins * 100:,} steps toward your daily goal.", "exercises": [],
                     "gear": gear(title, "movement", mode, start, wx)})
    recs.sort(key=lambda r: r["start"])
    return {"session": {**session, "effective_type": kind, "effective_focus": focus}, "recommendations": recs, "adjustments": adjustments}
