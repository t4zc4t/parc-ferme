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

  function endImg() {
    const b = el('button', { type: 'button', class: 'btn btn-quiet' }, 'Save the season as an image');
    b.addEventListener('click', () => shareImage(b));
    return b;
  }
  function draw() {
    const s = slides[at];
    $('story-box').dataset.tone = s.tone;
    $('story-stage').replaceChildren(el('div', { class: 'story-slide' },
      el('p', { class: 'story-kick' }, s.kick),
      el('p', { class: 'story-big' + (typeof s.big === 'string' && s.big.length <= 7 ? ' is-num' : '') }, s.big),
      s.line ? el('p', { class: 'story-line' }, ...[].concat(s.line)) : null,
      s.end ? el('div', { class: 'story-end' },
        el('a', { class: 'btn btn-solid', href: '/standings?y=' + year + '#wrapped' }, 'The full ' + year + ' wrapped'),
        endImg(),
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


  // ---- one image of the whole season, for posting ----
  const SITE = 'parc-ferme.pages.dev';
  async function poster() {
    const W = 1080, H = 1350, c = document.createElement('canvas');
    c.width = W; c.height = H;
    const g = c.getContext('2d');
    const DISPLAY = '"Shippori Mincho B1", "Shippori Mincho", serif', BODY = '"Zen Kaku Gothic New", sans-serif';
    try { await Promise.all(['800 60px "Shippori Mincho B1"', '700 20px "Zen Kaku Gothic New"', '400 20px "Zen Kaku Gothic New"'].map(f => document.fonts.load(f))); } catch (e) { /* falls back */ }
    const INK = '#0B0909', BONE = '#EDE6DA', SOFT = '#B9AD98', RED = '#C8283C', HOT = '#E8475B', SAND = '#C8A97E', PANEL = '#141010', LINE = '#2a2120';
    // night, the blood moon and the paper grain
    g.fillStyle = INK; g.fillRect(0, 0, W, H);
    const moon = g.createRadialGradient(930, 150, 10, 930, 150, 420);
    moon.addColorStop(0, 'rgba(179,18,31,.75)'); moon.addColorStop(.35, 'rgba(120,12,20,.35)'); moon.addColorStop(1, 'rgba(11,9,9,0)');
    g.fillStyle = moon; g.fillRect(0, 0, W, H);
    g.strokeStyle = 'rgba(237,230,218,.03)'; g.lineWidth = 1;
    for (let x = -H; x < W; x += 7) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x + H, H); g.stroke(); }

    const fit = (text, font, size, max) => {
      let s = size;
      do { g.font = font.replace('#', s + 'px'); s -= 2; } while (g.measureText(text).width > max && s > 12);
      return text;
    };
    const say = (text, x, y, font, size, color, max, align) => {
      fit(text, font, size, max || W);
      g.fillStyle = color; g.textAlign = align || 'left'; g.fillText(text, x, y);
    };
    const P = 72;
    // header
    say('PARC FERMÉ', P, 104, '700 # ' + BODY, 26, BONE);
    g.save(); g.translate(P + 196, 96); g.rotate(-0.05);
    g.fillStyle = RED; g.fillRect(0, -26, 150, 36);
    g.fillStyle = '#fff'; g.font = '700 20px ' + BODY; g.textAlign = 'center'; g.fillText('WRAPPED', 75, 0);
    g.restore();
    say(String(year), P - 6, 290, '800 # ' + DISPLAY, 190, BONE);
    say(plural(w.races, 'race', 'races') + '. The season in numbers.', P, 346, '400 # ' + BODY, 30, SOFT);

    // the champion
    g.fillStyle = RED; g.fillRect(P, 404, 4, 132);
    say('WORLD CHAMPION', P + 26, 432, '700 # ' + BODY, 20, HOT);
    say(w.champion.name, P + 24, 498, '800 # ' + DISPLAY, 64, BONE, W - 2 * P - 30);
    say(w.champion.pts + ' points, ' + plural(w.champion.wins, 'win', 'wins') + (w.runnerUp ? ', ' + w.runnerUp.gap + ' clear of ' + w.runnerUp.name : ''),
      P + 26, 534, '400 # ' + BODY, 24, SOFT, W - 2 * P - 30);

    // the rest, two by four
    const first = l => l && l[0];
    const tiles = [
      w.teams && ['Constructors', w.teams.name, w.teams.pts + ' points'],
      w.decided && ['Title settled', w.decided.left ? plural(w.decided.left, 'race', 'races') + ' early' : 'Last race', 'at the ' + w.decided.name],
      w.winners && ['Different winners', String(w.winners), 'from ' + plural(w.winnerTeams, 'team', 'teams')],
      first(w.wins) && ['Most wins', String(first(w.wins).n), first(w.wins).name],
      first(w.poles) && ['Most poles', String(first(w.poles).n), first(w.poles).name],
      rat && rat.cars[0] && ['Fastest car', rat.cars[0].team, rat.cars[1] && rat.cars[1].eng != null ? rat.cars[1].eng.toFixed(2) + 's a lap clear, drivers taken out' : 'drivers taken out'],
      w.climb && ['Biggest climb', '+' + w.climb.places, w.climb.name + ', P' + w.climb.from + ' to P' + w.climb.to],
      w.closest && ['Closest finish', w.closest.gap.toFixed(3) + 's', w.closest.name + ' behind ' + w.closest.winner.name],
      w.rookie && ['Rookie of the year', w.rookie.name, 'P' + w.rookie.pos + ', ' + w.rookie.pts + ' points'],
      w.leadChanges != null && ['Lead changes', String(w.leadChanges), 'in the championship'],
    ].filter(Boolean).slice(0, 8);
    const TW = (W - 2 * P - 24) / 2, TH = 144, TOP = 572;
    tiles.forEach(([kick, big, line], i) => {
      const x = P + (i % 2) * (TW + 24), y = TOP + Math.floor(i / 2) * (TH + 20);
      g.fillStyle = PANEL; g.fillRect(x, y, TW, TH);
      g.strokeStyle = LINE; g.lineWidth = 2; g.strokeRect(x + 1, y + 1, TW - 2, TH - 2);
      g.fillStyle = i % 3 === 0 ? RED : SAND; g.fillRect(x, y, 4, TH);
      say(kick.toUpperCase(), x + 26, y + 38, '700 # ' + BODY, 17, SOFT, TW - 44);
      say(big, x + 24, y + 96, '800 # ' + DISPLAY, big.length > 6 ? 40 : 54, BONE, TW - 44);
      say(line, x + 26, y + 130, '400 # ' + BODY, 19, SOFT, TW - 44);
    });

    // where it's from
    g.fillStyle = RED; g.fillRect(P, H - 100, W - 2 * P, 3);
    say(SITE, P, H - 48, '700 # ' + BODY, 34, BONE);
    say('F1 stats, ratings and replays', W - P, H - 50, '400 # ' + BODY, 22, SOFT, 420, 'right');
    return new Promise(res => c.toBlob(res, 'image/png'));
  }

  async function shareImage(btn) {
    const was = btn.textContent;
    btn.textContent = 'Making the image';
    btn.disabled = true;
    try {
      const blob = await poster();
      const file = new File([blob], 'parc-ferme-' + year + '-wrapped.png', { type: 'image/png' });
      const text = 'The ' + year + ' F1 season in numbers, from ' + SITE;
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        try { await navigator.share({ files: [file], text, url: location.origin + '/?wrapped=' + year }); return; } catch (e) { if (e.name === 'AbortError') return; }
      }
      const a = el('a', { href: URL.createObjectURL(blob), download: file.name });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } finally {
      btn.textContent = was;
      btn.disabled = false;
    }
  }
  const imgBtn = el('button', { type: 'button', class: 'story-btn' }, 'Save image');
  imgBtn.addEventListener('click', () => shareImage(imgBtn));
  const xLink = el('a', { class: 'story-btn', target: '_blank', rel: 'noopener',
    href: 'https://x.com/intent/post?text=' + encodeURIComponent('The ' + year + ' F1 season in numbers') + '&url=' + encodeURIComponent(location.origin + '/?wrapped=' + year) }, 'Post on X');
  $('story-pause').after(imgBtn, xLink);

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
