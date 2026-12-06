"""How fast each car is with the driver and the track taken out, 2023 on.

One number per car a season, in seconds a lap behind the best car:

  one lap   every driver's fastest qualifying lap, cut into straights and low, medium and
            high speed corners (sections.py), with three things taken off first
              the session  a lap from Q1 ran on a slower track than one from Q3, so it's
                           moved to Q3 by how much the same drivers found from one session
                           to the next that day
              the driver   the driver's own qualifying level (laptime.py) comes off, so the
                           car is read as if the field's average driver had it
              bad laps     a lap that doesn't match the official times (deleted) is dropped,
                           and a weekend where the track changed too much between sessions
                           (rain, red flags) is left out
            then every lap is one reading of car + weekend, fitted over the season with a
            heavy-tailed spread, so a missing car never moves anyone else's number and a
            scrappy lap barely counts
  tyres     each car's extra tyre wear from the race model, turned into the average time it
            costs a lap over that race's typical stint

The range comes from refitting on the season's weekends drawn again at random.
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


def rows_of(weeks, kind=None):
    """(weekend, car, % of that weekend's typical lap) for the whole lap or one kind"""
    out = []
    for k, (team, reads) in weeks.items():
        tot = {d: sum(p.values()) for d, p in reads.items()}
        ref = statistics.median(tot.values())
        for d, p in reads.items():
            if kind is None:
                out.append((k, team[d], 100 * math.log(tot[d] / ref)))
            elif kind in p:
                out.append((k, team[d], 100 * p[kind] / ref))
    return out


def season(weeks, wear, sec, seed=7):
    """weeks: round -> (driver -> car, readings); wear: car -> % a lap lost to tyres over a
    stint. Returns car -> {eng, low, high, lap, tyres, s_<kind>} in seconds."""
    if len(weeks) < 3:
        return {}
    lap = two_way(rows_of(weeks))
    score = {c: v + wear.get(c, 0.0) for c, v in lap.items()}
    best = min(score, key=score.get)
    out = {c: {"eng": sec(v - score[best]), "lap": sec(lap[c] - min(lap.values())),
               "tyres": sec(wear.get(c, 0.0) - min(wear.get(x, 0.0) for x in lap))} for c, v in score.items()}
    for kind in sections.KINDS:
        part = two_way(rows_of(weeks, kind))
        if part:
            top = min(part.values())
            for c, v in part.items():
                out[c]["s_" + kind] = sec(v - top)
    # the range: the season's weekends drawn again, the gap to the same leader each time
    rnd = random.Random(seed)
    keys = sorted(weeks)
    draws = defaultdict(list)
    for _ in range(DRAWS):
        pick = [rnd.choice(keys) for _ in keys]
        sample = {}
        for i, k in enumerate(pick):
            sample[(i, k)] = weeks[k]
        got = two_way(rows_of(sample), rounds=15)
        if best not in got:
            continue
        for c, v in got.items():
            draws[c].append(sec(v + wear.get(c, 0.0) - got[best] - wear.get(best, 0.0)))
    for c, v in draws.items():
        if c in out and len(v) >= DRAWS // 2:
            v.sort()
            out[c]["low"] = v[int(Z_LOW * len(v))]
            out[c]["high"] = v[int(Z_HIGH * len(v)) - 1]
    return out
