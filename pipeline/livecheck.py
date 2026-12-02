"""Look at the live site the way a visitor would and fail loudly if something's off.

Runs on a schedule after deploys have had time to land. Checks that the main pages
load, that the key data files aren't empty, and that the live data isn't stuck behind
the data branch (a deploy that never went out).
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import store

SITE = "https://parc-ferme.pages.dev"
PAGES = ["/", "/standings", "/races", "/drivers", "/teams", "/circuits", "/compare", "/ratings", "/analysis",
         "/trivia", "/sitemap.xml", "/feed.xml"]
# how long a new data commit gets to show up live before it counts as stuck
GRACE = timedelta(minutes=30)


def get(path, tries=3):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(SITE + path, headers={"User-Agent": "parc-ferme live check"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as err:
            if attempt == tries - 1:
                return err.code, b""
        except Exception:
            if attempt == tries - 1:
                return None, b""
        time.sleep(5 * (attempt + 1))


def data(path, problems):
    status, body = get("/data/" + path)
    if status != 200:
        problems.append(f"/data/{path} answered {status}")
        return None
    try:
        return json.loads(body)
    except ValueError:
        problems.append(f"/data/{path} isn't valid json")
        return None


def check(now=None):
    now = now or datetime.now(timezone.utc)
    problems = []
    for p in PAGES:
        status, body = get(p)
        if status != 200:
            problems.append(f"{p} answered {status}")
        elif not p.endswith(".xml") and b"<title>" not in body:
            problems.append(f"{p} has no title")

    home = data("home.json", problems) or {}
    if home and not home.get("standings"):
        problems.append("home.json has no standings")
    season = home.get("season")
    last = home.get("lastRace") or {}
    if last.get("round") and season:
        status, _ = get(f"/races/{season}/{last['round']}")
        if status != 200:
            problems.append(f"the last race page /races/{season}/{last['round']} answered {status}")
    if home.get("standings"):
        lead = home["standings"][0]["id"]
        status, _ = get(f"/drivers/{lead}")
        if status != 200:
            problems.append(f"the leader's page /drivers/{lead} answered {status}")

    sched = data("schedule.json", problems)
    if sched is not None and not sched:
        problems.append("schedule.json is empty")
    if season:
        rat = data(f"ratings/{season}.json", problems)
        if rat is not None and not rat.get("cars"):
            problems.append(f"ratings/{season}.json has no cars")

    # the live copy should catch up with the data branch soon after each commit
    live = data("meta.json", problems) or {}
    try:
        branch = store.read_json(store.ROOT / "site" / "meta.json")
    except (FileNotFoundError, ValueError):
        branch = {}
    if live and branch and live.get("updated") != branch.get("updated"):
        made = datetime.fromisoformat(branch["updated"].replace("Z", "+00:00"))
        if now - made > GRACE:
            problems.append(f"live data is from {live.get('updated')} but the data branch has {branch['updated']}")
    return problems


def main():
    problems = check()
    if problems:
        print("problems on the live site:")
        for p in problems:
            print(" - " + p)
        sys.exit(1)
    print("live site looks right")


if __name__ == "__main__":
    main()
