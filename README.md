# Parc Fermé

A one-stop site for Grand Prix racing data. Standings, driver records, race data and studies on the questions fans keep arguing about, all in one place.

I'm building it one feature at a time. Right now the homepage has the driver and team standings, the last race result, a countdown to the next session and a trivia card (a question of the day, a fact at a time and what happened on this day), and once the last race of a season is run, the season as a story of slides you tap through (champion, when it was settled, most wins and poles, the fastest car and the best driver against his car, the closest finish and more; `/?wrapped=2025` plays any past season; one Save image button downloads the whole season as one 4:5 picture with the site address at the bottom, made in the browser, ready to post on X), and every driver since 1950 has a page with their career numbers, how they finished each season and every win, plus the battle with their teammate for drivers on this year's grid. Finished seasons get a season wrapped story under their standings. The compare page puts any two drivers since 1950 side by side, careers, title finishes by season, and every race they had against each other or as teammates. The races page has this weekend and every session of the season in your own time zone, then every Grand Prix since 1950, with a lap chart, gaps and lap times from 1996 and tyre strategies, safety cars and weather from 2023. Every race from 2026 also has a replay: each car on the real track, second by second, with a live timing tower, the lap chart as the timeline, and what the data says once the flag drops. The analysis page is a wall of eleven questions people ask about the current era, each tile leading with its headline number and opening into its own answer with the chart, how it's counted and the next question, like whether Antonelli will be the youngest champion or whether Hamilton's move to Ferrari worked, and the answers update after every race. Below them are the longer reads, how much the car decides compared with the driver, and how retirements almost vanished from racing. The car or driver page covers every season since 2023 with one model fitted over every racing lap and qualifying run: each lap is the car that weekend, plus the driver that season, plus fuel, tyre compound and age, traffic, anything that went on that weekend and lap to lap scatter, all fitted at once with heavy-tailed spreads so damage, failures and team orders count for as little as the numbers say they should. Cars get an engineering profile from telemetry of every fastest qualifying lap (top speed, power, traction, slow, medium and fast corners), plus tyre wear, pit stops and failures, and drivers get a grade with a range showing how sure it is. Race control messages mark damage and penalties, and the published team radio is turned into text by a small speech model to catch damage, failures and team orders, keeping only what it finds, never the words. Seasons before 2023 don't have the data, so they aren't rated. `pipeline/rating_study.py` checks the model on made-up seasons with known answers and on weekends it never saw. The calendar can also go straight into Google, Apple or Outlook and keeps itself up to date there. The pages link into each other and pick up new data on their own: a result leads to its race, a race shows what race control and the radio said about it, a team page shows its car's profile each season, a driver page their grade against their car, and so on.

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

Results, qualifying, sprints, standings and the calendar come from the Jolpica API, which carries on the old Ergast database. Qualifying results are missing before 1994 and patchy from 1996 to 2002, so a pole is the fastest qualifier where those results exist and the driver starting from pole where they don't. From 2026 a pole goes to whoever starts first once grid penalties are applied, the way F1's own pole award counts it (Las Vegas 2026 is Verstappen's, though Antonelli was quickest). Lap times and pit stops come from Jolpica too, from 1996 on. The official fastest pit stop of every race from 2024 comes from formula1.com's DHL award page. Tyre stints, safety cars and weather come from OpenF1, which starts in 2023. OpenF1 sometimes misses a pit stop, so stints are checked against Jolpica's pit stops and a stint with no recorded tyre shows as "not recorded". Replays use OpenF1's car positions, twice a second and kept as distance along the traced track so the dots follow every corner, about 26 requests a race, fetched once a few hours after the flag and kept on the `data` branch, so a replay never depends on OpenF1 again. OpenF1 closes its free API from 30 minutes before any session until 30 minutes after it ends, so the updater leaves it alone during those windows. Until Jolpica has a result, the site shows OpenF1's classification marked provisional, read again once an hour for three days so a penalty given after the flag moves the order. Practice and sprint qualifying timesheets also come from OpenF1, one request per session, picked up by the updater about half an hour after each session ends. Track outlines come from the replays where there is one, and for circuits without a replay from the open [f1-circuits](https://github.com/bacinger/f1-circuits) map data (MIT, see `pipeline/maps-LICENSE.md`).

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
  sections.py   time through straights and low, medium and high speed corners
  grid.py       next season's line-ups against this season's results
  nextcal.py    next season's calendar dates until Jolpica has the season
  stewards.py   the stewards' documents for each weekend, from fia.com
  dhl.py        the official fastest pit stop of each race, from formula1.com
  carscore.py   the car order: race and one lap with the driver taken out, quicker car of each team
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
  pages.py      race and driver pages, the sitemap and the RSS feed, written during the build
  livecheck.py  looks at the live site and fails if a page or a deploy is broken
site/           the pages Cloudflare Pages serves
site/assets/    styles, scripts and icon
.github/workflows/
  update.yml    started every 10 minutes, does nothing unless a session just ended or the daily check is due
  backfill.yml  run by hand to fill the archive
  backup.yml    monthly copy of the full database dump
  racedata.yml  after each backup, rebuilds the lap charts and fills in OpenF1 data
  radio.yml     once a day, reads the team radio of new races through the Worker
  live-check.yml  every few hours, runs livecheck.py against the live site
worker/
  timer.js      Cloudflare Worker cron that starts update.yml, and fetches team radio for radio.yml
```

## Car or driver

This is the page that tries to answer who got the most out of their car. It covers every season from 2023, because that's when the telemetry, tyre and gap data starts. Before that there isn't enough to do it properly, so those seasons aren't rated.

**The model.** Every clean racing lap since 2023 is read as the car that weekend, plus the driver that season, plus fuel burning off, plus the tyre's compound and age, plus traffic (within one or two seconds of the car ahead), plus anything that went on that weekend, plus lap to lap scatter. Qualifying is read the same way, one lap per driver per weekend from the last session they set a time in. Everything is fitted at once, so no part can take credit for another. The code is `pipeline/laptime.py` and `pipeline/ratings.py`.

**Cars.** Cars are ranked by `pipeline/carscore.py`: how far a lap each car is behind the best one with the driver taken out. Two readings of every weekend go in. The race: every clean race lap from the lap-time model, the car's pace at the middle of that race's typical dry stint, so its tyre wear is part of it, plus what its driver did that weekend. The lap: every driver's fastest qualifying lap, cut into straights and low, medium and high speed corners (see section times below), with the session taken off (a lap from Q1 ran on a slower track than one from Q3, so it's moved to Q3 by how much the same drivers found between the sessions that day; for Q1 to Q2 the drivers who went out in Q2 are used, since the top teams often cruise through Q1), deleted laps dropped (a lap that doesn't match an official time), and weekends where the track moved more than 1.5% between sessions left out. From both readings the driver's own level comes off: race and qualifying joined, each weighted by how sure it is, so a great driver doesn't lift his car and a rookie doesn't sink it. Then only the team's quicker car counts each weekend, because a team can run its second car on older parts, a worse strategy or a setup built around the other driver, and none of that says what the car can do. Which car is quicker is read over the season, not picked lap by lap: taking the better of two noisy readings every weekend flatters a team with two cars by luck alone (about 0.15% a lap on one lap, more than the gap between some cars), so each driver's usual gap to the team's best driver is worked out over the season, both readings are moved onto that driver and averaged, and the better one is kept alone only when the two are far apart, since a slip makes a lap slower, never quicker. Every reading is one value of car plus weekend, fitted over the season with a heavy-tailed spread, so a car missing a weekend doesn't move anyone else and a scrappy weekend barely counts. A race is fifty-odd laps and the grid is set over one, so the race counts twice as much as the lap. The range under each gap comes from refitting 1,000 times on the season's weekends drawn again at random (10th to 90th percentile); two cars whose ranges overlap a lot are close to level. The same refits give a range of places under the rank, like 2–3, shown only when the place isn't certain, so two cars that can't be told apart say so.

**Pace and delivery.** The order is pace only. Reliability gets its own two numbers next to it, never mixed in. *Finish* is the chance of a race distance with no technical failure: failures (retirements with no incident race control reported) over the race distances the car actually ran, plus half a failure so a car that never broke isn't called certain. *Delivery* is the race as a whole: every car against every other, a car that finishes beats one that doesn't, two that finish are settled by how often the first was quicker on the same weekends (race pace with the driver taken out), two that don't count as half. 100 would beat everyone every time, 50 is the middle of the field. A quick car that keeps breaking can be high on pace and lower on delivery, and that gap is the point of showing both.

Three more orders sit behind the switches over the table. *With its lead driver* is the same thing with the driver left in, the car as it actually raced: a team with a great lead driver is ahead there, and the gap between the two orders is roughly what that driver is worth. *First half* and *Second half* run both on each half of the season's rounds, since a car can change a lot through a year (in 2026 Ferrari was second to Mercedes early on, while Red Bull with Verstappen was level with Mercedes late on, after being a second off in Japan). Why taking the driver out is never exact: a driver's level is read from beating teammates, so when a team builds its second car around the other driver, part of that gap is the car and gets credited to the driver; looking at the quicker car only takes out most of it, and the lead driver order shows the other end. The Qualifying and Race pace columns are the two parts of that number, each against the best car on its own. A season without position data yet falls back to pace. Reliability and pit stops aren't speed, so they're shown but never mixed in. What this still can't separate: a driver who's easy on tyres makes his car's wear look better, and the profile figures below (top speed, power, traction, corner speeds) still take the better of the two drivers with no session or driver correction, so they describe the car's character, not the order. The profile comes from telemetry of every driver's fastest qualifying lap (`pipeline/carprofile.py`): top speed, how fast it gains speed flat out from 200 to 290 km/h, traction out of slow corners, and the lowest speed through slow, medium and fast corners against the quickest car at the same corner. Tyre wear is seconds lost per 10 laps of tyre age against the average car, pit stops come from the stop times, failures from retirements with no incident reported.

**Next season's grid.** Once a season is over, `/grid` shows next year's teams and drivers in this year's constructors' order, each driver with how they finished, and a note when someone moves team, steps up to a full-time seat or makes a debut (`pipeline/grid.py`). The line-ups are typed in by hand from the teams' announcements until Jolpica carries the new season.

**Next season's calendar.** Once F1 publishes the next calendar, its weekend dates and pre-season testing are kept by hand in `pipeline/nextcal.py` until Jolpica carries the season, which can take weeks. The homepage then counts down to the start of testing (the start of that day, since session times come later) and the races page offers the new year in its season picker, listing every round with its dates. When Jolpica has the season its rounds take over and the file is dropped.

**Stewards.** Race pages from 2023 list the stewards' documents for the weekend (`pipeline/stewards.py`): every summons, offence, infringement, decision and right of review the FIA publishes on fia.com, read from the FIA's own document list, never the PDFs, so each row is the document's title, the driver it names and a link to the official PDF. Routine notes with no driver (deleted lap times, safety car times) sit on one line under the list. A weekend is read once an hour for ten days after its race, since decisions can land days later, and older weekends were filled in once.

**Section times.** The four columns shown like the TV graphic (high, medium and low speed corners and straights) are time, not speed (`pipeline/sections.py`). Every driver's fastest qualifying lap comes with where the car was on track about four times a second, and its speed trace about as often. Speed alone drifts because distance added up from it slides a few metres a lap, and positions alone have gaps, sometimes most of a second, so distance comes from the speed and the positions pin it to the track. The pole lap's own path is the reference track. A corner is where it turns more than 12 degrees across 80 m, corners closer than 30 m are joined and padded by 15 m each side, and its class comes from the pole car's slowest speed through it: low under 130 km/h, medium under 200, high above. Everything else is a straight. On the car or driver page each part goes through the same session and driver correction and season fit as the car order, so the four columns add up to the same story as the ranking. Checked on seven 2026 weekends, the corner times rank the cars much the same as the corner speeds do (0.88 for medium corners, 0.66 for low), and teammates' gaps don't just slide between corners and straights. Straights agree less with top speed (0.43), which is fair in 2026 when how the battery gets used down a straight matters as much as top speed. The TV graphic uses F1's own position feed, so the numbers won't match it exactly.

**Drivers.** A driver is graded on results against his car, never against his teammate. A teammate is often no fair yardstick: a team can build its car around one driver, give him new parts first and run the other on a worse strategy, so a rookie next to a long-time team leader says little about either. Two readings make the grade. Race: how many places a race a driver finished ahead of what an average driver gets from that car, counting only rivals from other teams, with the par read from every finish of the season (rivals finishing ahead against rivals in quicker cars), so a win in the best car is par rather than a ceiling. The race is judged from where he actually started (rivals who started ahead are part of the par), so a good qualifying isn't counted again in the race result. Qualifying: the same thing for the grid. Both are put on the same scale and added. The range of the grade and of the place (the small numbers under the rank) comes from regrading 1,000 times on the season's rounds drawn again at random, so a driver with a few races only, like a stand-in, or one great day among poor ones, gets a wide one. Retirements, grid penalties and pit lane starts are left out of the results, with one exception: a retirement the driver caused himself counts, as behind every rival who finished. That's when race control named him in a collision as he stopped and the stewards then penalised him for causing it (Pérez in Japan 2023, Stroll in Qatar 2024), since a crash he caused isn't a third factor.

**Pure pace.** Next to the grade sits a second driver number that does use teammates: seconds a lap quicker than an average driver in the same car, straight from the lap-time model below, race and qualifying joined by how sure each is. Teammates are linked across every season since 2023, so a driver who moved teams (Hamilton, Sainz, Hülkenberg) ties two cars together and puts everyone on one scale, the same idea as a teammate network. The small number under it is how far either way it could be. It's never mixed into the grade, since it carries all the problems of a teammate yardstick the grade avoids, and the two orders can disagree: a driver next to a strong teammate can have a modest pace number and still a high grade if the results came.

How quick each car is on the day comes from the lap-time model below, which does need both drivers of a car to measure that car, but only the car: the driver's grade never sees how he did against his teammate. Every race counts in full unless there's evidence a third factor hurt the car: team radio reporting damage or a failure takes that race out for that driver, a black and orange flag or a collision race control names him in takes out the laps after it, and team orders take out the laps after the order. A penalty doesn't make a car slower, so it takes nothing out, and nor does a weekend that's just slower or quicker than usual with no cause, since some tracks suit a driver and some don't, which is the driver. Laps spent being lapped under blue flags aren't used, and a driver's debut season starts from where debuts usually sit rather than from the average driver.

**Racecraft.** Shown next to the grade, not mixed into it. Starts are places gained on the opening lap against the usual gain from that grid slot that season (slots either side pooled in), so a driver on pole isn't marked down for having no one to pass. Penalties are counted from race control.

**How it's tested** (`pipeline/rating_study.py`, run by hand). First on made-up seasons: the real weekends since 2023 are kept as they were, same cars, drivers, laps, tyres and traffic, but every lap time is redrawn from car and driver values I pick, with damage, failures and team orders dropped on about one weekend in twelve. The model has to find the values I picked. Across three such seasons it lands 0.11% a lap from the truth on average with a 0.79 rank correlation, against 0.14% and 0.73 for the method it replaced, and half the teammate pairs come out within 0.05% a lap. Then on weekends it never saw: the real data is split five ways, fitted on four and asked for the gap between teammates on the fifth. It comes out 0.352% a lap off on average against 0.360% before. One weekend's gap is noisy so that difference is small, the made-up seasons show it better. This test also picked how heavy the tails are, the only numbers in the model that aren't worked out from the data each run. The wet number was checked the same way, a driver's wet results against their teammate repeat from one half of the wet races to the other (0.65 correlation), so it isn't just noise.

**Checks in the test suite** (`tests/test_pipeline.py`). Swapping the drivers' names changes no grade. Two equal cars come out level and a slower one places last in every refit. Made-up seasons with abilities I pick come back in the right order (rank correlation above 0.8). A driver with four races gets a wider range of places than the field. A quick car that keeps breaking stays ahead on pace and falls behind on delivery. A retirement only counts against a driver when he was penalised for the collision that ended it. A team whose two cars are equal gets no edge from taking the quicker one, and a team with a slow second car is still judged on its first. A driver who is only good on Saturdays gets a high qualifying number and an average race one, not both.

**What it can't do.** Car and driver can only be told apart through teammates. Two teammates who are both quick or both slow are only pinned down through who else they've driven with, so their ranges are wider. Damage, failures and team orders that neither race control nor the published radio mention are only caught by how far off they look, and the radio is only what F1 chooses to publish.

## Feeds for bots

Everything in the trivia card on the homepage is plain JSON anyone can fetch, from a Discord bot or anything else. No key needed, it refreshes after each race, just cache it instead of fetching on every message.

```
/data/trivia/facts.json       facts, each with an id, category, text and a link back to the data
/data/trivia/quiz.json        questions with q, two or four options, the answer index, an explain line,
                              a table of the numbers behind it, a link, category and difficulty, plus a
                              track svg path and an image link for "which circuit is this" questions
/data/trivia/onthisday.json   races by date, keyed "MM-DD", newest first
/data/trivia/daily.json       a question of the day, keyed "YYYY-MM-DD", set two weeks ahead
/data/og/races/2026/<round>.png   a 1200 by 630 result card for each race this season
/data/og/drivers/<id>.png         the same for each driver
/data/feed.json               new qualifying, sprint and race results, provisional or official, and what
                              changed when the official result lands (also as RSS at /feed.xml)
```

```js
const base = 'https://parc-ferme.pages.dev';
const { questions } = await (await fetch(base + '/data/trivia/quiz.json')).json();
const q = questions[Math.floor(Math.random() * questions.length)];
// q.q, q.options, q.options[q.answer], q.explain, base + q.link
```

## How some numbers are counted

The title fight works in two layers. The maths is exact: it adds up the points still on offer in the races and sprints left, using the season's own scoring read from the results, and anyone who can't reach the leader's current total is out. The chances come from replaying the rest of the season 10,000 times, where each driver's finishing spot in every race is drawn from their own results this season, recent ones weighted a little more, with a retirement chance based on their record. The seed comes from the data, so the same results always give the same numbers. It's a guide to the maths, not a prediction, so nobody shows 0% while they can still mathematically win and nobody shows 100% until it's settled. The same runs give everyone's chance of a top 3 finish. Who's locked into the top 3 or can't reach it is exact maths, and the "guaranteed with N more points" line counts the fact that rivals share the points on offer, so three of them can't all win the same race.

Titles only count finished seasons, so a driver leading the current season isn't a champion yet. Poles are counted as being fastest in qualifying, so they can differ by a few from the official record, which takes away poles after exclusions and gave them to the sprint winner on the 2021 sprint weekends. Hamilton, for example, shows 107 here against an official 104. The teammate battle only counts rounds where both cars were in the race, and the team's finishing order decides it, so a retirement counts as a loss. The teammate battles table under the standings takes each team's pairing that raced together most, stand-ins show on the driver pages instead, and its points include sprints.

On the compare page "as scored" points are each season's championship points, or the race points when only some races counted (no sprints, no dropped scores). "Today's system" re-scores every Grand Prix finish as 25, 18, 15, 12, 10, 8, 6, 4, 2, 1 so eras compare fairly. Until 1990 only a driver's best results counted and before 1979 only a team's best car scored, so the standings totals there are every point scored and the final table uses the official count.

Pit stops from 2024 use the time the car is stopped in the box, which OpenF1 publishes for most stops (not every one, and none before 2024). The standings table ranks crews on their middle stop of the season, so one great or one botched stop doesn't decide it, needs at least 8 timed stops, and counts anything over 6 s as a problem rather than service. Race pages show the fastest stationary stops where they exist and pit lane time (entry to exit) otherwise, and the pit stop column on Car or driver switches to stationary time once a season has enough of it. OpenF1's stop times are rounded to a tenth and timed its own way, so they often name a different crew as fastest than the official figure (Racing Bulls' 1.91 s for Lawson in Qatar 2026 reads 2.2 s there). So the fastest stop of a race and of a season, and each crew's fastest and number of awards, come from the official DHL Fastest Pit Stop award on formula1.com (`pipeline/dhl.py`), read once an hour for a week after each race until the award is in. The award names a crew, not a driver, so the driver shown is whoever that crew's quickest OpenF1 stop of the race was. OpenF1 stays for the typical stop, which the award doesn't give.

On a race page the grid before the official one is just qualifying order, penalties only show once the official grid is out. A lapped car shows laps down, the API gives it a time but that's when it crossed the line, not a gap. The overtakes card counts places won at the line each lap where neither car had just pitted. The lap chart's shaded laps are a safety car or red flag and the rings are pit stops. Circuit outlines show today's layout, older races there may have used a different one.

This is an independent, non-commercial fan project. It isn't associated with Formula 1 companies or any team.
