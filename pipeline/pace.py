"""Car pace and driver grades from lap times, 2003 on, where qualifying times exist.

The car, pure pace: every weekend, the team's best qualifying lap and its best clean race
pace, each as a gap to the quickest car. Taking the better of the two drivers each time
keeps a weak driver from dragging the car down. A season is the middle value of its
weekends, so one wet or chaotic weekend can't swing it. Top speed (2023 on) and breakdowns
are shown next to it.

The driver: every weekend's lap-time gap is read as car plus driver plus that season's form,
fitted over every season since 2003 at once. Teammates share a car and drivers change
teams, so beating a teammate counts for as much as that teammate has shown against everyone
else. The grade adds places made up on where the car's pace said they'd finish, and
retirements from their own crash or spin.
"""
import statistics
from collections import defaultdict

import ratings
import speed
import store

FIRST = 2003
MIN_STARTS = 8
DRIVER_PULL = 30.0
SEASON_PULL = 15.0
# what the grade is made of, out of 1
WEIGHTS = {"pace": 0.7, "over": 0.2, "errors": 0.1}
OWN_FAULT = {"Accident", "Spun off"}
CAR_FAULT = {"Engine", "Gearbox", "Hydraulics", "Brakes", "Suspension", "Power Unit", "Electrical", "Transmission",
             "Mechanical", "Oil leak", "Driveshaft", "Fuel pressure", "Clutch", "Power loss", "Electronics", "Overheating",
             "Throttle", "Water leak", "Exhaust", "Fuel system", "Steering", "Turbo", "Water pressure", "Pneumatics",
             "Oil pressure", "ERS", "Battery", "Cooling system", "Fuel pump", "Differential", "Radiator", "Vibrations",
             "Retired"}


def secs(t):
    if not t:
        return None
    try:
        m, s = t.split(":") if ":" in t else ("0", t)
        return int(m) * 60 + float(s)
    except ValueError:
        return None


def gap(a, b):
    return (a - b) / b * 100


def quali_laps(rnd):
    """driver -> best qualifying lap in seconds"""
    best = {}
    for q in rnd["quali"]:
        ts = [t for t in (secs(q.get(k)) for k in ("q1", "q2", "q3")) if t]
        if ts:
            best[q["d"]] = min(ts)
    return best


def race_pace(year, rnd):
    """driver -> typical clean lap in seconds, from the stored lap times"""
    try:
        laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rnd['round']}.json")
    except FileNotFoundError:
        return {}
    pitted = defaultdict(set)
    for p in laps.get("pits") or []:
        pitted[p[0]].update({p[1], p[1] + 1})      # the lap in and the lap out
    out = {}
    for d, rows in laps["drivers"].items():
        times = [ms / 1000 for n, (_, ms) in enumerate(rows, 1) if ms and n > 1 and n not in pitted[d]]
        if len(times) < 10:
            continue
        quick = min(times)
        # safety cars, traffic and slow laps sit well off a driver's own pace
        clean = sorted(t for t in times if t < quick * 1.07)
        if len(clean) >= 8:
            out[d] = statistics.median(clean[: max(8, len(clean) // 2)])
    return out


def weekends(seasons):
    """every raced weekend since 2003 with its qualifying laps and race pace"""
    out = []
    for s in seasons:
        if s["year"] < FIRST:
            continue
        for r in s["rounds"]:
            if not r["results"]:
                continue
            q = quali_laps(r)
            if len(q) >= 10:
                out.append((s["year"], r, q, race_pace(s["year"], r)))
    return out


def cars(year, weeks):
    """the season's cars on pure pace, best first"""
    by_team, order, broke, laps, out_of = defaultdict(dict), {}, defaultdict(int), [], defaultdict(int)
    for y, r, q, rp in weeks:
        if y != year:
            continue
        team = {x["d"]: x["c"] for x in r["results"]}
        car_q, car_r = {}, {}
        for d, t in q.items():
            if d in team:
                car_q[team[d]] = min(car_q.get(team[d], 9e9), t)
        for d, t in rp.items():
            if d in team:
                car_r[team[d]] = min(car_r.get(team[d], 9e9), t)
        top_q, top_r = min(car_q.values()), min(car_r.values()) if car_r else None
        laps.append(top_q)
        trap = (speed.load(y, r["round"]) or {}).get("trap", {})
        score = {}
        for c, t in car_q.items():
            gq = gap(t, top_q)
            if gq > 7:                     # a lap lost to a crash or rain says nothing about the car
                continue
            week = {"round": r["round"], "q": round(gq, 3)}
            parts = [gq]
            if top_r and c in car_r and gap(car_r[c], top_r) < 5:
                week["r"] = round(gap(car_r[c], top_r), 3)
                parts.append(gap(car_r[c], top_r))
            if c in trap:
                week["kmh"] = trap[c]
            by_team[c][r["round"]] = week
            score[c] = sum(parts) / len(parts)
        order[r["round"]] = {c: i + 1 for i, c in enumerate(sorted(score, key=score.get))}
        for x in r["results"]:
            if x["status"] in CAR_FAULT:
                broke[x["c"]] += 1
            if not str(x.get("text", "")).isdigit() and x["status"] not in ("Did not start", "Disqualified", "Withdrew"):
                out_of[x["c"]] += 1
    raced = len(order)
    out = []
    for c, w in by_team.items():
        qs = [v["q"] for v in w.values()]
        rs = [v["r"] for v in w.values() if "r" in v]
        if len(qs) < raced * 0.4:
            continue
        row = {"id": c, "quali": round(statistics.median(qs), 3),
               "race": round(statistics.median(rs), 3) if len(rs) >= 3 else None,
               "out": out_of[c],
               "broke": broke[c], "weeks": sorted(w.values(), key=lambda v: v["round"])}
        row["pace"] = round((row["quali"] + row["race"]) / 2, 3) if row["race"] is not None else row["quali"]
        out.append(row)
    out.sort(key=lambda c: c["pace"])
    for i, c in enumerate(out):
        c["rank"] = i + 1
    # trap readings come in whole km/h and tows throw a few, so drop the fifth at each end and average the rest
    def trimmed(v):
        v = sorted(v)
        k = len(v) // 5
        return statistics.mean(v[k:len(v) - k])

    # top speed: the fastest car's own figure, everyone else against it on the same weekends
    ref = {w["round"]: w["kmh"] for w in out[0]["weeks"] if "kmh" in w} if out else {}
    for c in out:
        diffs = [w["kmh"] - ref[w["round"]] for w in c["weeks"] if "kmh" in w and w["round"] in ref]
        c["trap"] = round(trimmed(diffs), 1) if len(diffs) >= 3 else None
    if out and len(ref) >= 3:
        out[0]["kmh"] = round(trimmed(ref.values()), 1)
    for c in out:
        for w in c["weeks"]:
            w.pop("kmh", None)
    lap = statistics.median(laps) if laps else 90
    return out, order, lap


def drivers(seasons):
    """(year, driver) -> pace over an average driver in the same car, in % of a lap"""
    obs = []
    for y, r, q, rp in weekends(seasons):
        team = {x["d"]: x["c"] for x in r["results"]}
        tq, tr = min(q.values()), (min(rp.values()) if rp else None)
        for d, c in team.items():
            parts = []
            if d in q and gap(q[d], tq) < 5:
                parts.append(gap(q[d], tq))
            if tr and d in rp and gap(rp[d], tr) < 5:
                parts.append(gap(rp[d], tr))
            if parts:
                obs.append((y, c, d, -sum(parts) / len(parts)))     # higher is better
    if not obs:
        return {}, {}, []
    car, drv, form, by_car, by_form = ratings.fit(obs, DRIVER_PULL, SEASON_PULL)
    season = {(y, d): drv[d] + form[(y, d)] for (y, d) in by_form}
    return season, drv, obs


def season(s, weeks, fitted, names):
    """one season: cars on pace, drivers graded; None before qualifying times"""
    year = s["year"]
    table, order, lap = cars(year, weeks)
    if len(order) < 4 or not table:
        return None
    rank = {c["id"]: c["rank"] for c in table}
    mate_q, mate_r, over = defaultdict(list), defaultdict(list), defaultdict(list)
    errors, starts, team_of = defaultdict(int), defaultdict(int), defaultdict(lambda: defaultdict(int))
    for y, r, q, rp in weeks:
        if y != year:
            continue
        by_team = defaultdict(list)
        for x in r["results"]:
            by_team[x["c"]].append(x["d"])
            starts[x["d"]] += 1
            team_of[x["d"]][x["c"]] += 1
            if x["status"] in OWN_FAULT:
                errors[x["d"]] += 1
        for c, ds in by_team.items():
            if len(ds) != 2:
                continue
            a, b = ds
            if a in q and b in q and abs(gap(q[a], q[b])) < 3:
                mate_q[a].append(gap(q[a], q[b]))
                mate_q[b].append(gap(q[b], q[a]))
            if a in rp and b in rp and abs(gap(rp[a], rp[b])) < 3:
                mate_r[a].append(gap(rp[a], rp[b]))
                mate_r[b].append(gap(rp[b], rp[a]))
        # places made up on the car, counted among the cars that finished so others' failures hand out nothing
        pace_order = order.get(r["round"], {})
        done = [x for x in r["results"] if str(x.get("text", "")).isdigit() and x["c"] in pace_order]
        done.sort(key=lambda x: int(x["text"]))
        expect = sorted(range(len(done)), key=lambda i: pace_order[done[i]["c"]])
        slot = {}
        for place, i in enumerate(expect, 1):
            slot[i] = place
        for i, x in enumerate(done):
            over[x["d"]].append(slot[i] - (i + 1))

    # since 2024 the results only say "Retired", so a crash can't be told from a failure
    stops = [x["status"] for y, r, q, rp in weeks if y == year for x in r["results"]
             if not str(x.get("text", "")).isdigit() and x["status"] not in ("Did not start", "Disqualified", "Withdrew")]
    causes = bool(stops) and sum(st == "Retired" for st in stops) / len(stops) < 0.5
    rows = []
    for d, n in starts.items():
        if n < MIN_STARTS or (year, d) not in fitted:
            continue
        c = max(team_of[d], key=team_of[d].get)
        rows.append({"id": d, "name": names.driver(d), "teamId": c, "team": names.team(c), "carRank": rank.get(c),
                     "starts": n, "pace": round(fitted[(year, d)] / 100 * lap, 3),
                     "quali": round(statistics.median(mate_q[d]), 3) if len(mate_q[d]) >= 4 else None,
                     "race": round(statistics.median(mate_r[d]), 3) if len(mate_r[d]) >= 4 else None,
                     "over": round(statistics.mean(over[d]), 2) if len(over[d]) >= 4 else None,
                     "errors": errors[d] if causes else None})
    grade(rows)
    for c in table:
        c["team"] = names.team(c["id"])
        c["drivers"] = sorted({names.driver(x["id"]) for x in rows if x["teamId"] == c["id"]})
    return {"year": year, "method": "pace", "races": len(order), "lap": round(lap, 1), "causes": causes, "cars": table, "drivers": rows}


def grade(rows):
    """each part against the season's field, weighted into one number around 50"""
    def z(key, flip=False, per=False):
        have = [r for r in rows if r[key] is not None]
        vals = [r[key] / r["starts"] if per else r[key] for r in have]
        if len(vals) < 4:
            return {}
        m, sd = statistics.mean(vals), statistics.pstdev(vals) or 1
        return {r["id"]: ((m - v) if flip else (v - m)) / sd for r, v in zip(have, vals)}
    parts = {"pace": z("pace"), "over": z("over"), "errors": z("errors", flip=True, per=True)}
    for r in rows:
        have = {k: parts[k][r["id"]] for k in WEIGHTS if r["id"] in parts[k]}
        weight = sum(WEIGHTS[k] for k in have)
        score = sum(WEIGHTS[k] * v for k, v in have.items()) / weight if weight else 0
        r["grade"] = round(max(1, min(99, 50 + 15 * score)))
    rows.sort(key=lambda r: (-r["grade"], -r["pace"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        if r["carRank"]:
            # two drivers to a car: the 3rd best car should give about the 5th or 6th best driver
            r["beat"] = round(2 * r["carRank"] - 0.5 - r["rank"])
