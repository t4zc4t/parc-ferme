"""Car or driver, 2023 on: every car's pace and what it's made of, every driver's pace with
the car taken out.

The numbers come from laptime.py (one model over every lap and qualifying run) and
carprofile.py (telemetry of the fastest qualifying laps). How sure each driver's number is
comes from the model itself, so a driver with a thin record or few links to the rest of the
field shows a wide range.
Seasons before 2023 have no telemetry, tyres or gaps, so they're left out on purpose.

  ratings/index.json      the seasons there are
  ratings/<year>.json     that season's cars and drivers
"""
import hashlib
import json
import math
from pathlib import Path
import random
import re
import statistics
from collections import defaultdict

import carprofile
import carscore
import openf1
import laptime
import radio
import speed
import store
import trackside

FIRST = laptime.FIRST
MIN_WEEKS = 5          # race weekends a driver needs to be graded
Z80 = 1.2816           # an 80% range either side
PENALTY = re.compile(r"(TIME PENALTY|DRIVE THROUGH|STOP AND GO|GRID PENALTY|PENALTY POINT)", re.I)


def trimmed(v):
    """speed traps read whole km/h and a tow adds a few, so the fifth at each end goes"""
    v = sorted(v)
    k = len(v) // 5
    return statistics.mean(v[k:len(v) - k])


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def collect(seasons):
    """every weekend from 2023 with its laps, qualifying gaps and trackside file"""
    weeks = []
    for s in seasons:
        if s["year"] < FIRST:
            continue
        for r in s["rounds"]:
            if not r["results"]:
                continue
            side = trackside.load(s["year"], r["round"])
            heard = radio.load(s["year"], r["round"])
            laps, typical = laptime.race_laps(s["year"], r, side, heard)
            weeks.append({"year": s["year"], "rnd": r, "laps": laps, "typical": typical, "side": side, "radio": heard,
                          "stint": stint_length(s["year"], r),
                          "quali": laptime.quali_gaps(r) if r.get("quali") else {}})
    return weeks


def stint_length(year, rnd):
    """the race's typical dry stint, in laps"""
    try:
        laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rnd['round']}.json")
        tyres = store.read_json(openf1.path(year, rnd["round"]))
    except (FileNotFoundError, ValueError):
        return None
    runs = []
    for d, st in (tyres.get("stints") or {}).items():
        stops = sorted(p[1] for p in laps.get("pits") or [] if p[0] == d)
        for a, b, c, _ in openf1.reconcile(st, stops):
            if c not in laptime.WET and c != "UNKNOWN" and b - a >= 4:
                runs.append(b - a + 1)
    return statistics.median(runs) if len(runs) >= 10 else None


def quali_rows(weeks):
    rows = []
    for w in weeks:
        team = {x["d"]: x["c"] for x in w["rnd"]["results"]}
        for d, g in w["quali"].items():
            if d in team:
                rows.append((w["year"], w["rnd"]["round"], team[d], d, g))
    return rows


def debuts(seasons):
    """(year, driver) for each driver's first season in F1, from all of history"""
    first = {}
    for s in sorted(seasons, key=lambda s: s["year"]):
        for r in s["rounds"]:
            for x in r["results"] or []:
                first.setdefault(x["d"], s["year"])
    return {(y, d) for d, y in first.items()}


def fit_all(weeks, new=()):
    race = laptime.Model([((w["year"], w["rnd"]["round"]), w["laps"]) for w in weeks if w["laps"]], debuts=new)
    race.fit()
    quali = laptime.quali_fit(quali_rows(weeks), debuts=new)
    return race, quali


def combine(race, quali):
    """each driver season: race and qualifying levels joined by how precise each is, and the
    spread of the joined number"""
    out = {}
    for key in race.drivers:
        r, vr = race.drv[key], race.drv_var[key]
        if key in quali["drv"]:
            q, vq = quali["drv"][key], quali["var"][key]
            out[key] = ((r / vr + q / vq) / (1 / vr + 1 / vq), 1 / (1 / vr + 1 / vq))
        else:
            out[key] = (r, vr)
    return out


CAR = re.compile(r"\b(\d{1,2}) \([A-Z]{3}\)")


def control_notes(side, results):
    """driver -> list of what race control said about them in the race; the car is in the
    message itself, "CAR 18 (STR)", more often than in the driver field"""
    numbers = {str(x.get("no")): x["d"] for x in results}
    notes = defaultdict(list)
    for m in (side or {}).get("control", {}).get("race", []):
        who = {numbers[n] for n in CAR.findall(m["text"]) if n in numbers}
        if m.get("d"):
            who.add(m["d"])
        for d in who:
            notes[d].append(m)
    return notes


def wet_of(race, d, sec):
    """a driver's wet pace over every season, against teammates on the same wet laps: quicker
    is positive, and it's only shown with two wet races behind it"""
    n = race.wet_n.get(d, 0)
    if n < 2:
        return {}
    v, sd = race.wetskill[d], race.wet_var[d] ** 0.5
    return {"wet": round(-sec(v), 3), "wetLow": round(-sec(v + Z80 * sd), 2), "wetHigh": round(-sec(v - Z80 * sd), 2),
            "wetRaces": n}


TYRE_WEEKS = 6        # weekends against a teammate before a driver's tyre number is shown


def tyres_of(race, d, sec):
    """how much of his pace a driver keeps over 10 laps on the same tyres, against whoever
    drove the same car, over every season: positive is gentler on the tyres. Never part of
    the grade, the grade only reads results"""
    if not hasattr(race, "tyres"):
        race.tyres = race.wear_skill()
    level, var, n = race.tyres
    if n.get(d, 0) < TYRE_WEEKS:
        return {}
    v, sd = 10 * level[d], 10 * var[d] ** 0.5
    return {"tyres": round(-sec(v), 3), "tyresLow": round(-sec(v + Z80 * sd), 3), "tyresHigh": round(-sec(v - Z80 * sd), 3),
            "tyreRaces": n[d]}


def caused(control, x, last):
    """race control named the car in a collision within two laps of where it stopped, and the
    stewards then penalised it for causing one"""
    no = str(x.get("no"))
    for m in control or []:
        t = m["text"].upper()
        if (m.get("lap") is not None and abs(m["lap"] - last) <= 2 and "CAUSING A COLLISION" in t
                and "PENALTY" not in t and no in CAR.findall(m["text"])):
            if any("CAUSING A COLLISION" in n["text"].upper() and "PENALTY" in n["text"].upper()
                   and f"FOR CAR {no} (" in n["text"].upper() and "SERVED" not in n["text"].upper()
                   and (n.get("lap") or 99) >= m["lap"] for n in control):
                return True
    return False


def par_line(obs):
    """what an average driver gets from a car: rivals ahead against rivals in quicker cars, a
    straight line over every result, so a win in the best car is par, not a ceiling. With a
    third number, rivals who started ahead, the line is fitted on both, so the race is judged
    from where the driver actually started and a good qualifying isn't counted twice"""
    if len(obs) <= 10:
        return lambda a, g=None: a
    if len(obs[0]) == 2:
        mx, my = statistics.mean(a for a, _ in obs), statistics.mean(b for _, b in obs)
        k = sum((a - mx) * (b - my) for a, b in obs) / (sum((a - mx) ** 2 for a, _ in obs) or 1)
        return lambda a, g=None: my + k * (a - mx)
    ma, mg, mb = (statistics.mean(o[i] for o in obs) for i in range(3))
    saa = sum((a - ma) ** 2 for a, _, _ in obs)
    sgg = sum((g - mg) ** 2 for _, g, _ in obs)
    sag = sum((a - ma) * (g - mg) for a, g, _ in obs)
    sab = sum((a - ma) * (b - mb) for a, _, b in obs)
    sgb = sum((g - mg) * (b - mb) for _, g, b in obs)
    det = saa * sgg - sag * sag
    if abs(det) < 1e-9:
        return par_line([(a, b) for a, _, b in obs])
    ka, kg = (sab * sgg - sgb * sag) / det, (sgb * saa - sab * sag) / det
    return lambda a, g: mb + ka * (a - ma) + kg * (g - mg)


GRADE_DRAWS = 1000


def grades(finish, grid, who, draws=GRADE_DRAWS, seed=11):
    """finish: driver -> [(round, rivals in quicker cars, rivals ahead, rivals who started
    ahead)], grid: driver -> [(round, rivals in quicker cars, rivals ahead)], for every driver
    of the season, so the par lines see every result; who: the drivers graded. A driver's race
    number is how many places a race he beat the par line by from where he started, qualifying
    the same for the grid against the car alone;
    both on one scale and added. The range of the grade and of the place comes from the
    season's rounds drawn again at random, so a driver with few races, or one great day among
    poor ones, shows a wide range."""
    def score(fin, grd, need):
        rpar = par_line([(a, g, b) for v in fin.values() for _, a, b, g in v])
        qpar = par_line([(a, b) for v in grd.values() for _, a, b in v])
        res = {d: statistics.mean(rpar(a, g) - b for _, a, b, g in v) for d, v in fin.items() if d in who and len(v) >= need}
        qal = {d: statistics.mean(qpar(a) - b for _, a, b in v) for d, v in grd.items() if d in who and len(v) >= need}
        rsd = statistics.pstdev(res.values()) if len(res) > 1 else 1
        qsd = statistics.pstdev(qal.values()) if len(qal) > 1 else 1
        z = {}
        for d in who:
            parts = ([res[d] / (rsd or 1)] if d in res else []) + ([qal[d] / (qsd or 1)] if d in qal else [])
            if parts:
                z[d] = statistics.mean(parts)
        return z, res, qal
    grade = lambda v, sd: max(1, min(99, round(100 * phi(v / (sd or 1)))))
    z, res, qal = score(finish, grid, 4)
    for d in who:
        z.setdefault(d, 0.0)
    sd = statistics.pstdev(z.values()) if len(z) > 1 else 1
    rounds = sorted({o[0] for src in (finish, grid) for v in src.values() for o in v})
    seen_g, seen_p = defaultdict(list), defaultdict(list)
    rnd = random.Random(seed)
    for _ in range(draws if rounds else 0):
        pick = defaultdict(int)
        for _ in rounds:
            pick[rnd.choice(rounds)] += 1
        again = lambda src: {d: [o for o in v for _ in range(pick[o[0]])] for d, v in src.items()}
        dz, _, _ = score(again(finish), again(grid), 1)
        if len(dz) < 2:
            continue
        dsd = statistics.pstdev(dz.values())
        for i, d in enumerate(sorted(dz, key=lambda d: -dz[d])):
            seen_g[d].append(grade(dz[d], dsd))
            seen_p[d].append(i + 1)
    out = {}
    for d in who:
        g, p = sorted(seen_g[d]), sorted(seen_p[d])
        point = grade(z[d], sd)
        cut = lambda v, q: v[min(len(v) - 1, int(q * len(v)))]
        out[d] = {"z": z[d], "grade": point,
                  "gradeLow": min(point, cut(g, 0.1)) if g else point, "gradeHigh": max(point, cut(g, 0.9 - 1e-9)) if g else point,
                  "placeLow": cut(p, 0.1) if p else None, "placeHigh": cut(p, 0.9 - 1e-9) if p else None,
                  "results": round(res[d], 2) if d in res else None, "grid": round(qal[d], 2) if d in qal else None}
    return out


def season_page(year, weeks, race, quali, both, names, spread):
    ws = [w for w in weeks if w["year"] == year]
    if not ws:
        return None
    lap = statistics.median(w["typical"] for w in ws if w["typical"]) if any(w["typical"] for w in ws) else 90
    sec = lambda pct: pct / 100 * lap
    cars_w = {wk["key"][1]: wk for wk in race.weeks if wk["key"][0] == year}
    # cars, weekend by weekend, as a gap to the best car
    weekly = defaultdict(dict)
    profiles, team_of, drivers_of = [], {}, defaultdict(set)
    fails, stops, still, ran = defaultdict(int), defaultdict(list), defaultdict(list), defaultdict(float)
    for w in ws:
        rd = w["rnd"]["round"]
        team = {x["d"]: x["c"] for x in w["rnd"]["results"]}
        for d, c in team.items():
            drivers_of[c].add(d)
        qc = {c: v for (y, r_, c), v in quali["car"].items() if y == year and r_ == rd}
        rc = cars_w[rd]["car"] if rd in cars_w else {}
        trap = (speed.load(year, rd) or {}).get("trap", {})
        for c in set(qc) | set(rc):
            row = {"round": rd}
            if c in qc:
                row["q"] = round(qc[c] - min(qc.values()), 3)
            if c in rc:
                row["r"] = round(rc[c] - min(rc.values()), 3)
            if c in trap:
                row["kmh"] = trap[c]
            if rd in cars_w:
                row["wear"] = cars_w[rd]["extra"].get(c)
            weekly[c][rd] = row
        if w["side"]:
            profiles.append(carprofile.weekend(w["side"]["traces"], team))
        notes = control_notes(w["side"], w["rnd"]["results"])
        full = max((x.get("laps") or 0 for x in w["rnd"]["results"]), default=0)
        for x in w["rnd"]["results"]:
            # how far each car ran, in race distances, for failures per distance
            if full and x.get("status") not in ("Did not start", "Withdrew"):
                ran[x["c"]] += (x.get("laps") or 0) / full
            if not str(x.get("text", "")).isdigit() and x.get("status") not in ("Did not start", "Disqualified", "Withdrew"):
                last = x.get("laps") or 0
                if not any(m.get("lap") and abs(m["lap"] - last) <= 2 and ("INCIDENT" in m["text"].upper() or "COLLISION" in m["text"].upper())
                           for m in notes.get(x["d"], [])):
                    fails[x["c"]] += 1
        try:
            laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rd}.json")
            for p in laps.get("pits") or []:
                if len(p) > 3 and p[3] and p[3] < 40000 and p[0] in team:
                    stops[team[p[0]]].append(p[3] / 1000)
        except FileNotFoundError:
            pass
        try:
            for d, _, _, stop in store.read_json(openf1.path(year, rd)).get("pits") or []:
                if stop and 1.0 < stop < 6 and d in team:
                    still[team[d]].append(stop)
        except (FileNotFoundError, ValueError):
            pass
    prof = carprofile.season(profiles)
    # the time stopped in the box says more about a crew than the whole pit lane, so use it
    # once a season has enough of it
    if sum(len(v) >= 5 for v in still.values()) >= 8:
        stops = still
    best_stop = min((statistics.median(v) for v in stops.values() if len(v) >= 5), default=None)
    cars = []
    for c, rows in weekly.items():
        qs = [v["q"] for v in rows.values() if "q" in v]
        rs = [v["r"] for v in rows.values() if "r" in v]
        if len(qs) < max(3, len(ws) * 0.4):
            continue
        wear = [v["wear"] for v in rows.values() if v.get("wear") is not None]
        p = prof.get(c, {})
        row = {"id": c, "team": names.team(c),
               "quali": round(sec(statistics.median(qs)), 3),
               "race": round(sec(statistics.median(rs)), 3) if len(rs) >= 3 else None,
               "wear": round(sec(statistics.mean(wear)) * 10, 3) if wear else None,
               "failures": fails[c],
               "stop": round(statistics.median(stops[c]) - best_stop, 2) if best_stop and len(stops[c]) >= 5 else None,
               "profile": {k: p.get(k) for k in carprofile.KEYS},
               "weeks": [{k: v for k, v in r.items() if k != "wear"} for _, r in sorted(rows.items())]}
        row["pace"] = round((row["quali"] + row["race"]) / 2, 3) if row["race"] is not None else row["quali"]
        cars.append(row)
    # the car order (carscore.py): race and one lap, the driver taken off, the team's quicker
    # car each weekend; then with the lead driver left in, and both over the late season
    level = {d: v for (y, d), (v, _) in both.items() if y == year}
    views = {}
    for name, drv in (("out", level), ("lead", {})):
        reads, run = {}, {}
        for w in ws:
            rd = w["rnd"]["round"]
            team = {x["d"]: x["c"] for x in w["rnd"]["results"]}
            got = carscore.readings((w["side"] or {}).get("traces"), w["rnd"].get("quali"), team, drv)
            if got:
                reads[rd] = (team, got)
            wk = cars_w.get(rd)
            if wk:
                # the race at a typical point of a stint, so tyre wear is in it
                age = (w["stint"] - 1) / 2 if w["stint"] else 0
                got = {}
                for d, c in team.items():
                    key = (year, rd, d)
                    if c in wk["car"] and key in race.inc and (year, d) in race.drv:
                        got[d] = (c, wk["car"][c] + wk["extra"].get(c, 0.0) * age + race.drv[(year, d)]
                                  + race.inc[key] - drv.get(d, 0.0))
                if got:
                    run[rd] = got
        views[name] = (reads, run)
    score = carscore.season(*views["out"], sec)
    if cars and all(c["id"] in score for c in cars):
        for c in cars:
            sc = score[c["id"]]
            c["eng"] = round(sc["eng"], 3)
            # the qualifying and race columns are the two parts of it
            if sc["lap"] is not None:
                c["quali"] = round(sc["lap"], 3)
            if sc["race"] is not None:
                c["race"] = round(sc["race"], 3)
            if "low" in sc:
                c["engLow"], c["engHigh"] = round(sc["low"], 3), round(sc["high"], 3)
                c["placeLow"], c["placeHigh"] = sc["placeLow"], sc["placeHigh"]
            for k in carprofile.SECTIONS:
                if k in sc:
                    c["profile"][k] = round(sc[k], 3)
        cars.sort(key=lambda c: (c["eng"], c["pace"]))
        # the race as a whole, reliability in: its own number, never mixed into the order
        chance = {c["id"]: carscore.finish_chance(fails[c["id"]], ran[c["id"]]) for c in cars}
        deliv = carscore.delivery(views["out"][1], chance)
        for c in cars:
            c["finish"] = round(100 * chance[c["id"]]) if chance[c["id"]] is not None else None
            c["delivery"] = round(deliv[c["id"]]) if c["id"] in deliv else None
        for i, c in enumerate(sorted((c for c in cars if c["delivery"] is not None), key=lambda c: -deliv[c["id"]])):
            c.setdefault("ranks", {})["delivery"] = i + 1
        # the other orders, each its own gap and place
        other = {"lead": carscore.order(*views["lead"], sec)}
        for n, part in ((1, "first"), (2, "second")):
            other[part] = carscore.order(*carscore.half(*views["out"], n), sec)
            other[part + "Lead"] = carscore.order(*carscore.half(*views["lead"], n), sec)
        for name, got in other.items():
            have = sorted((c for c in cars if c["id"] in got), key=lambda c: got[c["id"]]["eng"])
            for i, c in enumerate(have):
                g = got[c["id"]]
                c.setdefault("views", {})[name] = {"eng": round(g["eng"], 3), "rank": i + 1, "quali": g["lap"] and round(g["lap"], 3),
                                                   "race": g["race"] and round(g["race"], 3)}
    else:
        # seasons without position data yet fall back to pace
        cars.sort(key=lambda c: c["pace"])
    for i, c in enumerate(cars):
        c["rank"] = i + 1
    # top speed: the fastest car's own figure, everyone else against it on the same weekends
    if cars:
        ref = {w["round"]: w["kmh"] for w in cars[0]["weeks"] if "kmh" in w}
        for c in cars:
            diffs = [w["kmh"] - ref[w["round"]] for w in c["weeks"] if "kmh" in w and w["round"] in ref]
            c["trap"] = round(trimmed(diffs), 1) if len(diffs) >= 3 else None
        if len(ref) >= 3:
            cars[0]["kmh"] = round(trimmed(list(ref.values())), 1)
        for c in cars:
            for w in c["weeks"]:
                w.pop("kmh", None)
    # profile ranks, 1 is best
    for key in carprofile.KEYS + ("wear", "stop"):
        val = (lambda c: c["profile"].get(key)) if key in carprofile.KEYS else (lambda c: c.get(key))
        have = [c for c in cars if val(c) is not None]
        # speeds: higher is better; times and gaps: lower is better
        higher = key in carprofile.KEYS and key not in carprofile.SECTIONS
        have.sort(key=lambda c: -val(c) if higher else val(c))
        for i, c in enumerate(have):
            c.setdefault("ranks", {})[key] = i + 1
    rank = {c["id"]: c["rank"] for c in cars}
    for c in cars:
        c["drivers"] = sorted({names.driver(d) for d in drivers_of[c["id"]] if (year, d) in both})

    # drivers
    weeks_of, team_count = defaultdict(int), defaultdict(lambda: defaultdict(int))
    start_gain, over, pens, flagged = defaultdict(list), defaultdict(list), defaultdict(int), defaultdict(list)
    finish, grid_obs = defaultdict(list), defaultdict(list)
    for w in ws:
        rd = w["rnd"]["round"]
        res = w["rnd"]["results"]
        team = {x["d"]: x["c"] for x in res}
        notes = control_notes(w["side"], res)
        for d, ms in notes.items():
            # a penalty is announced once, "10 SECOND TIME PENALTY FOR CAR 18 (STR) - ..."
            pens[d] += sum(1 for m in ms if PENALTY.search(m["text"]) and " FOR CAR" in m["text"].upper()
                           and "SERVED" not in m["text"].upper())
        for x in res:
            team_count[x["d"]][x["c"]] += 1
        try:
            laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rd}.json")["drivers"]
        except FileNotFoundError:
            laps = {}
        for x in res:
            if x.get("grid") and x["d"] in laps and laps[x["d"]]:
                start_gain[x["d"]].append((x["grid"], x["grid"] - laps[x["d"]][0][0]))
        if rd in cars_w:
            wk = cars_w[rd]
            mine = {}
            for x in res:
                key = (year, rd, x["d"])
                if key in race.inc and x["c"] in wk["car"]:
                    weeks_of[x["d"]] += 1
                    mine[x["d"]] = wk["car"][x["c"]] + race.drv.get((year, x["d"]), 0) + race.inc[key]
            # what was set aside on evidence: the radio, or a black and orange flag
            said = {"damage": "team radio: damage", "failure": "team radio: a failure", "orders": "team radio: team orders"}
            for d, fl in ((w["radio"] or {}).get("flags") or {}).items():
                for f in fl:
                    if d in team:
                        flagged[d].append({"round": rd, "race": w["rnd"].get("name", ""), "why": said[f["kind"]] + (
                            ", race left out" if f["kind"] != "orders" else f", laps from {f['lap']} left out"), "off": None})
            control = (w["side"] or {}).get("control", {}).get("race")
            orange = laptime.damaged(control)
            for d, from_lap in laptime.damaged(control, {str(x.get("no")): x["d"] for x in res}).items():
                if d in team and not any(f["round"] == rd and f["off"] is None for f in flagged[d]):
                    what = "black and orange flag" if d in orange else "collision"
                    flagged[d].append({"round": rd, "race": w["rnd"].get("name", ""),
                                       "why": f"{what}, laps from {from_lap} left out", "off": None})
            qpos = {q["d"]: q.get("pos") for q in w["rnd"].get("quali") or []}
            # qualifying against the car alone, the same way: rivals in quicker cars that day
            # against rivals who qualified ahead
            qcar = {c: quali["car"].get((year, rd, c)) for c in set(team.values())}
            for d, p in qpos.items():
                c = team.get(d)
                if p and c and qcar.get(c) is not None:
                    others = [(o, qcar.get(team.get(o))) for o in qpos if team.get(o) not in (None, c) and qpos[o]]
                    grid_obs[d].append((rd, sum(v is not None and v < qcar[c] for _, v in others),
                                        sum(qpos[o] < p for o, _ in others)))
            done = [x for x in res if str(x.get("text", "")).isdigit() and x["d"] in mine]
            # started ahead: a pit lane start (grid 0) is behind everyone
            slot = lambda x: x.get("grid") or 99
            ahead = lambda o, x: slot(o) < slot(x)
            for x in done:
                g, qp = x.get("grid"), qpos.get(x["d"])
                rivals = [o for o in done if o["c"] != x["c"]]
                did = sum(int(o["text"]) < int(x["text"]) for o in rivals)
                if not (g == 0 or (g and qp and g - qp >= 3)):
                    should = sum(mine[o["d"]] < mine[x["d"]] for o in rivals)
                    over[x["d"]].append(should - did)
                # the result against the car alone: rivals in quicker cars, rivals who finished ahead,
                # judged from where he actually started, so a grid penalty or pit lane start counts too
                car = wk["car"][x["c"]]
                finish[x["d"]].append((rd, sum(wk["car"][o["c"]] < car for o in rivals), did,
                                       sum(ahead(o, x) for o in rivals)))
            # a retirement the driver caused himself counts, behind every rival who finished: race
            # control named him in a collision as he stopped and the stewards penalised him for it
            for x in res:
                if (x["c"] in wk["car"] and not str(x.get("text", "")).isdigit()
                        and x.get("status") not in ("Did not start", "Disqualified", "Withdrew")
                        and caused(control, x, x.get("laps") or 0)):
                    rivals = [o for o in done if o["c"] != x["c"]]
                    finish[x["d"]].append((rd, sum(wk["car"][o["c"]] < wk["car"][x["c"]] for o in rivals), len(rivals),
                                           sum(ahead(o, x) for o in rivals)))
    # starts against the usual for that grid slot: from the front there's nowhere to gain
    gains = [g for v in start_gain.values() for g in v]
    def usual(slot):
        near = [n for g, n in gains if abs(g - slot) <= 1]
        return statistics.mean(near) if near else 0.0
    starts = {d: statistics.mean(n - usual(g) for g, n in v) for d, v in start_gain.items() if len(v) >= 4}
    rows = []
    for (y, d), (v, var) in both.items():
        if y != year or weeks_of[d] < MIN_WEEKS:
            continue
        c = max(team_count[d], key=team_count[d].get)
        lo, hi = v - Z80 * var ** 0.5, v + Z80 * var ** 0.5
        grade = lambda x: max(1, min(99, round(100 * phi(-x / spread))))
        qv = quali["drv"].get((y, d))
        rows.append({"id": d, "name": names.driver(d), "teamId": c, "team": names.team(c), "carRank": rank.get(c),
                     "weeks": weeks_of[d],
                     "pace": round(-sec(v), 3), "low": round(-sec(hi), 3), "high": round(-sec(lo), 3),
                     "grade": grade(v), "gradeLow": grade(hi), "gradeHigh": grade(lo),
                     "quali": round(-sec(qv), 3) if qv is not None else None,
                     "race": round(-sec(race.drv[(y, d)]), 3),
                     "start": round(starts[d], 2) if d in starts else None,
                     "over": round(statistics.mean(over[d]), 2) if len(over[d]) >= 4 else None,
                     "penalties": pens[d],
                     **wet_of(race, d, sec),
                     **tyres_of(race, d, sec),
                     "flagged": sorted(flagged[d], key=lambda f: f["round"])})
    # the grade: results against the car only, never against the teammate (grades())
    got = grades(finish, grid_obs, {r["id"] for r in rows})
    comb = {}
    for r in rows:
        g = got[r["id"]]
        comb[r["id"]] = g["z"]
        r.update({k: g[k] for k in ("grade", "gradeLow", "gradeHigh", "results", "grid", "placeLow", "placeHigh")})
    rows.sort(key=lambda r: -comb[r["id"]])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        if r["carRank"]:
            # two drivers to a car: the 3rd best car should give about the 5th or 6th best driver
            r["beat"] = round(2 * r["carRank"] - 0.5 - r["rank"])
    model = {"lapScatter": round(sec(race.sigma2 ** 0.5), 3), "weekendSwing": round(sec(race.tau2 ** 0.5), 3),
             "yearToYear": round(sec(race.omega2 ** 0.5), 3), "driverSpread": round(sec(spread), 3),
             "traffic": [round(sec(race.traffic[1]), 3), round(sec(race.traffic[2]), 3)],
             "tails": {"laps": race.nu_lap, "weekends": race.nu_week},
             "wetSpread": round(sec(race.wet2 ** 0.5), 3), "wetRaces": sum(1 for wk in race.weeks if wk["wet"])}
    return {"year": year, "method": "model", "races": len(ws), "lap": round(lap, 1), "cars": cars, "drivers": rows,
            "model": model}


def fingerprint(weeks):
    h = hashlib.sha256()
    # a change to the model itself counts as new input too
    here = Path(__file__).resolve().parent
    for name in ("laptime.py", "ratings.py", "carprofile.py", "sections.py", "carscore.py"):
        h.update((here / name).read_bytes())
    for w in weeks:
        h.update(json.dumps([w["year"], w["rnd"]["round"], len(w["laps"]), sorted(w["quali"].items()),
                             [(x["d"], x.get("text")) for x in w["rnd"]["results"]], bool(w["side"]),
                             sum("p" in tr for tr in (w["side"] or {}).get("traces", {}).values()),
                             (w["radio"] or {}).get("flags")]).encode())
    return h.hexdigest()


def build(seasons, names, out):
    weeks = collect(seasons)
    folder = out / "ratings"
    if not any(w["laps"] for w in weeks):
        return False
    stamp = fingerprint(weeks)
    try:
        if store.read_json(folder / "state.json").get("inputs") == stamp:
            return False
    except FileNotFoundError:
        pass
    race, quali = fit_all(weeks, debuts(seasons))
    both = combine(race, quali)
    spread = statistics.pstdev(v for v, _ in both.values()) or 0.1
    changed, years = False, []
    for y in sorted({w["year"] for w in weeks}):
        page = season_page(y, weeks, race, quali, both, names, spread)
        if page and page["drivers"]:
            changed |= store.write_json(folder / f"{y}.json", page)
            years.append(y)
    changed |= store.write_json(folder / "index.json", {"years": sorted(years, reverse=True)})
    # seasons that aren't rated any more go
    for f in folder.glob("*.json"):
        if f.stem not in {str(y) for y in years} | {"index", "state"}:
            f.unlink()
            changed = True
    store.write_json(folder / "state.json", {"inputs": stamp})
    return changed
