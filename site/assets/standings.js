// standings for any season after any round, with the points race and the season's leaders
(async function () {
  const { $, el } = PF;
  // the first three lines take the theme's accents, the rest stay fixed
  const theme = () => { const c = getComputedStyle(document.documentElement); return ['--pink', '--cyan', '--amber', '--text'].map(v => c.getPropertyValue(v).trim()); };
  let COLORS = [];
  const paint = () => { const [a, b, c, d] = theme(); COLORS = [a, b, c, '#A493FF', '#5BE38B', d, '#E07A4F', '#6F9BD6']; };
  paint();
  window.addEventListener('themechange', () => { paint(); draw(); });
  let index;
  try {
    [index] = await Promise.all([PF.json('/data/standings/index.json'), PF.loadGrid()]);
  } catch (e) {
    PF.fail($('st-body'), 6, 'The standings could not be loaded right now.');
    return;
  }
  PF.stamp();

  const q = new URLSearchParams(location.search);
  const years = index.years;
  let year = years.includes(+q.get('y')) ? +q.get('y') : years[0];
  let which = q.get('t') === 'teams' ? 'teams' : 'drivers';
  let wantRound = +q.get('r') || null;
  let data, round, picked = null;

  const sel = $('year'), slider = $('round'), teamSel = $('team-filter');
  years.forEach(y => sel.append(el('option', { value: y }, String(y))));
  sel.addEventListener('change', () => load(+sel.value));
  $('prev-year').addEventListener('click', () => load(years[years.indexOf(year) + 1]));
  $('next-year').addEventListener('click', () => load(years[years.indexOf(year) - 1]));
  slider.addEventListener('input', () => { round = +slider.value; picked = null; draw(); });
  teamSel.addEventListener('change', draw);
  document.querySelectorAll('[data-table]').forEach(btn => btn.addEventListener('click', () => {
    which = btn.dataset.table;
    picked = null;
    draw();
  }));
  $('share-slot').replaceWith(PF.shareButton(() => ({
    title: year + ' F1 standings', text: year + ' F1 ' + (which === 'teams' ? 'constructors' : 'drivers') + ' standings after round ' + data.rounds[round - 1].round,
    url: '/standings?' + query() })));

  load(year);

  function query() {
    const p = new URLSearchParams({ y: year });
    if (round !== data.rounds.length) p.set('r', data.rounds[round - 1].round);
    if (which === 'teams') p.set('t', 'teams');
    return p.toString();
  }

  const who = p => el('a', { href: PF.driverHref(p.id) }, p.name);
  const race = (y, rnd, name) => el('a', { href: '/races/' + y + '/' + rnd }, name);
  const card = (label, big, ...note) => el('div', { class: 'wr-card' }, el('span', { class: 'wr-label' }, label), el('span', { class: 'wr-big' }, big), el('p', { class: 'wr-note' }, ...note));
  async function wrapped(y) {
    // a finished season gets its story told under the table
    $('wrapped').hidden = true;
    let w;
    try { w = await PF.json('/data/wrapped/' + y + '.json'); } catch (e) { return; }
    if (y !== year) return;
    $('wrapped').hidden = false;
    $('wr-title').textContent = y + ' wrapped';
    const c = w.champion;
    // counts the champion led go in the hero line, so their name shows once
    const mine = [['wins', w.wins], ['poles', w.poles], ['podiums', w.podiums]].filter(([, l]) => l[0] && l[0].id === c.id);
    const most = mine.map(([k, l]) => k === 'wins' ? k : k + ' (' + l[0].n + ')');
    $('w-hero').replaceChildren(
      el('span', { class: 'wr-label' }, y + ' world champion'),
      el('span', { class: 'wr-champ' }, who(c)),
      el('p', { class: 'wr-note' }, c.pts + ' points and ' + c.wins + (c.wins === 1 ? ' win' : ' wins') +
        (w.runnerUp ? ', ' + w.runnerUp.gap + ' clear of ' : ''), w.runnerUp ? who(w.runnerUp) : '', '.',
        most.length ? ' The most ' + PF.listJoin(most) + ' of anyone.' : '',
        w.teams ? ' ' + w.teams.name + ' took the constructors\' title.' : ''));
    const cards = [];
    if (w.decided) cards.push(w.decided.left
      ? card('Settled early', w.decided.left + (w.decided.left === 1 ? ' race' : ' races'), 'Out of reach after the ', race(y, w.decided.round, w.decided.name), '.')
      : card('Settled at the', 'Finale', 'Still open until the ', race(y, w.decided.round, w.decided.name), '.'));
    cards.push(card('Different winners', String(w.winners), 'in ' + w.races + ' races, from ' + w.winnerTeams + (w.winnerTeams === 1 ? ' team.' : ' teams.')));
    const led = [...new Map(w.leaders.map(l => [l.id, l])).values()];
    cards.push(card('Lead changes', String(w.leadChanges), !w.leaders.length ? '' : w.leadChanges === 0 ? [who(w.leaders[0]), ' led from start to finish.']
      : w.leaders.length <= 3 ? ['Led by ', w.leaders.map((l, i) => [i ? ', then ' : '', who(l), ' after the ', race(y, l.round, l.race)]), '.']
      : ['The lead swapped between ', led.map((l, i) => [i ? (i === led.length - 1 ? ' and ' : ', ') : '', who(l)]), ', last changing hands at the ', race(y, w.leaders[w.leaders.length - 1].round, w.leaders[w.leaders.length - 1].race), '.']));
    if (w.wins[0] && w.wins[0].id !== c.id) cards.push(card('Most wins', String(w.wins[0].n), who(w.wins[0]), w.wins[1] ? ', ahead of ' + w.wins[1].name + ' (' + w.wins[1].n + ').' : '.'));
    if (w.poles[0] && w.poles[0].id !== c.id) cards.push(card('Most poles', String(w.poles[0].n), who(w.poles[0]), '.'));
    if (w.podiums[0] && w.podiums[0].id !== c.id) cards.push(card('Most podiums', String(w.podiums[0].n), who(w.podiums[0]), '.'));
    if (w.closest) cards.push(card('Closest finish', w.closest.gap.toFixed(3) + 's', who(w.closest.winner), ' beat ', who(w.closest), ' at the ', race(y, w.closest.round, w.closest.race), '.'));
    if (w.climb) cards.push(card('Biggest climb', '+' + w.climb.places, who(w.climb), ' went from P' + w.climb.from + ' to P' + w.climb.to + ' at the ', race(y, w.climb.round, w.climb.race), '.'));
    if (w.battle) cards.push(card('Qualifying battle', w.battle.a.n + '–' + w.battle.b.n, who(w.battle.a), ' against team mate ', who(w.battle.b), ', the most one-sided of the year.'));
    if (w.rookie) cards.push(card('Best rookie', w.rookie.pos ? 'P' + w.rookie.pos : '–', who(w.rookie), ', ' + w.rookie.pts + ' points in a first season.'));
    if (w.oneTwos[0]) cards.push(card('One-twos', String(w.oneTwos[0].n), el('a', { href: '/teams/' + w.oneTwos[0].id }, w.oneTwos[0].name), ' finished first and second the most.'));
    if (w.dnfs[0]) cards.push(card('Toughest luck', String(w.dnfs[0].n), who(w.dnfs[0]), ' failed to finish the most races.'));
    // full rows only, a lone card on its own row looks unfinished
    const cols = getComputedStyle($('w-cards')).gridTemplateColumns.split(' ').filter(Boolean).length || 1;
    const keep = cards.length > cols ? cards.length - cards.length % cols : cards.length;
    $('w-cards').replaceChildren(...cards.slice(0, keep));
  }

  // crews ranked on the middle stop, time stopped in the box
  function pitStops() {
    const p = data.pitStops;
    $('pitstops').hidden = !p;
    if (!p) return;
    const f = p.fastest;
    $('ps-fastest').textContent = f ? 'fastest: ' + f.time.toFixed(2) + 's, ' + (f.name ? f.name + ', ' + f.team : f.team) + ', ' + f.race.replace(' Grand Prix', ' GP') : '';
    $('ps-body').replaceChildren(...p.teams.map(t => el('tr', t.rank === 1 ? { class: 'rt-first' } : null,
      el('td', { class: 'num mono' }, t.rank),
      el('td', null, el('a', { href: '/teams/' + t.teamId }, t.team)),
      el('td', { class: 'num mono' }, t.median.toFixed(2) + 's'),
      el('td', { class: 'num mono' }, t.best != null ? t.best.toFixed(2) + 's' : '–'),
      el('td', { class: 'num mono' }, t.awards || '–'),
      el('td', { class: 'num mono opt' }, t.quick + ' (' + Math.round(100 * t.quick / t.stops) + '%)'),
      el('td', { class: 'num mono opt' }, t.slow),
      el('td', { class: 'num mono opt' }, t.stops))));
  }

  // each team's two drivers over the season, the one ahead on points first
  function battles() {
    const list = data.battles || [];
    $('battles').hidden = !list.length;
    const hasQ = list.some(b => b.quali[0] + b.quali[1] > 0);
    document.querySelectorAll('.bt-table th')[3].hidden = !hasQ;
    const score = p => el('span', { class: 'mono' }, el('b', null, p[0]), '–', p[1]);
    $('bt-body').replaceChildren(...list.map(b => el('tr', null,
      el('td', null, el('a', { href: '/teams/' + b.teamId }, b.team)),
      el('td', null, PF.driverLink(b.a.id, el('span', { class: 'only-big' }, b.a.name), el('span', { class: 'only-small' }, b.a.name.split(' ').slice(-1))), el('span', { class: 'dim only-small' }, ' vs ' + b.b.name.split(' ').slice(-1))),
      el('td', { class: 'opt' }, PF.driverLink(b.b.id, b.b.name)),
      hasQ ? el('td', null, score(b.quali)) : null,
      el('td', null, score(b.race)),
      el('td', { class: 'num mono opt' }, b.points[0] + '–' + b.points[1]),
      el('td', { class: 'num mono opt' }, b.gap == null ? '–' : (b.gap <= 0 ? '' : '+') + b.gap.toFixed(3) + '%')
    )));
  }

  async function load(y) {
    if (!y) return;
    year = y;
    sel.value = y;
    $('prev-year').disabled = years.indexOf(y) === years.length - 1;
    $('next-year').disabled = years.indexOf(y) === 0;
    let d;
    try {
      d = await PF.json('/data/standings/' + y + '.json');
    } catch (e) {
      PF.fail($('st-body'), 6, 'This season could not be loaded right now.');
      return;
    }
    if (y !== year) return;
    data = d;
    wrapped(y);
    battles();
    pitStops();
    const n = data.rounds.length;
    const at = wantRound ? data.rounds.findIndex(r => r.round === wantRound) + 1 : 0;
    wantRound = null;
    round = at || n;
    slider.max = String(n);
    slider.value = String(round);
    slider.disabled = n < 2;
    picked = null;
    if (!data.teams.length) which = 'drivers';
    document.querySelector('[data-table="teams"]').disabled = !data.teams.length;
    const teams = [...new Set(data.drivers.map(x => x.team))].sort();
    teamSel.replaceChildren(el('option', { value: '' }, 'All teams'), ...teams.map(t => el('option', { value: t }, t)));
    draw();
  }

  // order after round r: the official table at the end, points then the earlier order before it
  function table(r) {
    const rows = which === 'teams' ? data.teams : data.drivers;
    if (r === data.rounds.length) return rows.slice();
    return rows.map((x, i) => [x, i]).sort((a, b) => (b[0].pts[r - 1] - a[0].pts[r - 1]) || (a[1] - b[1])).map(p => p[0]);
  }

  function draw() {
    if (!data) return;
    history.replaceState(null, '', '/standings?' + query());
    document.querySelectorAll('[data-table]').forEach(b => { b.classList.toggle('on', b.dataset.table === which); b.setAttribute('aria-pressed', b.dataset.table === which); });
    const n = data.rounds.length, rd = data.rounds[round - 1];
    const last = round === n;
    $('round-label').textContent = 'After round ' + rd.round + ', ' + rd.name + (last ? (data.complete ? ' (final)' : ' (latest)') : '');
    teamSel.hidden = which === 'teams';
    const notes = [];
    if (!data.complete) notes.push(n + ' of ' + data.total + ' rounds run.');
    if (data.dropped) notes.push('Until 1990 only best results counted, totals here are every point scored.');
    if (which === 'teams' && year < 1979) notes.push('Before 1979 only a team\'s best car scored, totals are every point.');
    $('st-note').textContent = notes.join(' ');

    const now = table(round), before = round > 1 ? table(round - 1) : null;
    const prevPos = new Map(before ? before.map((x, i) => [x.id, i]) : []);
    const team = which === 'drivers' ? teamSel.value : '';
    const pts = x => last && x.final !== undefined ? x.final : x.pts[round - 1];
    const leader = pts(now[0]);
    if (!picked) picked = now.slice(0, 6).map(x => x.id);
    const color = id => COLORS[picked.indexOf(id) % COLORS.length];

    const head = $('st-head');
    const cols = which === 'teams' ? ['Pos', 'Team', 'Wins', 'Gap', 'Points'] : ['Pos', 'Driver', 'Team', 'Gap', 'Points'];
    head.replaceChildren(...cols.map((c, i) => el('th', { scope: 'col', class: i >= cols.length - 2 ? 'num' + (c === 'Gap' ? ' opt' : '') : (c === 'Team' && which === 'drivers' ? 'opt' : null) }, c)));
    const body = $('st-body');
    body.replaceChildren();
    now.forEach((x, i) => {
      if (team && x.team !== team) return;
      const was = prevPos.get(x.id);
      const moved = was === undefined ? 0 : was - i;
      const on = picked.includes(x.id);
      const pos = last && x.pos ? x.pos : String(i + 1);
      const who = which === 'teams' ? el('span', null, x.name)
        : PF.driverLink(x.id, el('span', { class: 'code' }, x.code), ...PF.name(x.name));
      const tr = el('tr', { class: 'st-row' + (on ? ' picked' : ''), tabindex: '0', 'aria-pressed': on, title: on ? 'Remove from the chart' : 'Add to the chart' },
        el('td', { class: 'pos num-font' }, pos, moved ? el('span', { class: 'delta ' + (moved > 0 ? 'up' : 'down'), title: 'Places since the round before' }, (moved > 0 ? '+' : '') + moved) : null),
        el('td', { class: 'driver' }, on ? el('span', { class: 'swatch', style: 'background:' + color(x.id) }) : el('span', { class: 'swatch off' }), who),
        which === 'teams' ? el('td', { class: 'num-font' }, x.wins) : el('td', { class: 'team opt' }, x.team),
        el('td', { class: 'num num-font opt dim' }, i ? (pts(x) === leader ? 'level' : '-' + fmt(leader - pts(x))) : ''),
        el('td', { class: 'num num-font pts' }, fmt(pts(x))));
      const flip = e => {
        if (e.target.closest('a')) return;
        picked = on ? picked.filter(p => p !== x.id) : [...picked, x.id].slice(-8);
        draw();
      };
      tr.addEventListener('click', flip);
      tr.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(e); } });
      body.append(tr);
    });
    if (!body.children.length) PF.fail(body, 5, 'Nobody from that team scored this season.');
    chart(color);
    leaders();
  }

  const fmt = v => (v % 1 ? v.toFixed(1) : String(v));

  function chart(color) {
    const rows = (which === 'teams' ? data.teams : data.drivers).filter(x => picked.includes(x.id));
    const n = data.rounds.length;
    const W = 600, H = 340, L = 40, R = 56, T = 14, B = 30;
    const max = Math.max(1, ...rows.map(x => x.pts[n - 1]));
    const X = i => L + (n < 2 ? 0 : i * (W - L - R) / (n - 1));
    const Y = v => T + (H - T - B) * (1 - v / max);
    const ns = 'http://www.w3.org/2000/svg';
    const s = (tag, attrs, text) => {
      const node = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
      if (text !== undefined) node.textContent = text;
      return node;
    };
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Points after each round for the picked ' + which });
    const step = niceStep(max);
    for (let v = 0; v <= max; v += step) {
      svg.append(s('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: 'grid-line' }));
      svg.append(s('text', { x: L - 8, y: Y(v) + 4, class: 'axis', 'text-anchor': 'end' }, String(v)));
    }
    const every = Math.ceil(n / 8);
    data.rounds.forEach((r, i) => {
      if (i % every === 0 || i === n - 1) svg.append(s('text', { x: X(i), y: H - 8, class: 'axis', 'text-anchor': 'middle' }, 'R' + r.round));
    });
    svg.append(s('line', { x1: X(round - 1), x2: X(round - 1), y1: T, y2: H - B, class: 'now-line' }));
    // labels at the right edge, nudged apart
    const ends = [];
    rows.forEach(x => {
      const d = x.pts.map((v, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1)).join(' ');
      svg.append(s('path', { d, class: 'st-line', stroke: color(x.id) }));
      svg.append(s('circle', { cx: X(round - 1), cy: Y(x.pts[round - 1]), r: 4, fill: color(x.id) }));
      ends.push({ y: Y(x.pts[n - 1]), text: which === 'teams' ? x.name.split(' ')[0] : x.code, c: color(x.id) });
    });
    ends.sort((a, b) => a.y - b.y);
    ends.forEach((e, i) => { if (i && e.y - ends[i - 1].y < 15) e.y = ends[i - 1].y + 15; });
    ends.forEach(e => svg.append(s('text', { x: W - R + 6, y: e.y + 4, class: 'end-label', fill: e.c }, e.text)));
    $('st-chart').replaceChildren(svg);
    $('chart-note').textContent = rows.length ? '' : 'Pick rows in the table';
    $('chart-note').hidden = !!rows.length;
  }

  function niceStep(max) {
    const raw = max / 5, mag = 10 ** Math.floor(Math.log10(raw));
    return [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw);
  }

  function leaders() {
    const ds = data.drivers;
    const stats = [
      ['Wins', 'wins'], ['Podiums', 'podiums'], ['Poles', 'poles'], ['Fastest laps', 'fastest'],
      ['Points finishes', 'scored'], ['Retirements', 'dnfs'],
    ];
    // a driver leading several counts gets one card, not their name on each
    const cards = new Map();
    stats.forEach(([label, key]) => {
      const best = Math.max(...ds.map(x => x[key]));
      if (!best) return;
      const top = ds.filter(x => x[key] === best);
      const who = top.length > 2 ? top.length + ' drivers' : top.map(x => x.name).join(' and ');
      const c = cards.get(who) || cards.set(who, []).get(who);
      c.push([label, best]);
    });
    const all = [...cards].sort((a, b) => b[1].length - a[1].length);
    $('leaders').replaceChildren(...all.map(([who, list]) => list.length > 1
      ? el('div', { class: 'leader leader-wide' }, el('span', { class: 'leader-who' }, who),
        el('div', { class: 'leader-stats' }, ...list.map(([l, v]) => el('span', { class: 'leader-stat' },
          el('span', { class: 'leader-label' }, l), el('span', { class: 'leader-val num-font' }, v)))))
      : el('div', { class: 'leader' },
        el('span', { class: 'leader-label' }, list[0][0]),
        el('span', { class: 'leader-val num-font' }, list[0][1]),
        el('span', { class: 'leader-who' }, who))));
    $('leaders-note').textContent = data.complete ? 'Across the whole season.' : 'Across the season so far.';
  }
})();
