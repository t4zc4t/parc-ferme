"""Car or driver? Every result since 1950 split into what the car gave and what the driver added.

Each start gives a score for where the driver lined up and where they finished. Scores are
put on the same spread for every season so eras compare, then read as car (the team in that
season) plus driver (the same across a career) plus a little form for that one season.
Teammates share a car and drivers move between teams, which is what lets the two be told
apart. Retirements count for the grid half only, a broken car says nothing about the driver.
Numbers come out in grid places: +2 means two places better than an average driver would
have done in the same car. From 2003, where qualifying times exist, pace.py does it from
lap times instead, which is far sharper, and this model covers the seasons before.

  ratings/index.json          the seasons there are
  ratings/<year>.json         that season's cars ranked and its drivers against their car
  ratings/all-time.json       careers with the car taken out, by era
"""
import statistics
from collections import defaultdict

import pace
import store

# how hard a short career, one season or one car is pulled back to average
DRIVER_PULL = 20.0
SEASON_PULL = 10.0
CAR_PULL = 1.0
ROUNDS = 40
MIN_STARTS = 8           # a season needs this many starts to be rated
ERAS = [(1950, 1979), (1980, 2002), (2003, 9999)]
SKIP = {"Did not qualify", "Did not prequalify", "Withdrew", "Not classified"}


def observations(seasons):
    """(year, team, driver, score) for every start, and the size of the field that year"""
    out, field = [], defaultdict(list)
    for s in seasons:
        for r in s["rounds"]:
            rows = [x for x in r["results"] if x.get("status") not in SKIP or str(x.get("text", "")).isdigit()]
            n = len(rows)
            if n < 4:
                continue
            field[s["year"]].append(n)
            for x in rows:
                g = min(x.get("grid") or n, n)        # pit lane starts go to the back
                grid = 1 - (g - 1) / (n - 1)
                if str(x.get("text", "")).isdigit():
                    score = (grid + 1 - (min(int(x["text"]), n) - 1) / (n - 1)) / 2
                else:
                    score = grid
                out.append((s["year"], x["c"], x["d"], score))
    return out, {y: statistics.mean(v) for y, v in field.items()}


def fit(obs, driver_pull=None, season_pull=None, car_pull=None, weights=None):
    """car, driver and season form, by backfitting each part on what the other two leave"""
    dp = DRIVER_PULL if driver_pull is None else driver_pull
    sp = SEASON_PULL if season_pull is None else season_pull
    cp = CAR_PULL if car_pull is None else car_pull
    w = weights or [1.0] * len(obs)
    mean = sum(o[3] * w[i] for i, o in enumerate(obs)) / sum(w)
    car, drv, form = defaultdict(float), defaultdict(float), defaultdict(float)
    by_car, by_drv, by_form = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, (y, c, d, _) in enumerate(obs):
        by_car[(y, c)].append(i)
        by_drv[d].append(i)
        by_form[(y, d)].append(i)

    def part(idx, rest, pull):
        return sum(w[i] * (obs[i][3] - mean - rest(i)) for i in idx) / (sum(w[i] for i in idx) + pull)
    for _ in range(ROUNDS):
        for key, idx in by_car.items():
            car[key] = part(idx, lambda i: drv[obs[i][2]] + form[(obs[i][0], obs[i][2])], cp)
        for key, idx in by_drv.items():
            drv[key] = part(idx, lambda i: car[(obs[i][0], obs[i][1])] + form[(obs[i][0], key)], dp)
        for key, idx in by_form.items():
            form[key] = part(idx, lambda i: car[(obs[i][0], obs[i][1])] + drv[key[1]], sp)
    return car, drv, form, by_car, by_form


def build(seasons, names, out):
    raw, field = observations(seasons)
    if not raw:
        return False
    by_year = defaultdict(list)
    for o in raw:
        by_year[o[0]].append(o[3])
    spread = {y: (statistics.mean(v), statistics.pstdev(v) or 1) for y, v in by_year.items()}
    obs = [(y, c, d, (s - spread[y][0]) / spread[y][1] * 0.25 + 0.5) for y, c, d, s in raw]
    car, drv, form, by_car, by_form = fit(obs)

    # model units back to grid places for that season
    def places(y, v):
        return round(v / 0.25 * spread[y][1] * (field[y] - 1), 2)

    # 2003 on: cars on pure pace, drivers from lap times
    weeks = pace.weekends(seasons)
    fitted = pace.drivers(seasons)[0]
    pace_pages = {}
    for s in seasons:
        if s["year"] >= pace.FIRST:
            page = pace.season(s, weeks, fitted, names)
            if page:
                pace_pages[s["year"]] = page

    changed, years, careers = False, [], defaultdict(list)
    teams_of = defaultdict(lambda: defaultdict(int))
    for y, c, d, _ in obs:
        teams_of[(y, d)][c] += 1
    for y in sorted(by_year):
        cars = sorted(((v, c) for (yy, c), v in car.items() if yy == y), key=lambda x: -x[0])
        rank = {c: i + 1 for i, (_, c) in enumerate(cars)}
        rows = []
        for (yy, d), idx in by_form.items():
            if yy != y or len(idx) < MIN_STARTS:
                continue
            c = max(teams_of[(y, d)], key=teams_of[(y, d)].get)
            value = places(y, drv[d] + form[(y, d)])
            rows.append({"id": d, "name": names.driver(d), "team": names.team(c), "teamId": c,
                         "carRank": rank[c], "rating": value, "starts": len(idx)})
            if y not in pace_pages:
                careers[d].append((value, y, c, len(idx)))
        rows.sort(key=lambda r: -r["rating"])
        for i, r in enumerate(rows):
            r["rank"] = i + 1
            # two drivers to a car: the 3rd best car should give about the 5th or 6th best driver
            r["beat"] = round(2 * r["carRank"] - 0.5 - r["rank"])
        laps = pace_pages.get(y)
        if laps:
            changed |= store.write_json(out / "ratings" / f"{y}.json", laps)
            years.append(y)
            continue
        page = {"year": y, "method": "model", "field": round(field[y], 1),
                "cars": [{"id": c, "team": names.team(c), "rank": i + 1, "places": places(y, v),
                          "drivers": sorted({names.driver(obs[k][2]) for k in by_car[(y, c)]})}
                         for i, (v, c) in enumerate(cars)],
                "drivers": rows}
        changed |= store.write_json(out / "ratings" / f"{y}.json", page)
        years.append(y)
    changed |= store.write_json(out / "ratings" / "index.json", {"years": sorted(years, reverse=True)})

    # careers from 2003 on are read from lap times, in seconds a lap
    for y, page in pace_pages.items():
        for r in page["drivers"]:
            careers[r["id"]].append((r["pace"], y, r["teamId"], r["starts"]))
    eras = []
    for lo, hi in ERAS:
        rows = []
        for d, seas in careers.items():
            mine = [x for x in seas if lo <= x[1] <= hi]
            if len(mine) < 3:
                continue
            best = sorted(mine, reverse=True)[:3]
            starts = sum(x[3] for x in mine)
            rows.append({"id": d, "name": names.driver(d),
                         "peak": round(sum(x[0] for x in best) / 3, 2),
                         "career": round(sum(x[0] * x[3] for x in mine) / starts, 2),
                         "best": {"year": best[0][1], "team": names.team(best[0][2]), "rating": best[0][0]},
                         "seasons": len(mine), "from": min(x[1] for x in mine), "to": max(x[1] for x in mine)})
        rows.sort(key=lambda r: -r["peak"])
        eras.append({"from": lo, "to": hi if hi < 9999 else None, "unit": "laps" if lo >= pace.FIRST else "places", "drivers": rows[:40]})
    changed |= store.write_json(out / "ratings" / "all-time.json", {"eras": eras})
    return changed
