// car or driver: each season's cars on pace, its drivers graded with the car taken out, and the greats by era
(async function () {
  const { $, el } = PF;
  let index, all;
  try {
    [index, all] = await Promise.all([PF.json('/data/ratings/index.json'), PF.json('/data/ratings/all-time.json')]);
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
  const head = (id, cols) => $(id).replaceChildren(el('tr', null, ...cols.map(([t, cls]) => el('th', cls ? { class: cls } : null, t))));
  const td = (v, cls) => el('td', cls ? { class: cls } : null, v);

  // a car's gap weekend by weekend, lower is quicker
  function line(weeks) {
    const NS = 'http://www.w3.org/2000/svg', W = 120, H = 28;
    const pts = weeks.map(w => w.r != null ? (w.q + w.r) / 2 : w.q);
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

  // the greats, by era
  let era = all.eras.length - 1;
  const eraName = e => e.from + (e.to ? '–' + String(e.to).slice(2) : ' on');
  all.eras.forEach((e, i) => {
    const b = el('button', { type: 'button', class: 'seg-btn' }, eraName(e));
    b.addEventListener('click', () => { era = i; greats(); });
    $('eras').append(b);
  });
  greats();
  go(year);

  function greats() {
    const e = all.eras[era];
    [...$('eras').children].forEach((b, i) => { b.setAttribute('aria-pressed', String(i === era)); b.classList.toggle('on', i === era); });
    const laps = e.unit === 'laps';
    const val = v => laps ? signed(v, 2) + 's' : signed(v, 1);
    $('greats').replaceChildren(...e.drivers.slice(0, 25).map((d, i) => el('tr', null,
      td(i + 1, 'num mono'), td(who(d)), td(val(d.peak), 'num mono rt-hot'), td(val(d.career), 'num mono opt'),
      td(el('a', { href: '/ratings?y=' + d.best.year, class: 'rt-season' }, d.best.year + ' ' + d.best.team)),
      td(d.from === d.to ? String(d.from) : d.from + '–' + d.to, 'opt dim mono'))));
    $('greats-fine').textContent = (laps
      ? 'Seconds a lap quicker than an average driver in the same car, from lap times.'
      : 'Places a race over an average driver in the same car, from grids and results.') +
      ' Peak is the average of a driver\'s three best seasons, career weighs every season by starts. Three rated seasons in the era are needed to appear.';
  }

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
    if (page.method === 'pace') paceSeason(page); else modelSeason(page);

    const beat = page.drivers.filter(d => d.beat >= 3 && (d.grade ? d.grade >= 55 : d.rating > 0))
      .sort((a, b) => b.beat - a.beat).slice(0, 3);
    $('beaters').replaceChildren(...beat.map(d => el('div', { class: 'beater' },
      el('span', { class: 'beater-tag' }, 'Beat the car'),
      el('p', { class: 'beater-name' }, who(d)),
      el('p', { class: 'beater-note' }, nth(d.rank) + ' best driver in the ' + nth(d.carRank) + ' fastest car, the ' + d.team + '.'))));
  }

  function paceSeason(page) {
    const s = v => v == null ? '–' : v === 0 ? 'fastest' : '+' + (v / 100 * page.lap).toFixed(3) + 's';
    const traps = page.cars.some(c => c.trap != null);
    const trap = v => v == null ? '–' : v > -0.5 ? 'quickest' : '−' + Math.abs(v).toFixed(1) + ' km/h';
    $('cars-note').textContent = 'gap to the fastest car, typical weekend';
    head('cars-head', [['#', 'num'], ['Car'], ['One lap', 'num'], ['Race pace', 'num'], ...(traps ? [['Top speed', 'num opt']] : []), [page.causes ? 'Breakdowns' : 'Retirements', 'num opt'], ['Weekend by weekend', 'opt']]);
    $('cars').replaceChildren(...page.cars.map(c => el('tr', c.rank === 1 ? { class: 'rt-first' } : null,
      td(c.rank, 'num mono'),
      td([team(c.id, c.team), el('span', { class: 'rt-sub' }, c.drivers.join(', '))]),
      td(s(c.quali), 'num mono rt-hot'), td(s(c.race), 'num mono'),
      ...(traps ? [td(trap(c.trap), 'num mono opt')] : []),
      td(page.causes ? c.broke : c.out, 'num mono opt'), td(line(c.weeks), 'opt'))));
    $('cars-fine').textContent = 'Each car\'s best qualifying lap and best clean race pace, as a gap to the quickest car that weekend, middle value over ' + page.races + ' races. The line climbs when a car falls back.' +
      (traps ? ' Top speed is the average gap to the quickest car through the qualifying speed trap.' : '') +
      (page.causes ? ' Breakdowns count retirements from engines, gearboxes and other failures.' : ' The results for this season don\'t say why a car retired, so retirements of any kind are counted.');

    $('drivers-note').textContent = 'grade out of 100, 50 is average, + is quicker';
    head('drivers-head', [['#', 'num'], ['Driver'], ['Car', 'num'], ['Grade', 'num'], ['Over an average driver', 'num'], ['vs teammate, lap', 'num opt'], ['vs teammate, race', 'num opt'], ['Places made up', 'num opt'], ...(page.causes ? [['Own crashes', 'num opt']] : [])]);
    const pct = v => v == null ? '–' : signed(-v, 2) + '%';
    $('drivers').replaceChildren(...page.drivers.map(d => el('tr', d.beat >= 3 && d.grade >= 55 ? { class: 'rt-beat' } : null,
      td(d.rank, 'num mono'),
      td([who(d), el('span', { class: 'rt-sub' }, d.team)]),
      td(d.carRank ? nth(d.carRank) : '–', 'num mono'),
      td(el('b', { class: 'rt-grade' }, d.grade), 'num'),
      td(signed(d.pace, 3) + 's', 'num mono'),
      td(pct(d.quali), 'num mono opt'), td(pct(d.race), 'num mono opt'),
      td(d.over == null ? '–' : signed(d.over, 1), 'num mono opt'),
      ...(page.causes ? [td(d.errors, 'num mono opt')] : []))));
  }

  function modelSeason(page) {
    const top = page.cars[0] ? page.cars[0].places : 1;
    $('cars-note').textContent = 'places a race over an average car';
    head('cars-head', [['#', 'num'], ['Car'], ['', 'opt'], ['Strength', 'num']]);
    $('cars').replaceChildren(...page.cars.slice(0, 10).map(c => el('tr', c.rank === 1 ? { class: 'rt-first' } : null,
      td(c.rank, 'num mono'),
      td([team(c.id, c.team), el('span', { class: 'rt-sub' }, c.drivers.slice(0, 3).join(', '))]),
      td(el('span', { class: 'car-bar' }, el('span', { class: 'car-fill', style: 'width:' + Math.max(4, 100 * Math.max(0, c.places) / Math.max(top, 0.1)).toFixed(1) + '%' })), 'opt rt-barcell'),
      td(signed(c.places, 1), 'num mono rt-hot'))));
    $('cars-fine').textContent = 'No reliable lap times before 2003, so these come from starting grids and finishing places with each driver\'s part taken out. Coarser than the pace rankings from 2003 on.';
    $('drivers-note').textContent = 'places a race over an average driver in the same car';
    head('drivers-head', [['#', 'num'], ['Driver'], ['Car', 'num'], ['Over an average driver', 'num'], ['Starts', 'num opt']]);
    $('drivers').replaceChildren(...page.drivers.map(d => el('tr', d.beat >= 3 && d.rating > 0 ? { class: 'rt-beat' } : null,
      td(d.rank, 'num mono'),
      td([who(d), el('span', { class: 'rt-sub' }, d.team)]),
      td(nth(d.carRank), 'num mono'),
      td(signed(d.rating, 1), 'num mono rt-hot'),
      td(d.starts, 'num mono opt'))));
  }
})();
