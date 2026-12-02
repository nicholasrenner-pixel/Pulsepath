"""Plan engine: BMR/TDEE, calorie + macro targets, weekly pace and the 7-day split."""

ACTIVITY_MULT = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "very_active": 1.9}
TRAINING_DAYS = {"sedentary": 3, "light": 4, "moderate": 5, "active": 5, "very_active": 6}
MIN_CALORIES = {"male": 1500, "female": 1200}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

STRENGTH = {
    "gym": {
        "Upper Body": [("Barbell Bench Press", 4, "6-8"), ("Lat Pulldown", 4, "8-10"), ("Seated Cable Row", 3, "10-12"),
                       ("Dumbbell Shoulder Press", 3, "8-10"), ("Cable Triceps Pushdown", 3, "12-15")],
        "Lower Body": [("Barbell Back Squat", 4, "6-8"), ("Romanian Deadlift", 3, "8-10"), ("Leg Press", 3, "10-12"),
                       ("Walking Lunges", 3, "10/leg"), ("Plank", 3, "45 s")],
        "Full Body": [("Trap-Bar Deadlift", 4, "5-6"), ("Incline Dumbbell Press", 3, "8-10"), ("Goblet Squat", 3, "10-12"),
                      ("Single-Arm DB Row", 3, "10/side"), ("Farmer Carry", 3, "40 m")],
    },
    "home_weights": {
        "Upper Body": [("Dumbbell Floor Press", 4, "8-12"), ("Bent-Over DB Row", 4, "10-12"), ("Push-Ups", 3, "AMRAP-2"),
                       ("Arnold Press", 3, "10"), ("DB Skull Crushers", 3, "12")],
        "Lower Body": [("Goblet Squat", 4, "10-12"), ("DB Romanian Deadlift", 4, "10"), ("Bulgarian Split Squat", 3, "8/leg"),
                       ("Glute Bridge", 3, "15"), ("Dead Bug", 3, "10/side")],
        "Full Body": [("DB Thruster", 4, "10"), ("Renegade Row", 3, "8/side"), ("Reverse Lunge", 3, "10/leg"),
                      ("DB Swing", 3, "15"), ("Side Plank", 3, "30 s/side")],
    },
    "outdoors_only": {
        "Upper Body": [("Push-Ups", 4, "AMRAP-2"), ("Bench Dips", 3, "12-15"), ("Pike Push-Ups", 3, "8-10"),
                       ("Inverted Row (bar/table)", 3, "10"), ("Bear Crawl", 3, "20 m")],
        "Lower Body": [("Jump Squats", 4, "12"), ("Walking Lunges", 3, "12/leg"), ("Step-Ups", 3, "12/leg"),
                       ("Single-Leg Glute Bridge", 3, "12/leg"), ("Wall Sit", 3, "45 s")],
        "Full Body": [("Burpees", 4, "10"), ("Squat to Press (bodyweight)", 3, "15"), ("Mountain Climbers", 3, "30 s"),
                      ("Reverse Lunge", 3, "10/leg"), ("Plank Shoulder Taps", 3, "20")],
    },
}

# One extra exercise per focus area, added on the days that train that area.
ACCESSORY = {
    "gym": {"arms": ("EZ-Bar Curl", 3, "10-12"), "chest": ("Cable Fly", 3, "12"), "back": ("Chest-Supported Row", 3, "10"),
            "shoulders": ("Cable Lateral Raise", 3, "15"), "core": ("Hanging Knee Raise", 3, "12"),
            "glutes": ("Hip Thrust", 3, "10"), "legs": ("Leg Curl", 3, "12")},
    "home_weights": {"arms": ("DB Hammer Curl", 3, "12"), "chest": ("DB Fly", 3, "12"), "back": ("DB Pullover", 3, "12"),
                     "shoulders": ("DB Lateral Raise", 3, "15"), "core": ("Hollow Hold", 3, "30 s"),
                     "glutes": ("DB Hip Thrust", 3, "12"), "legs": ("DB Step-Up", 3, "10/leg")},
    "outdoors_only": {"arms": ("Diamond Push-Ups", 3, "AMRAP-2"), "chest": ("Decline Push-Ups", 3, "10"),
                      "back": ("Superman Hold", 3, "30 s"), "shoulders": ("Pike Push-Ups", 3, "8"), "core": ("Hollow Hold", 3, "30 s"),
                      "glutes": ("Single-Leg Glute Bridge", 3, "12/leg"), "legs": ("Cossack Squat", 3, "8/side")},
}
AREAS_FOR = {"Upper Body": {"arms", "chest", "back", "shoulders", "core"}, "Lower Body": {"glutes", "legs", "core"},
             "Full Body": {"arms", "chest", "back", "shoulders", "core", "glutes", "legs"}}
# muscle goal -> (sets, reps) for the main lifts; None keeps the template's scheme
REP_SCHEME = {"strength": (5, "4-6"), "build_muscle": (4, "8-12"), "tone": (3, "12-15"), "lose_fat": None}
GOAL_LABEL = {"strength": "Strength", "build_muscle": "Muscle", "tone": "Toning", "lose_fat": "Strength"}

MEAL_IDEAS = {
    "none": ["Grilled chicken, rice & roasted veggies", "Greek yogurt + berries + granola", "Turkey & avocado whole-grain wrap"],
    "vegetarian": ["Lentil & veggie curry with brown rice", "Egg-white veggie omelette + toast", "Greek yogurt parfait with chia"],
    "vegan": ["Tofu stir-fry with edamame & quinoa", "Black bean & sweet potato bowl", "Protein oats with soy milk & PB"],
    "pescatarian": ["Salmon, quinoa & asparagus", "Tuna salad lettuce wraps", "Shrimp & veggie stir-fry"],
    "low_carb": ["Steak salad with olive oil dressing", "Egg & spinach scramble", "Chicken thighs with cauliflower mash"],
    "keto": ["Salmon with buttered broccoli", "Bacon & avocado egg cups", "Zucchini noodles with pesto chicken"],
    "gluten_free": ["Chicken & rice burrito bowl", "Potato-hash with eggs", "Quinoa salad with chickpeas & feta"],
    "dairy_free": ["Turkey chili with beans", "Oats with almond milk & banana", "Chicken, rice & coconut-curry veggies"],
}


def _split_templates(n: int) -> list[str]:
    """Session types for Mon..Sun given number of training days."""
    return {
        3: ["strength", "rest", "cardio", "rest", "strength", "recovery", "rest"],
        4: ["strength", "cardio", "rest", "strength", "rest", "sport", "recovery"],
        5: ["strength", "cardio", "strength", "recovery", "strength", "sport", "rest"],
        6: ["strength", "cardio", "strength", "cardio", "strength", "sport", "recovery"],
    }[n]


def strength_exercises(access: str, focus: str, goal: str = "lose_fat", areas: list[str] = ()) -> list[dict]:
    scheme = REP_SCHEME.get(goal)
    ex = [{"name": n, "sets": scheme[0] if scheme and i < 3 else s, "reps": scheme[1] if scheme and i < 3 else r}
          for i, (n, s, r) in enumerate(STRENGTH[access][focus])]
    extra = [a for a in areas if a in AREAS_FOR[focus]][:2]
    return ex + [dict(zip(("name", "sets", "reps"), ACCESSORY[access][a])) for a in extra]


def build_week(activity_level: str, access: str, prefs: list[str], goal: str = "lose_fat", areas: list[str] = ()) -> list[dict]:
    n = TRAINING_DAYS.get(activity_level, 4)
    kinds = _split_templates(n)
    focuses = ["Upper Body", "Lower Body", "Full Body"]
    cardio = "Run" if "running" in prefs else "Brisk Walk"
    if "pickleball" in prefs:
        sport = "Pickleball"
    elif "team_sports" in prefs:
        sport = "Rec League / Pickup Game"
    else:
        sport = "Trail Hike" if "walking" in prefs or not prefs else "Long " + cardio
    lift_heavy = "lifting" in prefs or access == "gym"
    week, s = [], 0
    for day, kind in zip(DAYS, kinds):
        if kind == "strength":
            focus = focuses[s % 3] if lift_heavy else "Full Body"
            s += 1
            week.append({"day": day, "type": "strength", "focus": f"{focus} {GOAL_LABEL.get(goal, 'Strength')}",
                         "duration_min": (45 if lift_heavy else 35) + (5 if areas else 0), "intensity": "moderate",
                         "exercises": strength_exercises(access, focus, goal, areas)})
        elif kind == "cardio":
            week.append({"day": day, "type": "cardio", "focus": f"Zone 2 {cardio}", "duration_min": 35, "intensity": "moderate", "exercises": []})
        elif kind == "sport":
            week.append({"day": day, "type": "sport", "focus": sport, "duration_min": 60, "intensity": "moderate", "exercises": []})
        elif kind == "recovery":
            week.append({"day": day, "type": "recovery", "focus": "Mobility + Easy Walk", "duration_min": 25, "intensity": "light", "exercises": []})
        else:
            week.append({"day": day, "type": "rest", "focus": "Rest Day (light steps)", "duration_min": 15, "intensity": "light", "exercises": []})
    return week


def compute_plan(p: dict) -> dict:
    """p: survey dict (imperial units). Returns the full plan."""
    kg = p["weight_lb"] * 0.453592
    cm = p["height_in"] * 2.54
    sex = p["sex"]
    bmr = 10 * kg + 6.25 * cm - 5 * p["age"] + (5 if sex == "male" else -161)
    tdee = bmr * ACTIVITY_MULT[p["activity_level"]]

    to_lose = max(0.0, p["weight_lb"] - p["target_weight_lb"])
    wanted_pace = to_lose / max(1, p["timeline_weeks"])
    safe_cap = min(2.0, p["weight_lb"] * 0.01)  # >1% bodyweight/week or >2 lb/week is not advised
    pace = min(wanted_pace, safe_cap)
    floor = MIN_CALORIES[sex]
    calories = max(floor, tdee - pace * 3500 / 7)
    calories = min(calories, tdee)
    actual_pace = (tdee - calories) * 7 / 3500
    clamped = []
    if wanted_pace > safe_cap:
        clamped.append(f"Requested pace of {wanted_pace:.1f} lb/week exceeds the safe cap of {safe_cap:.1f} lb/week.")
    if tdee - pace * 3500 / 7 < floor:
        clamped.append(f"Calories held at the {floor} kcal minimum for safety.")

    diet = p.get("diet", "none")
    goal_lb = p["target_weight_lb"] if to_lose else p["weight_lb"]
    protein = round(goal_lb * (0.7 if diet == "vegan" else 0.9))
    if diet == "keto":
        carbs = 30
    elif diet == "low_carb":
        carbs = 90
    else:
        carbs = None
    if carbs is None:
        fat = round(calories * 0.28 / 9)
        carbs = max(50, round((calories - protein * 4 - fat * 9) / 4))
    else:
        fat = max(30, round((calories - protein * 4 - carbs * 4) / 9))

    weeks_to_goal = round(to_lose / actual_pace, 1) if actual_pace > 0 and to_lose else 0
    return {
        "bmr": round(bmr), "tdee": round(tdee), "calories": round(calories),
        "protein_g": protein, "carbs_g": carbs, "fat_g": fat,
        "weekly_loss_lb": round(actual_pace, 2), "requested_weekly_loss_lb": round(wanted_pace, 2),
        "weeks_to_goal": weeks_to_goal, "to_lose_lb": round(to_lose, 1),
        "water_oz": round(p["weight_lb"] * 0.5), "steps_goal": p.get("steps_goal") or (8000 if p["activity_level"] in ("sedentary", "light") else 10000),
        "notes": clamped, "meal_ideas": MEAL_IDEAS.get(diet, MEAL_IDEAS["none"]),
        "week": build_week(p["activity_level"], p["access"], p.get("activities", []), p.get("muscle_goal", "lose_fat"),
                           p.get("focus_areas", [])),
    }
