"""Where on the lap each car is quick, timed like the TV graphic: straights and low,
medium and high speed corners, from every driver's fastest qualifying lap, 2023 on.

Speed alone drifts (it's sampled about four times a second, so distance added up from it
slides a few metres a lap) and positions alone are patchy (a sample can go missing for
most of a second), so both are used: distance comes from the speed trace and the
positions pin it to the track every quarter second or so.

The pole lap's own positions are the reference track. Corners are where it turns more than
12 degrees across 80 metres, joined when they're closer than 30 metres apart and padded by
15 metres each side, and a corner's class comes from the pole car's slowest speed through
it: low under 130 km/h, medium under 200, high above. Everything else is a straight.
"""
import bisect
import math
import statistics
from collections import defaultdict

KINDS = ("straight", "low", "medium", "high")
OFF_LINE = 400      # position units are decimetres, so 40 m off the line isn't this lap


def track(p):
    pts = [(x, y) for _, x, y in p]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.dist(pts[i - 1], pts[i]))
    return pts, cum


def _project(pts, cum, q, hint):
    best, n = (1e18, hint, 0.0), len(pts) - 1
    for j in range(hint - 15, hint + 40):
        i = j % n
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy or 1
        t = max(0.0, min(1.0, ((q[0] - ax) * dx + (q[1] - ay) * dy) / l2))
        d2 = (q[0] - ax - t * dx) ** 2 + (q[1] - ay - t * dy) ** 2
        if d2 < best[0]:
            best = (d2, i, cum[i] + t * math.sqrt(l2))
    return best


def _raw(p, pts, cum):
    """(distance along the reference, ms) for each position sample, always moving forward"""
    out, hint = [], None
    for t, x, y in p:
        if hint is None:
            d2, hint, d = min(_project(pts, cum, (x, y), h) for h in range(0, len(pts) - 1, 10))
        else:
            d2, hint, d = _project(pts, cum, (x, y), hint)
        if d2 ** 0.5 <= OFF_LINE:
            out.append((d, t))
    length, laps, last, fixed = cum[-1], 0, None, []
    for d, t in out:
        if last is not None and d - last < -length / 2:
            laps += 1
        elif last is not None and d - last > length / 2:
            laps -= 1
        last = d
        fixed.append((d + laps * length, t))
    # samples from just before the line sit at the end of the track
    if fixed and fixed[0][0] > length / 2:
        fixed = [(d - length, t) for d, t in fixed]
    mono = []
    for d, t in fixed:
        if not mono or d > mono[-1][0]:
            mono.append((d, t))
    return mono


def _interp(xs, ys, x):
    i = max(1, min(bisect.bisect_left(xs, x), len(xs) - 1))
    a, b = xs[i - 1], xs[i]
    return ys[i - 1] + (ys[i] - ys[i - 1]) * ((x - a) / (b - a) if b > a else 0)


def path(tr, pts, cum):
    """(distance, ms) through the lap from speed, pinned to the track by the positions"""
    raw = _raw(tr["p"], pts, cum)
    t, v = tr["t"], tr["v"]
    if len(raw) < 20 or len(t) < 20:
        return raw
    s = [0.0]
    for i in range(1, len(t)):
        s.append(s[-1] + (v[i] + v[i - 1]) / 2 / 3.6 * (t[i] - t[i - 1]) / 1000 * 10)
    offs = [(tm, d - _interp(t, s, tm)) for d, tm in raw if t[0] <= tm <= t[-1]]
    if len(offs) < 20:
        return raw
    # a running median keeps one bad fix from bending the lap
    sm = [statistics.median(o for _, o in offs[max(0, i - 3):i + 4]) for i in range(len(offs))]
    ot = [a for a, _ in offs]
    out = [(d, tm) for d, tm in raw if tm < t[0]]
    for x in range(t[0], t[-1], 20):
        d = _interp(t, s, x) + _interp(ot, sm, x)
        if not out or d > out[-1][0]:
            out.append((d, x))
    for d, tm in raw:
        if tm > t[-1] and d > out[-1][0]:
            out.append((d, tm))
    return out


def _time_at(dt, d):
    ds = [a for a, _ in dt]
    i = bisect.bisect_left(ds, d)
    if i <= 0 or i >= len(ds):
        return None
    (d0, t0), (d1, t1) = dt[i - 1], dt[i]
    return t0 + (t1 - t0) * (d - d0) / (d1 - d0)


def _bends(pts, cum, span=400, turn=12):
    length = cum[-1]

    def at(d):
        d %= length
        i = max(1, min(bisect.bisect_left(cum, d), len(pts) - 1))
        a, b = cum[i - 1], cum[i]
        f = (d - a) / (b - a) if b > a else 0
        return pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f

    zones, cur = [], None
    for k in range(0, int(length), 50):
        p0, p1, p2 = at(k - span), at(k), at(k + span)
        h1 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        h2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        bent = abs((h2 - h1 + math.pi) % (2 * math.pi) - math.pi) > math.radians(turn)
        if bent and cur is None:
            cur = [k, k]
        elif bent:
            cur[1] = k
        elif cur is not None:
            zones.append(cur)
            cur = None
    if cur:
        zones.append(cur)
    joined = []
    for z in zones:
        if joined and z[0] - joined[-1][1] <= 300:
            joined[-1][1] = z[1]
        else:
            joined.append(z)
    return joined


def split(ref, pts, cum):
    """the lap cut into (start, end, kind), from the pole lap"""
    length = cum[-1]
    dt = path(ref, pts, cum)

    def speed(d):
        tm = _time_at(dt, d)
        if tm is None:
            return None
        i = max(0, min(bisect.bisect_left(ref["t"], tm), len(ref["v"]) - 1))
        return ref["v"][i]

    segs, last = [], 0.0
    for a, b in _bends(pts, cum):
        a, b = max(last, a - 150), min(length, b + 150)
        if a > last:
            segs.append((last, a, "straight"))
        vs = [v for v in (speed(d) for d in range(int(a), int(b), 20)) if v]
        low = min(vs) if vs else 999
        segs.append((a, b, "low" if low < 130 else "medium" if low < 200 else "high"))
        last = b
    if last < length:
        segs.append((last, length, "straight"))
    return segs


_seen = {}


def by_driver(traces, team):
    """driver -> {kind: seconds} through each part of their fastest qualifying lap"""
    hit = _seen.get(id(traces))
    if hit and hit[0] is traces:
        return hit[1]
    out = _by_driver(traces, team)
    _seen[id(traces)] = (traces, out)
    return out


def _by_driver(traces, team):
    have = {d: tr for d, tr in traces.items() if tr.get("p") and d in team}
    if len(have) < 10:
        return {}
    pole = min(have, key=lambda d: have[d]["lap"])
    ref = have[pole]
    pts, cum = track([q for q in ref["p"] if 0 <= q[0] <= ref["lap"] * 1000])
    if len(pts) < 50:
        return {}
    segs = split(ref, pts, cum)
    length = cum[-1]
    out = {}
    for d, tr in have.items():
        dt = path(tr, pts, cum)
        tot = defaultdict(float)
        for a, b, k in segs:
            ta, tb = _time_at(dt, a), _time_at(dt, min(b, length - 1))
            if ta is None or tb is None:
                break
            tot[k] += (tb - ta) / 1000
        else:
            out[d] = dict(tot)
    return out


def weekend(traces, team):
    """car -> {kind: seconds}, the better of its two drivers in each part, for one weekend"""
    out = defaultdict(dict)
    for d, tot in by_driver(traces, team).items():
        c = team[d]
        for k, v in tot.items():
            out[c][k] = min(out[c].get(k, 1e9), v)
    return dict(out)
