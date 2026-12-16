// homepage
(async function () {
  const { $, el, pad2, driverLink } = PF;
  let home, schedule, clockTimer;
  try {
    [home, schedule] = await Promise.all([PF.json('/data/home.json'), PF.json('/data/schedule.json')]);
  } catch (e) {
    $('next-meta').textContent = 'The calendar could not be loaded right now.';
    PF.fail($('standings-body'), 5, 'The standings could not be loaded right now.');
    return;
  }

  showNext();
  weekendNews();
  showLast(home.lastRace);
  showStandings('drivers');
  let which = 'drivers', stake = 'title';
  showTitle();
  PF.stamp();
  PF.watch();

  ['title', 'stake'].forEach(attr => {
    document.querySelectorAll('[data-' + attr + ']').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-' + attr + ']').forEach(b => {
          b.classList.toggle('on', b === btn);
          b.setAttribute('aria-pressed', b === btn);
        });
        if (attr === 'title') which = btn.dataset.title; else stake = btn.dataset.stake;
        showTitle();
      });
    });
  });

  document.querySelectorAll('[data-table]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-table]').forEach(b => {
        b.classList.toggle('on', b === btn);
        b.setAttribute('aria-pressed', b === btn);
      });
      showStandings(btn.dataset.table);
    });
  });

  // what has happened so far this weekend, from the updates feed
  async function weekendNews() {
    const race = schedule.rounds.find(r => !PF.weekendOver(r, Date.now()));
    if (!race) return;
    let feed;
    try { feed = await PF.json('/data/feed.json'); } catch (e) { return; }
    const mine = feed.items.filter(x => (x.year ? x.year === schedule.season : x.id.startsWith(schedule.season + '-')) && x.round === race.round).slice(0, 4);
    if (!mine.length) return;
    const ago = iso => {
      const m = Math.round((Date.now() - Date.parse(iso)) / 60000);
      return m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + 'h ago' : Math.round(m / 1440) + 'd ago';
    };
    $('wk-news').replaceChildren(...mine.map(x => el('li', null,
      el('a', { href: x.link }, x.title), el('span', { class: 'wk-when' }, (x.type === 'provisional' ? 'live timing, ' : '') + ago(x.time)))));
    $('wk-news').hidden = false;
  }

  // once the title is settled and there are still races to run
  function champion(race) {
    const c = home.champion;
    if (!c || !race) return;
    $('champ-link').href = PF.driverHref(c.id);
    $('champ-text').replaceChildren(el('b', null, c.name), ' is the ' + c.year + ' world champion, settled at the ' + c.race +
      (c.racesLeft ? ' with ' + c.racesLeft + (c.racesLeft === 1 ? ' race' : ' races') + ' to spare.' : '.'));
    $('champ-banner').hidden = false;
  }

  // between the last race and the next calendar: the champion and the season in numbers
  async function offSeason() {
    const year = schedule.season, top = home.standings || [], teams = home.teams || [];
    const champ = top[0];
    $('next-title').textContent = year + ' season';
    $('next-round').textContent = 'all ' + schedule.rounds.length + ' rounds run';
    $('next-name').textContent = champ ? champ.driver : 'Season complete';
    $('next-meta').textContent = champ ? year + ' world champion, ' + champ.points + ' points and ' + champ.wins + (champ.wins === 1 ? ' win' : ' wins') +
      (top[1] ? ', ' + (champ.points - top[1].points) + ' clear of ' + top[1].driver : '') + '.' : '';
    const row = (label, who, value) => el('li', { class: 'ns ns-fact' },
      el('span', { class: 'ns-label' }, label), el('span', { class: 'ns-val' }, who), el('span', { class: 'ns-time mono' }, value));
    $('next-sessions').setAttribute('aria-label', 'How the ' + year + ' season finished');
    $('next-sessions').replaceChildren(
      ...top.slice(1, 3).map((d, i) => row(i ? 'Third' : 'Runner-up', driverLink(d.id, d.driver), d.points + ' pts')),
      ...(teams[0] ? [row('Constructors', el('a', { href: '/teams/' + teams[0].id }, teams[0].team), teams[0].points + ' pts')] : []),
      row('Every race', el('a', { href: '/races' }, 'Results and replays'), schedule.rounds.length + ' races'));
    $('clock').hidden = true;
    $('clock-for').replaceChildren('The ' + (year + 1) + ' calendar isn\'t out yet, the countdown starts here once it is. ',
      el('a', { class: 'next-grid', href: '/grid' }, 'See the ' + (year + 1) + ' grid'));
    nextSeason(year);
    const foot = document.querySelector('.clock-foot .text-link');
    foot.textContent = 'The ' + year + ' calendar';
    foot.href = '/races?y=' + year;
    let w;
    try { w = await PF.json('/data/wrapped/' + year + '.json'); } catch (e) { return; }
    $('at-track').querySelector('.at-title').textContent = year + ' in numbers';
    // the season wrapped story sits right below, no link to it here
    $('at-link').hidden = true;
    // one row a driver: the champion's name is already the heading
    const rows = new Map();
    [['Wins', w.wins], ['Poles', w.poles], ['Podiums', w.podiums]].forEach(([label, list]) => {
      const who = list && list[0];
      if (!who) return;
      const key = champ && who.id === champ.id ? label : who.id;
      const row = rows.get(key) || rows.set(key, { who, labels: [], ns: [] }).get(key);
      row.labels.push(label);
      row.ns.push(who.n);
    });
    $('at-list').classList.add('at-facts');
    $('at-list').replaceChildren(...[...rows.values()].map(({ who, labels, ns }) => el('li', null,
      el('span', { class: 'at-year' }, labels.map((l, i) => i ? l.toLowerCase() : l).join(', ')),
      champ && who.id === champ.id ? el('span', null, 'Champion') : el('a', { href: PF.driverHref(who.id) }, who.name),
      el('span', { class: 'at-team' }, ns.join(', ')))));
    $('at-shape').hidden = true;
    $('at-note').textContent = [w.winners ? w.winners + ' different winners' : null,
      w.leadChanges != null ? w.leadChanges + (w.leadChanges === 1 ? ' change' : ' changes') + ' of leader' : null,
      w.closest ? 'closest finish ' + w.closest.gap + 's' : null].filter(Boolean).join(', ');
    $('at-track').hidden = false;
  }

  // next season announced but not raced yet: count down to the first car on track
  async function nextSeason(year) {
    let cal;
    try { cal = await PF.json('/data/nextcal.json'); } catch (e) { return; }
    if (!cal || cal.season !== year + 1 || !cal.rounds.length) return;
    const day = d => new Date(d + 'T12:00:00Z').toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
    const test = cal.testing[0], first = cal.rounds[0];
    // testing and race weekends run on local days, so the count goes to the start of the first day there
    const target = Date.parse((test ? test.start : first.start) + 'T00:00:00Z');
    if (target <= Date.now()) return;
    $('clock-for').replaceChildren('Until ' + (test ? 'testing in ' + test.place + ', ' + day(test.start) : 'the ' + first.name),
      '. The ' + cal.season + ' season opens at the ' + first.name + ', ' + day(first.start) + '. ',
      el('a', { class: 'next-grid', href: '/races?y=' + cal.season }, 'The ' + cal.season + ' calendar'), ' · ',
      el('a', { class: 'next-grid', href: '/grid' }, 'the grid'));
    const cells = {};
    document.querySelectorAll('#clock b').forEach(b => { cells[b.dataset.unit] = b; });
    const tick = () => {
      let left = Math.max(0, Math.floor((target - Date.now()) / 1000));
      cells.d.textContent = pad2(Math.floor(left / 86400)); left %= 86400;
      cells.h.textContent = pad2(Math.floor(left / 3600)); left %= 3600;
      cells.m.textContent = pad2(Math.floor(left / 60));
      cells.s.textContent = pad2(left % 60);
    };
    tick();
    clearInterval(clockTimer);
    clockTimer = setInterval(tick, 1000);
    $('clock').hidden = false;
    // the old season's calendar link is noise next to the new one
    const old = document.querySelector('.clock-foot .text-link');
    if (old) old.hidden = true;
  }

  // past winners and the outline of the next circuit, under the countdown
  async function atTrack(id) {
    let c;
    try { c = await PF.json('/data/circuits/' + id + '.json'); } catch (e) { return; }
    if (!c.races || !c.races.length) return;
    $('at-link').href = '/circuits/' + id;
    $('at-list').replaceChildren(...c.races.slice(0, 3).map(r => el('li', null,
      el('span', { class: 'at-year mono' }, r.year),
      el('a', { href: PF.driverHref(r.winner.id) }, r.winner.name),
      el('span', { class: 'at-team' }, r.winner.team))));
    $('at-shape').replaceChildren(...(c.track ? [PF.trackSvg(c.track, 'at-svg')] : []));
    $('at-shape').hidden = !c.track;
    const top = c.topDrivers && c.topDrivers[0];
    const kings = top ? c.topDrivers.filter(x => x.wins === top.wins).map(x => x.name) : [];
    $('at-note').textContent = [c.held + (c.held === 1 ? ' race' : ' races') + ' since ' + c.first,
      top && top.wins > 1 ? 'most wins ' + PF.listJoin(kings) + ' (' + top.wins + ')' : null,
      c.poleWins == null ? null : 'pole won ' + c.poleWins + '% of them'].filter(Boolean).join(', ');
    $('at-track').hidden = false;
  }

  function showNext() {
    clearInterval(clockTimer);
    const now = Date.now();
    const race = schedule.rounds.find(r => !PF.weekendOver(r, now));
    if (!race) {
      offSeason();
      return;
    }
    champion(race);
    const c = race.circuit;
    $('next-round').textContent = 'Round ' + race.round + ' of ' + schedule.rounds.length;
    $('next-name').textContent = race.name;
    $('next-meta').textContent = c.name + ', ' + c.locality + ', ' + c.country;
    atTrack(c.id);

    const upcoming = race.sessions.find(s => PF.status(s, now) === 'upcoming');
    const live = race.sessions.find(s => PF.status(s, now) === 'live');
    $('next-sessions').replaceChildren(...race.sessions.map(s => {
      const status = PF.status(s, now);
      const isNext = s === upcoming && !live;
      const flag = status === 'live' ? el('span', { class: 'ns-flag flag-live' }, 'Live')
        : status === 'done' ? el('span', { class: 'ns-flag' }, 'Done')
        : isNext ? el('span', { class: 'ns-flag flag-next' }, 'Next') : el('span', { class: 'ns-flag' });
      const when = new Date(s.start).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' });
      return el('li', { class: 'ns is-' + status + (isNext ? ' is-next' : '') },
        el('span', { class: 'ns-label' }, s.label),
        el('span', { class: 'ns-time mono' }, when),
        flag);
    }));

    // while a session runs we count up from its start, nobody knows exactly when it ends
    let from, up, label;
    if (live) {
      from = Date.parse(live.start); up = true;
      label = live.label + ' is on now, running for';
    } else if (upcoming) {
      from = Date.parse(upcoming.start); up = false;
      label = 'Until ' + (upcoming.type === 'R' ? 'lights out' : upcoming.label);
    } else {
      // everything has run, the result is on its way
      from = null;
      label = 'Result on the way';
    }
    $('clock').hidden = from === null;
    $('clock-for').textContent = label;
    // the moment the picture changes: a session starts or ends, or the weekend is over
    const change = live ? Date.parse(live.end) : upcoming ? Date.parse(upcoming.start)
      : Date.parse(race.race) + PF.RACE_LIMIT;

    const cells = {};
    document.querySelectorAll('#clock b').forEach(b => { cells[b.dataset.unit] = b; });
    function tick() {
      const t = Date.now();
      if (t >= change) { showNext(); return; }
      if (from === null) return;
      let left = Math.max(0, Math.floor((up ? t - from : from - t) / 1000));
      cells.d.textContent = pad2(Math.floor(left / 86400)); left %= 86400;
      cells.h.textContent = pad2(Math.floor(left / 3600)); left %= 3600;
      cells.m.textContent = pad2(Math.floor(left / 60));
      cells.s.textContent = pad2(left % 60);
    }
    tick();
    clockTimer = setInterval(tick, 1000);
  }

  function showLast(last) {
    // a sprint run since the last Grand Prix is the newest result
    const sprint = home.lastSprint;
    if (sprint && sprint.results.length) last = sprint;
    if (!last || !last.results.length) return;
    $('last').hidden = false;
    $('last-title').textContent = last === sprint ? 'Latest sprint' : 'Last race';
    $('last-note').textContent = last.name + (last === sprint ? ' sprint' : '') + ', round ' + last.round + ', ' + last.dateLabel +
      (last.provisional ? '. Provisional, from live timing until the official result is out' : '');
    $('last-body').replaceChildren(...last.results.map(r => {
      const moved = Number.isFinite(+r.pos) && r.grid > 0 ? r.grid - +r.pos : null;
      return el('li', { class: 'rl-row' + (+r.pos <= 3 ? ' rl-top' : '') },
        el('span', { class: 'rl-pos num-font' }, r.pos),
        el('span', { class: 'rl-who' }, driverLink(r.id, el('span', { class: 'code' }, r.code), ...PF.name(r.driver)),
          el('span', { class: 'rl-team' }, r.team)),
        el('span', { class: 'rl-gap num-font' }, r.gap),
        moved ? el('span', { class: 'delta ' + (moved > 0 ? 'up' : 'down'), title: 'Places gained from the grid' }, (moved > 0 ? '+' : '') + moved) : el('span'));
    }));
    $('last-links').replaceChildren(
      el('a', { class: 'btn btn-solid', href: '/races/' + schedule.season + '/' + last.round }, last === sprint ? 'Sprint and qualifying' : schedule.season >= 2026 ? 'Watch the replay' : 'Lap chart and tyres'),
      el('a', { class: 'btn btn-quiet', href: '/races?y=' + schedule.season }, 'Every race this season'));
  }

  function showTitle() {
    const t = home.title;
    // once the season is run the champion is up top, no fight left to show
    if (!t || t.finished) { placeCod(); return; }
    $('title').hidden = false;
    placeCod();
    const top3 = stake === 'top3';
    $('fight-name').textContent = top3 ? 'Top 3 fight' : 'Title fight';
    const left = t.racesLeft + (t.racesLeft === 1 ? ' race' : ' races') +
      (t.sprintsLeft ? ' + ' + t.sprintsLeft + (t.sprintsLeft === 1 ? ' sprint' : ' sprints') : '');
    $('title-note').textContent = t.finished ? t.season + ' season over'
      : left + ' left, ' + (which === 'teams' ? t.maxTeam : t.maxDriver) + ' points still on offer';

    const rows = which === 'teams' ? t.teams : t.drivers;
    const label = r => top3 ? PF.top3(r) : PF.chance(r);
    const inIt = top3
      ? rows.filter(r => r.top3Alive || r.top3Locked)
      : rows.filter(r => r.alive || r.clinched || (r.note || '').startsWith('Champion'));
    const out = rows.filter(r => !inIt.includes(r));
    const box = $('fight');
    box.textContent = '';
    inIt.forEach((r, i) => {
      const text = label(r);
      const sure = text === 'Champion' || text === 'Locked';
      const p = top3 ? r.top3 : r.prob;
      const width = sure ? 100 : Math.max(p * 100, 1.5);
      const who = which === 'teams'
        ? el('span', { class: 'f-name' }, r.name)
        : PF.driverLink(r.id, el('span', { class: 'code mono' }, r.code), ...PF.name(r.name));
      const gapTo = top3 && i >= 3 ? +inIt[2].points - r.points : r.gap;
      box.append(el('div', { class: 'f-row' + (i === 0 || (top3 && i < 3) ? ' f-lead' : '') },
        el('span', { class: 'f-pos num-font' }, r.pos),
        el('span', { class: 'f-who' }, who,
          el('span', { class: 'f-pts mono' }, r.points + ' pts' + (gapTo > 0 && (!top3 || i >= 3) ? ', ' + gapTo + ' behind' : ''))),
        el('span', { class: 'f-bar', role: 'img', 'aria-label': (top3 ? 'top 3 chance ' : 'title chance ') + text },
          el('span', { class: 'f-fill', style: 'width:' + width.toFixed(1) + '%' })),
        el('span', { class: 'f-pct mono' }, text),
        el('span', { class: 'f-note' }, top3 ? r.top3Note : r.note)
      ));
    });
    $('out-line').textContent = out.length
      ? (top3 ? 'Can\'t reach the top 3: ' : 'Mathematically out: ') +
        out.map(r => which === 'teams' ? r.name : r.code).join(', ') + '.'
      : '';
  }

  function showStandings(which) {
    const body = $('standings-body');
    const head = $('standings-head');
    const rows = which === 'teams' ? home.teams : home.standings;
    if (!rows || !rows.length) {
      PF.fail(body, 5, 'No races run yet this season.');
      return;
    }
    $('standings-note').textContent = home.season + ', ' + home.standingsNote.toLowerCase();
    head.textContent = '';
    const cols = which === 'teams' ? ['Pos', 'Team', 'Wins', 'Points'] : ['Pos', 'Driver', 'Team', 'Wins', 'Points'];
    cols.forEach((c, i) => head.append(el('th', {
      scope: 'col',
      class: i === cols.length - 1 ? 'num' : (which === 'drivers' && c === 'Team' ? 'opt' : null)
    }, c)));

    body.textContent = '';
    // the top of the order here, the whole table is one click away
    rows.slice(0, 12).forEach((r, i) => {
      const cells = which === 'teams'
        ? [el('td', { class: 'driver' }, r.team)]
        : [el('td', { class: 'driver' }, driverLink(r.id, el('span', { class: 'code mono' }, r.code), ...PF.name(r.driver))),
           el('td', { class: 'team opt' }, r.team)];
      body.append(el('tr', { class: i < 3 ? 'top3' : null },
        el('td', { class: 'pos num-font' }, r.pos),
        ...cells,
        el('td', { class: 'mono' }, r.wins),
        el('td', { class: 'num mono pts' }, r.points)
      ));
    });
  }

  // the season's fastest car and the drivers who got most out of theirs
  codHome();
  async function codHome() {
    let index, page;
    try {
      index = await PF.json('/data/ratings/index.json');
      page = await PF.json('/data/ratings/' + index.years[0] + '.json');
    } catch (e) { return; }
    const car = page.cars[0];
    if (!car) return;
    const nth = n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');
    $('cod-home-note').replaceChildren('Fastest car of ' + page.year + ': ', el('a', { href: '/teams/' + car.id }, car.team),
      '. Quickest against their car:');
    // same rows as the last race card: place, driver over team and car, grade on the right
    $('cod-home-list').replaceChildren(...page.drivers.slice(0, 3).map((d, i) => el('li', { class: 'rl-row rl-top' },
      el('span', { class: 'rl-pos num-font' }, i + 1),
      el('span', { class: 'rl-who' }, el('a', { href: PF.driverHref(d.id) }, d.name),
        el('span', { class: 'rl-team' }, d.team + ', ' + nth(d.carRank) + ' fastest car')),
      el('span', { class: 'rl-gap mono' }, 'grade ' + d.grade),
      el('span'))));
    $('cod-home').hidden = false;
    placeCod();
  }

  // with no title fight in the side column the car or driver card takes the full width below
  function placeCod() {
    const cod = $('cod-home'), wide = $('title').hidden;
    cod.classList.toggle('home-wide', wide);
    (wide ? document.querySelector('.home-grid') : document.querySelector('.home-main')).append(cod);
  }
})();
