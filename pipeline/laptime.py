"""Car and driver pace from every lap, 2023 on: one model, fitted at once.

A clean racing lap, in % of that weekend's typical lap, is read as

    lap = car(weekend) + driver(season) + fuel + tyres + traffic + incident + noise

  car       one value per car per weekend, so a car that suits a track, or an upgrade, is
            the car's and never the driver's
  driver    one value per driver per season, allowed to move from one season to the next
            by as much as drivers really do (estimated, not set)
  fuel      a straight line in lap number for each weekend, which also takes in the track
            rubbering in
  tyres     a fixed step for each compound and a cost per lap of tyre age, per compound,
            plus how much harder each car is on its tyres
  traffic   what running within one or two seconds of the car ahead costs, from the gaps
            at each line
  incident  a weekend where a driver runs off their usual level against their teammate:
            damage, a failure, team orders. Drawn from a heavy-tailed (Student t) spread,
            so a big one is put down to something outside the driver's season level
            rather than dragging it, and a lap after a black and orange flag isn't used
  noise     lap to lap scatter, also heavy-tailed, so one bad lap barely counts

Qualifying is the same idea with one reading per driver per weekend: the gap to the
quickest lap of the last session they set a time in.

Everything is solved by backfitting with the t spreads turned into weights (the EM way of
fitting a t model), and every spread (lap scatter, incident size, how much a driver moves
year to year, how far drivers sit apart) is re-estimated from the data each time. The
drivers are solved all at once as one linear system with each car taken out exactly, and
how sure each one is comes from the inverse of that system, so two teammates with few
links to anyone else show a wide range. The only
fixed numbers are the t degrees of freedom, picked by the held-out test in rating_study.py.
Drivers of a season average zero, so a car's number is its pace with the field's average
driver, and a driver's is their pace over that average in the same car.
"""
import math
import re
import statistics
from collections import defaultdict

import openf1
import store

FIRST = 2023
NU_LAP = 8          # lap scatter, t degrees of freedom, picked by the held-out test
NU_WEEK = 8         # weekend incidents, same
NU_QUALI = 4        # qualifying readings, picked the same way
ROUNDS = 30
VALID = 1.07        # slower than this on a driver's own best green lap isn't racing
WET = {"INTERMEDIATE", "WET"}


def secs(t):
    if not t:
        return None
    try:
        m, s = t.split(":") if ":" in t else ("0", t)
        return int(m) * 60 + float(s)
    except ValueError:
        return None


def quali_gaps(rnd):
    """driver -> % off the quickest lap of the last session they set a time in"""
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
                out[q["d"]] = 100 * math.log(t / fastest[k])
                break
    return out


CARS = re.compile(r"\b(\d{1,2}) \([A-Z]{3}\)")


def damaged(control, numbers=None):
    """driver -> first lap their car may have been hurt: the black and orange flag, or a
    collision race control named them in (numbers: car number -> driver)"""
    out = {}
    for m in control or []:
        text = m["text"].upper()
        if not m.get("lap"):
            continue
        if m.get("d") and "BLACK AND ORANGE" in text:
            out[m["d"]] = min(out.get(m["d"], m["lap"]), m["lap"])
        elif numbers and "COLLISION" in text and "NO FURTHER" not in text:
            for n in CARS.findall(m["text"]):
                if n in numbers:
                    d = numbers[n]
                    out[d] = min(out.get(d, m["lap"]), m["lap"])
    return out


def race_laps(year, rnd, trackside=None, radio=None):
    """every clean racing lap of one race as (driver, team, lap, y, compound, tyre age, traffic),
    and the race's typical lap in seconds that y is measured against"""
    try:
        laps = store.read_json(store.ROOT / "laps" / str(year) / f"{rnd['round']}.json")
        tyres = store.read_json(store.ROOT / "openf1" / str(year) / f"{rnd['round']}.json")
    except FileNotFoundError:
        return [], None
    team = {x["d"]: x["c"] for x in rnd["results"]}
    pits = defaultdict(set)
    for p in laps.get("pits") or []:
        pits[p[0]].update({p[1], p[1] + 1})
    neutral = set()
    for kind, a, b in tyres.get("periods") or []:
        neutral.update(range(a, b + 2))
    hurt = damaged((trackside or {}).get("control", {}).get("race"), {str(x.get("no")): x["d"] for x in rnd["results"]})
    # what the team radio said: damage or a failure takes the whole race, an order the laps after it
    for d, flags in ((radio or {}).get("flags") or {}).items():
        for f in flags:
            lap = 2 if f["kind"] in ("damage", "failure") else (f["lap"] or 2)
            hurt[d] = min(hurt.get(d, lap), lap)
    # where everyone was at each line, for the gap to the car ahead
    total, at = {}, defaultdict(dict)
    for d, rows in laps["drivers"].items():
        t = 0
        for n, (pos, ms) in enumerate(rows, 1):
            if not ms:
                break
            t += ms
            at[n][d] = (pos, t)
    out = []
    for d, rows in laps["drivers"].items():
        if d not in team:
            continue
        stops = sorted(p[1] for p in laps.get("pits") or [] if p[0] == d)
        stints = openf1.reconcile(tyres.get("stints", {}).get(d, []), stops)
        comp = {}
        for a, b, c, age in stints:
            for n in range(a, b + 1):
                comp[n] = (c, (age or 0) + n - a)
        times = {n: ms / 1000 for n, (_, ms) in enumerate(rows, 1)
                 if ms and n > 1 and n not in pits[d] and n not in neutral}
        if len(times) < 5:
            continue
        # wet and dry laps each held against their own best, or a wet spell would all go
        best = {}
        for n, t in times.items():
            if n in comp:
                kind = comp[n][0] in WET
                best[kind] = min(best.get(kind, t), t)
        for n, t in times.items():
            if n not in comp or comp[n][0] == "UNKNOWN" or t > best[comp[n][0] in WET] * VALID:
                continue
            if d in hurt and n >= hurt[d]:
                continue
            # a lap spent letting the leaders by under blue flags says nothing about pace
            if lapped(d, n, at):
                continue
            pos, gone = at[n - 1].get(d, (None, None))
            gap = None
            if pos and pos > 1:
                ahead = [v for v in at[n - 1].values() if v[0] == pos - 1]
                if ahead:
                    gap = (gone - ahead[0][1]) / 1000
            traffic = 0 if gap is None or gap >= 2 else (1 if gap < 1 else 2)
            out.append((d, team[d], n, t, comp[n][0], comp[n][1], traffic))
    if not out:
        return [], None
    typical = statistics.median(x[3] for x in out)
    return [(d, c, n, 100 * math.log(t / typical), k, age, tr) for d, c, n, t, k, age, tr in out], typical


def solve(a, b):
    """small dense linear system, Gaussian elimination with partial pivoting"""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        if abs(m[p][i]) < 1e-12:
            continue
        m[i], m[p] = m[p], m[i]
        for r in range(i + 1, n):
            f = m[r][i] / m[i][i]
            if f:
                for c in range(i, n + 1):
                    m[r][c] -= f * m[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        if abs(m[i][i]) < 1e-12:
            continue
        x[i] = (m[i][n] - sum(m[i][c] * x[c] for c in range(i + 1, n))) / m[i][i]
    return x


def invert(a):
    """inverse of a small dense matrix, Gauss-Jordan"""
    n = len(a)
    m = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        piv = m[i][i] or 1e-12
        m[i] = [v / piv for v in m[i]]
        for r in range(n):
            if r != i and m[r][i]:
                f = m[r][i]
                m[r] = [a_ - f * b_ for a_, b_ in zip(m[r], m[i])]
    return [row[n:] for row in m]


def lapped(d, n, at, margin=1500):
    """d was caught by a car a lap up on its lap n: one crossed the line for the n+1th time
    between d's last two crossings, or right behind it"""
    start = at[n - 1].get(d, (None, None))[1]
    end = at[n].get(d, (None, None))[1]
    if start is None or end is None:
        return False
    return any(start < t <= end + margin for e, (_, t) in at.get(n + 1, {}).items() if e != d)


def drivers_exact(groups, omega2, spread2, prior=None):
    """every driver season at once. groups are the readings that share a car on one weekend,
    each a list of (driver season, reading, precision); the car is taken out of each group
    exactly, so only the gaps between teammates speak. Seasons of the same driver are tied
    by the walk, and every season is held loosely to the field, a debut season to where
    debuts usually sit (prior: driver season -> that mean). Returns each level and how
    sure it is, the latter from the inverse, so a pair with few links to anyone else shows it."""
    keys = sorted({k for g in groups for k, _, _ in g})
    at = {k: i for i, k in enumerate(keys)}
    n = len(keys)
    a = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for g in groups:
        tot = sum(p for _, _, p in g)
        mean = sum(p * m for _, m, p in g) / tot
        for k, m, p in g:
            i = at[k]
            b[i] += p * (m - mean)
            for k2, _, p2 in g:
                a[i][at[k2]] -= p * p2 / tot
            a[i][i] += p
    for (y, d), i in at.items():
        a[i][i] += 1 / spread2
        b[i] += (prior or {}).get((y, d), 0.0) / spread2
        if (y - 1, d) in at:
            j = at[(y - 1, d)]
            a[i][i] += 1 / omega2
            a[j][j] += 1 / omega2
            a[i][j] -= 1 / omega2
            a[j][i] -= 1 / omega2
    inv = invert(a)
    x = [sum(inv[i][j] * b[j] for j in range(n)) for i in range(n)]
    return {k: x[at[k]] for k in keys}, {k: inv[at[k]][at[k]] for k in keys}


def t_weight(r, scale2, nu):
    return (nu + 1) / (nu + r * r / scale2)


class Model:
    """the race model; data is a list of weekends, each a list of laps from race_laps,
    keyed (year, round)"""

    def __init__(self, weekends, nu_lap=NU_LAP, nu_week=NU_WEEK, start=None, debuts=()):
        self.nu_lap, self.nu_week = nu_lap, nu_week
        # driver seasons that are a debut: they start from where debuts sit, not the field
        self.debuts, self.mu_debut = set(debuts), 0.0
        self.weeks = []
        for (year, rnd), laps in weekends:
            if len(laps) < 100:
                continue
            cars = sorted({x[1] for x in laps})
            comps = sorted({x[4] for x in laps})
            mid = statistics.mean(x[2] for x in laps)
            wet = sorted({x[2] for x in laps if x[4] in WET})
            self.weeks.append({"key": (year, rnd), "laps": laps, "cars": cars, "comps": comps, "mid": mid,
                               "wet": wet, "w": [1.0] * len(laps)})
        self.drv = defaultdict(float)          # (year, driver)
        self.inc = defaultdict(float)          # (year, round, driver)
        self.inc_u = defaultdict(lambda: 1.0)
        self.traffic = [0.0, 0.0, 0.0]
        self.wetskill = defaultdict(float)     # driver, over every season: pace on a wet track
        self.wet_var, self.wet_n = {}, {}
        self.wet2 = 0.01
        self.sigma2, self.tau2, self.omega2, self.spread2 = 0.04, 0.01, 0.01, 0.04
        if start is not None:
            # a refit on resampled weekends starts from the full fit, so it settles quickly
            self.drv.update(start.drv)
            self.traffic = list(start.traffic)
            self.sigma2, self.tau2, self.omega2, self.spread2 = start.sigma2, start.tau2, start.omega2, start.spread2

    def fixed(self, wk, r):
        """per weekend: car steps, fuel line, compound steps and wear, each car's extra wear"""
        cars, comps = wk["cars"], wk["comps"]
        ci = {c: i for i, c in enumerate(cars)}
        ki = {k: i for i, k in enumerate(comps)}
        nc, nk = len(cars), len(comps)
        li = {n: i for i, n in enumerate(wk["wet"])}
        nl = len(li)
        # columns: car steps | fuel | compound steps (first is 0) | wear per compound | extra wear per car
        # then, if it rained: a step for each wet lap (the track changes lap to lap as it dries)
        # and each car's step on a wet track, so the wet is compared car against car on the same lap
        base = nc + 1 + (nk - 1) + nk + nc
        size = base + (nl + nc if nl else 0)
        a = [[0.0] * size for _ in range(size)]
        b = [0.0] * size
        for x, res, w in zip(wk["laps"], r, wk["w"]):
            d, c, n, y, k, age, tr = x
            cols = [(ci[c], 1.0), (nc, n - wk["mid"])]
            if ki[k]:
                cols.append((nc + ki[k], 1.0))
            cols.append((nc + nk + ki[k], age))
            cols.append((nc + 2 * nk + ci[c], age))
            if k in WET:
                cols += [(base + li[n], 1.0), (base + nl + ci[c], 1.0)]
            for i, vi in cols:
                b[i] += w * vi * res
                for j, vj in cols:
                    a[i][j] += w * vi * vj
        # extra wear per car is a spread around the compound's own, so it's held to sum to zero
        for i in range(nc + 2 * nk, base):
            a[i][i] += 50.0
        # both left free: a car that's quick in the wet is the car's, so a driver's wet number
        # only ever comes from beating whoever drove the same car on the same laps
        for i in range(base, size):
            a[i][i] += 1e-6
        x = solve(a, b)
        car = {c: x[ci[c]] for c in cars}
        fuel = x[nc]
        step = {k: (x[nc + ki[k]] if ki[k] else 0.0) for k in comps}
        wear = {k: x[nc + nk + ki[k]] for k in comps}
        extra = {c: x[nc + 2 * nk + ci[c]] for c in cars}
        wk["lapstep"] = {n: x[base + li[n]] for n in li}
        wk["carwet"] = {c: x[base + nl + ci[c]] for c in cars} if nl else {}
        return car, fuel, step, wear, extra

    def wet_of(self, x):
        return self.wetskill[x[0]] if x[4] in WET else 0.0

    def pieces(self, wk):
        """each lap's fixed part, traffic, driver and incident, as plain lists"""
        y0, rd = wk["key"]
        car, fuel, step, wear, extra, mid = wk["car"], wk["fuel"], wk["step"], wk["wear"], wk["extra"], wk["mid"]
        fx, tr, dv, ic = [], [], [], []
        lapstep, carwet = wk.get("lapstep", {}), wk.get("carwet", {})
        for d, c, n, y, k, age, t in wk["laps"]:
            f = car[c] + fuel * (n - mid) + step[k] + (wear[k] + extra[c]) * age
            if k in WET:
                f += lapstep.get(n, 0.0) + carwet.get(c, 0.0)
            fx.append(f)
            tr.append(self.traffic[t])
            dv.append(self.drv[(y0, d)] + (self.wetskill[d] if k in WET else 0.0))
            ic.append(self.inc[(y0, rd, d)])
        return fx, tr, dv, ic

    def fit(self, rounds=ROUNDS, tol=1e-3):
        for wk in self.weeks:
            wk.update({"car": {c: 0.0 for c in wk["cars"]}, "fuel": 0.0, "step": {k: 0.0 for k in wk["comps"]},
                       "wear": {k: 0.0 for k in wk["comps"]}, "extra": {c: 0.0 for c in wk["cars"]}})
        seasons = {(wk["key"][0], x[0]) for wk in self.weeks for x in wk["laps"]}
        for it in range(rounds):
            before = dict(self.drv)
            # weekend fixed parts, then traffic pooled over every lap
            num, den = [0.0] * 3, [0.0] * 3
            for wk in self.weeks:
                _, tr, dv, ic = self.pieces(wk)
                r = [x[3] - a - b_ - c_ for x, a, b_, c_ in zip(wk["laps"], tr, dv, ic)]
                wk["car"], wk["fuel"], wk["step"], wk["wear"], wk["extra"] = self.fixed(wk, r)
                fx, _, _, _ = self.pieces(wk)
                wk["fx"] = fx
                for x, a, b_, c_, w in zip(wk["laps"], fx, dv, ic, wk["w"]):
                    num[x[6]] += w * (x[3] - a - b_ - c_)
                    den[x[6]] += w
            self.traffic = [0.0] + [num[i] / den[i] if den[i] else 0.0 for i in (1, 2)]
            # each driver's weekend: the laps' mean with everything but the car taken off
            week = defaultdict(lambda: [0.0, 0.0])
            for wk in self.weeks:
                y0, rd = wk["key"]
                traffic, car = self.traffic, wk["car"]
                for x, a, w in zip(wk["laps"], wk["fx"], wk["w"]):
                    s = week[(y0, rd, x[0])]
                    s[0] += w * (x[3] - a + car[x[1]] - traffic[x[6]] - self.wet_of(x))
                    s[1] += w
            team_of = {}
            for wk in self.weeks:
                y0, rd = wk["key"]
                for x in wk["laps"]:
                    team_of[(y0, rd, x[0])] = x[1]
            # drivers: every weekend is one reading of the season level, its spread is the lap
            # scatter left in the mean plus the incident spread (wider for a weekend that
            # already looks like an incident); solved together, teammates against each other
            groups = defaultdict(list)
            for (y0, rd, d), (sw, w) in week.items():
                var = self.sigma2 / w + self.tau2 / self.inc_u[(y0, rd, d)]
                groups[(y0, rd, team_of[(y0, rd, d)])].append(((y0, d), sw / w, 1 / var))
            drv, self.drv_var = drivers_exact(list(groups.values()), self.omega2, self.spread2,
                                              {k: self.mu_debut for k in self.debuts})
            self.drv.update(drv)
            per = {k: True for k in drv}
            # each car given its drivers, the laps' own weight deciding
            for wk in self.weeks:
                y0, rd = wk["key"]
                num, den = defaultdict(float), defaultdict(float)
                for (yy, r_, d), (sw, w) in ((k, week[k]) for k in week if k[0] == y0 and k[1] == rd):
                    c = team_of[(yy, r_, d)]
                    num[c] += sw - w * (self.drv[(y0, d)] + self.inc[(y0, rd, d)])
                    den[c] += w
                new = {c: num[c] / den[c] for c in den}
                wk["fx"] = [a - wk["car"][x[1]] + new.get(x[1], wk["car"][x[1]]) for x, a in zip(wk["laps"], wk["fx"])]
                wk["car"].update(new)
            # drivers of each season average zero, the cars take the rest
            for y0 in {k[0] for k in per}:
                m = statistics.mean(self.drv[k] for k in per if k[0] == y0)
                for k in per:
                    if k[0] == y0:
                        self.drv[k] -= m
                for wk in self.weeks:
                    if wk["key"][0] == y0:
                        wk["car"] = {c: v + m for c, v in wk["car"].items()}
                        wk["fx"] = [a + m for a in wk["fx"]]
            # incidents given the season level
            self.inc_var = {}
            cars = {wk["key"]: wk["car"] for wk in self.weeks}
            for (y0, rd, d), (sw, w) in week.items():
                key = (y0, rd, d)
                prec = w / self.sigma2 + self.inc_u[key] / self.tau2
                off = sw - w * (self.drv[(y0, d)] + cars[(y0, rd)][team_of[key]])
                self.inc[key] = (off / self.sigma2) / prec
                self.inc_var[key] = 1 / prec
                # every weekend counts in full: one only leaves on evidence (radio, a black and
                # orange flag, a collision), which race_laps has already taken out; a weekend off
                # the usual with no cause is the driver, a hard track included
                self.inc_u[key] = 1.0
            # wet skill: each wet weekend is one reading (its wet laps against the same car on the
            # same laps), with the lap scatter and the weekend swing as its spread; pulled to zero
            # by how far apart drivers really are in the wet, itself read from the data
            reads = defaultdict(lambda: [0.0, 0.0, None])
            for wk in self.weeks:
                if not wk["wet"]:
                    continue
                y0, rd = wk["key"]
                for x, a, w in zip(wk["laps"], wk["fx"], wk["w"]):
                    if x[4] in WET:
                        s = reads[(y0, rd, x[0])]
                        # the weekend's own swing isn't taken off: in a race that's wet throughout
                        # it would swallow the very thing being read; the spread below allows for it
                        s[0] += w * (x[3] - a - self.traffic[x[6]] - self.drv[(y0, x[0])])
                        s[1] += w
                        s[2] = x[1]
            groups = defaultdict(list)
            for (y0, rd, d), (sw, w, c) in reads.items():
                if w >= 3:
                    groups[(y0, rd, c)].append(((0, d), sw / w, 1 / (self.sigma2 / w + self.tau2)))
            # only teammates on the same wet laps speak, same as the season levels
            groups = [g for g in groups.values() if len(g) > 1]
            cnt = defaultdict(int)
            for g in groups:
                for (_, d), _, _ in g:
                    cnt[d] += 1
            if groups:
                skill, var = drivers_exact(groups, 1.0, self.wet2)
                self.wetskill = defaultdict(float, {d: v for (_, d), v in skill.items()})
                self.wet_var = {d: v for (_, d), v in var.items()}
                self.wet_n = {d: cnt[d] for d in self.wet_var}
                self.wet2 = max(statistics.mean(self.wetskill[d] ** 2 + self.wet_var[d] for d in self.wet_var), 1e-5)
            # lap weights from the t spread, then every spread from the data (EM)
            tot, cnt = 0.0, 0
            for wk in self.weeks:
                y0, rd = wk["key"]
                drv, inc, traffic = self.drv, self.inc, self.traffic
                r = [x[3] - a - traffic[x[6]] - drv[(y0, x[0])] - inc[(y0, rd, x[0])] - self.wet_of(x)
                     for x, a in zip(wk["laps"], wk["fx"])]
                wk["w"] = [t_weight(v, self.sigma2, self.nu_lap) for v in r]
                tot += sum(w * v * v for w, v in zip(wk["w"], r))
                cnt += len(r)
            self.sigma2 = max(tot / cnt, 1e-5)
            keys = list(self.inc)
            # how much a weekend usually swings, read robustly so a few wild weekends don't
            # make every weekend look like noise; the weekends themselves all count in full
            scale = [t_weight(self.inc[k], self.tau2, self.nu_week) for k in keys]
            self.tau2 = max(sum(u * (self.inc[k] ** 2 + self.inc_var[k]) for u, k in zip(scale, keys)) / len(keys), 1e-5)
            steps = [(self.drv[(y0, d)] - self.drv[(y0 - 1, d)]) ** 2 + self.drv_var[(y0, d)] + self.drv_var[(y0 - 1, d)]
                     for (y0, d) in per if (y0 - 1, d) in per]
            if steps:
                self.omega2 = max(statistics.mean(steps), 1e-5)
            new = [k for k in per if k in self.debuts]
            self.mu_debut = statistics.mean(self.drv[k] for k in new) if new else 0.0
            self.spread2 = max(statistics.mean((self.drv[k] - (self.mu_debut if k in self.debuts else 0)) ** 2
                                               + self.drv_var[k] for k in per), 1e-5)
            if it > 5 and max(abs(self.drv[k] - before.get(k, 0)) for k in per) < tol:
                break
        self.drivers = set(per)
        self.rounds = it + 1
        return self

    def wear_readings(self):
        """each driver's weekend as one reading of how fast his pace fades over a dry stint: the
        laps the model can't explain, against the tyre's age within each stint. The car's own
        fade is already taken out that weekend, so what's left is the driver against his
        teammate. Returns (year, round, driver) -> (slope, its variance from the lap scatter, car)"""
        out = {}
        for wk in self.weeks:
            y0, rd = wk["key"]
            stints = defaultdict(list)
            for x, a, w in zip(wk["laps"], wk["fx"], wk["w"]):
                if x[4] not in WET:
                    r = x[3] - a - self.traffic[x[6]] - self.drv[(y0, x[0])] - self.inc[(y0, rd, x[0])]
                    # tyre age and lap number climb together within a stint, so this pairs them up
                    stints[(x[0], x[4], x[2] - x[5])].append((x[5], r, w, x[1]))
            sums = defaultdict(lambda: [0.0, 0.0, None])
            for (d, _, _), v in stints.items():
                if len(v) < 5:
                    continue
                sw = sum(w for _, _, w, _ in v)
                ma, mr = sum(w * a for a, _, w, _ in v) / sw, sum(w * r for _, r, w, _ in v) / sw
                s = sums[d]
                s[0] += sum(w * (a - ma) * (r - mr) for a, r, w, _ in v)
                s[1] += sum(w * (a - ma) ** 2 for a, _, w, _ in v)
                s[2] = v[0][3]
            for d, (sxy, sxx, c) in sums.items():
                if sxx >= 50:
                    out[(y0, rd, d)] = (sxy / sxx, self.sigma2 / sxx, c)
        return out

    def wear_skill(self, use=lambda key: True, rounds=40):
        """each driver's fade against his teammates over every season, like the wet number: one
        reading a weekend, its spread the lap scatter plus how much a weekend's fade swings on its
        own, pulled to zero by how far apart drivers really are, read from the data. Read per
        season, the pull took every driver to zero, a season is too few races to tell drivers
        apart. use picks the weekends, for checks on half the races"""
        reads = {k: v for k, v in self.wear_readings().items() if use(k[:2])}
        by = defaultdict(list)
        for (y0, rd, d), (m, v, c) in reads.items():
            by[(y0, rd, c)].append((d, m, v))
        pairs = [sorted(g) for g in by.values() if len(g) == 2]
        # a weekend's own swing: how much the gap between the same two teammates moves from one
        # weekend to the next beyond the lap scatter (their real difference stays put, so it drops out)
        same = defaultdict(list)
        for (y0, rd, c), g in by.items():
            if len(g) == 2:
                a, b = sorted(g)
                same[(y0, c, a[0], b[0])].append((a[1] - b[1], a[2] + b[2]))
        moves = [(statistics.variance([g for g, _ in v]) - statistics.mean(n for _, n in v)) / 2
                 for v in same.values() if len(v) >= 3]
        swing = max(statistics.mean(moves), 1e-7) if moves else 1e-5
        groups = [[((0, d), m, 1 / (v + swing)) for d, m, v in g] for g in pairs]
        # started wide so the pull can only tighten from the data
        spread2 = statistics.pvariance([m for g in pairs for _, m, _ in g]) if pairs else 1e-5
        level, var = {}, {}
        for _ in range(rounds if groups else 0):
            level, var = drivers_exact(groups, 1.0, spread2)
            spread2 = max(statistics.mean(level[k] ** 2 + var[k] for k in level), 1e-8)
        n = defaultdict(int)
        for g in groups:
            for k, _, _ in g:
                n[k[1]] += 1
        return {k[1]: v for k, v in level.items()}, {k[1]: v for k, v in var.items()}, n


def quali_fit(rows, nu=NU_QUALI, rounds=ROUNDS, debuts=()):
    """qualifying: rows of (year, round, team, driver, gap); car per weekend plus driver per
    season with the same walk between seasons, t spread on each reading, debut seasons held
    to where debuts sit"""
    car, drv = defaultdict(float), defaultdict(float)
    debuts, mu = set(debuts), 0.0
    w = [1.0] * len(rows)
    sigma2, omega2, spread2 = 0.04, 0.01, 0.04
    seasons = {(y, d) for y, rd, c, d, g in rows}
    for _ in range(rounds):
        num, den = defaultdict(float), defaultdict(float)
        for (y, rd, c, d, g), wi in zip(rows, w):
            num[(y, rd, c)] += wi * (g - drv[(y, d)])
            den[(y, rd, c)] += wi
        for k in num:
            car[k] = num[k] / den[k]
        groups = defaultdict(list)
        for (y, rd, c, d, g), wi in zip(rows, w):
            groups[(y, rd, c)].append(((y, d), g, wi / sigma2))
        found, var = drivers_exact(list(groups.values()), omega2, spread2, {k: mu for k in debuts})
        drv.update(found)
        for key, g in groups.items():
            car[key] = sum(p * (m - drv[k]) for k, m, p in g) / sum(p for _, _, p in g)
        for y in {k[0] for k in seasons}:
            m = statistics.mean(drv[k] for k in seasons if k[0] == y)
            for k in seasons:
                if k[0] == y:
                    drv[k] -= m
            for k in list(car):
                if k[0] == y:
                    car[k] += m
        res = [g - car[(y, rd, c)] - drv[(y, d)] for y, rd, c, d, g in rows]
        w = [t_weight(r, sigma2, nu) for r in res]
        sigma2 = max(sum(wi * r * r for wi, r in zip(w, res)) / len(res), 1e-4)
        steps = [(drv[(y, d)] - drv[(y - 1, d)]) ** 2 + var[(y, d)] + var[(y - 1, d)] for (y, d) in seasons if (y - 1, d) in seasons]
        if steps:
            omega2 = max(statistics.mean(steps), 1e-4)
        new = [k for k in seasons if k in debuts]
        mu = statistics.mean(drv[k] for k in new) if new else 0.0
        spread2 = max(statistics.mean((drv[k] - (mu if k in debuts else 0)) ** 2 + var[k] for k in seasons), 1e-4)
    return {"car": dict(car), "drv": dict(drv), "var": var, "sigma2": sigma2, "omega2": omega2,
            "spread2": spread2, "w": w}
