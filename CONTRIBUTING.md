# Before you change anything

Read this whole file before you touch the code, then the README. It applies to every change, small fixes too.

Everything down to "This project" is the shared part. It's worded the same in every one of my repos, sites, bots and extensions alike, so when a shared rule changes, change it in every repo's copy in the same go. A check in each repo compares this part with site-starter's copy and fails when they differ. The part from "This project" on belongs to this repo only: how changes go live here, its own decisions, a map of the code, what has broken before and a dated log of my decisions.

## When something breaks, or there are two ways to do it

Stop and ask me before going on. That covers a failing build, test or workflow, an API or site that refuses requests, data that looks wrong, and any choice between two approaches. Don't work around it quietly and tell me afterwards.

## Keeping this file current

- When I set a new rule, criteria or logic, write it into this file in the same task, in plain words. A rule for this repo goes under This project. A rule for every repo goes into the shared part of every repo's file, worded the same, starting with site-starter's copy.
- When the code's layout changes (a new folder, data file, workflow, page or shared helper), update the site map in the same commit.
- When something breaks and you find the cause, add a line under Watch out for, so it doesn't happen twice.
- Every decision I make gets a dated line in the decisions log at the end of this file, with the reason in a few words. The Decisions list holds only what's true now, so change it too when a decision replaces an old one.
- If anything you were told elsewhere disagrees with this file, ask me which one is right, then fix the wrong one.
- Every new project starts from the site-starter repo: this shared part, the rules check and an empty This project section.

## How changes go live

- Build on a preview first (a branch preview or a local run), check every page you touched, and only then show me.
- It goes live only when I say live.
- Commit messages are a few plain words starting with a capital letter, like "Add rankings page". No prefixes like feat: or fix:, no full stop, no body. A commit that only changes the look is "Minor UI patches".
- Commits are authored as Foraxsys with the account's noreply address. No co-author lines, tool names, session links or generated-by footers anywhere: commits, PRs, code, comments or the built site.
- Read the commit message and the diff back before every push.
- After fixing anything that runs by itself (a scheduled job, a workflow, a timer), run it by hand once straight away, watch it to the end and check what it wrote. Never wait for its next turn to find out.
- Keep libraries, actions and runtimes on their latest versions and check for known vulnerabilities.
- Images and charts carry no embedded generator metadata.

## Keeping the code clean

- Read the site map before adding anything. New code goes where its kind already lives, and a new file gets a plain, specific name, never something like utils2 or new.js.
- Reuse what's there: the shared helpers, pager, tabs, pickers and data loaders. Don't write a second version of something that exists or copy a block to tweak it, extend the original.
- One source for each piece of data and each rule. Where the same logic has to live in two places, the site map says so, and both change together.
- After replacing or moving a block, check that every name it used is still defined and that nothing else relied on what was removed.
- Take out dead code, unused files and debug output in the same change. No commented-out code left behind.
- Comments are short and plain. Files and functions stay focused on one job.
- A data job never replaces good data with less. A failed or partial fetch keeps the last good copy.
- When a script, stylesheet or data file changes shape, change its version or cache key so a browser never mixes old and new copies.
- Run the tests and a local preview before every push. A test that quietly skips counts as a failing one.
- Secrets live only in the repo's secrets, never in code or committed files.

## Page rules

They cover everything a project shows: site pages, popups, settings pages, panels and bot embeds. Where a rule only makes sense for a website, like page height, it applies to the sites. Check every page you changed against this list before showing it. When a page is edited, recheck the whole page, not only the part you edited.

Text
- Titles, short labels, bare numbers and one-line notes only. No intro paragraphs, explaining subtitles or method notes on screen, those go in the README.
- Short wording on every page, never the full wording for something obvious. A count goes in brackets after its name, Erangel (6), not "Erangel, 6 matches". A table heading is a word or the usual short form (Pts, Place, Kills). Text the page works without comes out.
- No leftover or placeholder text.
- Never name, list, link or credit data sources on screen. The only exceptions are a credit a licence legally requires, which I decide on, and the filing links on Market Study.
- No decorative foreign-language text.
- Never write the same name twice, like a tag next to its own name.

Layout
- No blank space. Cards side by side are the same height and fill their row, a lone last card takes the full row, the footer stays at the bottom.
- Cards stay a fixed size. Long lists page in place (‹ 1–8 of N ›), charts don't grow, no "Show all". Use one card with tabs or a switch instead of ragged grids or split pages.
- Every page is about the same height at desktop width, roughly 1,500 to 1,850px. Fill a thin page with useful side cards or merge it with another, don't leave it short or stretch it long.
- An empty chart or card drops out with one short line saying what's missing. A filter that leaves little data still fills the page, for example by showing every state together instead of a tab per state.
- Nothing repeats on a page, matching text in a row wraps the same way, nothing overlaps at any width.
- The header never scrolls sideways or gets cut off. When its links don't fit on one row, on phones and small tablets, it keeps only the logo with the name, the site-wide picker if there is one, and a menu button. The links to pages or sections open from it in a two-column panel under the header, the current one marked, with the theme switch below them. A tap outside, Escape or picking a link closes it. Check it at 320, 360 and 412px wide and in both themes.
- A site that doesn't have this phone menu yet gets it with its next change, whatever that change is.
- Cards show only what matters. Details already on an item's own page aren't repeated on its card.
- A redesign is a proper rethink, never a patch.

Data
- Accurate and consistent everywhere, no duplicates of one item, no stale states like a finished event still showing Live.
- Everything updates by itself, and every fix has to hold for all items without me checking each one.
- Show data on our own pages instead of linking out to other sites.
- Don't show anything that doesn't work right now: no empty feature boxes, no video or live parts when nothing is live.

Controls
- Pickers and dropdowns are custom and good looking, with logos where they help, search and keyboard support, each item shown once and sensible defaults. Never the browser default.
- No duplicate filters on a page.
- Charts adapt to how much data there is and react to filters.
- Rows and cards open their item on click.
- Live parts move by themselves at a sensible speed, with controls where they help.
- A loading animation only when a page really needs the time. Motion stays smooth.

Look
- Never generic or template looking.
- The homepage is attractive and smart, not crowded or repetitive.
- A polished footer with grouped page links.
- Icons, logos and artwork are artistic and original, never machine-made looking, and share images are rich, not bland. Show me a preview and get my OK before pushing any of them.

Security
- Strict security headers, right click and dev-tools shortcuts blocked, a console warning against pasting code.
- No personal details anywhere: no real names, gamer tags or personal addresses in pages, links or code.

## Suggest these first

Some choices depend on the project. For these, tell me in a line or two what you plan and wait for my OK: theme, a global filter, where data and logos come from, hiding inactive items, live features and refresh speed, video, and extras like share images, spoiler-free mode, a season recap, add to calendar or RSS. Smart ideas are welcome too, pitch them at the start and wait for my OK.

# This project

Parc Fermé is an all-in-one F1 site, live at parc-ferme.pages.dev.

## How changes go live here

- Work goes on a descriptively named branch and into a PR, squash merged, branch deleted after. Each branch gets its own preview at <branch>.parc-ferme.pages.dev.
- main is protected and only takes PRs that pass the Cloudflare check. Open, edit and merge PRs from the GitHub website, not from scripts or the API. PR titles are short and descriptions one or two lines.
- The data branch and the updater commit directly.
- Never rebase or rewrite a commit in a way that changes its author or committer.

## Decisions

- Theme is the Dazai look, Port Mafia dark by default and Detective Agency light.
- No team or fan bias. Every number on screen comes from the data, the method lives in the README.
- Car rankings are pure engineering. Driver grades are race results and qualifying against the car, with no teammate comparison, and a race is only set aside for a reported outside cause like a failure, collision or flag. Ratings start from 2023, nothing before.
- Grades use that weekend's car as the yardstick, the reason is in the README.
- Pole goes to whoever starts P1 after grid penalties, from 2026 on.
- Tyre, wet and pure pace columns sit beside the grade and never feed into it. Reliability never feeds into the car order.
- No race replays before 2026, no 3D car models.
- Live timing only if it becomes free, it isn't now.
- Stays on pages.dev, a custom domain comes later.
- One Google sitemap check now and then, no indexing request loops.

## Site map

How it fits together: the site keeps its own copy of the data on the repo's data branch (archive/ for every finished season since 1950, written once, current/ for the season in progress, site/ for the files the pages read). The Update workflow fetches new results only when a session has just ended, rebuilds the site files, commits them to the data branch and asks Cloudflare for one build. Cloudflare runs pipeline/build.py, which never calls an API, it only copies the site files from the data branch and writes the race and driver pages, sitemap and RSS.

The file by file list of pipeline/, site/, workflows and worker/ is in the README under Folders. Keep that list current when files come or go.

Where things live
- pipeline/: one job per file. api.py talks to Jolpica, store.py reads and writes the data branch, sitegen.py turns the store into page files, laptime.py and carscore.py are the rating model, ratings.py builds the car or driver page, pages.py writes the html during the build.
- site/: one html file per page, with its own script in site/assets/ (drivers.js for drivers.html and so on). common.js, charts.js and theme.js are shared by every page, so a helper used by two pages goes there, not into both.
- worker/timer.js: the Cloudflare Worker that starts the Update workflow every 10 minutes and fetches team radio for the Team radio workflow.
- tests/: the pipeline tests, run on every PR.

Workflows
- Update data: started by the Worker every 10 minutes, hourly cron as a backup. Does nothing unless a session just ended or the daily check is due.
- Team radio: daily, reads new races' radio through the Worker.
- Monthly backup: saves Jolpica's dump as a release asset. Race data rebuilds the lap charts from it after.
- Live check: every 3 hours, fails if a page or a deploy is broken.
- Tests: on every PR and push to main.
- Backfill archive: by hand only.

Running it
- python pipeline/update.py (PF_FORCE=1 fetches anyway), python pipeline/build.py, then any static server on site/.
- PF_STORE points at a checkout of the data branch, ./store by default.
- python -m unittest discover -s tests

## Watch out for

- The tests once skipped silently for weeks after 2026 was archived. Check they actually run, not just pass.
- F1's radio server refuses GitHub's runners, so radio goes through the Worker relay. The relay's address is the repo secret RADIO_RELAY, never write it in a file.
- OpenF1's free API closes from 30 minutes before a session until 30 minutes after it, leave it alone then.
- The updater refuses an API answer with less data than the store already holds. Keep it that way.

## Decisions log

- 2026-10-18: Branch and PR workflow for features and fixes, the data branch and updater commit directly.
- 2026-11-29: Stays on pages.dev until it gets traffic.
- 2026-12-01: No ratings before 2023, the data is too biased. One mathematical model instead of patches.
- 2026-12-02: Team radio goes through a Cloudflare Worker relay, F1's server refuses GitHub's runners.
- 2026-12-05: No long explanations on pages, the logic lives in the README.
- 2026-12-06: Dropped the 3D car model, it wouldn't look like the real cars. No replays before 2026.
- 2026-12-07: Pole goes to whoever starts P1 after grid penalties, from 2026 on.
- 2026-12-13: Driver grades never compare against the teammate. A race is only set aside for a reported outside cause.
- 2026-12-15: Pure pace sits beside the grade and never feeds into it. Grades use that weekend's car, the most reliable yardstick.
- 2026-12-20: Even the contributing guide goes in through a PR, main stays protected.
- 2026-12-21: The shared rules' master copy moved to site-starter, which is public, so no repo names another project.
- 2026-12-22: The radio relay's address moved into a repo secret.
- 2026-12-22: Phone menu made a rule for every site, rows of header links were getting cut off on phones. This site already has a menu button, bring it in line with the rule at the next change.
- 2026-12-27: A job that runs by itself gets run by hand once right after a fix, made a rule for every repo, waiting for the next turn leaves a bad fix standing for hours.
- 2026-12-30: Short labels, short table headings and no text a page works without made a rule for every repo, long wording for obvious things looked bad on the pages.
