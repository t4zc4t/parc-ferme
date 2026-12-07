"""The official fastest pit stop of every race, 2024 on, from formula1.com's DHL award page.

OpenF1's stop times are rounded to a tenth and timed its own way, so they often name a
different crew as fastest than the official figure does. The award page lists each race's
fastest crew and time, kept as fastest_stops/<year>.json:

  {"rounds": {"<round>": {"gp": "Qatar", "team": "rb", "time": 1.91}}}

Read once an hour for a week after each race until its award is in, and a past season with
no file once.
"""
import html
import re
import time
import urllib.request
from datetime import timedelta

import store

FIRST = 2024
URL = "https://www.formula1.com/en/results/{year}/awards/fastest-pit-stops"
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
# the page's team names to ours
TEAMS = {"red bull racing": "red_bull", "red bull": "red_bull", "racing bulls": "rb", "rb": "rb",
         "alphatauri": "alphatauri", "kick sauber": "sauber", "sauber": "sauber", "haas f1 team": "haas",
         "haas": "haas", "aston martin": "aston_martin", "mclaren": "mclaren", "ferrari": "ferrari",
         "mercedes": "mercedes", "williams": "williams", "alpine": "alpine", "audi": "audi", "cadillac": "cadillac"}


def path(year):
    return store.ROOT / "fastest_stops" / f"{year}.json"


def load(year):
    try:
        return store.read_json(path(year))
    except FileNotFoundError:
        return None


def text(cell):
    cell = re.sub(r"<svg.*?</svg>", "", cell, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()


def parse(page):
    """[(grand prix, team name, seconds)] in the page's order"""
    body = page[page.find("<tbody"):page.find("</tbody>")]
    out = []
    for row in ROW.findall(body):
        cells = [text(c) for c in CELL.findall(row)]
        if len(cells) < 3:
            continue
        m = re.match(r"(\d+(?:\.\d+)?)\s*s?$", cells[2])
        if m:
            out.append((cells[0], cells[1], float(m.group(1))))
    return out


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (parc-ferme updater)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except OSError as err:
            if i == tries - 1:
                raise RuntimeError(f"{url}: {err}")
            time.sleep(3 * (i + 1))


def match(rows, season):
    """round -> entry; the page runs in calendar order, so rows go to the raced rounds in turn,
    and a team the page names that didn't race that round is left out"""
    raced = [r for r in season["rounds"] if r["results"]]
    out = {}
    for (gp, name, t), r in zip(rows, raced):
        team = TEAMS.get(name.lower())
        if team and team in {x["c"] for x in r["results"]}:
            out[str(r["round"])] = {"gp": gp, "team": team, "time": t}
        else:
            print(f"fastest stops: {gp} {name} not matched to round {r['round']}")
    return out


def read(year, season):
    """True when the file changed"""
    data = {"rounds": match(parse(get(URL.format(year=year))), season)}
    if data["rounds"] and data != load(year):
        store.write_json(path(year), data)
        return True
    return False


def fill(year, season, now):
    """the current season once an hour for a week after a race whose award isn't in yet"""
    import sitegen
    if year < FIRST:
        return False
    saved = load(year)
    have = (saved or {}).get("rounds", {})
    due = saved is None
    for r in season["rounds"]:
        if not r["results"] or not r["sessions"].get("R"):
            continue
        age = now - sitegen.when(r["sessions"]["R"])
        if str(r["round"]) not in have and timedelta(hours=1) < age < timedelta(days=7) and now.minute < 10:
            due = True
    return read(year, season) if due else False


def backfill(seasons):
    """past seasons with no file yet, one a run"""
    for s in seasons:
        if FIRST <= s["year"] and s.get("complete") and load(s["year"]) is None:
            return read(s["year"], s)
    return False


def driver(crew, team, pits):
    """the driver behind a crew's award stop: that team's quickest stop of the race in OpenF1"""
    best = None
    for d, _, _, stop in pits or []:
        if team.get(d) == crew and stop and 1.0 < stop < 6 and (best is None or stop < best[0]):
            best = (stop, d)
    return best[1] if best else None
