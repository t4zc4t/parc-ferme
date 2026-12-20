# Before you change anything

Read this whole file before you touch the code, then the README. It applies to every change, small fixes too. The part at the bottom is just for this site.

## When something breaks, or there are two ways to do it

Stop and ask me before going on. That covers a failing build, test or workflow, an API or site that refuses requests, data that looks wrong, and any choice between two approaches. Don't work around it quietly and tell me afterwards.

## How changes go live

- Build on a preview first (a branch preview or a local run), check every page you touched, and only then show me.
- It goes live only when I say live.
- Work goes on a descriptively named branch and into a PR, squash merged, branch deleted after. The data branch and the updater commit directly.
- Open, edit and merge PRs from the GitHub website, not from scripts or the API. PR titles are short and descriptions one or two lines.
- Commit messages are a few plain words starting with a capital letter, like "Add rankings page". No prefixes like feat: or fix:, no full stop, no body. A commit that only changes the look is "Minor UI patches".
- Commits are authored as Foraxsys with the account's noreply address. No co-author lines, tool names, session links or generated-by footers anywhere: commits, PRs, code, comments or the built site.
- Read the commit message and the diff back before every push.
- Keep libraries, actions and runtimes on their latest versions and check for known vulnerabilities.
- Images and charts carry no embedded generator metadata.

## Page rules

Check every page you changed against this list before showing it. When a page is edited, recheck the whole page, not only the part you edited.

Text
- Titles, short labels, bare numbers and one-line notes only. No intro paragraphs, explaining subtitles or method notes on screen, those go in the README.
- No leftover or placeholder text.
- Never name, list, link or credit data sources on screen. The only exceptions are a credit a licence legally requires, which I decide on, and the filing links on Market Study.
- No decorative foreign-language text.
- Never write the same name twice, like a tag next to its own name.

Layout
- No blank space. Cards side by side are the same height and fill their row, a lone last card takes the full row, the footer stays at the bottom.
- Cards stay a fixed size. Long lists page in place (‹ 1–8 of N ›), charts don't grow, no "Show all". Use one card with tabs or a switch instead of ragged grids or split pages.
- Every page is about the same height at desktop width, roughly 1,500 to 1,850px. Fill a thin page with useful side cards or merge it with another, don't leave it short or stretch it long.
- An empty chart or card drops out with one short line saying what's missing.
- Nothing repeats on a page, matching text in a row wraps the same way, nothing overlaps at any width.
- Cards show only what matters. Details already on an item's own page aren't repeated on its card.
- A redesign is a proper rethink, never a patch.

Data
- Accurate and consistent everywhere, no duplicates of one item, no stale states like a finished event still showing Live.
- Everything updates by itself, and every fix has to hold for all items without me checking each one.
- Show data on our own pages instead of linking out to other sites.
- Don't show anything that doesn't work right now.

Controls
- Pickers and dropdowns are custom and good looking, with search and keyboard support, each item shown once and sensible defaults. Never the browser default.
- No duplicate filters on a page.
- Charts adapt to how much data there is and react to filters.
- Rows and cards open their item on click.
- Live parts move by themselves at a sensible speed.
- A loading animation only when a page really needs the time. Motion stays smooth.

Look
- Never generic or template looking.
- The homepage is attractive and smart, not crowded or repetitive.
- A polished footer with grouped page links.
- Icons, logos and artwork are artistic and original. Show me a preview and get my OK before pushing any of them.

Security
- Strict security headers, right click and dev-tools shortcuts blocked, a console warning against pasting code.
- No personal details anywhere: no real names, gamer tags or personal addresses in pages, links or code.

## Suggest these first

Some choices depend on the site. For these, tell me in a line or two what you plan and wait for my OK: theme, a global filter, where data and logos come from, hiding inactive items, live features and refresh speed, video, and extras like share images.

## This site

Parc Fermé is an all-in-one F1 site, live at parc-ferme.pages.dev.

- Theme is the Dazai look, Port Mafia dark by default and Detective Agency light.
- No team or fan bias. Every number on screen comes from the data, the method lives in the README.
- Car rankings are pure engineering. Driver grades are race results and qualifying against the car, with no teammate comparison, and a race is only set aside for a reported outside cause like a failure, collision or flag. Ratings start from 2023, nothing before.
- Pole goes to whoever starts P1 after grid penalties, from 2026 on.
- Tyre, wet and pure pace columns sit beside the grade and never feed into it.
- No race replays before 2026, no 3D car models.
- Live timing only if it becomes free, it isn't now.
- Stays on pages.dev, a custom domain comes later.
- One Google sitemap check now and then, no indexing request loops.
