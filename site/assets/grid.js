// next season's grid: each team and its two drivers, against how they did this year
(async function () {
  const { $, el } = PF;
  let g;
  try { g = await PF.json('/data/grid.json'); } catch (e) {
    $('grid-teams').replaceChildren(el('p', { class: 'dim' }, 'The next grid will show here once the line-ups are known.'));
    return;
  }
  PF.stamp();
  const nth = PF.nth;
  $('grid-title').textContent = 'The ' + g.year + ' grid';
  $('grid-lede').textContent = g.teams.length * 2 + ' drivers, ' + g.teams.length + ' teams, in the order they finished ' + g.from + '.';
  document.title = 'The ' + g.year + ' F1 grid: every team and driver · Parc Fermé';
  const pts = v => v == null ? '–' : (v % 1 ? v.toFixed(1) : String(v));
  const tag = d => d.change === 'full-time' ? el('span', { class: 'gr-tag' }, 'Full-time, stood in ' + d.races + ' times in ' + g.from)
    : d.change === 'moves' ? el('span', { class: 'gr-tag' }, 'From ' + d.from)
    : d.change === 'debut' ? el('span', { class: 'gr-tag gr-new' }, 'Debut') : null;
  $('grid-teams').replaceChildren(...g.teams.map(t => el('article', { class: 'gr-team' },
    el('header', { class: 'gr-head' },
      el('span', { class: 'gr-pos mono' }, t.pos ? 'P' + t.pos : '–'),
      el('h2', { class: 'gr-name' }, el('a', { href: '/teams/' + t.id }, t.name)),
      el('span', { class: 'gr-meta' }, pts(t.pts) + ' pts in ' + g.from + (t.car ? ', ' + nth(t.car) + ' fastest car' : ''))),
    el('ul', { class: 'gr-drivers' }, ...t.drivers.map(d => el('li', { class: 'gr-driver' },
      el('span', { class: 'gr-who' }, PF.driverLink(d.id, d.name), tag(d)),
      el('span', { class: 'gr-was mono' }, d.pos ? 'P' + d.pos + ', ' + pts(d.pts) + ' pts' : 'new')))))));
})();
