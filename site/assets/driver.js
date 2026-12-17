// driver page, id from /drivers/<id>
(async function () {
  const { $, el, pad2 } = PF;
  const id = (location.pathname.match(/\/drivers\/([a-z0-9_-]+)/i) || [])[1]
    || new URLSearchParams(location.search).get('id');

  // everyone since 1950 has a career file, the current grid also has a season file
  let d = null, p = null;
  if (id) {
    await PF.loadGrid();
    const onGrid = !PF.grid || PF.grid.has(id);
    [d, p] = await Promise.all([onGrid ? PF.json('/data/drivers/' + id + '.json').catch(() => null) : null,
      PF.json('/data/careers/' + encodeURIComponent(id) + '.json').catch(() => null)]);
  }
  if (!d && !p) {
    $('d-last').textContent = 'Driver not found';
    $('d-meta').textContent = 'There\'s no driver at this address. Head back to the full list.';
    return;
  }

  PF.stamp();
  $('static-summary')?.remove();
  if (d) {
    hero(d);
    season(d);
    career(d);
  } else {
    past(p);
  }
  if (p) wins(p);
  const rated = d ? d.season.year : Math.max(0, ...p.seasons.map(x => x.year).filter(y => y >= 2023));
  if (rated) carOrDriver(rated, id);

  // a driver who isn't on this year's grid: who they were and their whole career
  function past(p) {
    $('d-num').textContent = p.number || p.code || '';
    $('d-first').textContent = p.first;
    $('d-last').textContent = p.last;
    $('d-kicker').textContent = (p.code ? p.code + ' ' : '') + 'Former driver';
    const yrs = p.seasons.map(x => x.year);
    const span = yrs[0] === yrs[yrs.length - 1] ? 'in ' + yrs[0] : 'from ' + yrs[0] + ' to ' + yrs[yrs.length - 1];
    document.title = p.name + ': F1 career, wins and seasons · Parc Fermé';
    $('d-meta').textContent = [p.nat, p.dob ? 'born ' + new Date(p.dob + 'T12:00:00Z').toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) : null].filter(Boolean).join(', ') +
      (p.nat || p.dob ? '. ' : '') + 'Raced in Formula 1 ' + span + ' for ' + p.teams.map(t => t.name).join(', ') + '.';
    $('d-links').replaceChildren(
      el('a', { class: 'go', href: '/compare?a=' + encodeURIComponent(p.id) }, 'Compare with anyone'),
      PF.shareButton(() => ({ title: p.name, text: p.name + ' in Formula 1', url: '/drivers/' + p.id })));
    $('career-block').hidden = false;
    $('career-note').textContent = p.seasons.length + (p.seasons.length === 1 ? ' season' : ' seasons') + ' from ' + yrs[0];
    const pct = n => p.starts ? Math.round(100 * n / p.starts) + '% of races' : '';
    $('career-tiles').append(
      tile('Races', p.starts, yrs[0] + '–' + yrs[yrs.length - 1]),
      tile('Wins', p.wins, pct(p.wins), p.wins ? 'tile-hot' : ''),
      tile('Podiums', p.podiums, pct(p.podiums)),
      tile('Poles', p.poles, pct(p.poles)),
      tile('Titles', p.titles.length, p.titles.length ? p.titles.join(', ') : 'never champion', p.titles.length ? 'tile-gold' : ''),
      tile('Best finish', p.best ? 'P' + p.best : '–', p.wins ? '' : 'never won'));
    chart(p.seasons, 0);
    $('season-rows').replaceChildren(...[...p.seasons].reverse().map(x => el('tr', { class: x.pos === '1' ? 'champ' : null },
      el('td', { class: 'mono' }, el('a', { href: '/standings?y=' + x.year }, x.year)),
      el('td', { class: 'team' }, x.teams.join(', ')),
      el('td', { class: 'mono' }, x.races),
      el('td', { class: 'mono' }, x.wins || 0),
      el('td', { class: 'mono pos' }, /^\d+$/.test(x.pos || '') ? 'P' + x.pos : 'NC', x.pos === '1' ? el('span', { class: 'crown' }, ' Champion') : null),
      el('td', { class: 'num mono pts' }, x.pts ?? '–'))));
  }

  // every win, each one a link to its race
  function wins(p) {
    if (!p.winList || !p.winList.length) return;
    $('wins-block').hidden = false;
    $('wins-title').textContent = p.winList.length === 1 ? 'The win' : 'All ' + p.winList.length + ' wins';
    $('win-list').replaceChildren(...[...p.winList].reverse().map(w => el('li', null,
      el('a', { href: '/races/' + w.year + '/' + w.round }, w.year + ' ' + w.name),
      el('span', { class: 'dim' }, ' ' + w.team + (w.grid ? ', from P' + w.grid : '')))));
  }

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

  function seasonOver(d) { return !!(d.season && d.season.title && d.season.title.racesLeft === 0 && !d.season.title.sprintsLeft); }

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

    // title fight, only while there is one; once it's over the tile above says it all
    if (s.title && !over) {
      const t = s.title;
      const label = PF.chance(t);
      const state = label === 'Champion' ? 'champ' : !t.alive ? 'out' : t.pos === '1' ? 'lead' : 'alive';
      const word = { champ: 'Champion', out: 'Out of the fight', lead: 'Leading', alive: 'Still in it' }[state];
      const top3State = t.top3Locked ? 'champ' : !t.top3Alive ? 'out' : +t.pos <= 3 ? 'lead' : 'alive';
      const top3Word = { champ: 'Top 3 locked', out: 'Top 3 out of reach', lead: 'In the top 3', alive: 'Chasing the top 3' }[top3State];
      $('title-panel').hidden = false;
      // the pill already says where they stand, so the line under it doesn't repeat it
      const rest = (note, word) => {
        const n = (note || '').replace(new RegExp('^' + word + '[,.]\\s*', 'i'), '');
        return n ? n[0].toUpperCase() + n.slice(1) + '.' : '';
      };
      const half = (cls, pillState, pillWord, pct, cap, note) => el('div', { class: 'tp-half ' + cls },
        el('div', { class: 'tp-head' },
          el('span', { class: 'pill tp-' + pillState }, pillWord),
          pct ? el('span', { class: 'tp-pct' }, pct) : null,
          pct ? el('span', { class: 'tp-cap' }, cap) : null),
        note ? el('p', { class: 'tp-note' }, note) : null);
      $('title-panel').append(el('div', { class: 'tp-grid' },
        half('', state, word, state === 'out' || state === 'champ' ? '' : label, 'title chance', rest(t.note, word)),
        half('', top3State, top3Word, top3State === 'out' || top3State === 'champ' ? '' : PF.top3(t), 'top 3 chance', rest(t.top3Note, top3Word))),
        over ? null : el('p', { class: 'fine' }, state === 'out'
          ? 'Even winning every remaining race wouldn\'t win the title, the maximum is ' + t.maxPoints + ' points.'
          : 'The most they can finish on is ' + t.maxPoints + ' points.'));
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
    // even rows that fill the card, so no square sits alone on the last row
    const even = () => {
      const n = strip.children.length, fit = Math.max(1, Math.floor((strip.clientWidth + 6) / 40));
      const rows = Math.ceil(n / fit);
      strip.style.gridTemplateColumns = 'repeat(' + Math.ceil(n / rows) + ', minmax(0, 1fr))';
    };
    even();
    addEventListener('resize', even);
  }

  function gapText(g) {
    const pct = Math.abs(g).toFixed(3) + '%';
    return g === 0 ? 'Level on a typical qualifying lap.' :
      'Typical qualifying lap: ' + pct + (g < 0 ? ' quicker' : ' slower') + ' than their teammate.';
  }

  // where the driver ranks once the car is taken out, 2023 on
  async function carOrDriver(year, did) {
    let season;
    try { season = await PF.json('/data/ratings/' + year + '.json'); }
    catch (e) { return; }
    const me = season.drivers.find(x => x.id === did);
    if (!me) return;
    const sign = (v, dp) => { const k = 10 ** dp, r = Math.round(v * k) / k; return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(dp); };
    const nth = n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th');
    const flagged = me.flagged || [];
    $('cod').replaceChildren(...[
      el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, String(me.grade)),
        el('span', null, 'grade' + (me.gradeLow !== me.gradeHigh ? ', ' + me.gradeLow + ' to ' + me.gradeHigh + ' likely' : '') + ', ' + nth(me.rank) + ' of ' + season.drivers.length + ' in ' + year)),
      me.results != null ? el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, sign(me.results, 1)),
        el('span', null, 'places a race against an average driver in the ' + nth(me.carRank) + ' fastest car')) : null,
      flagged.length ? el('div', { class: 'cod-item' }, el('b', { class: 'cod-num' }, String(flagged.length)),
        el('span', { title: flagged.map(f => f.race + ' (' + f.why + ')').join(', ') }, (flagged.length === 1 ? 'weekend' : 'weekends') + ' partly left out: ' +
          flagged.slice(0, 3).map(f => f.race.replace(' Grand Prix', '')).join(', ') + (flagged.length > 3 ? ' and ' + (flagged.length - 3) + ' more' : ''))) : null].filter(Boolean));
    $('cod-panel').hidden = false;
    const car = season.cars.find(c => c.id === me.teamId);
    const parts = [['s_high', 'High speed'], ['s_medium', 'Medium speed'], ['s_low', 'Low speed'], ['s_straight', 'Straights']]
      .filter(([k]) => car && (car.ranks || {})[k]);
    if (!parts.length) return;
    $('cp-grid').replaceChildren(...parts.map(([k, name]) => {
      const v = car.profile[k];
      return el('div', { class: 'cp-tile' + (car.ranks[k] <= 3 ? ' cp-good' : '') },
        el('span', { class: 'cp-name' }, name), el('b', { class: 'cp-rank' }, PF.nth(car.ranks[k])),
        el('span', { class: 'cp-gap mono' }, v < 0.005 ? 'fastest' : '+' + v.toFixed(2) + 's'));
    }));
    $('cp-title').textContent = 'Car performance, ' + year;
    $('cp-panel').hidden = false;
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
        el('td', { class: 'mono' }, s.year + (s.year === d.season.year && !seasonOver(d) ? ' *' : '')),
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
