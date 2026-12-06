"""Pit crews, 2025 on: how long each car sat on the jacks at every stop, from OpenF1.

OpenF1 has had the stationary time since 2025, as well as the time through the pit lane.
One request per race, stored as stops/<year>/<round>.json and never fetched again.

A team's figure is its middle stop of the season, so one fumbled wheel doesn't sink it and
one lucky stop doesn't make it. Stops over six seconds are counted as slow stops (a stuck
wheel, a front wing change, a penalty served) and kept out of the middle and the fastest.
"""
import statistics
from collections import defaultdict

import early
import openf1
import store

FIRST = 2025
SLOW = 6.0


def path(year, rnd):
    return store.ROOT / "stops" / str(year) / f"{rnd}.json"


def have(year, rnd):
    return path(year, rnd).exists()


def load(year, rnd):
    try:
        return store.read_json(path(year, rnd))
    except FileNotFoundError:
        return None


def fill(year, season, limit=None, only=None):
    """fetch the races that are missing; returns how many were saved"""
    if year < FIRST:
        return 0
    todo = [r for r in season["rounds"] if r["results"] and not have(year, r["round"])
            and (only is None or r["round"] in only)]
    saved = 0
    for rnd in todo[:limit]:
        key = early.session_key(year, rnd, "Race")
        if key is None:
            print(f"{year} round {rnd['round']}: no race session on openf1")
            continue
        numbers = {int(x["no"]): x["d"] for x in rnd["results"] if str(x.get("no") or "").isdigit()}
        rows = []
        for p in openf1.get(f"pit?session_key={key}") or []:
            d = numbers.get(p.get("driver_number"))
            if d and (p.get("stop_duration") or p.get("lane_duration")):
                rows.append([d, p.get("lap_number"), p.get("stop_duration"), p.get("lane_duration") or p.get("pit_duration")])
        # saved even when empty, so a race without pit data isn't asked for again
        store.write_json(path(year, rnd["round"]), {"stops": rows})
        saved += 1
    return saved


def season(year, s, names):
    """the season's pit crews, ranked, and its fastest stops"""
    team_of = {}
    stops = defaultdict(list)
    slow, fastest, races = defaultdict(int), [], {}
    for rnd in s["rounds"]:
        data = load(year, rnd["round"])
        if not data:
            continue
        races[rnd["round"]] = rnd["name"]
        for x in rnd["results"]:
            team_of[(rnd["round"], x["d"])] = x["c"]
        for d, lap, stop, _ in data["stops"]:
            c = team_of.get((rnd["round"], d))
            if not c or not stop:
                continue
            if stop > SLOW:
                slow[c] += 1
                continue
            stops[c].append(stop)
            fastest.append((stop, rnd["round"], d, c, lap))
    if not stops:
        return None
    teams = []
    for c, v in stops.items():
        if len(v) < 5:
            continue
        teams.append({"id": c, "team": names.team(c), "typical": round(statistics.median(v), 2),
                      "best": round(min(v), 2), "under": round(100 * sum(x < 2.5 for x in v) / len(v)),
                      "slow": slow[c], "stops": len(v) + slow[c]})
    teams.sort(key=lambda t: (t["typical"], t["best"]))
    for i, t in enumerate(teams):
        t["rank"] = i + 1
    fastest.sort()
    top = [{"time": t, "round": r, "race": races[r], "id": d, "driver": names.driver(d), "team": names.team(c), "lap": lap}
           for t, r, d, c, lap in fastest[:10]]
    by_round = defaultdict(list)
    for t, r, d, c, lap in fastest:
        by_round[r].append([d, lap, t])
    return {"year": year, "teams": teams, "fastest": top,
            "races": {str(r): sorted(v, key=lambda x: x[2])[:6] for r, v in by_round.items()}}


def build(seasons, names, out):
    folder = out / "pitstops"
    years, changed = [], False
    for s in seasons:
        if s["year"] < FIRST:
            continue
        page = season(s["year"], s, names)
        if page:
            changed |= store.write_json(folder / f"{s['year']}.json", page)
            years.append(s["year"])
    if years:
        changed |= store.write_json(folder / "index.json", {"years": sorted(years, reverse=True)})
    return changed
