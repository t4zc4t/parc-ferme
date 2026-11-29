// driver page, id from /drivers/<id>
(async function () {
  const { $, el, pad2 } = PF;
  const id = (location.pathname.match(/\/drivers\/([a-z0-9_-]+)/i) || [])[1]
    || new URLSearchParams(location.search).get('id');

  let d;
  try {
    if (!id) throw new Error('no driver');
    d = await PF.json('/data/drivers/' + id + '.json');
  } catch (e) {
    $('d-last').textContent = 'Driver not found';
    $('d-meta').textContent = 'That driver isn\'t on this season\'s grid. Head back to the full list.';
    return;
  }

  PF.stamp();
  hero(d);
  $('static-summary')?.remove();
  season(d);
  career(d);

  function hero(d) {
    $('d-num').textContent = d.number || d.code;
    $('d-first').textContent = d.first;
    $('d-last').textContent = d.last;
    $('d-kicker').textContent = d.code + ' ';
    const bits = [d.team, d.nationality, d.age ? d.age + ' years old' : null];
    if (d.career.debut) bits.push('debut ' + d.career.debut.year + ' ' + d.career.debut.race);
    $('d-meta').textContent = bits.filter(Boolean).join(', ');
    const mate = d.season.teammates[0];
    $('d-links').replaceChildren(...[
      mate ? el('a', { class: 'go', href: '/compare?' + new URLSearchParams({ a: d.id, b: mate.id, r: 'mates' }) },
        'Compare with ' + mate.name.split(' ').slice(-1)[0]) : null,
      el('a', { class: 'go', href: '/compare?a=' + encodeURIComponent(d.id) }, 'Compare with anyone'),
      PF.shareButton(() => ({ title: d.first + ' ' + d.last, text: d.first + ' ' + d.last + ', career and ' + d.season.year + ' season', url: '/drivers/' + d.id }))].filter(Boolean));
  }

  function tile(label, value, sub, cls) {
    return el('div', { class: 'tile' + (cls ? ' ' + cls : '') },
      el('span', { class: 'tile-label' }, label),
      el('span', { class: 'tile-value' + (String(value).length >= 4 ? ' long' : '') }, value),
      sub ? el('span', { class: 'tile-sub' }, sub) : null
    );
  }

  function season(d) {
    const s = d.season;
    $('season-block').hidden = false;
    $('season-title').firstChild.textContent = s.year + ' season ';
    // once the last race is run the season reads as finished, not as it stands
    const over = !!(s.title && s.title.racesLeft === 0 && !s.title.sprintsLeft);
    $('season-note').textContent = s.rounds.length + ' Grands Prix' + (over ? '' : ' so far');
    const podiums = s.rounds.filter(r => ['1', '2', '3'].includes(r.finish)).length;
    $('season-tiles').append(
      tile('Championship', 'P' + s.pos, over ? 'final' : 'right now', 'tile-hot'),
      tile('Points', s.points, s.wins + (s.wins === 1 ? ' win' : ' wins')),
      tile('Podiums', podiums, podiums ? 'in ' + s.rounds.length + ' races' : 'none yet')
    );

    // title fight
    if (s.title) {
      const t = s.title;
      const label = PF.chance(t);
      const state = label === 'Champion' ? 'champ' : !t.alive ? 'out' : t.pos === '1' ? 'lead' : 'alive';
      const word = { champ: 'Champion', out: 'Out of the fight', lead: 'Leading', alive: 'Still in it' }[state];
      const top3State = t.top3Locked ? 'champ' : !t.top3Alive ? 'out' : +t.pos <= 3 ? 'lead' : 'alive';
      const top3Word = { champ: 'Top 3 locked', out: 'Top 3 out of reach', lead: 'In the top 3', alive: 'Chasing the top 3' }[top3State];
      $('title-panel').hidden = false;
      $('title-panel').append(
        el('div', { class: 'tp-head' },
          el('span', { class: 'pill tp-' + state }, word),
          el('span', { class: 'tp-pct' }, state === 'out' ? '' : label),
          state === 'out' || state === 'champ' ? null : el('span', { class: 'tp-cap' }, 'title chance')),
        t.note && t.note !== word ? el('p', { class: 'tp-note' }, t.note + '.') : null,
        el('div', { class: 'tp-head tp-sub' },
          el('span', { class: 'pill tp-' + top3State }, top3Word),
          el('span', { class: 'tp-pct' }, top3State === 'out' || top3State === 'champ' ? '' : PF.top3(t)),
          top3State === 'out' || top3State === 'champ' ? null : el('span', { class: 'tp-cap' }, 'top 3 chance')),
        el('p', { class: 'tp-note' }, t.top3Note + '.'),
        over ? null : el('p', { class: 'fine' }, state === 'out'
          ? 'Even winning every remaining race wouldn\'t win the title, the maximum is ' + t.maxPoints + ' points.'
          : 'The most they can finish on is ' + t.maxPoints + ' points. Chances come from replaying the rest of the season ' +
            (t.sims || 0).toLocaleString() + ' times using this season\'s results, a guide rather than a prediction.')
      );
    }

    // teammate battle
    const box = $('duels');
    if (!s.teammates.length) {
      box.append(el('p', { class: 'panel-note' }, 'No teammate data for this season yet.'));
    }
    s.teammates.forEach(t => {
      box.append(el('div', { class: 'mate' },
        el('p', { class: 'mate-head' }, 'vs ', PF.driverLink(t.id, t.name),
          el('span', { class: 'dim mono' }, ', ' + t.rounds + (t.rounds === 1 ? ' round' : ' rounds') + ' together')),
        duelBar('Qualifying', t.quali),
        duelBar('Race', t.race),
        t.points ? duelBar('Points', t.points) : null,
        t.gap != null ? el('p', { class: 'mate-gap' }, gapText(t.gap)) : null
      ));
    });

    // form: the last five races against the season as a whole
    const done = s.rounds.filter(r => r.points != null);
    if (done.length >= 6) {
      const pts = list => list.reduce((a, r) => a + (r.points || 0), 0) / list.length;
      const last = done.slice(-5), now = pts(last), all = pts(done);
      const trend = now > all * 1.15 ? 'up on' : now < all * 0.85 ? 'down on' : 'in line with';
      $('form-note').textContent = 'Last five races: ' + now.toFixed(1) + ' points a race, ' + trend + ' the season\'s ' + all.toFixed(1) + '.';
      $('form-note').hidden = false;
    }
    carOrDriver(s.year, d.id || id);

    // round by round
    const strip = $('strip');
    const detail = $('strip-detail');
    s.rounds.forEach(r => {
      const n = +r.finish;
      let cls = 'sq-out';
      if (!r.classified && !Number.isFinite(n)) cls = 'sq-dnf';
      else if (n === 1) cls = 'sq-win';
      else if (n <= 3) cls = 'sq-pod';
      else if (r.points > 0) cls = 'sq-pts';
      if (!r.classified) cls = 'sq-dnf';
      const text = 'R' + r.round + ' ' + r.race + ': ' +
        (r.classified ? 'P' + r.finish : 'did not finish (' + r.status + ')') +
        (r.grid ? ', started P' + r.grid : ', started from the pit lane') + ', ' + r.points + ' pts';
      const cell = el('button', { type: 'button', class: 'cell ' + cls, title: text, 'aria-label': text },
        r.classified ? r.finish : 'DNF');
      const tell = () => detail.replaceChildren(text + ', ',
        el('a', { href: '/races/' + s.year + '/' + r.round }, 'race page'));
      cell.addEventListener('mouseenter', tell);
      cell.addEventListener('focus', tell);
      cell.addEventListener('click', tell);
      strip.append(cell);
    });
  }

  function gapText(g) {
    const pct = Math.abs(g).toFixed(3) + '%';
    return g === 0 ? 'Level on a typical qualifying lap.' :
      'Typical qualifying lap: ' + pct + (g < 0 ? ' quicker' : ' slower') + ' than their teammate.';
  }

  // where the driver ranks once the car is taken out, this season and over their era
  async function carOrDriver(year, did) {
    let season, all;
    try { [season, all] = await Promise.all([PF.json('/data/ratings/' + year + '.json'), PF.json('/data/ratings/all-time.json')]); }
    catch (e) { return; }
    const me = season.drivers.find(x => x.id === did);
    if (!me) return;
    const sign = v => { const r = Math.round(v * 10) / 10; return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(1); };
    const sign3 = v => { const r = Math.round(v * 1000) / 1000; return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(3); };
    const nth = n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');
    const era = all.eras.find(e => year >= e.from && (!e.to || year <= e.to));
    const place = era ? era.drivers.findIndex(x => x.id === did) : -1;
    const laps = season.method === 'pace';
    $('cod').replaceChildren(
      laps
        ? el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, String(me.grade)),
          el('span', null, 'grade out of 100, ' + nth(me.rank) + ' of ' + season.drivers.length + ' in ' + year))
        : el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, nth(me.rank)),
          el('span', null, 'of ' + season.drivers.length + ' drivers in ' + year)),
      el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, laps ? sign3(me.pace) + 's' : sign(me.rating)),
        el('span', null, (laps ? 'a lap' : 'places a race') + ' over an average driver in the ' + nth(me.carRank) + (laps ? ' fastest' : ' best') + ' car')),
      place >= 0 ? el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, nth(place + 1)),
        el('span', null, 'at their peak, among drivers since ' + era.from)) : null);
    $('cod-panel').hidden = false;
  }

  function duelBar(label, pair) {
    const total = pair[0] + pair[1];
    const share = total ? (100 * pair[0] / total) : 50;
    return el('div', { class: 'duel-row' },
      el('span', { class: 'duel-label' }, label),
      el('span', { class: 'duel-score mono' }, el('b', null, pair[0]), ' – ', pair[1]),
      el('span', { class: 'duel-bar', role: 'img', 'aria-label': label.toLowerCase() + ' ' + pair[0] + ' to ' + pair[1] },
        el('span', { class: 'duel-fill', style: 'width:' + share.toFixed(1) + '%' }))
    );
  }

  function career(d) {
    const c = d.career;
    $('career-block').hidden = false;
    $('career-note').textContent = c.seasons.length + (c.seasons.length === 1 ? ' season' : ' seasons') +
      (c.debut ? ' since ' + c.debut.year : '');
    const pct = n => c.races ? Math.round(100 * n / c.races) + '% of races' : '';
    $('career-tiles').append(
      tile('Races', c.races, c.finishRate + '% finished'),
      tile('Wins', c.wins, pct(c.wins), c.wins ? 'tile-hot' : ''),
      tile('Podiums', c.podiums, pct(c.podiums)),
      tile('Poles', c.poles, pct(c.poles)),
      tile('Titles', c.titles, c.titles ? 'world champion' : 'not yet', c.titles ? 'tile-gold' : ''),
      tile('Points', c.points, c.pointsFinishes + ' points finishes')
    );

    chart(c.seasons, d.season.year);

    const body = $('season-rows');
    c.seasons.slice().reverse().forEach(s => {
      const champ = s.pos === '1' && s.year < d.season.year;
      body.append(el('tr', { class: champ ? 'champ' : null },
        el('td', { class: 'mono' }, s.year + (s.year === d.season.year ? ' *' : '')),
        el('td', { class: 'team' }, s.teams.join(', ')),
        el('td', { class: 'mono' }, s.races),
        el('td', { class: 'mono' }, s.wins),
        el('td', { class: 'mono pos' }, /^\d+$/.test(s.pos || '') ? 'P' + s.pos : 'NC', champ ? el('span', { class: 'crown' }, ' Champion') : null),
        el('td', { class: 'num mono pts' }, s.points ?? '–')
      ));
    });
  }

  function chart(seasons, current) {
    const pts = seasons.filter(s => Number.isFinite(+s.pos));
    const box = $('chart');
    if (pts.length < 2) {
      box.append(el('p', { class: 'panel-note' }, 'The chart appears once there are two seasons to compare.'));
      return;
    }
    const NS = 'http://www.w3.org/2000/svg';
    const svg = (tag, attrs) => {
      const n = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      return n;
    };
    const step = 32, padL = 44, padR = 28, padT = 26, padB = 40, h = 280;
    // scroll sideways on phones instead of squashing
    const w = Math.max(box.clientWidth || 560, padL + padR + step * (pts.length - 1));
    const worst = Math.max(10, ...pts.map(s => +s.pos));
    const x = i => padL + (pts.length === 1 ? 0 : i * (w - padL - padR) / (pts.length - 1));
    const y = p => padT + (p - 1) * (h - padT - padB) / (worst - 1);

    const root = svg('svg', { viewBox: `0 0 ${w} ${h}`, width: w, height: h, role: 'img',
      'aria-label': 'Championship position by season, from ' + pts[0].year + ' to ' + pts[pts.length - 1].year });

    [1, 5, 10, 15, 20].filter(p => p <= worst).forEach(p => {
      root.append(svg('line', { x1: padL, x2: w - padR, y1: y(p), y2: y(p), class: 'grid-line' }));
      const t = svg('text', { x: padL - 12, y: y(p) + 4, class: 'axis', 'text-anchor': 'end' });
      t.textContent = 'P' + p;
      root.append(t);
    });

    root.append(svg('polyline', { points: pts.map((s, i) => x(i) + ',' + y(+s.pos)).join(' '), class: 'line' }));

    pts.forEach((s, i) => {
      const champ = s.pos === '1' && s.year < current;
      const live = s.year === current;
      root.append(svg('circle', { cx: x(i), cy: y(+s.pos), r: champ ? 7 : 5,
        class: 'dot' + (champ ? ' dot-champ' : '') + (live ? ' dot-live' : '') }));
      const lab = svg('text', { x: x(i), y: y(+s.pos) - 12, class: 'val', 'text-anchor': 'middle' });
      lab.textContent = 'P' + s.pos;
      root.append(lab);
      const yr = svg('text', { x: x(i), y: h - 14, class: 'axis', 'text-anchor': 'middle' });
      yr.textContent = "'" + String(s.year).slice(2);
      root.append(yr);
    });
    box.append(root);
  }
})();
