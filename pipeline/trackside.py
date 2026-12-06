"""What happened on track that results don't say, 2023 on, from OpenF1's free tier.

Per weekend, kept as trackside/<year>/<round>.json and never fetched again:
  control   every race control message from qualifying and the race: incidents noted,
            investigations, penalties, deleted laps, red flags and the black and orange
            flag a damaged car gets
  traces    every driver's fastest qualifying lap, sample by sample (time, speed,
            throttle, brake, gear), about 300 points a lap, which is what the car
            profiles are read from, plus where the car was on track ("p": time, x, y)
            for the section times

About 45 requests a weekend (two sessions, two control feeds, the qualifying laps and a
trace and positions per driver) at openf1's free pace of one every 2.1 seconds.
"""
from datetime import datetime, timedelta

import openf1
import store

FIRST = 2023
_keys = {}


def path(year, rnd):
    return store.ROOT / "trackside" / str(year) / f"{rnd}.json"


def have(year, rnd):
    return path(year, rnd).exists()


def load(year, rnd):
    try:
        return store.read_json(path(year, rnd))
    except FileNotFoundError:
        return None


def session(year, rnd, name):
    if (year, name) not in _keys:
        _keys[(year, name)] = {openf1.day(s["date_start"]): s["session_key"]
                               for s in openf1.get(f"sessions?year={year}&session_name={name}")}
    start = rnd["sessions"].get("R")
    if not start:
        return None
    d = openf1.day(start)
    for off in (0, -1, 1, -2):
        if d + timedelta(days=off) in _keys[(year, name)]:
            return _keys[(year, name)][d + timedelta(days=off)]
    return None


def control(key, numbers):
    out = []
    for m in openf1.get(f"race_control?session_key={key}") or []:
        out.append({"lap": m.get("lap_number"), "kind": m.get("category"), "flag": m.get("flag"),
                    "d": numbers.get(m.get("driver_number")), "phase": m.get("qualifying_phase"),
                    "text": m.get("message") or ""})
    return out


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:23]


def positions(key, no, lap):
    """where the car was through the lap, a second either side so the line is covered"""
    start = when(lap["date_start"])
    end = start + timedelta(seconds=lap["lap_duration"])
    rows = openf1.get(f"location?session_key={key}&driver_number={no}"
                      f"&date>={stamp(start - timedelta(seconds=1))}&date<={stamp(end + timedelta(seconds=1))}") or []
    rows = [r for r in rows if r.get("x") is not None]
    if len(rows) < 100:
        return None
    return [[round((when(r["date"]) - start).total_seconds() * 1000), r["x"], r["y"]] for r in rows]


def trace(key, no, lap):
    """one lap's samples, time in ms from the start of the lap"""
    start = when(lap["date_start"])
    end = start + timedelta(seconds=lap["lap_duration"])
    rows = openf1.get(f"car_data?session_key={key}&driver_number={no}"
                      f"&date>={stamp(start)}&date<={stamp(end)}") or []
    rows = [r for r in rows if r.get("speed") is not None]
    if len(rows) < 100:
        return None
    return {"t": [round((when(r["date"]) - start).total_seconds() * 1000) for r in rows],
            "v": [r["speed"] for r in rows],
            "th": [min(100, r.get("throttle") or 0) for r in rows],
            "b": [1 if (r.get("brake") or 0) > 0 else 0 for r in rows],
            "g": [r.get("n_gear") or 0 for r in rows]}


def weekend(year, rnd):
    numbers = {int(x["no"]): x["d"] for x in rnd["results"] if str(x.get("no") or "").isdigit()}
    qk, rk = session(year, rnd, "Qualifying"), session(year, rnd, "Race")
    if qk is None or rk is None:
        print(f"{year} round {rnd['round']}: sessions not on openf1")
        return False
    laps = openf1.get(f"laps?session_key={qk}") or []
    best = {}
    for lap in laps:
        if lap.get("lap_duration") and lap.get("date_start") and not lap.get("is_pit_out_lap"):
            no = lap["driver_number"]
            if no in numbers and (no not in best or lap["lap_duration"] < best[no]["lap_duration"]):
                best[no] = lap
    if len(best) < 10:
        print(f"{year} round {rnd['round']}: qualifying laps not out yet")
        return False
    traces = {}
    for no, lap in sorted(best.items()):
        tr = trace(qk, no, lap)
        if tr:
            traces[numbers[no]] = {"lap": lap["lap_duration"], "st": lap.get("st_speed"), **tr}
            p = positions(qk, no, lap)
            if p:
                traces[numbers[no]]["p"] = p
    out = {"control": {"quali": control(qk, numbers), "race": control(rk, numbers)}, "traces": traces}
    return store.write_json(path(year, rnd["round"]), out)


def fill(year, season, limit=None, only=None):
    """weekends with results and no trackside file yet; returns how many were saved"""
    if year < FIRST:
        return 0
    todo = [r for r in season["rounds"] if r["results"] and r["quali"] and not have(year, r["round"])
            and (only is None or r["round"] in only)]
    saved = 0
    for rnd in todo[:limit]:
        saved += bool(weekend(year, rnd))
    return saved


def fill_positions(year, season, limit=None):
    """weekends saved before positions were kept get them added, once; returns how many"""
    if year < FIRST:
        return 0
    saved = 0
    for rnd in season["rounds"]:
        if limit is not None and saved >= limit:
            break
        side = load(year, rnd["round"])
        if not side or not side["traces"] or any("p" in tr for tr in side["traces"].values()):
            continue
        qk = session(year, rnd, "Qualifying")
        if qk is None:
            continue
        numbers = {int(x["no"]): x["d"] for x in rnd["results"] if str(x.get("no") or "").isdigit()}
        laps = openf1.get(f"laps?session_key={qk}") or []
        got = 0
        for lap in laps:
            d = numbers.get(lap.get("driver_number"))
            tr = side["traces"].get(d)
            # the same lap the trace came from, matched on its time
            if tr and "p" not in tr and lap.get("lap_duration") and lap.get("date_start") \
                    and abs(lap["lap_duration"] - tr["lap"]) < 0.0005:
                p = positions(qk, lap["driver_number"], lap)
                if p:
                    tr["p"] = p
                    got += 1
        if got:
            store.write_json(path(year, rnd["round"]), side)
            saved += 1
        print(f"{year} round {rnd['round']}: positions for {got} drivers")
    return saved
