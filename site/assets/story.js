// the season told as a story on the homepage, once its last race is run
(async function () {
  const { $, el } = PF;
  const asked = +new URLSearchParams(location.search).get('wrapped');
  let home, w, rat = null;
  try { home = await PF.json('/data/home.json'); } catch (e) { return; }
  const year = asked || home.season;
  if (!asked && !(home.rounds && home.afterRound >= home.rounds)) return;
  try { w = await PF.json('/data/wrapped/' + year + '.json'); } catch (e) { return; }
  try { rat = await PF.json('/data/ratings/' + year + '.json'); } catch (e) { /* seasons before 2023 have none */ }

  const link = (href, text) => el('a', { href }, text);
  const who = p => link(PF.driverHref(p.id), p.name);
  const team = t => link('/teams/' + t.id, t.name);
  const also = list => list.slice(1).map(x => x.name + ' ' + x.n).join(', ');
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);

  // each slide: kicker, the big thing, the line under it, and its colour
  const slides = [
    { tone: 'blood', kick: 'Parc Fermé wrapped', big: String(year), line: plural(w.races, 'race', 'races') + ' run. Here\'s how the season went.' },
    w.champion && { tone: 'ink', kick: 'World champion', big: who(w.champion),
      line: w.champion.pts + ' points and ' + plural(w.champion.wins, 'win', 'wins') +
        (w.runnerUp ? ', ' + w.runnerUp.gap + ' clear of ' + w.runnerUp.name + '.' : '.') },
    w.decided && { tone: 'sand', kick: 'When it was settled', big: w.decided.left ? plural(w.decided.left, 'race', 'races') + ' early' : 'The last race',
      line: w.decided.left ? 'The title was sealed at the ' + w.decided.name + '.' : 'It went all the way to the ' + w.decided.name + '.' },
    w.winners && { tone: 'ink', kick: 'Different winners', big: String(w.winners),
      line: 'drivers won a race, from ' + plural(w.winnerTeams, 'team', 'teams') + '.' },
    w.wins && w.wins[0] && { tone: 'blood', kick: 'Most wins', big: String(w.wins[0].n), line: [who(w.wins[0]), ' won the most races', w.wins.length > 1 ? ', then ' + also(w.wins) + '.' : '.'] },
    w.poles && w.poles[0] && { tone: 'ink', kick: 'Most poles', big: String(w.poles[0].n), line: [who(w.poles[0]), ' started from pole the most', w.poles.length > 1 ? ', then ' + also(w.poles) + '.' : '.'] },
    rat && rat.cars[0] && { tone: 'sand', kick: 'Fastest car', big: team({ id: rat.cars[0].id, name: rat.cars[0].team }),
      line: rat.cars[1] && rat.cars[1].eng != null ? rat.cars[1].eng.toFixed(2) + 's a lap clear of the ' + rat.cars[1].team + ', with the drivers taken out.' : 'With the drivers taken out.' },
    rat && rat.drivers[0] && { tone: 'blood', kick: 'Best against his car', big: link(PF.driverHref(rat.drivers[0].id), rat.drivers[0].name),
      line: (rat.drivers[0].pace >= 0 ? rat.drivers[0].pace.toFixed(2) + 's a lap quicker' : 'closest') + ' than an average driver would be in the same car.' },
    w.climb && { tone: 'ink', kick: 'Biggest climb', big: '+' + w.climb.places, line: [who(w.climb), ' went from P' + w.climb.from + ' to P' + w.climb.to + ' at the ' + w.climb.race + '.'] },
    w.closest && { tone: 'sand', kick: 'Closest finish', big: w.closest.gap.toFixed(3) + 's', line: [who(w.closest), ' finished that far behind ' + w.closest.winner.name + ' at the ' + w.closest.race + '.'] },
    w.leadChanges != null && { tone: 'ink', kick: 'Lead changes', big: String(w.leadChanges),
      line: w.leadChanges ? 'times the championship lead changed hands.' : 'The leader after the first race led all the way.' },
    w.rookie && { tone: 'blood', kick: 'Rookie of the year', big: who(w.rookie), line: 'P' + w.rookie.pos + ' in the championship with ' + w.rookie.pts + ' points.' },
    w.battle && { tone: 'ink', kick: 'Most one-sided teammate battle', big: w.battle.a.n + '–' + w.battle.b.n,
      line: [who(w.battle.a), ' against ', who(w.battle.b), ' in qualifying.'] },
    w.teams && { tone: 'sand', kick: 'Constructors\' champions', big: team(w.teams), line: w.teams.pts + ' points.' },
    { tone: 'blood', kick: 'That was ' + year, big: 'See you next season', line: '', end: true },
  ].filter(Boolean);

  const TIME = 5200;
  let at = 0, timer = null, paused = false, started = 0, left = TIME;
  const bars = slides.map(() => el('span', { class: 'story-bar' }, el('i')));
  $('story-bars').replaceChildren(...bars);

  function draw() {
    const s = slides[at];
    $('story-box').dataset.tone = s.tone;
    $('story-stage').replaceChildren(el('div', { class: 'story-slide' },
      el('p', { class: 'story-kick' }, s.kick),
      el('p', { class: 'story-big' + (typeof s.big === 'string' && s.big.length <= 7 ? ' is-num' : '') }, s.big),
      s.line ? el('p', { class: 'story-line' }, ...[].concat(s.line)) : null,
      s.end ? el('div', { class: 'story-end' },
        el('a', { class: 'btn btn-solid', href: '/standings?y=' + year + '#wrapped' }, 'The full ' + year + ' wrapped'),
        el('a', { class: 'btn btn-quiet', href: '/ratings?y=' + year }, 'Car or driver')) : null));
    bars.forEach((b, i) => { b.className = 'story-bar' + (i < at ? ' done' : i === at ? ' now' : ''); });
    $('story-box').setAttribute('aria-label', 'Slide ' + (at + 1) + ' of ' + slides.length);
    run(TIME);
  }
  function run(ms) {
    clearTimeout(timer);
    left = ms; started = Date.now();
    const bar = bars[at].firstChild;
    bar.style.transition = 'none';
    bar.style.width = (100 * (1 - ms / TIME)) + '%';
    if (paused || at === slides.length - 1) { if (at === slides.length - 1) bar.style.width = '100%'; return; }
    requestAnimationFrame(() => { bar.style.transition = 'width ' + ms + 'ms linear'; bar.style.width = '100%'; });
    timer = setTimeout(() => go(1), ms);
  }
  function go(d) {
    const n = at + d;
    if (n < 0 || n >= slides.length) return;
    at = n;
    draw();
  }
  function pause(p) {
    if (p === paused) return;
    paused = p;
    $('story-pause').textContent = p ? 'Play' : 'Pause';
    $('story-pause').setAttribute('aria-label', p ? 'Play' : 'Pause');
    if (p) {
      clearTimeout(timer);
      left = Math.max(0, left - (Date.now() - started));
      const bar = bars[at].firstChild;
      bar.style.transition = 'none';
      bar.style.width = (100 * (1 - left / TIME)) + '%';
    } else run(left);
  }

  $('story-next').addEventListener('click', () => go(1));
  $('story-prev').addEventListener('click', () => go(-1));
  $('story-pause').addEventListener('click', () => pause(!paused));
  $('story-box').addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { go(1); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { go(-1); e.preventDefault(); }
    else if (e.key === ' ') { pause(!paused); e.preventDefault(); }
  });
  // stop when it's off screen or the tab is hidden, so nobody misses a slide
  const seen = new IntersectionObserver(([en]) => pause(!en.isIntersecting || document.hidden), { threshold: 0.4 });
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(true); });
  $('story-share').replaceWith(PF.shareButton(() => ({ title: year + ' F1 season wrapped', text: 'The ' + year + ' F1 season in a few slides', url: '/?wrapped=' + year + '#story' })));
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) paused = true;
  $('story').hidden = false;
  draw();
  seen.observe($('story-box'));
})();
