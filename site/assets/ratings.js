// car or driver: each season's cars ranked, its drivers against their car, and the greats by era
(async function () {
  const { $, el } = PF;
  let index, all;
  try {
    [index, all] = await Promise.all([PF.json('/data/ratings/index.json'), PF.json('/data/ratings/all-time.json')]);
  } catch (e) {
    $('cars').replaceChildren(el('li', null, 'The ratings could not be loaded right now.'));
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
  $('share-slot').replaceWith(PF.shareButton(() => ({ title: 'Car or driver, ' + year, text: 'The best F1 cars of ' + year + ' and the drivers who beat them', url: '/ratings?y=' + year })));
  // rounded first, so a tiny number never shows as −0.0
  const sign = v => { const r = Math.round(v * 10) / 10; return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(1); };
  const who = p => el('a', { href: PF.driverHref(p.id) }, p.name);
  const nth = n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');

  // the greats, by era
  let era = all.eras.length - 1;
  const eraName = e => e.from + (e.to ? '–' + String(e.to).slice(2) : ' on');
  all.eras.forEach((e, i) => {
    const b = el('button', { type: 'button', class: 'seg-btn', 'aria-pressed': String(i === era) }, eraName(e));
    b.addEventListener('click', () => { era = i; greats(); });
    $('eras').append(b);
  });
  greats();
  go(year);

  function greats() {
    [...$('eras').children].forEach((b, i) => { b.setAttribute('aria-pressed', String(i === era)); b.classList.toggle('on', i === era); });
    $('greats').replaceChildren(...all.eras[era].drivers.slice(0, 25).map((d, i) => el('tr', null,
      el('td', { class: 'num mono' }, i + 1),
      el('td', null, who(d)),
      el('td', { class: 'num mono rt-hot' }, sign(d.peak)),
      el('td', { class: 'num mono opt' }, sign(d.career)),
      el('td', null, el('a', { href: '/ratings?y=' + d.best.year, class: 'rt-season' }, d.best.year + ' ' + d.best.team)),
      el('td', { class: 'opt dim mono' }, d.from === d.to ? String(d.from) : d.from + '–' + d.to))));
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
    const top = page.cars[0] ? page.cars[0].places : 1;
    $('cars-title').textContent = 'The best cars of ' + y;
    $('cars-note').textContent = 'places a race over an average car';
    $('cars').replaceChildren(...page.cars.slice(0, 6).map(c => el('li', { class: 'car' },
      el('span', { class: 'car-rank mono' }, c.rank),
      el('div', { class: 'car-body' },
        el('p', { class: 'car-name' }, el('a', { href: '/teams/' + c.id }, c.team), el('span', { class: 'car-who' }, c.drivers.slice(0, 3).join(', '))),
        el('span', { class: 'car-bar' }, el('span', { class: 'car-fill', style: 'width:' + Math.max(4, 100 * Math.max(0, c.places) / Math.max(top, 0.1)).toFixed(1) + '%' }))),
      el('span', { class: 'car-val mono' }, sign(c.places)))));

    // the three who did most with the least
    const beat = page.drivers.filter(d => d.beat >= 2 && d.rating > 0).sort((a, b) => b.beat - a.beat || b.rating - a.rating).slice(0, 3);
    $('drivers-title').textContent = 'Drivers against their car in ' + y;
    $('beaters').replaceChildren(...beat.map(d => el('div', { class: 'beater' },
      el('span', { class: 'beater-tag' }, 'Beat the car'),
      el('p', { class: 'beater-name' }, who(d)),
      el('p', { class: 'beater-note' }, nth(d.rank) + ' best driver in the ' + nth(d.carRank) + ' best car, the ' + d.team + '.'))));
    $('drivers').replaceChildren(...page.drivers.map(d => el('tr', d.beat >= 2 && d.rating > 0 ? { class: 'rt-beat' } : null,
      el('td', { class: 'num mono' }, d.rank),
      el('td', null, who(d)),
      el('td', null, el('a', { href: '/teams/' + d.teamId }, d.team)),
      el('td', { class: 'num mono' }, nth(d.carRank)),
      el('td', { class: 'num mono rt-hot' }, sign(d.rating)),
      el('td', { class: 'num mono opt' }, d.starts))));
  }
})();
