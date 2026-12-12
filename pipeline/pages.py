"""Real HTML for every race and driver page, plus the sitemap, written at build time.

The pages still draw everything with JavaScript, but search engines and link previews
get a proper title, description and a plain result summary without running any.
"""
import json
from datetime import date, datetime
from email.utils import format_datetime
from html import escape
from pathlib import Path

SITE = "https://parc-ferme.pages.dev"
ROOT = Path(__file__).resolve().parent.parent / "site"
DATA = ROOT / "data"
DEFAULT_IMAGE = f"{SITE}/assets/share.png"
STATIC = ["", "standings", "races", "drivers", "teams", "circuits", "compare", "ratings", "analysis", "grid"]


def read(p):
    return json.loads(Path(p).read_text())


def long_date(iso):
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def image(rel):
    """a share image drawn for this page, else the site's own"""
    return f"{SITE}/data/og/{rel}" if (DATA / "og" / rel).exists() else f"{SITE}/assets/share.png"


def fill(template, url, title, desc, h1_id, h1, extra_head="", swap=None, static="", img=None):
    """drop page specific bits into a page shell"""
    t = template.replace('<meta name="robots" content="noindex">\n', "")
    t = t.replace(t[t.index("<title>"):t.index("</title>") + 8], f"<title>{escape(title)}</title>")
    start = t.index('<meta name="description"')
    t = t[:start] + f'<meta name="description" content="{escape(desc)}">' + t[t.index(">", start) + 1:]
    head = (f'<link rel="canonical" href="{SITE}{url}">\n'
            f'<meta property="og:type" content="website">\n'
            f'<meta property="og:site_name" content="Parc Fermé">\n'
            f'<meta property="og:title" content="{escape(title)}">\n'
            f'<meta property="og:description" content="{escape(desc)}">\n'
            f'<meta property="og:url" content="{SITE}{url}">\n'
            f'<meta property="og:image" content="{img or DEFAULT_IMAGE}">\n'
            f'<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
            f'<meta name="twitter:card" content="summary_large_image">\n' + extra_head)
    t = t.replace("</head>", head + "</head>", 1)
    t = t.replace(f'id="{h1_id}">Loading<', f'id="{h1_id}">{escape(h1)}<', 1)
    for old, new in (swap or {}).items():
        t = t.replace(old, new, 1)
    if static:
        t = t.replace("</main>", static + "\n</main>", 1)
    return t


def race_page(template, race, info):
    year, rnd = race["year"], race["round"]
    name, c = race["name"], race["circuit"]
    res = race["results"] or race.get("sprint") or []
    if not res and race.get("quali"):
        res = [dict(q, pos=str(q["pos"]), time=q.get("q3") or q.get("q2") or q.get("q1")) for q in race["quali"]]
    session = "race" if race["results"] else "sprint" if race.get("sprint") else "qualifying"
    win = res[0] if res else None
    podium = [r for r in res if r["pos"] in ("2", "3")]
    has = ["Full results"]
    if info.get("laps"):
        has.append("a lap-by-lap chart")
    if info.get("tyres"):
        has.append("tyre strategies")
    title = f"{year} {name}: results" + (", lap chart and tyres" if info.get("tyres") else
                                         " and lap chart" if info.get("laps") else "") + " · Parc Fermé"
    lead = {"race": "won the", "sprint": "won the sprint at the", "qualifying": "took pole for the"}[session]
    desc = (f"{win['name']} {lead} {year} {name} for {win['team']}"
            + (f", ahead of {' and '.join(r['name'] for r in podium)}" if podium else "")
            + ". " + (", ".join(has[:-1]) + " and " + has[-1] if len(has) > 1 else has[0]) + ".")
    where = f"{c['name']}, {c['locality']}, {c['country']} · {long_date(race.get('date'))}"
    event = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{year} {name}",
             "startDate": race.get("date"), "sport": "Formula One",
             "location": {"@type": "Place", "name": c["name"],
                          "address": {"@type": "PostalAddress", "addressLocality": c["locality"],
                                      "addressCountry": c["country"]}}}
    rows = "".join(f"<tr><td>{escape(str(r['pos']))}</td><td>{escape(r['name'])}</td>"
                   f"<td>{escape(r['team'])}</td><td>{escape(r.get('time') or r.get('status') or '')}</td></tr>"
                   for r in res)
    static = (f'<section class="wrap block" id="static-summary">\n<h2>Result</h2>\n'
              f'<table class="results"><thead><tr><th>POS</th><th>DRIVER</th><th>TEAM</th><th>TIME / STATUS</th>'
              f'</tr></thead><tbody>{rows}</tbody></table>\n</section>')
    return fill(template, f"/races/{year}/{rnd}", title, desc, "race-name", name,
                extra_head=f'<script type="application/ld+json">{json.dumps(event)}</script>\n',
                swap={'id="race-where"></p>': f'id="race-where">{escape(where)}</p>'}, static=static,
                img=image(f"races/{year}/{rnd}.png"))


def driver_page(template, d):
    c, s = d["career"], d["season"]
    title = f"{d['name']}: career stats and {s['year']} season · Parc Fermé"
    desc = (f"{d['name']} drives for {d['team']}. {c['races']} Grands Prix, {c['wins']} wins, {c['podiums']} podiums, "
            f"{c['poles']} poles" + (f" and {c['titles']} world titles" if c["titles"] > 1 else
                                     " and a world title" if c["titles"] else "")
            + f". P{s['pos']} in {s['year']} with {s['points']} points so far.")
    person = {"@context": "https://schema.org", "@type": "Person", "name": d["name"], "jobTitle": "Racing driver",
              "memberOf": {"@type": "SportsTeam", "name": d["team"]}}
    static = (f'<section class="wrap block" id="static-summary"><p class="lede">{escape(desc)}</p></section>')
    return fill(template, f"/drivers/{d['id']}", title, desc, "d-last", d["last"],
                extra_head=f'<script type="application/ld+json">{json.dumps(person)}</script>\n',
                swap={'id="d-first"></span>': f'id="d-first">{escape(d["first"])}</span>'}, static=static,
                img=image(f"drivers/{d['id']}.png"))


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def circuit_page(template, c):
    where = ", ".join(x for x in (c.get("locality"), c.get("country")) if x)
    span = str(c["first"]) if c["first"] == c["last"] else f"{c['first']} to {c['last']}"
    title = f"{c['name']}: every F1 winner and record · Parc Fermé"
    desc = f"{c['name']} in {where} has held {plural(c['held'], 'championship race')}, {span}."
    if c["topDrivers"]:
        t = c["topDrivers"][0]
        desc += f" {t['name']} has won there the most, {plural(t['wins'], 'time')}."
    if c["races"] and c["races"][0]["winner"]:
        desc += f" Last winner: {c['races'][0]['winner']['name']} in {c['races'][0]['year']}."
    rows = "".join(f"<tr><td>{r['year']}</td><td>{escape(r['winner']['name']) if r['winner'] else ''}</td>"
                   f"<td>{escape(r['winner']['team']) if r['winner'] else ''}</td></tr>" for r in c["races"])
    static = (f'<section class="wrap block" id="static-summary">\n<h2>Winners</h2>\n<table><thead><tr><th>YEAR</th>'
              f'<th>WINNER</th><th>TEAM</th></tr></thead><tbody>{rows}</tbody></table>\n</section>')
    return fill(template, f"/circuits/{c['id']}", title, desc, "c-name", c["name"], static=static)


def team_page(template, t):
    span = str(t["first"]) if t["first"] == t["last"] else f"{t['first']} to {t['last']}"
    title = f"{t['name']}: F1 wins, titles and drivers · Parc Fermé"
    desc = (f"{t['name']} raced in Formula 1 from {span}: {plural(t['entries'], 'race')}, {plural(t['wins'], 'win')}, "
            f"{plural(t['poles'], 'pole')}")
    if t["titles"]:
        n = len(t["titles"])
        desc += f" and {n} constructors' title" + ("" if n == 1 else "s")
    desc += "."
    static = f'<section class="wrap block" id="static-summary"><p class="lede">{escape(desc)}</p></section>'
    return fill(template, f"/teams/{t['id']}", title, desc, "t-name", t["name"], static=static)


def career_page(template, p):
    yrs = [s["year"] for s in p["seasons"]]
    span = str(yrs[0]) if yrs[0] == yrs[-1] else f"{yrs[0]} to {yrs[-1]}"
    title = f"{p['name']}: F1 career, wins and seasons · Parc Fermé"
    desc = (f"{p['name']} raced in Formula 1 from {span} for {', '.join(t['name'] for t in p['teams'][:4])}. "
            f"{plural(p['starts'], 'start')}, {plural(p['wins'], 'win')}, {plural(p['podiums'], 'podium')}")
    if p["titles"]:
        desc += f" and {plural(len(p['titles']), 'world title')}"
    desc += "."
    person = {"@context": "https://schema.org", "@type": "Person", "name": p["name"], "jobTitle": "Racing driver"}
    static = f'<section class="wrap block" id="static-summary"><p class="lede">{escape(desc)}</p></section>'
    return fill(template, f"/drivers/{p['id']}", title, desc, "d-last", p["last"],
                extra_head=f'<script type="application/ld+json">{json.dumps(person)}</script>\n',
                swap={'id="d-first"></span>': f'id="d-first">{escape(p["first"])}</span>'}, static=static)


def link_list(items, cls="static-links"):
    return f'<ul class="{cls}">' + "".join(f'<li><a href="{h}">{escape(t)}</a>{escape(x)}</li>' for h, t, x in items) + "</ul>"


def directory(name):
    """plain html for the list pages, so their links and numbers are there before any script runs"""
    sched = read(DATA / "schedule.json")
    year = sched["season"]
    if name == "":
        home = read(DATA / "home.json")
        nxt = next((r for r in sched["rounds"] if not r.get("winner") and r["race"] > now_iso()), None)
        parts = []
        if nxt:
            c = nxt["circuit"]
            parts.append(f'<h2>Next race</h2><p>Round {nxt["round"]} of {len(sched["rounds"])}: the {escape(nxt["name"])} at '
                         f'<a href="/circuits/{c["id"]}">{escape(c["name"])}</a>, {escape(c["locality"])}, {escape(c["country"])}, '
                         f'on {nxt["race"][:10]}.</p>')
        # before a new season starts there is no title fight and no table yet
        champ = home.get("champion") or next((d for d in (home.get("title") or {}).get("drivers", []) if d.get("clinched")), None)
        if champ:
            parts.append(f'<p><a href="/drivers/{champ["id"]}">{escape(champ["name"])}</a> is the {year} world champion.</p>')
        if home["standings"]:
            parts.append(f'<h2>{year} standings, {escape(home["standingsNote"])}</h2>' + link_list(
                (f'/drivers/{d["id"]}', d["driver"], f' {d["team"]}, {d["points"]} points, {plural(d["wins"], "win")}') for d in home["standings"][:10]))
        last = home.get("lastRace")
        if last and last.get("results"):
            w = last["results"][0]
            parts.append(f'<h2>Last race</h2><p>{escape(w["driver"])} won the {escape(last["name"])} on {escape(last["dateLabel"])}.</p>')
        run = [r for r in sched["rounds"] if r.get("winner")]
        if run:
            parts.append(f'<h2>{year} races</h2>' + link_list((f'/races/{year}/{r["round"]}', r["name"], f' round {r["round"]}') for r in run))
        return "\n".join(parts)
    if name == "drivers":
        grid = read(DATA / "drivers.json")["drivers"]
        out = f'<h2>The {year} grid</h2>' + link_list((f'/drivers/{d["id"]}', d["name"], f' {d["team"]}') for d in grid)
        careers = []
        for src in sorted((DATA / "careers").glob("*.json")):
            c = read(src)
            careers.append((c["name"].split()[-1], c))
        careers.sort(key=lambda x: (x[0], x[1]["name"]))
        out += '<h2>Every driver since 1950</h2>' + link_list(
            (f'/drivers/{c["id"]}', c["name"], f' {c["seasons"][0]["year"]}–{c["seasons"][-1]["year"]}') for _, c in careers)
        return out
    if name == "circuits" and (DATA / "circuits" / "index.json").exists():
        cs = read(DATA / "circuits" / "index.json")["circuits"]
        return '<h2>Every circuit</h2>' + link_list(
            (f'/circuits/{c["id"]}', c["name"], f' {c["locality"]}, {c["country"]}, {plural(c["held"], "race")}') for c in cs)
    if name == "teams" and (DATA / "teams" / "index.json").exists():
        ts = read(DATA / "teams" / "index.json")["teams"]
        return '<h2>Every constructor</h2>' + link_list(
            (f'/teams/{t["id"]}', t["name"], f' {t["first"]}–{t["last"]}, {plural(t["wins"], "win")}') for t in ts)
    if name == "races":
        # this season's calendar first, then every season's races
        out = [f'<h2>{year} calendar</h2>' + link_list(
            (f'/races/{year}/{r["round"]}' if r.get("winner") else f'/circuits/{r["circuit"]["id"]}', r["name"],
             f' round {r["round"]}, {r["race"][:10]}') for r in sched["rounds"])]
        for y in read(DATA / "races" / "index.json")["years"]:
            season = read(DATA / "races" / f"{y['year']}.json")
            items = [(f'/races/{y["year"]}/{r["round"]}', r["name"], "") for r in season["rounds"] if r.get("winner") or r.get("page")]
            if items:
                out.append(f'<h2>{y["year"]}</h2>' + link_list(items, "static-links inline"))
        return "".join(out)
    if name == "analysis":
        parts = []
        if (DATA / "questions.json").exists():
            parts.append('<h2>Questions</h2>' + link_list(
                (f'/analysis#{q["id"]}', q["q"], f' {q["answer"]}') for q in read(DATA / "questions.json")["questions"]))
        if (DATA / "studies.json").exists():
            parts.append('<h2>Studies</h2>' + link_list(
                (f'/analysis#{x["id"]}', x["title"], f' {x["answer"]}') for x in read(DATA / "studies.json")["studies"]))
        return "".join(parts)
    if name == "standings":
        home = read(DATA / "home.json")
        return (f'<h2>{year} drivers, {escape(home["standingsNote"])}</h2>' + link_list(
            (f'/drivers/{d["id"]}', d["driver"], f' {d["points"]} points') for d in home["standings"])
            + '<h2>Constructors</h2>' + link_list((f'/teams/{t["id"]}', t["team"], f' {t["points"]} points') for t in home["teams"]))
    return ""


def now_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


START, END = "<!-- directory -->", "<!-- /directory -->"


def write_directories():
    """fill the marked block on the list pages, replaced on every build"""
    for name in ("", "drivers", "circuits", "teams", "races", "analysis", "standings"):
        path = ROOT / f"{name or 'index'}.html"
        t = path.read_text()
        if START not in t:
            continue
        body = directory(name)
        block = f'{START}<section class="wrap block static-dir" id="static-dir" aria-label="Site directory">{body}</section>{END}' if body else f"{START}{END}"
        t = t[:t.index(START)] + block + t[t.index(END) + len(END):]
        path.write_text(t)


def write_home():
    """the next race and its sessions written into the homepage, so it reads right before the scripts run"""
    import re
    from datetime import datetime, timedelta, timezone
    path = ROOT / "index.html"
    try:
        sched = read(DATA / "schedule.json")
    except FileNotFoundError:
        return
    now = datetime.now(timezone.utc)
    when = lambda iso: datetime.fromisoformat(iso.replace("Z", "+00:00"))
    race = next((r for r in sched["rounds"] if not r.get("winner") and when(r["race"]) + timedelta(hours=4) > now), None)
    t = path.read_text()
    if race:
        c = race["circuit"]
        title, name = f"Round {race['round']} of {len(sched['rounds'])}", race["name"]
        meta = f"{c['name']}, {c['locality']}, {c['country']}"
        rows = "".join(f'<li class="ns"><span class="ns-label">{escape(x["label"])}</span>'
                       f'<span class="ns-time mono">{when(x["start"]):%a %d %b, %H:%M} UTC</span><span class="ns-flag"></span></li>'
                       for x in race["sessions"])
    else:
        title, name, meta, rows = "season complete", f"{sched['season']} season complete", "", ""
    swaps = [
        (r'(<span id="next-round">)[^<]*(</span>)', title),
        (r'(<h1 class="next-name" id="next-name">)[^<]*(</h1>)', name),
        (r'(<p class="next-meta" id="next-meta">)[^<]*(</p>)', meta),
        (r'(<ul class="next-sessions" id="next-sessions"[^>]*>).*?(</ul>)', rows),
    ]
    for pattern, value in swaps:
        t = re.sub(pattern, lambda m: m.group(1) + (value if pattern.startswith("(<ul") else escape(value)) + m.group(2), t, count=1, flags=re.S)
    path.write_text(t)


def ics_text(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_fold(line):
    """calendar lines stop at 75 bytes, the rest carries on after a space"""
    raw, out = line.encode(), []
    while len(raw) > 75:
        cut = 75 if not out else 74
        while (raw[cut] & 0xC0) == 0x80:     # never split a character
            cut -= 1
        out.append(raw[:cut].decode())
        raw = raw[cut:]
    out.append(raw.decode())
    return "\r\n ".join(out)


def write_calendars():
    """subscribe-able feeds of the season: every session, or just qualifying, sprints and races"""
    try:
        sched = read(DATA / "schedule.json")
    except FileNotFoundError:
        return
    flat = lambda iso: iso.replace("-", "").replace(":", "")[:15] + "Z"    # 20261129T130000Z
    stamp = flat(now_iso())
    feeds = {"all": (None, "Parc Fermé, every session"), "races": ({"SQ", "SR", "Q", "R"}, "Parc Fermé, qualifying and races")}
    folder = ROOT / "calendar"
    folder.mkdir(exist_ok=True)
    for name, (kinds, title) in feeds.items():
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//parc-ferme.pages.dev//schedule//EN", "CALSCALE:GREGORIAN",
                 "METHOD:PUBLISH", f"X-WR-CALNAME:{ics_text(title)}", "X-PUBLISHED-TTL:PT6H", "REFRESH-INTERVAL;VALUE=DURATION:PT6H"]
        for r in sched["rounds"]:
            c = r["circuit"]
            for x in r["sessions"]:
                if kinds and x["type"] not in kinds:
                    continue
                link = f"{SITE}/races/{sched['season']}/{r['round']}"
                lines += ["BEGIN:VEVENT",
                          f"UID:{sched['season']}-{r['round']}-{x['type']}@parc-ferme.pages.dev",
                          f"DTSTAMP:{stamp}", f"DTSTART:{flat(x['start'])}", f"DTEND:{flat(x['end'])}",
                          f"SUMMARY:{ics_text(r['name'] + ': ' + ('Race' if x['type'] == 'R' else x['label']))}",
                          f"LOCATION:{ics_text(c['name'] + ', ' + c['locality'] + ', ' + c['country'])}",
                          f"DESCRIPTION:{ics_text('Round ' + str(r['round']) + ' of ' + str(len(sched['rounds'])) + '. Results and replays: ' + link)}",
                          f"URL:{link}", "END:VEVENT"]
        lines.append("END:VCALENDAR")
        (folder / f"{name}.ics").write_text("\r\n".join(ics_fold(l) for l in lines) + "\r\n", encoding="utf-8", newline="")


def build():
    write_directories()
    write_home()
    write_calendars()
    # the date each race was run, so every page in the sitemap carries the day it last really changed
    seasons = {y["year"]: read(DATA / "races" / f"{y['year']}.json") for y in read(DATA / "races" / "index.json")["years"]}
    when = {(year, r["round"]): r["date"] for year, season in seasons.items() for r in season["rounds"] if r.get("date")}
    season_end = {year: max((r["date"] for r in season["rounds"] if r.get("date")), default=None) for year, season in seasons.items()}
    latest = max((r["date"] for season in seasons.values() for r in season["rounds"] if r.get("done") and r.get("date")),
                 default=now_iso()[:10])
    urls = [(f"{SITE}/{p}", latest) for p in STATIC]
    race_tpl = (ROOT / "race.html").read_text()
    count = 0
    for year, season in seasons.items():
        y = {"year": year}
        for info in season["rounds"]:
            src = DATA / "races" / str(y["year"]) / f"{info['round']}.json"
            if not (info.get("winner") or info.get("page")) or not src.exists():
                continue
            out = ROOT / "races" / str(y["year"]) / f"{info['round']}.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(race_page(race_tpl, read(src), info))
            urls.append((f"{SITE}/races/{y['year']}/{info['round']}", min(info.get("date") or latest, latest)))
            count += 1
    driver_tpl = (ROOT / "driver.html").read_text()
    for d in read(DATA / "drivers.json")["drivers"]:
        src = DATA / "drivers" / f"{d['id']}.json"
        if not src.exists():
            continue
        out = ROOT / "drivers" / f"{d['id']}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(driver_page(driver_tpl, read(src)))
        urls.append((f"{SITE}/drivers/{d['id']}", latest))
        count += 1
    grid = {d["id"] for d in read(DATA / "drivers.json")["drivers"]}
    for kind, tpl, fn, url in (("circuits", "circuit.html", circuit_page, "circuits"),
                               ("teams", "team.html", team_page, "teams")):
        template = (ROOT / tpl).read_text()
        if not (DATA / kind / "index.json").exists():
            continue
        for x in read(DATA / kind / "index.json")[kind]:
            out = ROOT / url / f"{x['id']}.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            data = read(DATA / kind / f"{x['id']}.json")
            out.write_text(fn(template, data))
            if kind == "circuits":
                held = [when.get((r["year"], r["round"])) for r in data.get("races", [])]
                day = max(filter(None, held), default=latest)
            else:
                day = season_end.get(data.get("last")) or latest
            urls.append((f"{SITE}/{url}/{x['id']}", min(day, latest)))
            count += 1
    # chassis-engine entries now live on the builder's page
    if (DATA / "teams" / "index.json").exists():
        merged = read(DATA / "teams" / "index.json").get("merged") or {}
        rules = ROOT / "_redirects"
        have = rules.read_text() if rules.exists() else ""
        add = "".join(f"/teams/{c} /teams/{b} 301\n" for c, b in merged.items() if f"/teams/{c} " not in have)
        if add:
            rules.write_text(have + ("" if have.endswith("\n") or not have else "\n") + add)
        for c in merged:
            (ROOT / "teams" / f"{c}.html").unlink(missing_ok=True)
    career_tpl = (ROOT / "driver.html").read_text()
    for src in sorted((DATA / "careers").glob("*.json")):
        if src.stem in grid:
            continue
        out = ROOT / "drivers" / f"{src.stem}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        person = read(src)
        out.write_text(career_page(career_tpl, person))
        last = person.get("lastRace") or {}
        urls.append((f"{SITE}/drivers/{src.stem}", min(when.get((last.get("year"), last.get("round"))) or latest, latest)))
        count += 1
    # one sitemap per section under an index, so Search Console shows how each part is doing
    parts = {}
    for u, day in urls:
        rest = u[len(SITE) + 1:]
        part = rest.split("/")[0] if "/" in rest else "pages"
        parts.setdefault(part, []).append((u, day))
    (ROOT / "sitemaps").mkdir(exist_ok=True)
    for part, rows in parts.items():
        (ROOT / "sitemaps" / f"{part}.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{u}</loc><lastmod>{day}</lastmod></url>\n" for u, day in rows) + "</urlset>\n")
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <sitemap><loc>{SITE}/sitemaps/{part}.xml</loc><lastmod>{max(d for _, d in rows)}</lastmod></sitemap>\n"
                  for part, rows in parts.items()) + "</sitemapindex>\n")
    feed_xml()
    print(f"wrote {count} pages and a sitemap of {len(urls)} links")


def feed_xml():
    """the same news the homepage feed shows, as RSS for readers and search engines"""
    try:
        items = read(DATA / "feed.json")["items"]
    except (FileNotFoundError, ValueError, KeyError):
        items = []
    when = lambda iso: format_datetime(datetime.fromisoformat(iso.replace("Z", "+00:00")))
    body = "".join(
        "  <item>\n"
        f"    <title>{escape(x['title'])}</title>\n"
        f"    <link>{SITE}{escape(x.get('link') or '/')}</link>\n"
        f"    <guid isPermaLink=\"false\">{escape(x['id'])}</guid>\n"
        f"    <pubDate>{when(x['time'])}</pubDate>\n"
        + (f"    <description>{escape(x['text'])}</description>\n" if x.get("text") else "")
        + "  </item>\n"
        for x in items if x.get("title") and x.get("time"))
    latest = f"  <lastBuildDate>{when(items[0]['time'])}</lastBuildDate>\n" if items else ""
    (ROOT / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
        "  <title>Parc Fermé</title>\n"
        f"  <link>{SITE}/</link>\n"
        f'  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>\n'
        "  <description>F1 results, standings changes and race data as they come in.</description>\n"
        "  <language>en</language>\n" + latest + body + "</channel>\n</rss>\n")
