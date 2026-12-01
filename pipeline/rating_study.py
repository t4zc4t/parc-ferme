"""How the car and driver model is checked. Run by hand: python pipeline/rating_study.py

1. Made-up seasons with known answers. The real 2023 on weekends are kept as they are
   (same cars, drivers, laps, tyres and traffic), but every lap time is replaced by one
   drawn from known car and driver values, with damage, failures and team orders dropped
   on a share of weekends. A method is good if it gets the known driver values back.
2. Weekends it never saw. The real data is split five ways; the model is fitted on four
   and asked for the gap between teammates on the fifth, against what they really did.
   This is also how the t degrees of freedom are picked.

Both compare the model with the method it replaces (weekend medians, teammate split held
to 1%, Huber weights).
"""
import math
import random
import statistics
import sys
import time
from collections import defaultdict

import laptime
import store
import trackside


def real_weekends():
    out = []
    for s in store.all_seasons():
        if s["year"] < laptime.FIRST:
            continue
        for r in s["rounds"]:
            if r["results"]:
                laps, _ = laptime.race_laps(s["year"], r, trackside.load(s["year"], r["round"]))
                if len(laps) >= 100:
                    out.append(((s["year"], r["round"]), laps))
    return out


def old_fit(obs, driver_pull=None, season_pull=None, car_pull=None, weights=None):
    """car, driver and season form, by backfitting each part on what the other two leave"""
    dp = 20.0 if driver_pull is None else driver_pull
    sp = 10.0 if season_pull is None else season_pull
    cp = 1.0 if car_pull is None else car_pull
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
    for _ in range(40):
        for key, idx in by_car.items():
            car[key] = part(idx, lambda i: drv[obs[i][2]] + form[(obs[i][0], obs[i][2])], cp)
        for key, idx in by_drv.items():
            drv[key] = part(idx, lambda i: car[(obs[i][0], obs[i][1])] + form[(obs[i][0], key)], dp)
        for key, idx in by_form.items():
            form[key] = part(idx, lambda i: car[(obs[i][0], obs[i][1])] + drv[key[1]], sp)
    return car, drv, form, by_car, by_form


def old_method(weekends):
    """the method this replaces: each driver's weekend is the median of their clean laps,
    the teammate split held to 1%, car per weekend plus driver, Huber weights"""
    obs = []
    for (y, rd), laps in weekends:
        by = defaultdict(list)
        team = {}
        for d, c, n, v, k, age, tr in laps:
            by[d].append(v)
            team[d] = c
        med = {d: statistics.median(v) for d, v in by.items() if len(v) >= 8}
        cars = defaultdict(list)
        for d in med:
            cars[team[d]].append(d)
        for c, ds in cars.items():
            if len(ds) == 2:
                a, b = ds
                split = med[a] - med[b]
                if abs(split) > 1:
                    mid = (med[a] + med[b]) / 2
                    med[a], med[b] = mid + math.copysign(0.5, split), mid - math.copysign(0.5, split)
            for d in ds:
                obs.append((y, f"{c}#{rd}", d, -med[d]))
    weights = None
    for _ in range(3):
        car, drv, form, by_car, by_form = old_fit(obs, 30.0, 15.0, 0.0, weights)
        mean = statistics.mean(o[3] for o in obs)
        res = [o[3] - mean - car[(o[0], o[1])] - drv[o[2]] - form[(o[0], o[2])] for o in obs]
        scale = 1.4826 * statistics.median(abs(x) for x in res if x) * 1.5
        weights = [1.0 if abs(x) <= scale else scale / abs(x) for x in res]
    out = {}
    for (y, d) in by_form:
        out[(y, d)] = -(drv[d] + form[(y, d)])
    for y in {k[0] for k in out}:
        m = statistics.mean(v for k, v in out.items() if k[0] == y)
        for k in out:
            if k[0] == y:
                out[k] -= m
    return out


def centred(vals):
    out = dict(vals)
    for y in {k[0] for k in out}:
        m = statistics.mean(v for k, v in out.items() if k[0] == y)
        for k in out:
            if k[0] == y:
                out[k] -= m
    return out


def spearman(a, b):
    keys = sorted(set(a) & set(b))
    ra = {k: i for i, k in enumerate(sorted(keys, key=lambda k: a[k]))}
    rb = {k: i for i, k in enumerate(sorted(keys, key=lambda k: b[k]))}
    n = len(keys)
    return 1 - 6 * sum((ra[k] - rb[k]) ** 2 for k in keys) / (n * (n * n - 1))


def t_draw(rng, nu):
    return rng.gauss(0, 1) / math.sqrt(rng.gammavariate(nu / 2, 2 / nu))


def made_up(weekends, seed):
    """the real weekends with lap times redrawn from known values"""
    rng = random.Random(seed)
    drivers = sorted({(y, x[0]) for (y, rd), laps in weekends for x in laps})
    truth = {}
    for d in sorted({d for y, d in drivers}):
        level = rng.gauss(0, 0.15)
        for y in range(2023, 2030):
            level += rng.gauss(0, 0.08)
            if (y, d) in drivers:
                truth[(y, d)] = level
    out, hit = [], set()
    for (y, rd), laps in weekends:
        cars = {c: rng.gauss(0, 0.8) for c in {x[1] for x in laps}}
        wear = {c: rng.gauss(0.04, 0.015) for c in cars}
        step = {"SOFT": -0.5, "MEDIUM": 0.0, "HARD": 0.3, "INTERMEDIATE": 8.0, "WET": 14.0}
        drivers_here = sorted({x[0] for x in laps})
        bad = {}
        for d in drivers_here:
            u = rng.random()
            if u < 0.05:        # damage or a failing car from some lap on
                bad[d] = (rng.randint(2, 40), rng.uniform(0.5, 2.0))
            elif u < 0.08:      # told to hold station behind the teammate for a stint
                bad[d] = (rng.randint(10, 30), rng.uniform(0.2, 0.5))
            if d in bad:
                hit.add((y, rd, d))
        form = {d: t_draw(rng, 3) * 0.08 for d in drivers_here}
        new = []
        for d, c, n, v, k, age, tr in laps:
            t = cars[c] + truth[(y, d)] + form[d] - 0.06 * n + step.get(k, 0) + wear[c] * age
            t += [0, 0.4, 0.18][tr] + t_draw(rng, 4) * 0.3
            if d in bad and n >= bad[d][0]:
                t += bad[d][1]
            new.append((d, c, n, t, k, age, tr))
        out.append(((y, rd), new))
    return out, truth, hit


def score(est, truth, label):
    e, t = centred(est), centred(truth)
    keys = sorted(set(e) & set(t))
    rmse = math.sqrt(statistics.mean((e[k] - t[k]) ** 2 for k in keys))
    return {"method": label, "rmse": round(rmse, 4), "rank": round(spearman(e, t), 3)}


def check_made_up(weekends, runs=3):
    rows = []
    for seed in range(runs):
        data, truth, hit = made_up(weekends, seed)
        m = laptime.Model(data).fit()
        rows.append(score(m.drv, truth, "model"))
        old = old_method(data)
        rows.append(score(old, truth, "old"))
        print(seed, rows[-2], rows[-1], flush=True)
    return rows


def teammate_gaps(laps):
    """(driver a, driver b) -> median lap gap over the laps both ran, a minus b"""
    by = defaultdict(dict)
    team = {}
    for d, c, n, v, k, age, tr in laps:
        by[d][n] = v
        team[d] = c
    out = {}
    cars = defaultdict(list)
    for d in by:
        cars[team[d]].append(d)
    for c, ds in cars.items():
        if len(ds) == 2:
            a, b = sorted(ds)
            both = set(by[a]) & set(by[b])
            if len(both) >= 10:
                out[(a, b)] = statistics.median(by[a][n] - by[b][n] for n in both)
    return out


def check_held_out(weekends, settings, folds=5):
    rng = random.Random(1)
    order = list(range(len(weekends)))
    rng.shuffle(order)
    errors = defaultdict(list)
    for f in range(folds):
        test = {i for j, i in enumerate(order) if j % folds == f}
        train = [w for i, w in enumerate(weekends) if i not in test]
        fitted = {}
        for nu_lap, nu_week in settings:
            m = laptime.Model(train, nu_lap, nu_week).fit()
            fitted[f"model t{nu_lap}/{nu_week}"] = m.drv
        fitted["old"] = old_method(train)
        for i in test:
            (y, rd), laps = weekends[i]
            for (a, b), g in teammate_gaps(laps).items():
                for label, drv in fitted.items():
                    if (y, a) in drv and (y, b) in drv:
                        errors[label].append(abs(drv[(y, a)] - drv[(y, b)] - g))
        print("fold", f, {k: round(statistics.mean(v), 4) for k, v in errors.items()}, flush=True)
    return {k: (round(statistics.mean(v), 4), round(statistics.median(v), 4), len(v)) for k, v in errors.items()}


def check_quali_held_out(settings=(2, 3, 4, 8, 30), folds=5):
    """the same five-way split for qualifying, one reading per driver per weekend"""
    import ratings
    weeks = [{"year": s["year"], "rnd": r, "quali": laptime.quali_gaps(r)}
             for s in store.all_seasons() if s["year"] >= laptime.FIRST
             for r in s["rounds"] if r["results"] and r.get("quali")]
    rng = random.Random(1)
    order = list(range(len(weeks)))
    rng.shuffle(order)
    errors = defaultdict(list)
    for f in range(folds):
        train = [weeks[i] for j, i in enumerate(order) if j % folds != f]
        test = [weeks[i] for j, i in enumerate(order) if j % folds == f]
        fits = {nu: laptime.quali_fit(ratings.quali_rows(train), nu=nu) for nu in settings}
        for w in test:
            team = defaultdict(list)
            for y, rd, c, d, g in ratings.quali_rows([w]):
                team[c].append((d, g))
            for c, ds in team.items():
                if len(ds) == 2:
                    (a, ga), (b, gb) = ds
                    for nu, q in fits.items():
                        if (w["year"], a) in q["drv"] and (w["year"], b) in q["drv"]:
                            errors[nu].append(abs(q["drv"][(w["year"], a)] - q["drv"][(w["year"], b)] - (ga - gb)))
    return {nu: (round(statistics.mean(v), 4), round(statistics.median(v), 4)) for nu, v in errors.items()}


if __name__ == "__main__":
    t0 = time.time()
    weekends = real_weekends()
    print(len(weekends), "weekends", sum(len(l) for _, l in weekends), "laps")
    if "made-up" in sys.argv or len(sys.argv) == 1:
        print(check_made_up(weekends))
    if "held-out" in sys.argv or len(sys.argv) == 1:
        print(check_held_out(weekends, [(2, 2), (3, 3), (4, 3), (8, 8), (100, 100)]))
    if "quali" in sys.argv or len(sys.argv) == 1:
        print(check_quali_held_out())
    print(round(time.time() - t0), "s")
