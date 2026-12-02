# Parc Fermé

A one-stop site for Grand Prix racing data. Standings, driver records, race data and studies on the questions fans keep arguing about, all in one place.

I'm building it one feature at a time. Right now the homepage has the driver and team standings, the last race result and a countdown to the next session, and every driver since 1950 has a page with their career numbers, how they finished each season and every win, plus the battle with their teammate for drivers on this year's grid. Finished seasons get a season wrapped story under their standings. The compare page puts any two drivers since 1950 side by side, careers, title finishes by season, and every race they had against each other or as teammates. The races page has this weekend and every session of the season in your own time zone, then every Grand Prix since 1950, with a lap chart, gaps and lap times from 1996 and tyre strategies, safety cars and weather from 2023. Every race from 2026 also has a replay: each car on the real track, second by second, with a live timing tower, the lap chart as the timeline, and what the data says once the flag drops. The analysis page answers eleven things people ask about the current era, like whether Antonelli will be the youngest champion or whether Hamilton's move to Ferrari worked, and the answers update after every race. Below them are the longer reads, how much the car decides compared with the driver, and how retirements almost vanished from racing. The car or driver page covers every season since 2023 with one model fitted over every racing lap and qualifying run: each lap is the car that weekend, plus the driver that season, plus fuel, tyre compound and age, traffic, anything that went on that weekend and lap to lap scatter, all fitted at once with heavy-tailed spreads so damage, failures and team orders count for as little as the numbers say they should. Cars get an engineering profile from telemetry of every fastest qualifying lap (top speed, power, traction, slow, medium and fast corners), plus tyre wear, pit stops and failures, and drivers get a grade with a range showing how sure it is. Race control messages mark damage and penalties, and the published team radio is turned into text by a small speech model to catch damage, failures and team orders, keeping only what it finds, never the words. Seasons before 2023 don't have the data, so they aren't rated. `pipeline/rating_study.py` checks the model on made-up seasons with known answers and on weekends it never saw. The calendar can also go straight into Google, Apple or Outlook and keeps itself up to date there. The pages link into each other and pick up new data on their own: a result leads to its race, a race shows what race control and the radio said about it, a team page shows its car's profile each season, a driver page their grade against their car, and so on.

## How the data stays up to date

I didn't want the site to depend on someone else's API being up, so it keeps its own copy of the data on the repo's `data` branch. `archive/` has every finished season back to 1950, one file each, written once and never touched again. `current/` has the season in progress. `site/` holds the files the pages actually read, generated from the other two.

The updater is a GitHub Action. GitHub's own schedule is best effort and can skip hours at a time, so a tiny Cloudflare Worker (`worker/timer.js`) starts it every 10 minutes instead, with GitHub's schedule kept as an hourly backup. Almost every run ends straight away without touching the API. It knows the time of every session from the calendar, so it only starts checking once a qualifying, sprint or race is over, with one tiny request to see if the result is out. For the first 6 hours after a session it checks every run, then once an hour for two days. There's also one full check a day to catch penalties and calendar changes. When something new shows up it fetches the season, rebuilds the site files, commits them to the `data` branch and asks Cloudflare for a single build. If nothing changed, nothing gets committed or built.

Cloudflare's build (`pipeline/build.py`) never calls the API either, it just copies the site files from the `data` branch. So an API outage can't break a deploy, the site keeps showing the last good data. It also writes a real page for every race and driver, with its own title, description and a plain result summary, plus the sitemap, so search engines and link previews don't need to run any JavaScript.

Once a month another Action saves Jolpica's full database dump as a release asset, as a backup of the backup. That same dump is where the lap-by-lap data comes from, so a second Action rebuilds the lap charts from it afterwards with no API calls at all. Races newer than the dump get their laps from the API a few hours after the flag, one race per run, and tyres, safety cars and weather come from OpenF1's free tier, which allows 30 requests a minute, so those calls are spaced two seconds apart.

## Limits I'm working within

The Jolpica API allows 4 requests a second and 500 an hour, shared by everyone on the same IP. A normal update is about 15 requests, and the one-time backfill of all 76 finished seasons was spread out at one request every 7.5 seconds to stay under the hourly cap. GitHub's scheduled runs often come late or not at all, which is why the Worker does the waking; Cloudflare's free plan gives it 100,000 runs a day and it uses 144. Cloudflare's free plan allows 500 builds a month, and this uses a handful per race weekend.

Live timing during sessions isn't free anywhere I've found, so for now the site updates after each session rather than during it (since this is a totally cost free version maybe in future might upgrade it )

## Security

Every GitHub Action is pinned to the exact commit of its latest release, not a tag that could be moved, and Dependabot opens a pull request when a new release comes out. Each workflow starts with no permissions and each job only gets what it needs, the code checkout doesn't keep the GitHub token on disk, and form inputs reach scripts through environment variables and get checked, never pasted into the shell. The only secret in the repo is the Cloudflare deploy hook, and only the update step sees it. The Worker holds one GitHub token, limited to this repo and to starting workflows, and its one public address only fetches F1 team radio clips, for requests carrying the token GitHub signs for this repo's radio workflow, so it can't be used as an open proxy.

The Cloudflare build checks every path in the archive it downloads, so nothing outside `site/data/` and nothing but JSON can be written. The updater refuses an API answer that has less data than the store already holds, so an outage or a half-broken response can't wipe anything. The site itself sends a strict content security policy (only its own scripts, plus Google Fonts), can't be framed, and is HTTPS only. All data goes into the page as text, never as HTML.

## Data

Results, qualifying, sprints, standings and the calendar come from the Jolpica API, which carries on the old Ergast database. Qualifying results are missing before 1994 and patchy from 1996 to 2002, so a pole is the fastest qualifier where those results exist and the driver starting from pole where they don't. Lap times and pit stops come from Jolpica too, from 1996 on. Tyre stints, safety cars and weather come from OpenF1, which starts in 2023. OpenF1 sometimes misses a pit stop, so stints are checked against Jolpica's pit stops and a stint with no recorded tyre shows as "not recorded". Replays use OpenF1's car positions, twice a second and kept as distance along the traced track so the dots follow every corner, about 26 requests a race, fetched once a few hours after the flag and kept on the `data` branch, so a replay never depends on OpenF1 again. OpenF1 closes its free API from 30 minutes before any session until 30 minutes after it ends, so the updater leaves it alone during those windows. Practice and sprint qualifying timesheets also come from OpenF1, one request per session, picked up by the updater about half an hour after each session ends. Track outlines come from the replays where there is one, and for circuits without a replay from the open [f1-circuits](https://github.com/bacinger/f1-circuits) map data (MIT, see `pipeline/maps-LICENSE.md`).

## Running it locally

Everything is plain Python 3 with no packages to install.

```
python pipeline/update.py      check for new data (set PF_FORCE=1 to fetch anyway)
python pipeline/backfill.py    fill in missing finished seasons, slowly
python pipeline/build.py       copy the site files from the data branch into site/data
```

`PF_STORE` points at a checkout of the `data` branch (by default `./store`). After `build.py`, any static server pointed at `site/` shows the site.

## Folders

```
pipeline/
  api.py        talks to the API, pages through long lists, waits when rate limited
  season.py     fetches one season into the format the store uses
  store.py      reads and writes the data branch
  sitegen.py    turns the store into the files the pages read, no API calls
  compare.py    the search list and a results file for every driver, for the compare page
  laps.py       lap positions, lap times and pit stops, from the dump or the API
  openf1.py     tyre stints, safety cars and weather from OpenF1, 2023 on
  races.py      the race explorer's files, one per race
  racedata.py   rebuilds all race data from the latest dump
  questions.py  the questions on the analysis page, worked out after every update
  studies.py    the studies on the analysis page, from every season in the store
  practice.py   practice and sprint qualifying times from OpenF1, 2023 on
  ratings.py    the car or driver page, 2023 on
  laptime.py    the lap-time model behind it: car, driver, fuel, tyres, traffic and incidents
  carprofile.py what each car is good at, from qualifying telemetry
  trackside.py  race control messages and fastest-lap telemetry from OpenF1, 2023 on
  radio.py      team radio read for damage, failures and team orders, 2023 on
  rating_study.py  how the model is checked, run by hand
  speed.py      qualifying speed trap readings from OpenF1, 2023 on
  maps.py       circuit outlines from open map data, for tracks with no replay
  replay.py     race replays from OpenF1 car positions, 2026 on
  findings.py   the cards a replay shows at the flag
  update.py     the schedule-aware updater
  backfill.py   one-time fill of the archive
  build.py      what Cloudflare runs
  pages.py      race and driver pages and the sitemap, written during the build
site/           the pages Cloudflare Pages serves
site/assets/    styles, scripts and icon
.github/workflows/
  update.yml    started every 10 minutes, does nothing unless a session just ended or the daily check is due
  backfill.yml  run by hand to fill the archive
  backup.yml    monthly copy of the full database dump
  racedata.yml  after each backup, rebuilds the lap charts and fills in OpenF1 data
  radio.yml     once a day, reads the team radio of new races through the Worker
worker/
  timer.js      Cloudflare Worker cron that starts update.yml, and fetches team radio for radio.yml
```

## How some numbers are counted

The title fight works in two layers. The maths is exact: it adds up the points still on offer in the races and sprints left, using the season's own scoring read from the results, and anyone who can't reach the leader's current total is out. The chances come from replaying the rest of the season 10,000 times, where each driver's finishing spot in every race is drawn from their own results this season, recent ones weighted a little more, with a retirement chance based on their record. The seed comes from the data, so the same results always give the same numbers. It's a guide to the maths, not a prediction, so nobody shows 0% while they can still mathematically win and nobody shows 100% until it's settled. The same runs give everyone's chance of a top 3 finish. Who's locked into the top 3 or can't reach it is exact maths, and the "guaranteed with N more points" line counts the fact that rivals share the points on offer, so three of them can't all win the same race.

Titles only count finished seasons, so a driver leading the current season isn't a champion yet. Poles are counted as being fastest in qualifying, so they can differ by a few from the official record, which takes away poles after exclusions and gave them to the sprint winner on the 2021 sprint weekends. Hamilton, for example, shows 107 here against an official 104. The teammate battle only counts rounds where both cars were in the race, and the team's finishing order decides it, so a retirement counts as a loss.

This is an independent, non-commercial fan project. It isn't associated with Formula 1 companies or any team.
