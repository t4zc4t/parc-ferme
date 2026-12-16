// analysis: a wall of questions, each opening into its own answer, plus the longer studies
(async function () {
  const { $, el } = PF;
  let qs, ss;
  try {
    [qs, ss] = await Promise.all([PF.json('/data/questions.json'), PF.json('/data/studies.json')]);
  } catch (e) {
    $('an-feature').replaceChildren(el('p', { class: 'dim' }, 'The analysis could not be loaded right now.'));
    return;
  }
  PF.stamp();
  const questions = qs.questions, studies = ss.studies;
  const TOPICS = ['This season', 'Drivers', 'Race craft', 'Records'];
  let topic = '';

  const go = (href, text) => el('a', { class: 'an-go', href }, text, el('span', { 'aria-hidden': 'true' }, ' →'));
  const tag = t => el('span', { class: 'an-tag' }, t);

  // where a study's first chart ends up, the latest decade, leads its card
  function cover(s) {
    const rows = (s.parts[0] && s.parts[0].chart && s.parts[0].chart.rows) || [];
    const hot = rows[rows.length - 1];
    return hot ? { value: String(hot.display ?? hot.value), label: hot.label } : null;
  }

  // ---- the gallery ----
  function feature() {
    const q = questions[0];
    $('an-feature').replaceChildren(
      el('div', { class: 'an-feature-copy' },
        el('div', { class: 'an-meta' }, el('span', { class: 'an-seal' }, 'Latest'), tag(q.topic)),
        el('h2', { class: 'an-feature-q' }, el('a', { href: '#' + q.id }, q.q)),
        el('p', { class: 'an-feature-a' }, q.answer),
        go('#' + q.id, 'Read the answer')),
      el('div', { class: 'an-feature-chart' }, PF.chart(q.chart)));
  }

  function topics() {
    // the latest one leads the page, so the grid starts after it
    const rest = questions.slice(1);
    const count = t => rest.filter(q => q.topic === t).length;
    const opts = [['', 'All', rest.length], ...TOPICS.filter(count).map(t => [t, t, count(t)])];
    $('an-topics').replaceChildren(...opts.map(([v, name, n]) => {
      const b = el('button', { type: 'button', class: 'chip' + (v === topic ? ' on' : ''), 'aria-pressed': String(v === topic) },
        name, el('span', { class: 'an-count' }, String(n)));
      b.addEventListener('click', () => { topic = v; topics(); grid(); });
      return b;
    }));
  }

  function grid() {
    const list = questions.map((q, i) => [q, i]).filter(([q, i]) => i && (!topic || q.topic === topic));
    $('an-grid').replaceChildren(...list.map(([q, i]) => el('a', { class: 'an-tile', href: '#' + q.id },
      el('div', { class: 'an-meta' }, el('span', { class: 'an-num mono' }, PF.pad2(i)), tag(q.topic)),
      el('h3', { class: 'an-tile-q' }, q.q),
      q.stat ? el('div', { class: 'an-stat' },
        el('b', { class: 'an-stat-v' }, q.stat.value),
        el('span', { class: 'an-stat-l' }, q.stat.label)) : null,
      el('span', { class: 'an-tile-go' }, 'Read the answer'))));
  }

  function reads() {
    $('an-reads').replaceChildren(...studies.map((s, i) => {
      const c = cover(s);
      return el('a', { class: 'an-read', href: '#' + s.id },
        c ? el('span', { class: 'an-read-big', 'aria-hidden': 'true' }, c.value) : null,
        el('div', { class: 'an-meta' }, el('span', { class: 'an-seal' }, 'Study ' + (i + 1)),
          el('span', { class: 'an-tag' }, s.parts.length + ' parts')),
        el('h3', { class: 'an-read-t' }, s.title),
        el('p', { class: 'an-read-a' }, s.answer),
        el('span', { class: 'an-tile-go' }, 'Read the study'));
    }));
  }

  // ---- one question or study at a time ----
  function pager(list, i, base, word) {
    const prev = list[i - 1], next = list[i + 1];
    const card = (x, dir) => x ? el('a', { class: 'an-page an-page-' + dir, href: '#' + x.id },
      el('span', { class: 'an-page-dir' }, dir === 'prev' ? '← Previous' : 'Next →'),
      el('span', { class: 'an-page-t' }, x.q || x.title)) : el('span');
    return el('nav', { class: 'an-pager', 'aria-label': 'More ' + word }, card(prev, 'prev'), card(next, 'next'));
  }

  function crumbs(i, n, word) {
    return el('div', { class: 'an-crumbs' },
      el('a', { class: 'an-back', href: '#' }, '← All of the analysis'),
      el('span', { class: 'an-pos mono' }, word + ' ' + (i + 1) + ' of ' + n));
  }

  function question(q, i) {
    return [
      crumbs(i, questions.length, 'Question'),
      el('header', { class: 'an-r-head' },
        el('div', { class: 'an-meta' }, tag(q.topic)),
        el('h1', { class: 'an-r-q' }, q.q),
        el('p', { class: 'an-r-a' }, q.answer)),
      el('div', { class: 'an-r-body' },
        el('div', { class: 'an-r-chart' }, PF.chart(q.chart)),
        el('aside', { class: 'an-r-side' },
          q.stat ? el('div', { class: 'an-r-stat' }, el('b', null, q.stat.value), el('span', null, q.stat.label)) : null,
          el('h2', { class: 'an-r-h' }, 'How it\'s counted'),
          el('p', { class: 'an-r-text' }, q.body),
          q.links && q.links.length ? el('div', { class: 'an-r-links' }, ...q.links.map(l => go(l.href, l.label))) : null,
          el('div', { class: 'an-r-share' }, PF.shareButton(() => ({ title: q.q, text: q.answer, url: '/analysis#' + q.id }))))),
      pager(questions, i, 'question', 'questions')];
  }

  function study(s, i) {
    return [
      crumbs(i, studies.length, 'Study'),
      el('header', { class: 'an-r-head' },
        el('div', { class: 'an-meta' }, el('span', { class: 'an-seal' }, 'Study ' + (i + 1))),
        el('h1', { class: 'an-r-q' }, s.title),
        el('p', { class: 'an-r-a' }, s.answer),
        el('p', { class: 'an-r-intro' }, s.intro)),
      ...s.parts.map((p, j) => el('section', { class: 'an-part' },
        el('h2', { class: 'an-part-h' }, el('span', { class: 'an-num mono' }, PF.pad2(j + 1)), p.h),
        el('div', { class: 'an-part-body' },
          el('div', { class: 'an-r-chart' }, PF.chart(p.chart)),
          el('p', { class: 'an-r-text' }, p.text)))),
      el('details', { class: 'an-method' }, el('summary', null, 'How this was counted'), el('p', null, s.method)),
      el('div', { class: 'an-r-share' }, PF.shareButton(() => ({ title: s.title, text: s.answer, url: '/analysis#' + s.id }))),
      pager(studies, i, 'study', 'studies')];
  }

  function route() {
    const id = decodeURIComponent(location.hash.slice(1));
    const qi = questions.findIndex(q => q.id === id), si = studies.findIndex(s => s.id === id);
    const open = qi >= 0 || si >= 0;
    $('an-gallery').hidden = open;
    $('an-reader').hidden = !open;
    document.querySelector('.an-head').hidden = open;
    if (open) {
      const item = qi >= 0 ? questions[qi] : studies[si];
      $('an-reader').replaceChildren(...(qi >= 0 ? question(item, qi) : study(item, si)));
      document.title = (item.q || item.title) + ' · Parc Fermé';
      window.scrollTo(0, 0);
    } else {
      document.title = 'F1 analysis: questions answered with data, and longer studies · Parc Fermé';
    }
  }

  feature();
  topics();
  grid();
  reads();
  route();
  window.addEventListener('hashchange', route);
  // "All of the analysis" goes back without leaving an empty hash behind
  document.addEventListener('click', e => {
    const a = e.target.closest('a.an-back');
    if (!a) return;
    e.preventDefault();
    history.pushState(null, '', location.pathname);
    route();
  });
})();
