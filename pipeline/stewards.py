"""The stewards' decisions for every race weekend, 2023 on, from the FIA's own document list.

The FIA publishes every summons, offence, infringement and decision as a numbered PDF on
fia.com. Only the list is read, never the PDFs: each document's number, title, time and link,
kept as stewards/<year>/<round>.json. The cars named in a title ("Car 81") are matched to the
drivers who raced them.

A weekend is read again once an hour (the first updater run of each hour) for ten days after
its race, since decisions and right of review notes can land days later, then left alone.
Older weekends without a file are filled in three at a time. A file is only written when
its list changes, so a quiet hour makes no commit.
"""
import html
import re
import time
import urllib.parse
import urllib.request
from datetime import timedelta

import store

FIRST = 2023
BASE = "https://www.fia.com/documents/championships/fia-formula-one-world-championship-14"
KEEP = re.compile(r"^(Summons|Offence|Infringement|Decision|Reprimand|Right of Review|Protest|Petition|Penalty)", re.I)
CAR = re.compile(r"\bCars?\s+((?:\d{1,2}(?:\s*(?:,|and|&)\s*)?)+)", re.I)
_seasons = {}


def path(year, rnd):
    return store.ROOT / "stewards" / str(year) / f"{rnd}.json"


def load(year, rnd):
    try:
        return store.read_json(path(year, rnd))
    except FileNotFoundError:
        return None


def get(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (parc-ferme.pages.dev)"})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except OSError as err:
            if i == tries - 1:
                raise RuntimeError(f"fia.com: {err}") from err
            time.sleep(3 * (i + 1))


def season_url(year):
    if not _seasons:
        for y, sid in re.findall(r"/season/season-(\d{4})-(\d+)", get(BASE)):
            _seasons[int(y)] = f"{BASE}/season/season-{y}-{sid}"
    return _seasons.get(year)


def events(year):
    """the season's events in race order, as the FIA names them"""
    page = get(season_url(year))
    names = [html.unescape(e).strip() for e in re.findall(r'<div class="event-title[^"]*">([^<]+)</div>', page)]
    names += [html.unescape(m).strip() for m in
              re.findall(r'href="/decision-document-list/nojs/\d+"[^>]*>\s*(?:<[^>]+>\s*)*([^<]+)', page)]
    seen = []
    for n in names:
        if n and n not in seen and "test" not in n.lower():
            seen.append(n)
    return list(reversed(seen))


def parse(page):
    """every stewards' document on an event page, in the order they came out; older pages
    have no "Doc N" in the title, so those have no number"""
    out = []
    for block in page.split('class="document-row')[1:]:
        href = re.search(r'href="([^"]*decision-document/[^"]+\.pdf)"', block)
        title = re.search(r'<div class="title">(.*?)<div class="published">', block, re.S)
        when = re.search(r"(\d{2})\.(\d{2})\.(\d{2})\s+(\d{2}:\d{2})", block)
        if not (href and title and when):
            continue
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title.group(1)))).strip()
        m = re.match(r"Doc (\d+)\s*-\s*(.+)", text)
        n, rest = (int(m.group(1)), m.group(2)) if m else (None, text)
        if not KEEP.match(rest):
            continue
        kind = rest.split(" - ")[0].strip().capitalize()
        cars = []
        for group in CAR.findall(rest):
            for c in re.findall(r"\d{1,2}", group):
                if int(c) not in cars:
                    cars.append(int(c))
        what = rest.split(" - ")[-1].strip() if " - " in rest else rest
        dd, mm, yy, t = when.groups()
        out.append({"n": n, "kind": kind, "what": what, "cars": cars, "at": f"20{yy}-{mm}-{dd} {t}",
                    "url": "https://www.fia.com" + urllib.parse.quote(href.group(1))})
    out.sort(key=lambda x: (x["at"], x["n"] or 0))
    return out


def fetch(year, rnd, fia_name):
    page = get(season_url(year) + "/event/" + urllib.parse.quote(fia_name))
    numbers = {int(x["no"]): x["d"] for x in rnd["results"] if str(x.get("no") or "").isdigit()}
    docs = parse(page)
    for doc in docs:
        doc["drivers"] = [numbers[c] for c in doc["cars"] if c in numbers]
    return {"event": fia_name, "docs": docs}


def fill(year, season, now, limit=3):
    """recent weekends every hour for ten days, older ones without a file a few at a time"""
    import sitegen
    if year < FIRST:
        return False
    rounds = [r for r in season["rounds"] if r["results"] and r["sessions"].get("R")]
    due = []
    for r in rounds:
        age = now - sitegen.when(r["sessions"]["R"])
        if age < timedelta(hours=1):
            continue
        if age < timedelta(days=10):
            if now.minute < 10 or not load(year, r["round"]):
                due.append(r)
        elif not load(year, r["round"]):
            due.append(r)
    if not due:
        return False
    due.sort(key=lambda r: -r["round"])
    names = events(year)
    by_round = {i + 1: n for i, n in enumerate(names)} if len(names) == len(season["rounds"]) else {}
    changed = False
    for r in due[:limit]:
        name = by_round.get(r["round"]) or next((n for n in names if n.lower() == r["name"].lower()), None)
        if not name:
            print(f"stewards: no FIA event for {r['name']}")
            continue
        data = fetch(year, r, name)
        if load(year, r["round"]) != data:
            store.write_json(path(year, r["round"]), data)
            changed = True
    return changed


def publish(out):
    """copies every weekend's list into the site data"""
    changed = False
    root = store.ROOT / "stewards"
    if not root.exists():
        return False
    for f in root.glob("*/*.json"):
        data = store.read_json(f)
        changed |= store.write_json(out / "stewards" / f.parent.name / f.name, {"docs": data["docs"]})
    return changed
