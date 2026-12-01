"""Car pace and driver grades from lap times, 2003 on, where qualifying times exist.

The car, pure pace: every weekend, each car's qualifying lap and clean race pace as a gap to
the quickest, with its drivers' own pace taken out, so it reads as the car would go with an
average driver in it. A season is the middle value of its weekends, so one wet or chaotic
weekend can't swing it. Top speed (2023 on) and breakdowns are shown next to it.

The driver: every weekend's lap-time gap is read as that weekend's car plus driver plus that
season's form, fitted over every season since 2003 at once. The car is its own for every
weekend, so a car that suits a track or gets an upgrade never counts as the driver, and
drivers change teams, so beating a teammate counts for as much as that teammate has shown
against everyone else. Qualifying is read in the session both drivers last set a time in,
races on the laps both cars ran, one weekend can't move the split between teammates by more
than CAP, and a weekend far off a driver's usual counts for less. So damage, a failure, team
orders or a bad session for one of them don't hand the other a free win. The grade adds
places made up on where their own pace put them, against other teams only, and retirements
from their own crash or spin.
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
# most teammates are within 0.3% a lap of each other, nine weekends in ten within 1%; past
# that it's nearly always damage, a failure or a session gone wrong, so a weekend counts as 1% at most
CAP = 1.0
# how far off a driver's usual a weekend can be, in spreads, before it starts counting for less
HUBER = 1.5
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


def quali_gaps(rnd):
    """driver -> % off the quickest lap of the last session they set a time in,
    so a Q1 exit isn't held against a Q3 lap on a faster track"""
    fastest = {}
    for k in ("q1", "q2", "q3"):
        ts = [t for t in (secs(q.get(k)) for q in rnd["quali"]) if t]
        if ts:
            fastest[k] = min(ts)
    out = {}
    for q in rnd["quali"]:
        for k in ("q3", "q2", "q1"):
            t = secs(q.get(k))
            if t and k in fastest:
                out[q["d"]] = gap(t, fastest[k])
                break
    return out


LAPS = {}


def clean_laps(year, rnd):
    """driver -> {lap: seconds} with lap 1, pit laps, safety cars and traffic taken out"""
    key = (year, rnd["round"])
    if key in LAPS:
        return LAPS[key]
    try:
        laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rnd['round']}.json")
    except FileNotFoundError:
        LAPS[key] = {}
        return {}
    pitted = defaultdict(set)
    for p in laps.get("pits") or []:
        pitted[p[0]].update({p[1], p[1] + 1})      # the lap in and the lap out
    out = {}
    for d, rows in laps["drivers"].items():
        times = {n: ms / 1000 for n, (_, ms) in enumerate(rows, 1) if ms and n > 1 and n not in pitted[d]}
        if len(times) < 10:
            continue
        quick = min(times.values())
        # safety cars, traffic and slow laps sit well off a driver's own pace
        out[d] = {n: t for n, t in times.items() if t < quick * 1.07}
    LAPS[key] = out
    return out


def race_pace(year, rnd):
    """driver -> typical clean lap in seconds"""
    out = {}
    for d, laps in clean_laps(year, rnd).items():
        clean = sorted(laps.values())
        if len(clean) >= 8:
            out[d] = statistics.median(clean[: max(8, len(clean) // 2)])
    return out


def side_by_side(year, rnd, a, b):
    """% a was off b on the laps both ran clean, same fuel and same track; None under 10 laps"""
    la, lb = clean_laps(year, rnd).get(a, {}), clean_laps(year, rnd).get(b, {})
    both = set(la) & set(lb)
    if len(both) < 10:
        return None
    return statistics.median(gap(la[n], lb[n]) for n in both)


def capped(a, b):
    """a teammate pair's two gaps with the split between them held to CAP"""
    split = a - b
    if abs(split) <= CAP:
        return a, b
    mid = (a + b) / 2
    half = CAP / 2 if split > 0 else -CAP / 2
    return mid + half, mid - half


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


def cars(year, weeks, fitted=None):
    """the season's cars on pure pace, best first, each driver's own pace taken out so a car
    is read as it would go with an average driver in it"""
    fitted = fitted or {}
    by_team, order, broke, laps, out_of = defaultdict(dict), {}, defaultdict(int), [], defaultdict(int)
    for y, r, q, rp in weeks:
        if y != year:
            continue
        laps.append(min(q.values()))
        car_q, car_r = defaultdict(list), defaultdict(list)
        team = {x["d"]: x["c"] for x in r["results"]}
        for d, p in weekend_parts(y, r, rp).items():
            own = fitted.get((y, d), 0)
            if "q" in p:
                car_q[team[d]].append(p["q"] + own)
            if "r" in p:
                car_r[team[d]].append(p["r"] + own)
        car_q = {c: statistics.mean(v) for c, v in car_q.items()}
        car_r = {c: statistics.mean(v) for c, v in car_r.items()}
        if not car_q:
            continue
        top_q = min(car_q.values())
        top_r = min(car_r.values()) if car_r else None
        trap = (speed.load(y, r["round"]) or {}).get("trap", {})
        score = {}
        for c, g in car_q.items():
            week = {"round": r["round"], "q": round(g - top_q, 3)}
            parts = [g - top_q]
            if top_r is not None and c in car_r:
                week["r"] = round(car_r[c] - top_r, 3)
                parts.append(car_r[c] - top_r)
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


def weekend_parts(y, r, rp):
    """driver -> {"q": qualifying gap, "r": race gap} in % for one weekend, teammate splits capped"""
    qg = quali_gaps(r)
    tr = min(rp.values()) if rp else None
    team = defaultdict(list)
    for x in r["results"]:
        team[x["c"]].append(x["d"])
    parts = defaultdict(dict)
    for c, ds in team.items():
        q = {d: qg[d] for d in ds if d in qg and qg[d] < 5}
        if len(ds) == 2 and len(q) == 2:
            a, b = ds
            q[a], q[b] = capped(q[a], q[b])
        race = {}
        if tr:
            race = {d: gap(rp[d], tr) for d in ds if d in rp and gap(rp[d], tr) < 5}
            if len(ds) == 2 and len(race) == 2:
                a, b = ds
                split = side_by_side(y, r, a, b)
                mid = (race[a] + race[b]) / 2
                if split is not None:
                    race[a], race[b] = mid + split / 2, mid - split / 2
                race[a], race[b] = capped(race[a], race[b])
        for d in ds:
            if d in q:
                parts[d]["q"] = q[d]
            if d in race:
                parts[d]["r"] = race[d]
    return parts


def drivers(seasons):
    """(year, driver) -> pace over an average driver in the same car, in % of a lap

    The car is fitted for every weekend on its own, so a car that suits one track or gets an
    upgrade mid-season never counts as the driver. A weekend that sits far off what a driver
    usually does next to their teammate, from damage, a failure, team orders or a session
    gone wrong, is weighed down rather than taken at face value (Huber weights)."""
    obs = []
    for y, r, q, rp in weekends(seasons):
        team = {x["d"]: x["c"] for x in r["results"]}
        for d, p in weekend_parts(y, r, rp).items():
            v = list(p.values())
            obs.append((y, f"{team[d]}#{r['round']}", d, -sum(v) / len(v)))     # higher is better
    if not obs:
        return {}, {}, []
    weights = None
    for _ in range(3):
        car, drv, form, by_car, by_form = ratings.fit(obs, DRIVER_PULL, SEASON_PULL, 0.0, weights)
        mean = statistics.mean(o[3] for o in obs)
        res = [o[3] - mean - car[(o[0], o[1])] - drv[o[2]] - form[(o[0], o[2])] for o in obs]
        scale = 1.4826 * statistics.median(abs(x) for x in res if x) * HUBER
        weights = [1.0 if abs(x) <= scale else scale / abs(x) for x in res]
    season = {(y, d): drv[d] + form[(y, d)] for (y, d) in by_form}
    return season, drv, obs


def season(s, weeks, fitted, names):
    """one season: cars on pace, drivers graded; None before qualifying times"""
    year = s["year"]
    table, order, lap = cars(year, weeks, fitted)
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
            qg = quali_gaps(r)
            if a in qg and b in qg and abs(qg[a] - qg[b]) < 3:
                mate_q[a].append(qg[a] - qg[b])
                mate_q[b].append(qg[b] - qg[a])
            split = side_by_side(y, r, a, b)
            if split is not None and abs(split) < 3:
                mate_r[a].append(split)
                mate_r[b].append(-split)
        # places made up: where each driver finished against where their own pace that weekend put
        # them, so this is starts, racecraft and strategy, not speed counted twice. Only cars from
        # other teams count, so team orders and a teammate's bad day change nothing, and a start
        # from a grid penalty or the pit lane is left out
        mine = {d: sum(p.values()) / len(p) for d, p in weekend_parts(y, r, rp).items()}
        qpos = {x["d"]: x.get("pos") for x in r.get("quali") or []}
        done = [x for x in r["results"] if str(x.get("text", "")).isdigit() and x["d"] in mine]
        for x in done:
            g, qp = x.get("grid"), qpos.get(x["d"])
            if g == 0 or (g and qp and g - qp >= 3):
                continue
            rivals = [o for o in done if o["c"] != x["c"]]
            should = sum(mine[o["d"]] < mine[x["d"]] for o in rivals)
            did = sum(int(o["text"]) < int(x["text"]) for o in rivals)
            over[x["d"]].append(should - did)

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
                     "over": round(trimmed(over[d]), 2) if len(over[d]) >= 4 else None,
                     "errors": errors[d] if causes else None})
    grade(rows)
    for c in table:
        c["team"] = names.team(c["id"])
        c["drivers"] = sorted({names.driver(x["id"]) for x in rows if x["teamId"] == c["id"]})
    return {"year": year, "method": "pace", "races": len(order), "lap": round(lap, 1), "causes": causes, "cars": table, "drivers": rows}


def trimmed(v):
    """average without the best and worst tenth, so a race wrecked by someone else doesn't count"""
    v = sorted(v)
    k = len(v) // 10
    return statistics.mean(v[k:len(v) - k])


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
