"""How fast each car is with the driver and the track taken out, 2023 on.

One number per car a season, in seconds a lap behind the best car, built from two readings
of every weekend:

  race      every clean race lap (laptime.py): the car's pace at a typical point of a stint,
            so its tyre wear is in it, plus what its driver did that weekend
  one lap   every driver's fastest qualifying lap, cut into straights and low, medium and
            high speed corners (sections.py), with the session moved to Q3 by how much the
            same drivers found from one session to the next, deleted laps dropped, and a
            weekend where the track changed too much between sessions (rain, red flags)
            left out

From each one the driver's own level comes off (race and qualifying joined, ratings.py), so
the car reads as if the field's average driver had it. Then only the team's quicker car
counts that weekend: a team can run its second car on older parts or a worse strategy, and
that's no measure of what the car can do. Every reading is one value of car + weekend,
fitted over the season with a heavy-tailed spread, so a missing car never moves anyone else
and a scrappy weekend barely counts. A race is fifty-odd laps and the grid is one, so the
race counts twice as much as the lap.

Next to it the same order with the lead driver left in (the car as it really raced), and
both again over each half of the season, since cars change a lot through a year.
The range, of the gap and of the place, comes from refitting on the season's weekends drawn
again at random. Reliability never goes into the order: it's a second number, the race as a
whole (delivery), where a car that keeps breaking loses to a slower one that finishes.
"""
import math
import random
import statistics
from collections import defaultdict

import laptime
import sections

NU = 4              # heavy tails for the one-lap readings
SHIFT_MAX = 1.5     # % the track may change between sessions before a weekend is left out
DRAWS = 300
RACE_WEIGHT = 2     # the race against the one lap
Z_LOW, Z_HIGH = 0.1, 0.9


def session_of(lap, q):
    """which qualifying session a lap time is from, matched to the official times"""
    for k in ("q3", "q2", "q1"):
        t = laptime.secs(q.get(k))
        if t and abs(t - lap) < 0.02:
            return k
    return None


def shifts(quali):
    """% the track moved from Q1 to Q2 and Q2 to Q3, from drivers who set a time in both.
    For Q1 to Q2 the drivers out in Q2 are used when there are enough, since they pushed in
    both; the top teams often cruise through Q1"""
    def moved(a, b, rows):
        v = [100 * math.log(laptime.secs(q[b]) / laptime.secs(q[a])) for q in rows
             if laptime.secs(q.get(a)) and laptime.secs(q.get(b))]
        return statistics.median(v) if len(v) >= 4 else None
    out_q2 = [q for q in quali if q.get("q2") and not q.get("q3")]
    e12 = moved("q1", "q2", out_q2 if len(out_q2) >= 4 else quali)
    e23 = moved("q2", "q3", quali)
    return e12, e23


def readings(traces, quali, team, drv):
    """driver -> {kind: seconds} for one weekend, moved to Q3 and with the driver taken off;
    None for a weekend that can't be read fairly"""
    if not traces or not quali:
        return None
    e12, e23 = shifts(quali)
    if e23 is None or any(e is not None and abs(e) > SHIFT_MAX for e in (e12, e23)):
        return None
    to_q3 = {"q3": 0.0, "q2": e23, "q1": e23 + (e12 or 0.0)}
    q_of = {q["d"]: q for q in quali}
    out = {}
    for d, parts in sections.by_driver(traces, team).items():
        if d not in q_of:
            continue
        k = session_of(traces[d]["lap"], q_of[d])
        if k is None:
            continue
        f = math.exp((to_q3[k] - drv.get(d, 0.0)) / 100)
        out[d] = {kind: v * f for kind, v in parts.items()}
    return out if len(out) >= 10 else None


def two_way(rows, rounds=40):
    """rows of (weekend, car, y): y = car + weekend + t noise. Returns car levels."""
    cars = sorted({c for _, c, _ in rows})
    car, wk = {c: 0.0 for c in cars}, defaultdict(float)
    w = [1.0] * len(rows)
    scale2 = 0.05
    for _ in range(rounds):
        num, den = defaultdict(float), defaultdict(float)
        for (k, c, y), wi in zip(rows, w):
            num[k] += wi * (y - car[c])
            den[k] += wi
        wk = {k: num[k] / den[k] for k in num}
        num, den = defaultdict(float), defaultdict(float)
        for (k, c, y), wi in zip(rows, w):
            num[c] += wi * (y - wk[k])
            den[c] += wi
        car = {c: num[c] / den[c] for c in cars}
        res = [y - car[c] - wk[k] for k, c, y in rows]
        w = [laptime.t_weight(r, scale2, NU) for r in res]
        scale2 = max(sum(wi * r * r for wi, r in zip(w, res)) / len(res), 1e-4)
    return car


def lead(rows):
    """the quicker of a team's cars each weekend"""
    best = {}
    for k, c, y in rows:
        if (k, c) not in best or y < best[(k, c)]:
            best[(k, c)] = y
    return [(k, c, y) for (k, c), y in best.items()]


def rows_of(weeks, kind=None):
    """(weekend, car, % of that weekend's typical lap) for the whole lap or one kind, the
    team's quicker car only"""
    out = []
    for k, (team, reads) in weeks.items():
        tot = {d: sum(p.values()) for d, p in reads.items()}
        ref = statistics.median(tot.values())
        for d, p in reads.items():
            if kind is None:
                out.append((k, team[d], 100 * math.log(tot[d] / ref)))
            elif kind in p:
                out.append((k, team[d], 100 * p[kind] / ref))
    return lead(out)


def race_rows(race):
    """race: round -> {driver: (car, % of the race's typical lap)}"""
    return lead([(k, c, y) for k, got in race.items() for c, y in got.values()])


def joint(weeks, race, rounds=40):
    """car -> (score, one lap, race) in % of a lap; a car with no race reading keeps its lap"""
    lap = two_way(rows_of(weeks), rounds) if weeks else {}
    run = two_way(race_rows(race), rounds) if race else {}
    out = {}
    for c in set(lap) | set(run):
        if c in lap and c in run:
            out[c] = ((lap[c] + RACE_WEIGHT * run[c]) / (1 + RACE_WEIGHT), lap[c], run[c])
        else:
            v = lap.get(c, run.get(c))
            out[c] = (v, lap.get(c), run.get(c))
    return out


def order(weeks, race, sec):
    """car -> {eng, lap, race} in seconds behind the best car, nothing if too few weekends"""
    if len(set(weeks) | set(race)) < 3:
        return {}
    got = joint(weeks, race)
    gap = lambda i: {c: v[i] - min(x[i] for x in got.values() if x[i] is not None) for c, v in got.items() if v[i] is not None}
    eng, lap, run = gap(0), gap(1), gap(2)
    return {c: {"eng": sec(eng[c]), "lap": sec(lap[c]) if c in lap else None, "race": sec(run[c]) if c in run else None}
            for c in got}


def season(weeks, race, sec, seed=7):
    """weeks: round -> (driver -> car, one-lap readings); race: round -> {driver: (car, %)}.
    Returns car -> {eng, lap, race, low, high, s_<kind>} in seconds behind the best car."""
    out = order(weeks, race, sec)
    if not out:
        return {}
    best = min(out, key=lambda c: out[c]["eng"])
    for kind in sections.KINDS:
        part = two_way(rows_of(weeks, kind)) if weeks else {}
        if part:
            top = min(part.values())
            for c, v in part.items():
                if c in out:
                    out[c]["s_" + kind] = sec(v - top)
    # the range: the season's weekends drawn again, the gap to the same leader each time
    rnd = random.Random(seed)
    keys = sorted(set(weeks) | set(race))
    draws, places = defaultdict(list), defaultdict(list)
    for _ in range(DRAWS):
        pick = [rnd.choice(keys) for _ in keys]
        wk = {(i, k): weeks[k] for i, k in enumerate(pick) if k in weeks}
        rc = {(i, k): race[k] for i, k in enumerate(pick) if k in race}
        got = joint(wk, rc, rounds=15)
        if best not in got:
            continue
        for c, v in got.items():
            draws[c].append(sec(v[0] - got[best][0]))
        # where each car would place in this draw, for a range of places
        for i, c in enumerate(sorted((c for c in got if c in out), key=lambda c: got[c][0])):
            places[c].append(i + 1)
    for c, v in draws.items():
        if c in out and len(v) >= DRAWS // 2:
            v.sort()
            out[c]["low"] = v[int(Z_LOW * len(v))]
            out[c]["high"] = v[int(Z_HIGH * len(v)) - 1]
            p = sorted(places[c])
            out[c]["placeLow"], out[c]["placeHigh"] = p[int(Z_LOW * len(p))], p[int(Z_HIGH * len(p)) - 1]
    return out


def finish_chance(failures, distance):
    """the chance of a race distance with no technical failure, from failures per race distance
    run; half a failure is added so a car that never broke isn't called certain to finish"""
    if distance <= 0:
        return None
    return math.exp(-(failures + 0.5) / distance)


def delivery(race, finish):
    """the race as a whole against every other car: a car that finishes beats one that doesn't,
    two that finish are settled by how often the first was quicker on the same weekends, two
    that don't count as half. 100 beats everyone every time, 50 is the middle of the field.
    race: round -> {driver: (car, %)} with the driver taken out; finish: car -> chance."""
    by = defaultdict(dict)
    for k, c, y in race_rows(race):
        by[c][k] = y
    out = {}
    for a in by:
        if finish.get(a) is None:
            continue
        vs = []
        for b in by:
            if b == a or finish.get(b) is None:
                continue
            both = set(by[a]) & set(by[b])
            if len(both) < 3:
                continue
            quick = sum((by[a][k] < by[b][k]) + 0.5 * (by[a][k] == by[b][k]) for k in both) / len(both)
            pa, pb = finish[a], finish[b]
            vs.append(pa * pb * quick + pa * (1 - pb) + 0.5 * (1 - pa) * (1 - pb))
        if vs:
            out[a] = 100 * statistics.mean(vs)
    return out


def half(weeks, race, which):
    """the same readings over the first or second half of the season's rounds"""
    ks = sorted(set(weeks) | set(race))
    keep = set(ks[:(len(ks) + 1) // 2] if which == 1 else ks[(len(ks) + 1) // 2:])
    return {k: v for k, v in weeks.items() if k in keep}, {k: v for k, v in race.items() if k in keep}
