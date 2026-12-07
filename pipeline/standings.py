"""Standings page data: every season's points round by round, plus who led the stats.

One file per season, site/standings/<year>.json:
  rounds   [{round, name, sprint}] the rounds run so far
  drivers  [{id, name, code, team, pts: [running total after each round], pos, final,
            wins, podiums, poles, fastest, scored, dnfs, starts}] in the official order,
           pos and final are the official place and points
  teams    [{id, name, pts, wins}] from 1958, when the constructors' title began
  battles  [{team, a, b, rounds, quali, race, points, gap}] each team's main pairing
  pitStops {teams: [{team, rank, median, best, awards, quick, slow, stops}], fastest} stationary
           times from openf1, 2024 on; best, awards and fastest are the official DHL figures
  complete true once the season is over
  dropped  true before 1991, when only a driver's best results counted, so running
           totals can end higher than the official points
"""
import statistics
from collections import defaultdict

from compare import classified, is_pole, quali_gap
import store

FIRST_TEAMS = 1958


def pit_stops(s, names):
    """each team's stationary times over the season (car stopped in the box, from 2024),
    ranked on the middle stop; stops over 6 s are counted as problems, not service"""
    import openf1
    by = defaultdict(list)
    fastest = None
    for r in s["rounds"]:
        try:
            page = store.read_json(openf1.path(s["year"], r["round"]))
        except (FileNotFoundError, ValueError):
            continue
        team = {x["d"]: x["c"] for x in r["results"]}
        for d, lap, lane, stop in page.get("pits") or []:
            if stop and 1.0 < stop < 60 and d in team:
                by[team[d]].append(stop)
                if fastest is None or stop < fastest["time"]:
                    fastest = {"time": stop, "id": d, "name": names.driver(d), "teamId": team[d],
                               "team": names.team(team[d]), "round": r["round"], "race": r["name"]}
    # the official fastest stop of each race (DHL award) beats openf1's rounded, differently
    # timed figure for "fastest", and counts each crew's awards
    import dhl
    awards, best = defaultdict(int), {}
    for rd, a in ((dhl.load(s["year"]) or {}).get("rounds") or {}).items():
        awards[a["team"]] += 1
        best[a["team"]] = min(best.get(a["team"], 99), a["time"])
        if fastest is None or fastest.get("official") is None or a["time"] < fastest["time"]:
            r = next((x for x in s["rounds"] if str(x["round"]) == rd), None)
            if r:
                team = {x["d"]: x["c"] for x in r["results"]}
                try:
                    pits = store.read_json(openf1.path(s["year"], r["round"])).get("pits")
                except (FileNotFoundError, ValueError):
                    pits = None
                who = dhl.driver(a["team"], team, pits)
                fastest = {"time": a["time"], "id": who, "name": names.driver(who) if who else None, "teamId": a["team"],
                           "team": names.team(a["team"]), "round": r["round"], "race": r["name"], "official": True}
    if fastest and not fastest.get("official"):
        fastest = None
    rows = []
    for c, v in by.items():
        if len(v) < 8:
            continue
        rows.append({"teamId": c, "team": names.team(c), "stops": len(v), "median": round(statistics.median(v), 2),
                     "best": best.get(c), "awards": awards[c], "quick": sum(x < 2.5 for x in v), "slow": sum(x > 6 for x in v)})
    rows.sort(key=lambda x: (x["median"], -x["awards"]))
    for i, x in enumerate(rows):
        x["rank"] = i + 1
    return {"teams": rows, "fastest": fastest} if rows else None


def battles(s, names):
    """each team's main pairing over the season: who out-qualified, out-raced and out-scored
    whom, and the typical qualifying gap between them"""
    pairs = defaultdict(lambda: {"rounds": 0, "quali": [0, 0], "race": [0, 0], "points": [0, 0], "gaps": []})
    for r in s["rounds"]:
        if not r["results"]:
            continue
        grid = {q["d"]: q["pos"] for q in r.get("quali") or []}
        laps = {q["d"]: q for q in r.get("quali") or []}
        teams = defaultdict(list)
        for row in r["results"]:
            teams[row["c"]].append(row)
        for c, rows in teams.items():
            if len(rows) != 2:
                continue
            a, b = sorted(rows, key=lambda x: x["d"])
            p = pairs[(c, a["d"], b["d"])]
            p["rounds"] += 1
            p["race"][0 if a["pos"] < b["pos"] else 1] += 1
            p["points"][0] += a["pts"] or 0
            p["points"][1] += b["pts"] or 0
            if grid.get(a["d"]) and grid.get(b["d"]):
                p["quali"][0 if grid[a["d"]] < grid[b["d"]] else 1] += 1
            for x in r.get("sprint") or []:
                if x["c"] == c and x["d"] in (a["d"], b["d"]):
                    p["points"][0 if x["d"] == a["d"] else 1] += x.get("pts") or 0
            if a["d"] in laps and b["d"] in laps:
                g = quali_gap(laps[a["d"]], laps[b["d"]])
                if g is not None and abs(g) < 5:      # a lap lost to a crash or red flag says nothing
                    p["gaps"].append(g)
    # the pairing that raced together most is the team's story; stand-ins show on driver pages
    best = {}
    for (c, a, b), p in pairs.items():
        if p["rounds"] >= 3 and p["rounds"] > best.get(c, (None, {"rounds": 0}))[1]["rounds"]:
            best[c] = ((a, b), p)
    out = []
    for c, ((a, b), p) in best.items():
        # the one ahead on points goes first
        if p["points"][1] > p["points"][0] or (p["points"][1] == p["points"][0] and p["race"][1] > p["race"][0]):
            a, b = b, a
            p = {k: v[::-1] if isinstance(v, list) and k != "gaps" else v for k, v in p.items()}
            p["gaps"] = [-g for g in p["gaps"]]
        gaps = p.pop("gaps")
        out.append({"team": names.team(c), "teamId": c,
                    "a": {"id": a, "name": names.driver(a)}, "b": {"id": b, "name": names.driver(b)},
                    **p, "gap": round(statistics.median(gaps), 3) if gaps else None})
    return sorted(out, key=lambda x: -(x["points"][0] + x["points"][1]))


def season(s, names):
    rounds = [r for r in s["rounds"] if r["results"]]
    n = len(rounds)
    drivers, teams = {}, {}

    def driver(d, c):
        if d not in drivers:
            drivers[d] = {"id": d, "name": names.driver(d), "code": names.code(d), "team": names.team(c),
                          "add": [0] * n, "wins": 0, "podiums": 0, "poles": 0, "fastest": 0,
                          "scored": 0, "dnfs": 0, "starts": 0}
        drivers[d]["team"] = names.team(c)
        return drivers[d]

    def team(c):
        if c not in teams:
            teams[c] = {"id": c, "name": names.team(c), "add": [0] * n, "wins": 0}
        return teams[c]

    for i, r in enumerate(rounds):
        quali = {q["d"]: q["pos"] for q in r["quali"]}
        for row in r["results"] + (r.get("sprint") or []):
            sprint = row not in r["results"]
            x = driver(row["d"], row["c"])
            pts = row.get("pts") or 0
            x["add"][i] += pts
            team(row["c"])["add"][i] += pts
            if sprint:
                continue
            x["starts"] += 1
            if row["text"] == "1":
                x["wins"] += 1
                team(row["c"])["wins"] += 1
            if row["text"] in ("1", "2", "3"):
                x["podiums"] += 1
            if is_pole(r, quali, row):
                x["poles"] += 1
            if str(row.get("fl") or "") == "1":
                x["fastest"] += 1
            if pts > 0:
                x["scored"] += 1
            if not classified(row["status"]):
                x["dnfs"] += 1

    def running(add):
        out, total = [], 0
        for v in add:
            total += v
            out.append(round(total, 1) if total % 1 else int(total))
        return out

    order = {x["d"]: k for k, x in enumerate(s["standings"]["drivers"])}
    final = {x["d"]: x for x in s["standings"]["drivers"]}
    out_d = []
    for x in sorted(drivers.values(), key=lambda x: (order.get(x["id"], 999), -sum(x["add"]))):
        x["pts"] = running(x.pop("add"))
        st = final.get(x["id"])
        x["pos"] = (st["text"] or str(st["pos"])) if st else "-"
        x["final"] = st["pts"] if st else x["pts"][-1]
        out_d.append(x)
    out_t = []
    if s["year"] >= FIRST_TEAMS:
        torder = {x["c"]: k for k, x in enumerate(s["standings"]["teams"])}
        for x in sorted(teams.values(), key=lambda x: (torder.get(x["id"], 999), -sum(x["add"]))):
            x["pts"] = running(x.pop("add"))
            out_t.append(x)
    return {
        "year": s["year"],
        "complete": bool(s["complete"]),
        "battles": battles(s, names),
        "pitStops": pit_stops(s, names),
        "dropped": s["year"] < 1991,
        "total": len(s["rounds"]),
        "rounds": [{"round": r["round"], "name": r["name"].replace(" Grand Prix", " GP"),
                    "sprint": bool(r.get("sprint"))} for r in rounds],
        "drivers": out_d,
        "teams": out_t,
    }


def build(seasons, names, out):
    """returns True if any file changed"""
    import store
    changed = False
    years = []
    for s in seasons:
        if not any(r["results"] for r in s["rounds"]):
            continue
        changed |= store.write_json(out / "standings" / f"{s['year']}.json", season(s, names))
        years.append(s["year"])
    changed |= store.write_json(out / "standings" / "index.json", {"years": sorted(years, reverse=True)})
    return changed
