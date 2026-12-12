"""Store -> site/*.json for the pages. No API calls."""
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

import compare
import practice
import questions
import studies
import races
import grid as next_grid
import nextcal
import history
import og
import ratings
import stewards
import standings
import trivia
from compare import is_pole, lap_secs, quali_gap
import store
import title

LABELS = {
    "FP1": "Practice 1", "FP2": "Practice 2", "FP3": "Practice 3",
    "SQ": "Sprint qualifying", "SR": "Sprint", "Q": "Qualifying", "R": "Grand Prix",
}
# rough session lengths
MINUTES = {"FP1": 60, "FP2": 60, "FP3": 60, "SQ": 45, "SR": 60, "Q": 60, "R": 120}
ORDER = ["FP1", "FP2", "FP3", "SQ", "SR", "Q", "R"]


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")) if iso else None


def iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def classified(status):
    return bool(status) and (status == "Finished" or status.startswith("+") or status == "Lapped")


def session_list(rnd):
    items = [(k, when(v)) for k, v in rnd["sessions"].items() if v]
    items.sort(key=lambda kv: (kv[1], ORDER.index(kv[0])))
    return items


def has_data(rnd, kind):
    return bool({"R": rnd["results"], "Q": rnd["quali"], "SR": rnd["sprint"]}.get(kind))


# teams whose name in the source lags the one they race under now
RENAMED = {"rb": "Racing Bulls"}


class Names:
    """Driver and team names, newest season wins."""
    def __init__(self, seasons):
        self.drivers, self.teams = {}, {}
        for s in seasons:
            self.drivers.update(s["drivers"])
            self.teams.update(s["teams"])
        for cid, name in RENAMED.items():
            if cid in self.teams:
                self.teams[cid] = dict(self.teams[cid], name=name)

    def driver(self, did):
        d = self.drivers.get(did, {})
        return f"{d.get('first', '')} {d.get('last', did)}".strip()

    def code(self, did):
        return self.drivers.get(did, {}).get("code") or did[:3].upper()

    def team(self, cid):
        return self.teams.get(cid, {}).get("name", cid)


def row_out(r, names, lead_laps=None):
    return {
        "pos": r["text"] if r["text"] not in (None, "") else r["pos"],
        "id": r["d"], "driver": names.driver(r["d"]), "code": names.code(r["d"]),
        "team": names.team(r["c"]), "grid": r.get("grid"),
        "gap": compare.finish_gap(r, lead_laps), "points": r.get("pts", 0),
    }


def main_team(season, d, listed):
    """the team a driver raced most for that season (a stand-in can sit in two), ties to the
    latest; the standings list them in no set order"""
    seen = {}
    for i, r in enumerate(season["rounds"]):
        for row in r["results"] or []:
            if row["d"] == d:
                n, _ = seen.get(row["c"], (0, 0))
                seen[row["c"]] = (n + 1, i)
    if seen:
        return max(seen, key=lambda c: seen[c])
    return listed[-1] if listed else None


def standings_out(season, names):
    return [{
        "pos": s["text"] or s["pos"], "id": s["d"], "driver": names.driver(s["d"]),
        "code": names.code(s["d"]), "team": names.team(main_team(season, s["d"], s["c"])) if s["c"] else "",
        "wins": s["wins"], "points": s["pts"],
    } for s in season["standings"]["drivers"]]


def team_standings_out(season, names):
    return [{
        "pos": s["text"] or s["pos"], "id": s["c"], "team": names.team(s["c"]),
        "wins": s["wins"], "points": s["pts"],
    } for s in season["standings"]["teams"]]


def clinched(season, names):
    """the race where the drivers' title was settled, None while it's open"""
    rounds = season["rounds"]
    total, done = {}, []
    for i, r in enumerate(rounds):
        if not r["results"]:
            break
        for row in (r.get("sprint") or []) + r["results"]:
            total[row["d"]] = total.get(row["d"], 0) + (row.get("pts") or 0)
        done.append(r)
        later = rounds[i + 1:]
        # the most anyone could still score: a win in every race and sprint left
        left = 25 * len(later) + 8 * sum(1 for x in later if "SR" in x["sessions"])
        order = sorted(total.items(), key=lambda kv: -kv[1])
        if len(order) > 1 and order[0][1] - order[1][1] > left:
            d = order[0][0]
            return {"id": d, "name": names.driver(d), "round": r["round"], "race": r["name"],
                    "year": season["year"], "racesLeft": len(later)}
    return None


def home(season, names):
    rounds = season["rounds"]
    done = [r for r in rounds if r["results"]]
    last = done[-1] if done else None
    after = season["standings"]["round"]
    last_gp = last["round"] if last else 0
    note = f"after round {last_gp} and the round {after} sprint" if after > last_gp else f"after round {after}"
    if rounds and len(done) == len(rounds) and after >= rounds[-1]["round"]:
        note = "final standings"

    out = {
        "season": season["year"],
        "rounds": len(rounds),
        "afterRound": after,
        "standingsNote": note,
        "standings": standings_out(season, names),
        "teams": team_standings_out(season, names),
        "lastRace": None,
        "champion": clinched(season, names),
    }
    sprint = next((r for r in reversed(rounds) if r.get("sprint")), None)
    if sprint and (not last or sprint["round"] > last["round"]):
        start = when(sprint["sessions"]["SR"])
        out["lastSprint"] = {
            "round": sprint["round"], "name": sprint["name"],
            "provisional": "SR" in (sprint.get("provisional") or []),
            "dateLabel": f"{start.day} {start.strftime('%b %Y')}",
            "results": [row_out(r, names, sprint["sprint"][0].get("laps")) for r in sprint["sprint"][:10]],
        }
    if last:
        start = when(last["sessions"]["R"])
        out["lastRace"] = {
            "round": last["round"], "name": last["name"],
            "provisional": "R" in (last.get("provisional") or []),
            "dateLabel": f"{start.day} {start.strftime('%b %Y')}",
            "results": [row_out(r, names, last["results"][0].get("laps")) for r in last["results"][:10]],
        }
    return out


def schedule(season, names):
    """next/live is worked out in the browser, so this only changes with real data"""
    rounds_out = []
    for r in season["rounds"]:
        sessions = []
        times = practice.for_site(season["year"], r["round"], names)
        for kind, start in session_list(r):
            end = start + timedelta(minutes=MINUTES[kind])
            top = []
            src = {"R": r["results"], "Q": r["quali"], "SR": r["sprint"]}.get(kind) or []
            for row in src[:3]:
                top.append({"id": row["d"], "code": names.code(row["d"]), "driver": names.driver(row["d"]),
                            "team": names.team(row["c"])})
            for row in times.get(kind, [])[:3]:
                top.append({"id": row["id"], "code": row["code"], "driver": row["name"], "team": row["team"]})
            sessions.append({"type": kind, "label": LABELS[kind], "start": iso(start), "end": iso(end),
                             "results": True, "top3": top})
        first, race = sessions[0]["start"] if sessions else None, r["sessions"]["R"]
        winner = r["results"][0] if r["results"] else None
        rounds_out.append({
            "round": r["round"], "name": r["name"], "circuit": r["circuit"],
            "start": first, "race": race, "sprint": "SR" in r["sessions"],
            "winner": {"id": winner["d"], "driver": names.driver(winner["d"]), "code": names.code(winner["d"]),
                       "team": names.team(winner["c"])} if winner else None,
            "sessions": sessions,
        })
    return {"season": season["year"], "rounds": rounds_out}


def age_on(dob, today):
    born = date.fromisoformat(dob)
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def drivers(seasons, current, names, today):
    grid = current["standings"]["drivers"]
    wanted = {s["d"] for s in grid}
    career = defaultdict(lambda: {"rows": [], "poles": 0, "seasons": {}})

    for s in seasons:
        final = {x["d"]: x for x in s["standings"]["drivers"]}
        for r in s["rounds"]:
            quali = {q["d"]: q["pos"] for q in r["quali"]}
            for row in r["results"]:
                if row["d"] in wanted:
                    c = career[row["d"]]
                    c["poles"] += is_pole(r, quali, row)
                    c["rows"].append((s["year"], r, row))
                    yrs = c["seasons"].setdefault(s["year"], {"teams": [], "races": 0})
                    yrs["races"] += 1
                    team = names.team(row["c"])
                    if team not in yrs["teams"]:
                        yrs["teams"].append(team)
        for did in wanted:
            if did in career and s["year"] in career[did]["seasons"]:
                st = final.get(did, {})
                career[did]["seasons"][s["year"]].update(
                    {"pos": st.get("text") or st.get("pos"), "points": st.get("pts"), "wins": st.get("wins", 0)})

    rounds_this, duels = this_season(current)
    files, index = {}, []
    for st in grid:
        did = st["d"]
        c = career[did]
        rows = [row for _, _, row in c["rows"]]
        wins = sum(1 for r in rows if r["pos"] == 1 and r["text"] == "1")
        podiums = sum(1 for r in rows if r["text"] in ("1", "2", "3"))
        seasons_out = [{"year": y, **v, "pos": str(v.get("pos")) if v.get("pos") is not None else None}
                       for y, v in sorted(c["seasons"].items())]
        # the season on show counts once it is finished
        titles = sum(1 for x in seasons_out if x["pos"] == "1" and (x["year"] < current["year"] or current["complete"]))
        points = sum(x["points"] or 0 for x in seasons_out)
        first = c["rows"][0] if c["rows"] else None
        info = names.drivers.get(did, {})
        team = names.team(main_team(current, did, st["c"])) if st["c"] else ""
        files[did] = {
            "id": did, "name": names.driver(did), "first": info.get("first", ""), "last": info.get("last", ""),
            "code": names.code(did), "number": info.get("number"), "nationality": info.get("nat"),
            "age": age_on(info["dob"], today) if info.get("dob") else None, "team": team,
            "season": {"year": current["year"], "pos": st["text"] or st["pos"], "points": st["pts"],
                       "wins": st["wins"], "rounds": rounds_this.get(did, []), "teammates": duels.get(did, [])},
            "career": {
                "races": len(rows), "wins": wins, "podiums": podiums, "poles": c["poles"], "titles": titles,
                "points": round(points, 1) if not float(points).is_integer() else int(points),
                "pointsFinishes": sum(1 for r in rows if (r["pts"] or 0) > 0),
                "finishRate": round(100 * sum(1 for r in rows if classified(r["status"])) / len(rows)) if rows else 0,
                "bestFinish": min((r["pos"] for r in rows if r["pos"]), default=None),
                "debut": {"year": first[0], "race": first[1]["name"]} if first else None,
                "seasons": seasons_out,
            },
        }
        index.append({"id": did, "name": names.driver(did), "code": names.code(did), "number": info.get("number"),
                      "team": team, "pos": st["text"] or st["pos"], "points": st["pts"], "nationality": info.get("nat"),
                      "wins": wins, "titles": titles, "races": len(rows)})
    return index, files


def this_season(season):
    by_driver = defaultdict(list)
    pairs = defaultdict(Counter)
    duels = defaultdict(lambda: defaultdict(lambda: {"race": [0, 0], "quali": [0, 0], "points": [0, 0], "gaps": []}))
    for r in season["rounds"]:
        grids = {q["d"]: q["pos"] for q in r["quali"]}
        laps = {q["d"]: q for q in r["quali"]}
        teams = defaultdict(list)
        for row in r["results"]:
            teams[row["c"]].append(row)
            by_driver[row["d"]].append({
                "round": r["round"], "race": r["name"].replace(" Grand Prix", " GP"),
                "grid": row["grid"], "quali": grids.get(row["d"]), "finish": row["text"],
                "classified": classified(row["status"]), "status": row["status"], "points": row["pts"],
            })
        for rows in teams.values():
            if len(rows) != 2:
                continue
            a, b = rows
            ia, ib = a["d"], b["d"]
            pairs[ia][ib] += 1
            pairs[ib][ia] += 1
            win = 0 if a["pos"] < b["pos"] else 1
            duels[ia][ib]["race"][win] += 1
            duels[ib][ia]["race"][1 - win] += 1
            for x, y in ((a, b), (b, a)):
                duels[x["d"]][y["d"]]["points"][0] += x["pts"] or 0
                duels[x["d"]][y["d"]]["points"][1] += y["pts"] or 0
            if ia in laps and ib in laps:
                g = quali_gap(laps[ia], laps[ib])
                if g is not None and abs(g) < 5:      # a lap lost to a crash or red flag says nothing
                    duels[ia][ib]["gaps"].append(g)
                    duels[ib][ia]["gaps"].append(-g)
            qa, qb = grids.get(ia), grids.get(ib)
            if qa and qb:
                win = 0 if qa < qb else 1
                duels[ia][ib]["quali"][win] += 1
                duels[ib][ia]["quali"][1 - win] += 1
    teammates = {}
    for did, mates in pairs.items():
        teammates[did] = []
        for m, n in mates.most_common():
            duel = dict(duels[did][m])
            gaps = duel.pop("gaps")
            # the typical gap over one lap, middle value so one odd session doesn't swing it
            duel["gap"] = round(statistics.median(gaps), 3) if gaps else None
            teammates[did].append({"id": m, "name": m, "rounds": n, **duel})
    return by_driver, teammates


def build(now=None):
    now = now or datetime.now(timezone.utc)
    seasons = list(store.all_seasons())
    if not seasons:
        raise RuntimeError("the store is empty")
    current = seasons[-1]
    # until a new season has its first result, the tables, grid and title come from the last one raced
    raced = next((s for s in reversed(seasons) if any(r["results"] for r in s["rounds"])), current)
    names = Names(seasons)
    stamp = iso(now.replace(second=0, microsecond=0))

    out = store.ROOT / "site"
    h = home(raced, names)
    h["title"] = title.build(raced, names)
    sched = schedule(current, names)
    index, files = drivers(seasons, raced, names, now.date())
    chances = {d["id"]: d for d in (h["title"] or {}).get("drivers", [])}
    for did, f in files.items():
        for t in f["season"]["teammates"]:
            t["name"] = names.driver(t["id"])
        if did in chances:
            f["season"]["title"] = {**chances[did], "racesLeft": h["title"]["racesLeft"],
                                    "sprintsLeft": h["title"]["sprintsLeft"], "sims": h["title"]["sims"]}

    changed = False
    changed |= store.write_json(out / "home.json", h)
    changed |= store.write_json(out / "schedule.json", sched)
    changed |= store.write_json(out / "drivers.json", {"season": raced["year"], "drivers": index})
    for did, f in files.items():
        changed |= store.write_json(out / "drivers" / f"{did}.json", f)
    people, results = compare.build(seasons, names, raced)
    changed |= store.write_json(out / "people.json", people)
    for did, f in results.items():
        changed |= store.write_json(out / "results" / f"{did}.json", f)
    changed |= races.build(seasons, names, out)
    changed |= standings.build(seasons, names, out)
    changed |= store.write_json(out / "questions.json", questions.build(seasons, names, h["title"]))
    changed |= store.write_json(out / "studies.json", studies.build(seasons, names))
    grid = {d["d"] for d in raced["standings"]["drivers"]} | {x["d"] for r in raced["rounds"] for x in r["results"]}
    changed |= history.build(seasons, names, out, grid)
    changed |= ratings.build(seasons, names, out)
    changed |= stewards.publish(out)
    changed |= next_grid.build(seasons, names, out)
    changed |= nextcal.build(seasons, out)
    try:
        changed |= og.build(out)
    except Exception as err:     # a picture never stops the data going out
        print(f"share images failed: {err}")
    for name, data in trivia.build(seasons, names, now.date()).items():
        changed |= store.write_json(out / "trivia" / f"{name}.json", data)
    # only bumps when something changed
    if changed or not (out / "meta.json").exists():
        store.write_json(out / "meta.json", {"updated": stamp, "season": current["year"]})
    return changed
