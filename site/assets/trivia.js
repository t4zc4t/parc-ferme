// the trivia card on the homepage: a quiz, a fact at a time and what happened on this day
(async function () {
  const { $, el } = PF;
  let facts, quiz, days, daily;
  try {
    [facts, quiz, days, daily] = await Promise.all(['facts', 'quiz', 'onthisday', 'daily'].map(n => PF.json('/data/trivia/' + n + '.json')));
  } catch (e) {
    $('quiz-q').textContent = 'The trivia could not be loaded right now.';
    $('fact-text').textContent = '';
    return;
  }

  const pick = list => list[Math.floor(Math.random() * list.length)];
  const TOPICS = { 'head to head': 'Head to head', records: 'Records', seasons: 'Seasons', teams: 'Teams', circuits: 'Circuits', drivers: 'Drivers', races: 'Races', 'this season': 'This season' };
  const label = c => TOPICS[c] || c[0].toUpperCase() + c.slice(1);

  // ---- quiz ----
  let current = null, answered = false, right = 0, asked = 0, streak = 0;
  const seen = new Set();
  // a shared link opens on that question, old /trivia links land here too
  const wanted = new URLSearchParams(location.search).get('q');

  function next() {
    let list = quiz.questions.filter(q => !seen.has(q.id));
    if (!list.length) { seen.clear(); list = quiz.questions; }
    // pick a topic first so the many race-winner questions don't crowd out the rest
    const topics = [...new Set(list.map(q => q.category))];
    if (topics.length > 1) { const t = pick(topics); list = list.filter(q => q.category === t); }
    show(pick(list));
  }
  function show(q, meta) {
    current = q; answered = false; seen.add(q.id);
    $('quiz-meta').textContent = meta || label(q.category) + ', ' + q.difficulty;
    $('quiz-q').textContent = q.q;
    $('quiz-explain').hidden = true;
    // a circuit drawn from the replay data
    const shape = $('quiz-track');
    shape.hidden = !q.track;
    if (q.track) {
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('viewBox', '0 0 100 100');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', 'Outline of a circuit');
      const path = document.createElementNS(ns, 'path');
      path.setAttribute('d', q.track);
      svg.append(path);
      shape.replaceChildren(svg);
    }
    $('quiz-options').classList.toggle('two', q.options.length === 2);
    $('quiz-options').replaceChildren(...q.options.map((o, i) => {
      const b = el('button', { type: 'button', class: 'tv-opt' }, el('span', { class: 'tv-key' }, 'ABCD'[i]), o);
      b.addEventListener('click', () => answer(i));
      return b;
    }));
  }
  function answer(i) {
    if (answered) return;
    answered = true; asked++;
    const ok = i === current.answer;
    if (ok) { right++; streak++; } else streak = 0;
    [...$('quiz-options').children].forEach((b, k) => {
      b.disabled = true;
      b.classList.toggle('right', k === current.answer);
      b.classList.toggle('wrong', k === i && !ok);
    });
    const ex = $('quiz-explain');
    ex.hidden = false;
    const answerText = current.options[current.answer];
    // the full answer, the numbers behind it and where to look
    ex.replaceChildren(
      el('p', { class: 'tv-verdict' }, el('b', null, ok ? 'Right, ' + answerText + '. ' : 'Not quite, it\'s ' + answerText + '. '), current.explain),
      current.table && current.table.length ? el('table', { class: 'tv-table' }, el('tbody', null, ...current.table.map(([k, v, href]) => el('tr', { class: k.includes(answerText) || v === answerText ? 'is-answer' : null },
        el('td', null, href ? el('a', { href }, k) : k), el('td', { class: 'num-font' }, v))))) : '',
      current.link ? el('a', { class: 'btn btn-quiet tv-source', href: current.link }, current.linkText || 'See the data') : '');
    $('quiz-score').textContent = right + ' of ' + asked + ' right' + (streak > 2 ? ', ' + streak + ' in a row' : '');
  }
  // keys only while the quiz is on screen, so they never fight the rest of the page
  document.addEventListener('keydown', e => {
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName) || document.querySelector('dialog[open]')) return;
    const box = $('quiz').getBoundingClientRect();
    if (box.bottom < 0 || box.top > innerHeight) return;
    const k = 'abcd'.indexOf(e.key.toLowerCase());
    if (k >= 0 && current && k < current.options.length) answer(k);
    else if (e.key === 'Enter' && answered) next();
  });
  $('quiz-next').addEventListener('click', next);
  $('quiz-share').replaceWith(PF.shareButton(() => ({ title: 'F1 quiz', text: current ? current.q : 'F1 quiz', url: '/' + (current ? '?q=' + encodeURIComponent(current.id) : '') + '#trivia' }), 'Share this question'));
  // today's question first, by the visitor's own date
  const d0 = new Date();
  const todays = daily.days[d0.getFullYear() + '-' + String(d0.getMonth() + 1).padStart(2, '0') + '-' + String(d0.getDate()).padStart(2, '0')];
  const first = wanted && quiz.questions.find(q => q.id === wanted);
  if (first) {
    show(first);
    $('trivia').scrollIntoView();
  } else if (todays) show(todays, 'Question of the day, ' + label(todays.category).toLowerCase());
  else next();

  // ---- a fact at a time ----
  let lastFact = null;
  function fact() {
    let f;
    do { f = pick(facts.facts); } while (facts.facts.length > 1 && f === lastFact);
    lastFact = f;
    $('fact-text').textContent = f.text;
    $('fact-cat').textContent = label(f.category);
    $('fact-link').hidden = !f.link;
    if (f.link) { $('fact-link').href = f.link; $('fact-link').textContent = f.linkText || 'See the data'; }
  }
  $('fact-next').addEventListener('click', fact);
  fact();

  // ---- on this day, or the next date that had a race ----
  const now = new Date();
  const keyOf = d => String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  let day = new Date(now), today = [];
  for (let i = 0; i < 366 && !today.length; i++) {
    day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
    today = days.days[keyOf(day)] || [];
  }
  const sameDay = keyOf(day) === keyOf(now);
  $('day-title').textContent = sameDay ? 'On this day' : day.toLocaleDateString(undefined, { day: 'numeric', month: 'long' });
  $('day-list').replaceChildren(...today.slice(0, 4).map(x => el('li', null,
    el('span', { class: 'tv-year num-font' }, x.year), el('a', { href: x.link }, x.text))));
})();
