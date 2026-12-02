"""Nearby venues from OpenStreetMap (Overpass). Only real mapped places; no sample data."""
import math

import httpx

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]
INDOOR_KINDS = {"center"}  # rec/fitness centers; parks, courts, fields, tracks and trails are outdoors


def km(lat1, lon1, lat2, lon2) -> float:
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def _kind(tags: dict) -> str | None:
    leisure, sport = tags.get("leisure"), tags.get("sport", "")
    if leisure == "pitch":
        if any(s in sport for s in ("pickleball", "tennis")):
            return "court"
        if any(s in sport for s in ("soccer", "baseball", "softball", "basketball", "volleyball")):
            return "field"
        return None
    return {"park": "park", "nature_reserve": "trail", "track": "track", "sports_centre": "center",
            "fitness_centre": "center"}.get(leisure)


def fetch_osm(lat: float, lon: float, radius_m: int = 8000) -> list[dict]:
    q = f"""[out:json][timeout:20];
(nwr(around:{radius_m},{lat},{lon})[leisure~"^(park|nature_reserve|track|sports_centre|fitness_centre)$"][name];
 nwr(around:{radius_m},{lat},{lon})[leisure=pitch][sport~"pickleball|tennis|soccer|baseball|softball|basketball|volleyball"];);
out center tags 250;"""
    last = None
    for url in OVERPASS:
        try:
            r = httpx.post(url, data={"data": q}, headers={"User-Agent": "PulsePath/1.0 (local fitness planner)"}, timeout=20)
            r.raise_for_status()
            els = r.json()["elements"]
            break
        except (httpx.HTTPError, ValueError, KeyError) as e:
            last = e
    else:
        raise RuntimeError(f"Overpass unavailable: {last}")
    out, seen = [], set()
    for el in els:
        tags = el.get("tags", {})
        kind = _kind(tags)
        c = el.get("center") or el
        if not kind or "lat" not in c:
            continue
        name = tags.get("name") or f"{tags.get('sport', 'sport').split(';')[0].title()} {'Courts' if kind == 'court' else 'Field'}"
        key = (name, kind)
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": name, "kind": kind, "lat": c["lat"], "lon": c["lon"], "source": "osm",
                    "sport": tags.get("sport"), "distance_km": round(km(lat, lon, c["lat"], c["lon"]), 2)})
    out.sort(key=lambda v: v["distance_km"])
    # keep the closest few of each kind so one kind (parks) can't crowd out the rest
    per: dict[str, int] = {}
    keep = []
    for v in out:
        per[v["kind"]] = per.get(v["kind"], 0) + 1
        if per[v["kind"]] <= 6:
            keep.append(v)
    return keep
