// races: this weekend and the calendar with every session up top, then every round of any season
(async function () {
  const { $, el } = PF;
  let index, sched = null;
  try {
    [index, sched] = await Promise.all([PF.json('/data/races/index.json'), PF.json('/data/schedule.json').catch(() => null)]);
  } catch (e) {
    $('rounds').replaceChildren(el('p', { class: 'dim' }, 'The race list could not be loaded right now.'));
    return;
  }
  PF.stamp();
  PF.watch();
  const now = Date.now();
  // the next weekend that isn't over, same rule as the homepage
  const focus = sched && sched.rounds.find(r => !PF.weekendOver(r, now));
  const nxt = sched && PF.nextSession(sched, now);
  const sessionsOf = round => sched ? (sched.rounds.find(r => r.round === round) || {}).sessions : null;

  const years = index.years.filter(y => y.races > 0 || y === index.years[0]).map(y => y.year);
  const asked = +new URLSearchParams(location.search).get('y');
  let year = years.includes(asked) ? asked : years[0];
  // next season's calendar sits in the picker as its own year until its rounds are in the data
  const cal = focus ? null : await PF.json('/data/nextcal.json').catch(() => null);
  if (cal && cal.rounds.length && !years.includes(cal.season)) {
    years.unshift(cal.season);
    if (asked === cal.season || location.hash === '#next-season') year = cal.season;
    const mon = d => 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[+d.slice(5, 7) - 1];
    const span = (a, b) => mon(a) === mon(b) ? +a.slice(8) + '–' + +b.slice(8) + ' ' + mon(b) : +a.slice(8) + ' ' + mon(a) + '–' + +b.slice(8) + ' ' + mon(b);
    $('next-season-body').replaceChildren(
      ...cal.testing.map(t => el('tr', null, el('td', { class: 'num mono dim' }, '–'), el('td', null, 'Testing, ' + t.place), el('td', { class: 'num mono' }, span(t.start, t.end)))),
      ...cal.rounds.map(r => el('tr', null, el('td', { class: 'num mono' }, r.round),
        el('td', null, el('a', { href: '/circuits/' + r.circuit }, r.name)), el('td', { class: 'num mono' }, span(r.start, r.end)))));
  }

  const sel = $('year');
  years.forEach(y => sel.append(el('option', { value: y }, String(y))));
  sel.addEventListener('change', () => go(+sel.value));
  // the list runs newest first, so "previous" is the next index along
  $('prev-year').addEventListener('click', () => go(years[years.indexOf(year) + 1]));
  $('next-year').addEventListener('click', () => go(years[years.indexOf(year) - 1]));

  let rounds = [], show = 'all';
  const teamSel = $('race-team');
  $('race-q').addEventListener('input', filter);
  teamSel.addEventListener('change', filter);
  document.querySelectorAll('[data-show]').forEach(btn => btn.addEventListener('click', () => {
    show = btn.dataset.show;
    document.querySelectorAll('[data-show]').forEach(b => { b.classList.toggle('on', b === btn); b.setAttribute('aria-pressed', b === btn); });
    filter();
  }));
  $('race-reset').addEventListener('click', () => {
    $('race-q').value = ''; teamSel.value = '';
    document.querySelector('[data-show="all"]').click();
  });

  go(year);

  function pill(status, isNext) {
    const text = status === 'live' ? 'Live' : status === 'done' ? 'Done' : isNext ? 'Next' : 'Later';
    return el('span', { class: 'pill pill-' + (isNext && status === 'upcoming' ? 'next' : status) }, text);
  }

  function sessionRow(r, s) {
    const status = PF.status(s, now);
    const isNext = nxt && nxt.session === s;
    let outcome = null;
    if (s.top3.length) {
      outcome = el('span', { class: 'podium3' },
        ...s.top3.map((t, i) => el(t.id ? 'a' : 'span', { href: t.id ? '/drivers/' + t.id : null, class: 'podium3-item', title: t.driver + ', ' + t.team },
          el('span', { class: 'mono dim' }, 'P' + (i + 1) + ' '), t.code)));
    } else if (status === 'done') {
      const timesheet = ['FP1', 'FP2', 'FP3', 'SQ'].includes(s.type);
      const old = now - Date.parse(s.end) > 24 * 3600e3;
      outcome = el('span', { class: 'dim small' }, timesheet
        ? (old ? 'No times were published for this session.' : 'Times usually land within the hour.')
        : 'Result usually lands a few hours after the session.');
    }
    return el('li', { class: 'srow srow-' + status + (isNext ? ' srow-next' : '') },
      el('span', { class: 'srow-when mono' }, PF.dayTime(s.start)),
      el('span', { class: 'srow-label' }, s.label),
      pill(status, isNext),
      el('span', { class: 'srow-out' }, outcome)
    );
  }

  function weekend(r) {
    $('focus-block').hidden = false;
    const started = Date.parse(r.sessions[0].start) <= now;
    $('focus-title').textContent = started ? 'This weekend' : 'Next weekend';
    $('focus-note').textContent = 'Round ' + r.round + ' of ' + sched.rounds.length + (r.sprint ? ', sprint weekend' : '');
    $('weekend').append(
      el('div', { class: 'weekend-head' },
        el('span', { class: 'weekend-name' }, r.name),
        el('span', { class: 'weekend-place' }, r.circuit.name + ', ' + r.circuit.locality + ', ' + r.circuit.country)
      ),
      el('ul', { class: 'srows' }, ...r.sessions.map(s => sessionRow(r, s)))
    );
    if (r.winner) $('weekend').append(el('div', { class: 'go-row' }, raceLink(r, sched.season)));
  }


  function raceLink(r, y) {
    return el('a', { class: 'go', href: '/races/' + y + '/' + r.round }, 'Race page');
  }

  async function go(y) {
    if (!y) return;
    year = y;
    sel.value = y;
    $('prev-year').disabled = years.indexOf(y) === years.length - 1;
    $('next-year').disabled = years.indexOf(y) === 0;
    history.replaceState(null, '', '/races?y=' + y);
    // the announced calendar: dates only, no rounds to filter yet
    const ahead = !!cal && y === cal.season;
    $('next-season').hidden = !ahead;
    $('race-filters').hidden = ahead;
    $('rounds-block').hidden = ahead;
    document.querySelector('.cal-add').hidden = ahead;
    if (ahead) {
      $('focus-block').hidden = true;
      $('year-note').textContent = cal.rounds.length + ' races, dates as announced';
      return;
    }
    let season;
    try {
      season = await PF.json('/data/races/' + y + '.json');
    } catch (e) {
      $('rounds').replaceChildren(el('p', { class: 'dim' }, 'This season could not be loaded right now.'));
      return;
    }
    if (y !== year) return;
    // this weekend's sessions only belong on the season they're in
    const live = sched && y === sched.season && focus;
    $('focus-block').hidden = !live;
    if (live) { $('weekend').replaceChildren(); weekend(focus); }
    const done = season.rounds.filter(r => r.done).length;
    const info = index.years.find(x => x.year === y);
    $('year-note').textContent = done + ' of ' + season.rounds.length + ' races run' +
      (y >= 2026 ? ', with race replays' : info.tyres ? ', with lap charts and tyres' : info.laps ? ', with lap charts' : '');
    rounds = season.rounds;
    const teams = [...new Set(rounds.filter(r => r.winner).map(r => r.winner.team))].sort();
    const keep = teamSel.value;
    teamSel.replaceChildren(el('option', { value: '' }, 'Any winning team'), ...teams.map(t => el('option', { value: t }, t)));
    teamSel.value = teams.includes(keep) ? keep : '';
    $('rounds').replaceChildren(...rounds.map(card));
    filter();
  }

  function filter() {
    const q = $('race-q').value.trim().toLowerCase();
    const team = teamSel.value;
    let shown = 0;
    $('rounds').querySelectorAll('.race-card').forEach((node, i) => {
      const r = rounds[i];
      const text = [r.name, r.country, r.winner && r.winner.name, r.winner && r.winner.team, r.winner && r.winner.code].join(' ').toLowerCase();
      const ok = (!q || text.includes(q)) && (!team || (r.winner && r.winner.team === team)) &&
        (show === 'all' || (show === 'done' ? !!r.winner : !r.winner));
      node.hidden = !ok;
      shown += ok;
    });
    $('race-empty').hidden = shown > 0;
  }

  function card(r) {
    const date = r.date ? new Date(r.date + 'T12:00:00Z').toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';
    const body = [
      el('span', { class: 'rc-top' }, el('span', null, 'Round ' + r.round), el('span', null, date)),
      el('span', { class: 'rc-name' }, r.name.replace(' Grand Prix', ' GP')),
      el('span', { class: 'rc-where' }, r.country),
    ];
    if (r.winner) {
      body.push(el('span', { class: 'rc-win' },
        el('span', { class: 'rc-win-label' }, 'Winner'),
        el('span', null, el('span', { class: 'code' }, r.winner.code), r.winner.name),
        el('span', { class: 'rc-team' }, r.winner.team)));
      if (r.replay) body.push(el('span', { class: 'rc-badge' }, 'Replay'));
      return el('a', { class: 'race-card', href: '/races/' + year + '/' + r.round }, ...body);
    }
    // qualifying or the sprint has run, the race is still to come
    if (r.page) {
      body.push(el('span', { class: 'rc-soon' }, r.sprint ? 'Sprint done, race to come' : 'Qualifying done, race to come'));
      return el('a', { class: 'race-card is-soon', href: '/races/' + year + '/' + r.round }, ...body);
    }
    body.push(el('span', { class: 'rc-soon' }, r.done ? 'No result' : 'Upcoming'));
    const sessions = sched && year === sched.season && !r.done ? sessionsOf(r.round) : null;
    if (sessions) {
      // every session in the viewer's own time
      return el('details', { class: 'race-card is-soon rc-sched' },
        el('summary', null, ...body),
        el('ul', { class: 'srows srows-small' }, ...sessions.map(x => sessionRow(r, x))));
    }
    return el('div', { class: 'race-card is-soon' }, ...body);
  }
})();
