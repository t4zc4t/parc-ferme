// car or driver, 2023 on: the cars on pace and what they're made of, the drivers with the car taken out
(async function () {
  const { $, el } = PF;
  let index;
  try {
    index = await PF.json('/data/ratings/index.json');
  } catch (e) {
    $('cars').replaceChildren(el('tr', null, el('td', null, 'The ratings could not be loaded right now.')));
    return;
  }
  PF.stamp();
  const years = index.years;
  const asked = +new URLSearchParams(location.search).get('y');
  let year = years.includes(asked) ? asked : years[0];
  years.forEach(y => $('year').append(el('option', { value: y }, String(y))));
  $('year').addEventListener('change', () => go(+$('year').value));
  $('prev-year').addEventListener('click', () => go(years[years.indexOf(year) + 1]));
  $('next-year').addEventListener('click', () => go(years[years.indexOf(year) - 1]));
  $('share-slot').replaceWith(PF.shareButton(() => ({ title: 'Car or driver, ' + year, text: 'The fastest F1 cars of ' + year + ' and the drivers who beat them', url: '/ratings?y=' + year })));

  // rounded first, so a tiny number never shows as -0.0
  const signed = (v, dp) => { const k = 10 ** dp, r = Math.round(v * k) / k; return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(dp); };
  const who = p => el('a', { href: PF.driverHref(p.id) }, p.name);
  const team = (id, name) => el('a', { href: '/teams/' + id }, name);
  const nth = n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');
  const head = (id, cols) => $(id).replaceChildren(el('tr', null, ...cols.map(([t, cls, title]) => el('th', Object.assign(cls ? { class: cls } : {}, title ? { title } : {}), t))));
  const td = (v, cls) => el('td', cls ? { class: cls } : null, v);
  const gap = v => v == null ? '–' : v === 0 ? 'fastest' : '+' + v.toFixed(3) + 's';

  // a car's gap weekend by weekend, lower is quicker
  function line(weeks) {
    const NS = 'http://www.w3.org/2000/svg', W = 120, H = 28;
    const pts = weeks.map(w => w.r != null && w.q != null ? (w.q + w.r) / 2 : (w.q != null ? w.q : w.r));
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('class', 'rt-line');
    svg.setAttribute('aria-hidden', 'true');
    if (pts.length < 2) return svg;
    const hi = Math.max(1, ...pts);
    const d = pts.map((v, i) => (i ? 'L' : 'M') + (i * W / (pts.length - 1)).toFixed(1) + ' ' + (2 + (v / hi) * (H - 4)).toFixed(1)).join(' ');
    const base = document.createElementNS(NS, 'path');
    base.setAttribute('d', `M0 2 L${W} 2`);
    base.setAttribute('class', 'rt-line-top');
    const path = document.createElementNS(NS, 'path');
    path.setAttribute('d', d);
    svg.append(base, path);
    return svg;
  }

  go(year);

  async function go(y) {
    if (!y) return;
    year = y;
    $('year').value = y;
    $('prev-year').disabled = years.indexOf(y) === years.length - 1;
    $('next-year').disabled = years.indexOf(y) === 0;
    history.replaceState(null, '', '/ratings?y=' + y);
    let page;
    try { page = await PF.json('/data/ratings/' + y + '.json'); } catch (e) { return; }
    if (y !== year) return;
    $('cars-title').textContent = 'The fastest cars of ' + y;
    $('drivers-title').textContent = 'Drivers against their car in ' + y;
    cars(page);
    profile(page);
    drivers(page);
    flags(page);
  }

  // which car order: the season or the late rounds, the driver taken out or left in
  const view = { part: '', lead: false };
  let shown;
  document.querySelectorAll('#car-views .seg-btn').forEach(b => b.addEventListener('click', () => {
    if ('part' in b.dataset) view.part = b.dataset.part; else view.lead = b.dataset.lead === '1';
    b.parentNode.querySelectorAll('.seg-btn').forEach(x => x.classList.toggle('on', x === b));
    if (shown) cars(shown);
  }));
  const pick = c => {
    const k = view.part ? view.part + (view.lead ? 'Lead' : '') : (view.lead ? 'lead' : null);
    return k ? (c.views || {})[k] : { eng: c.eng, rank: c.rank, low: c.engLow, high: c.engHigh, quali: c.quali, race: c.race, from: c.placeLow, to: c.placeHigh };
  };
  // where it could place: shown only when that isn't certain
  const places = (rank, from, to) => [String(rank), from != null && from !== to ? el('span', { class: 'rt-range mono' }, from + '–' + to) : null];

  function cars(page) {
    shown = page;
    const traps = page.cars.some(c => c.trap != null);
    const trap = c => c.kmh != null ? c.kmh.toFixed(1) + ' km/h' : c.trap == null ? '–' : Math.abs(c.trap) < 0.05 ? 'level' : signed(c.trap, 1);
    const wear = v => v == null ? '–' : signed(v, 2) + 's';
    const eng = page.cars.some(c => c.eng != null);
    const deliv = page.cars.some(c => c.delivery != null);
    const views = page.cars.some(c => c.views);
    $('car-views').hidden = !views;
    const list = eng && views ? page.cars.filter(pick).sort((a, b) => pick(a).rank - pick(b).rank) : page.cars;
    head('cars-head', [['#', 'num'], ['Car'], ...(eng ? [[view.lead ? 'With driver' : 'Car only', 'num', view.lead ? 'a lap behind the best car, lead driver in' : 'a lap behind the best car with the driver taken out']] : []),
      ['Qualifying', 'num' + (eng ? ' opt' : '')], ['Race pace', 'num' + (eng ? ' opt' : '')],
      ...(traps ? [['Top speed', 'num opt']] : []), ['Tyre wear', 'num opt', 'seconds lost over 10 laps of tyre age, against the average car'],
      ...(deliv ? [['Finish', 'num opt', 'chance of a race distance with no technical failure'], ['Delivery', 'num opt', 'the race as a whole, reliability in: 50 is the middle of the field']] : []),
      ['Through the season', 'opt']]);
    $('cars').replaceChildren(...list.map(c => { const v = eng && views ? pick(c) : { eng: c.eng, rank: c.rank, low: c.engLow, high: c.engHigh, quali: c.quali, race: c.race, from: c.placeLow, to: c.placeHigh }; return el('tr', v.rank === 1 ? { class: 'rt-first' } : null,
      td(places(v.rank, v.from, v.to), 'num mono'),
      td([team(c.id, c.team), el('span', { class: 'rt-sub', title: c.drivers.join(', ') }, c.drivers.map(n => n.split(' ').slice(1).join(' ') || n).join(', '))]),
      ...(eng ? [td([gap(v.eng), v.low != null && v.eng > 0 ? el('span', { class: 'rt-range mono' }, Math.max(0, v.low).toFixed(2) + ' to ' + v.high.toFixed(2)) : null], 'num mono rt-hot')] : []),
      td(gap(v.quali), 'num mono' + (eng ? ' opt' : ' rt-hot')), td(gap(v.race), 'num mono' + (eng ? ' opt' : '')),
      ...(traps ? [td(trap(c), 'num mono opt')] : []),
      td(wear(c.wear), 'num mono opt'),
      ...(deliv ? [td(c.finish == null ? '–' : c.finish + '%', 'num mono opt'), td(c.delivery == null ? '–' : String(c.delivery), 'num mono opt')] : []),
      td(line(c.weeks), 'opt')); }));
  }

  // time through each kind of corner and the straights, the way the TV shows it
  const SECTIONS = [['s_high', 'High speed'], ['s_medium', 'Medium speed'], ['s_low', 'Low speed'], ['s_straight', 'Straights']];
  const sectionGap = v => v == null ? '' : v < 0.005 ? 'fastest' : '+' + v.toFixed(2) + 's';

  function profile(page) {
    const cols = [['top', 'Top speed', v => signed(v, 1) + ' km/h'], ['power', 'Power', v => signed(v, 2) + ' km/h/s'],
      ['traction', 'Traction', v => signed(v, 2) + ' km/h/s'],
      ['wear', 'Tyre wear', v => signed(v, 2) + 's per 10 laps'], ['stop', 'Pit stops', v => signed(v, 2) + 's']];
    const n = page.cars.length;
    head('profile-head', [['Car'], ...SECTIONS.map(([k, name]) => [name, 'num']), ...cols.map(([k, name]) => [name, 'num opt']), ['Failures', 'num opt']]);
    const value = (c, k) => ['wear', 'stop'].includes(k) ? c[k] : (c.profile || {})[k];
    const tone = r => r <= 3 ? 'pf-good' : r > n - 3 ? 'pf-weak' : '';
    $('profile').replaceChildren(...page.cars.map(c => el('tr', null,
      td(team(c.id, c.team)),
      ...SECTIONS.map(([k]) => {
        const r = (c.ranks || {})[k];
        if (!r) return td('–', 'num mono dim');
        return el('td', { class: 'num pf-sec ' + tone(r) }, el('b', null, PF.nth(r)), el('span', { class: 'mono' }, sectionGap(value(c, k))));
      }),
      ...cols.map(([k, name, fmt]) => {
        const r = (c.ranks || {})[k], v = value(c, k);
        if (!r) return td('–', 'num mono opt dim');
        return el('td', { class: 'num mono opt ' + tone(r), title: name + ': ' + fmt(v) }, String(r));
      }),
      td(c.failures, 'num mono opt'))));
  }

  function drivers(page) {
    head('drivers-head', [['#', 'num'], ['Driver'], ['Car', 'num'], ['Grade', 'num', 'race and qualifying results against the car, never against the teammate'],
      ['Race', 'num', 'places a race ahead of what an average driver gets from that car, other teams only'],
      ['Qualifying', 'num', 'grid places ahead of what an average driver gets from that car, other teams only'],
      ['Pure pace', 'num', 'seconds a lap quicker than an average driver in the same car, read from teammates in every season since 2023, never part of the grade'],
      ['Starts', 'num opt', 'places gained on the opening lap, against the usual for that grid slot'],
      ['Wet', 'num opt', 'seconds a lap quicker in the wet than their dry pace'],
      ['Tyres', 'num opt', 'seconds a lap kept over 10 laps on the same tyres, against an average driver in the same car, from every season since 2023, never part of the grade'],
      ['Penalties', 'num opt']]);
    $('drivers').replaceChildren(...page.drivers.map(d => el('tr', d.beat >= 3 && d.grade >= 55 ? { class: 'rt-beat' } : null,
      td(places(d.rank, d.placeLow, d.placeHigh), 'num mono'),
      td([who(d), el('span', { class: 'rt-sub' }, d.team)]),
      td(d.carRank ? nth(d.carRank) : '–', 'num mono'),
      td([el('b', { class: 'rt-grade' }, d.grade), d.gradeLow !== d.gradeHigh ? el('span', { class: 'rt-range mono' }, d.gradeLow + '–' + d.gradeHigh) : null], 'num'),
      td(d.results == null ? '–' : signed(d.results, 1), 'num mono rt-hot'),
      td(d.grid == null ? '–' : signed(d.grid, 1), 'num mono'),
      d.pace == null ? td('–', 'num mono dim') : el('td', { class: 'num mono', title: signed(d.low, 2) + ' to ' + signed(d.high, 2) + 's' + (d.quali == null ? '' : ', qualifying ' + signed(d.quali, 2) + 's, race ' + signed(d.race, 2) + 's') },
        signed(d.pace, 2) + 's', d.high > d.low ? el('span', { class: 'rt-range' }, '±' + ((d.high - d.low) / 2).toFixed(2)) : null),
      td(d.start == null ? '–' : signed(d.start, 1), 'num mono opt'),
      d.wet == null ? td('–', 'num mono opt dim') : el('td', { class: 'num mono opt', title: signed(d.wetLow, 2) + ' to ' + signed(d.wetHigh, 2) + 's, from ' + d.wetRaces + ' wet races' }, signed(d.wet, 2) + 's'),
      d.tyres == null ? td('–', 'num mono opt dim') : el('td', { class: 'num mono opt', title: signed(d.tyresLow, 2) + ' to ' + signed(d.tyresHigh, 2) + 's, from ' + d.tyreRaces + ' races against a teammate' }, signed(d.tyres, 2) + 's'),
      td(d.penalties, 'num mono opt'))));

    const beat = page.drivers.filter(d => d.beat >= 3 && d.grade >= 55).sort((a, b) => b.beat - a.beat).slice(0, 3);
    $('beaters').replaceChildren(...beat.map(d => el('div', { class: 'beater' },
      el('span', { class: 'beater-tag' }, d.team),
      el('p', { class: 'beater-name' }, who(d)),
      el('p', { class: 'beater-note' }, (d.rank === 1 ? 'Best' : nth(d.rank) + ' best') + ' driver in the ' + nth(d.carRank) + ' fastest car.'))));
  }

  function flags(page) {
    const rows = [];
    page.drivers.forEach(d => (d.flagged || []).forEach(f => rows.push([d, f])));
    rows.sort((a, b) => a[1].round - b[1].round || a[0].name.localeCompare(b[0].name));
    $('flag-block').hidden = !rows.length;
    $('flags').replaceChildren(...rows.map(([d, f]) => el('tr', null,
      td(who(d)), td(el('a', { href: '/races/' + page.year + '/' + f.round }, f.race.replace(' Grand Prix', ''))),
      td(f.why, 'dim'), td(f.off == null ? 'set aside' : Math.abs(f.off).toFixed(2) + 's ' + (f.off > 0 ? 'slower' : 'quicker'), 'num mono'))));
  }
})();
