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
    tested(page);
  }

  function cars(page) {
    const traps = page.cars.some(c => c.trap != null);
    const trap = c => c.kmh != null ? c.kmh.toFixed(1) + ' km/h' : c.trap == null ? '–' : Math.abs(c.trap) < 0.05 ? 'level' : signed(c.trap, 1);
    const wear = v => v == null ? '–' : signed(v, 2) + 's';
    head('cars-head', [['#', 'num'], ['Car'], ['Qualifying', 'num'], ['Race pace', 'num'],
      ...(traps ? [['Top speed', 'num opt']] : []), ['Tyre wear', 'num opt', 'seconds lost over 10 laps of tyre age, against the average car'], ['Through the season', 'opt']]);
    $('cars').replaceChildren(...page.cars.map(c => el('tr', c.rank === 1 ? { class: 'rt-first' } : null,
      td(c.rank, 'num mono'),
      td([team(c.id, c.team), el('span', { class: 'rt-sub' }, c.drivers.join(', '))]),
      td(gap(c.quali), 'num mono rt-hot'), td(gap(c.race), 'num mono'),
      ...(traps ? [td(trap(c), 'num mono opt')] : []),
      td(wear(c.wear), 'num mono opt'), td(line(c.weeks), 'opt'))));
  }

  function profile(page) {
    const cols = [['top', 'Top speed', v => signed(v, 1) + ' km/h'], ['power', 'Power', v => signed(v, 2) + ' km/h/s'],
      ['traction', 'Traction', v => signed(v, 2) + ' km/h/s'], ['slow', 'Slow corners', v => signed(v, 1) + ' km/h'],
      ['medium', 'Medium corners', v => signed(v, 1) + ' km/h'], ['fast', 'Fast corners', v => signed(v, 1) + ' km/h'],
      ['wear', 'Tyre wear', v => signed(v, 2) + 's per 10 laps'], ['stop', 'Pit stops', v => signed(v, 2) + 's']];
    const n = page.cars.length;
    head('profile-head', [['Car'], ...cols.map(([k, name]) => [name, 'num']), ['Failures', 'num']]);
    const value = (c, k) => ['wear', 'stop'].includes(k) ? c[k] : (c.profile || {})[k];
    $('profile').replaceChildren(...page.cars.map(c => el('tr', null,
      td(team(c.id, c.team)),
      ...cols.map(([k, name, fmt]) => {
        const r = (c.ranks || {})[k], v = value(c, k);
        if (!r) return td('–', 'num mono dim');
        const cls = r <= 3 ? 'pf-good' : r > n - 3 ? 'pf-weak' : '';
        return el('td', { class: 'num mono ' + cls, title: name + ': ' + fmt(v) + (k === 'stop' || k === 'wear' ? '' : ' against the best car') }, String(r));
      }),
      td(c.failures, 'num mono'))));
  }

  function drivers(page) {
    head('drivers-head', [['#', 'num'], ['Driver'], ['Car', 'num'], ['Grade', 'num', 'share of drivers they would out-pace in the same car'],
      ['Per lap', 'num', 'seconds a lap quicker than an average driver in the same car'], ['One lap', 'num opt'], ['Race', 'num opt'],
      ['Starts', 'num opt', 'places gained on the opening lap'], ['Places gained', 'num opt', 'finish against where their own pace put them'],
      ['Wet', 'num opt', 'seconds a lap quicker on a wet track than their dry pace says, against teammates on the same laps, every wet race since 2023'], ['Penalties', 'num opt']]);
    $('drivers').replaceChildren(...page.drivers.map(d => el('tr', d.beat >= 3 && d.grade >= 55 ? { class: 'rt-beat' } : null,
      td(d.rank, 'num mono'),
      td([who(d), el('span', { class: 'rt-sub' }, d.team)]),
      td(d.carRank ? nth(d.carRank) : '–', 'num mono'),
      td([el('b', { class: 'rt-grade' }, d.grade), d.gradeLow !== d.gradeHigh ? el('span', { class: 'rt-range mono' }, d.gradeLow + '–' + d.gradeHigh) : null], 'num'),
      td([signed(d.pace, 3) + 's', el('span', { class: 'rt-range mono' }, signed(d.low, 2) + ' to ' + signed(d.high, 2))], 'num mono rt-hot'),
      td(d.quali == null ? '–' : signed(d.quali, 3), 'num mono opt'), td(signed(d.race, 3), 'num mono opt'),
      td(d.start == null ? '–' : signed(d.start, 1), 'num mono opt'),
      td(d.over == null ? '–' : signed(d.over, 1), 'num mono opt'),
      d.wet == null ? td('–', 'num mono opt dim') : el('td', { class: 'num mono opt', title: signed(d.wetLow, 2) + ' to ' + signed(d.wetHigh, 2) + 's, from ' + d.wetRaces + ' wet races' }, signed(d.wet, 2) + 's'),
      td(d.penalties, 'num mono opt'))));

    const beat = page.drivers.filter(d => d.beat >= 3 && d.grade >= 55).sort((a, b) => b.beat - a.beat).slice(0, 3);
    $('beaters').replaceChildren(...beat.map(d => el('div', { class: 'beater' },
      el('span', { class: 'beater-tag' }, 'Beat the car'),
      el('p', { class: 'beater-name' }, who(d)),
      el('p', { class: 'beater-note' }, nth(d.rank) + ' quickest driver in the ' + nth(d.carRank) + ' fastest car, the ' + d.team + '.'))));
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

  function tested(page) {
    const m = page.model;
    const body = [
      el('p', null, el('b', null, 'Made-up seasons. '), 'The real weekends since 2023 are kept as they were, the same cars, drivers, laps, tyres and traffic, but every lap time is redrawn from car and driver values we pick, with damage, failures and team orders dropped on about one weekend in twelve. The model has to find the values we picked. Across three such seasons it lands 0.11% a lap from the truth on average and gets the order right with a 0.79 rank correlation, against 0.14% and 0.73 for the method it replaced. Between teammates it\'s closer still: half the pairs within 0.05% a lap.'),
      el('p', null, el('b', null, 'Weekends it never saw. '), 'The real data is split five ways, the model fitted on four and asked for the gap between teammates on the fifth. It comes out 0.352% a lap off on average, against 0.360% for the method it replaced. One weekend\'s gap is noisy, so the difference here is small; the made-up seasons, where the right answer is known, show it better. This test also picked how heavy the tails are, the only numbers in the model that aren\'t worked out from the data each time.'),
      el('p', null, el('b', null, 'What the data says, ' + page.year + '. '),
        'Lap to lap scatter ' + m.lapScatter + 's, a weekend off a driver\'s usual ' + m.weekendSwing + 's, drivers sit ' + m.driverSpread + 's a lap apart, and move ' + m.yearToYear + 's from one season to the next. Running within a second of the car ahead costs ' + m.traffic[0] + 's a lap, one to two seconds ' + m.traffic[1] + 's.' +
        (m.wetRaces ? ' In the wet, ' + m.wetRaces + ' races since 2023, drivers sit ' + m.wetSpread + 's a lap apart beyond their dry pace, read only against a teammate on the same laps.' : '')),
      el('p', null, el('b', null, 'What it can\'t do. '), 'Car and driver can only be told apart through teammates. Two teammates who are both quick or both slow are only pinned down through who else they\'ve driven with, so their ranges are wider. Damage, failures and team orders that neither race control nor the published team radio mention are caught only by how far off they look, and the radio is only what F1 chooses to publish.')];
    $('tested-body').replaceChildren(...body);
  }
})();
