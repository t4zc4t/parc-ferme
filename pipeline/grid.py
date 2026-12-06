"""Next season's grid before it has raced: who drives where, against how they did this year.

The line-ups are kept by hand below, from the teams' own announcements, until Jolpica carries
next season's entries. Each driver is checked against this season: the same seat, a full-time
seat after standing in, a move from another team, or a debut.

  grid.json   next season's teams in this season's constructors' order
"""
from collections import Counter

import store

# the 2027 line-ups, all 22 confirmed by 26 November 2026 (Haas named Bearman last)
NEXT = {
    2027: {
        "mercedes": ["antonelli", "russell"],
        "red_bull": ["max_verstappen", "hadjar"],
        "mclaren": ["norris", "piastri"],
        "ferrari": ["leclerc", "hamilton"],
        "rb": ["lawson", "arvid_lindblad"],
        "alpine": ["gasly", "colapinto"],
        "audi": ["hulkenberg", "bortoleto"],
        "haas": ["bearman", "rafael_camara"],
        "williams": ["sainz", "albon"],
        "aston_martin": ["alonso", "stroll"],
        "cadillac": ["perez", "bottas"],
    },
}


def build(seasons, names, out):
    if not seasons:
        return False
    last = seasons[-1] if any(r["results"] for r in seasons[-1]["rounds"]) else seasons[-2]
    year = last["year"] + 1
    lineup = NEXT.get(year)
    if not lineup:
        f = out / "grid.json"
        if f.exists():
            f.unlink()
            return True
        return False
    races = sum(1 for r in last["rounds"] if r["results"])
    seats = Counter()
    for r in last["rounds"]:
        for x in r["results"]:
            seats[(x["d"], x["c"])] += 1
    drivers = {x["d"]: x for x in last["standings"]["drivers"]}
    teams = {x["c"]: x for x in last["standings"]["teams"]}
    try:
        cars = {c["id"]: c["rank"] for c in store.read_json(out / "ratings" / f"{last['year']}.json")["cars"]}
    except (FileNotFoundError, KeyError):
        cars = {}

    def seat(d, c):
        here = seats[(d, c)]
        if here >= races / 2:
            return {"change": "same"}
        if here:
            return {"change": "full-time", "races": here}
        before = [t for (dd, t), n in seats.most_common() if dd == d]
        if before:
            return {"change": "moves", "from": names.team(before[0])}
        return {"change": "debut"}

    rows = []
    for c, ds in lineup.items():
        t = teams.get(c, {})
        rows.append({"id": c, "name": names.team(c), "pos": t.get("pos"), "pts": t.get("pts"), "car": cars.get(c),
                     "drivers": [{"id": d, "name": names.driver(d), "pos": (drivers.get(d) or {}).get("pos"),
                                  "pts": (drivers.get(d) or {}).get("pts"), **seat(d, c)} for d in ds]})
    rows.sort(key=lambda t: t["pos"] or 99)
    return store.write_json(out / "grid.json", {"year": year, "from": last["year"], "races": races, "teams": rows})
