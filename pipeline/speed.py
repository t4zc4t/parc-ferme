"""Top speed through the speed trap in qualifying, per team, 2023 on, from OpenF1.

One request per weekend (every lap of qualifying), stored as speed/<year>/<round>.json and
never fetched again. Each driver's figure is the middle of their three best readings, so a
single tow down the straight doesn't count, and a team's figure is its quicker driver.
"""
import statistics

import early
import openf1
import store

FIRST = 2023


def path(year, rnd):
    return store.ROOT / "speed" / str(year) / f"{rnd}.json"


def have(year, rnd):
    return path(year, rnd).exists()


def load(year, rnd):
    try:
        return store.read_json(path(year, rnd))
    except FileNotFoundError:
        return None


def traps(rnd, laps):
    """team -> top speed in km/h"""
    cars = {int(x["no"]): (x["d"], x["c"]) for x in rnd["results"] if str(x.get("no") or "").isdigit()}
    seen = {}
    for lap in laps:
        if lap.get("st_speed") and lap.get("lap_duration") and lap.get("driver_number") in cars:
            seen.setdefault(lap["driver_number"], []).append(lap["st_speed"])
    out = {}
    for no, speeds in seen.items():
        if len(speeds) < 3:
            continue
        fig = statistics.median(sorted(speeds, reverse=True)[:3])
        team = cars[no][1]
        out[team] = max(out.get(team, 0), fig)
    return out


def fill(year, season, limit=None, only=None):
    """fetch the qualifying traps that are missing; returns how many weekends were saved"""
    if year < FIRST:
        return 0
    todo = [r for r in season["rounds"] if r["results"] and r["quali"] and not have(year, r["round"])
            and (only is None or r["round"] in only)]
    saved = 0
    for rnd in todo[:limit]:
        key = early.session_key(year, rnd, "Qualifying")
        if key is None:
            print(f"{year} round {rnd['round']}: no qualifying session on openf1")
            continue
        found = traps(rnd, openf1.get(f"laps?session_key={key}") or [])
        if len(found) < 5:
            print(f"{year} round {rnd['round']}: speed trap readings not out yet")
            continue
        store.write_json(path(year, rnd["round"]), {"trap": {c: round(v, 1) for c, v in sorted(found.items())}})
        saved += 1
    return saved
