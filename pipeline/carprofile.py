"""What each car is good and bad at, read from telemetry of the fastest qualifying laps, 2023 on.

Every driver's fastest qualifying lap comes as ~300 samples of speed, throttle, brake and
gear (trackside.py). From each lap:

  top speed      the highest speed on the lap
  power          how fast the car gains speed flat out between 200 and 290 km/h, where
                 engine power against drag is all that matters and the driver is just
                 holding the throttle down
  traction       the same out of slow corners, 90 to 170 km/h at full throttle
  slow, medium   the lowest speed through every corner, in three bands by how slow the
  and fast       quickest car takes it (under 120, 120 to 200, over 200 km/h), as a gap to
  corners        the quickest car at that same corner

The two drivers of a car are both read and the better figure counts, so a driver who
didn't get a clean lap doesn't hide what the car can do. Every figure is a gap to the best
car that weekend, and a season is the middle weekend. Tyre wear comes from the lap-time
model, pit stops from the stop times, failures from retirements with no incident reported.
"""
import statistics
from collections import defaultdict

import sections

BANDS = (("slow", 0, 120), ("medium", 120, 200), ("fast", 200, 999))


def distance(tr):
    """metres along the lap at each sample"""
    s, out = 0.0, [0.0]
    for i in range(1, len(tr["t"])):
        dt = (tr["t"][i] - tr["t"][i - 1]) / 1000
        s += (tr["v"][i] + tr["v"][i - 1]) / 2 / 3.6 * dt
        out.append(s)
    return out


def rate(tr, lo, hi, throttle=98):
    """mean km/h gained a second, flat out, between two speeds"""
    gains = []
    for i in range(1, len(tr["t"])):
        if (lo <= tr["v"][i - 1] <= hi and tr["th"][i] >= throttle and tr["th"][i - 1] >= throttle
                and not tr["b"][i] and not tr["b"][i - 1]):
            dt = (tr["t"][i] - tr["t"][i - 1]) / 1000
            if 0.1 < dt < 0.6:
                gains.append((tr["v"][i] - tr["v"][i - 1]) / dt)
    return statistics.mean(gains) if len(gains) >= 4 else None


def corners(tr):
    """(share of the lap, lowest speed) for every corner: a speed low point at least 10 km/h
    under the fastest point of the three seconds before it"""
    s = distance(tr)
    total = s[-1] or 1
    v, t = tr["v"], tr["t"]
    out = []
    for i in range(2, len(v) - 2):
        if v[i] <= min(v[i - 2:i + 3]):
            back = [v[j] for j in range(i - 1, -1, -1) if t[i] - t[j] <= 3000]
            if back and max(back) - v[i] >= 10:
                if out and s[i] / total - out[-1][0] < 0.01:
                    if v[i] < out[-1][1]:
                        out[-1] = (s[i] / total, v[i])
                    continue
                out.append((s[i] / total, v[i]))
    return out


def weekend(traces, team):
    """car -> raw figures for one weekend, the better of its two drivers each time"""
    per = defaultdict(lambda: defaultdict(list))
    corner_sets = {}
    for d, tr in traces.items():
        c = team.get(d)
        if not c:
            continue
        per[c]["top"].append(max(tr["v"]))
        for key, val in (("power", rate(tr, 200, 290)), ("traction", rate(tr, 90, 170, 95))):
            if val is not None:
                per[c][key].append(val)
        corner_sets[d] = corners(tr)
    # corners are matched by where they fall on the lap, against the pole lap's list
    pole = min(traces, key=lambda d: traces[d]["lap"])
    ref = corner_sets.get(pole) or []
    best_at = defaultdict(dict)         # corner index -> car -> best low speed
    for d, cs in corner_sets.items():
        c = team.get(d)
        if not c:
            continue
        for i, (at, _) in enumerate(ref):
            near = [v for a, v in cs if abs(a - at) < 0.02]
            if near:
                best_at[i][c] = max(best_at[i].get(c, 0), min(near))
    out = {c: {k: max(v) for k, v in figs.items()} for c, figs in per.items()}
    for name, lo, hi in BANDS:
        gaps = defaultdict(list)
        for i, cars in best_at.items():
            if len(cars) < 6:
                continue
            top = max(cars.values())
            if lo <= top < hi:
                for c, v in cars.items():
                    gaps[c].append(v - top)
        for c, g in gaps.items():
            if c in out and g:
                out[c][name] = statistics.mean(g)
    # time through straights and low, medium and high speed corners (sections.py)
    for c, parts in sections.weekend(traces, team).items():
        if c in out:
            for k, v in parts.items():
                out[c]["s_" + k] = v
    return out


SECTIONS = tuple("s_" + k for k in sections.KINDS)
KEYS = ("top", "power", "traction", "slow", "medium", "fast") + SECTIONS


def season(weekends):
    """weekends: list of {car: figures}; returns car -> {figure: season value as a gap to the
    best car, middle weekend}"""
    gaps = defaultdict(lambda: defaultdict(list))
    for wk in weekends:
        for key in KEYS:
            have = {c: f[key] for c, f in wk.items() if f.get(key) is not None}
            if len(have) < 6:
                continue
            top = max(have.values())
            best = min(have.values())
            for c, v in have.items():
                if key in SECTIONS:
                    gaps[c][key].append(v - best)       # seconds behind the quickest car there
                else:
                    gaps[c][key].append(v - top if key in ("top", "power", "traction") else v)
    return {c: {k: round(statistics.median(v), 3 if k in SECTIONS else 2) for k, v in figs.items() if len(v) >= 3}
            for c, figs in gaps.items()}
