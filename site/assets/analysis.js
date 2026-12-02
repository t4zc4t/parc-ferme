// analysis: the questions answered after every race, then the longer studies
(async function () {
  const { $, el } = PF;
  let data;
  try {
    data = await PF.json('/data/questions.json');
  } catch (e) {
    $('q-list').replaceChildren(el('p', { class: 'dim' }, 'The questions could not be loaded right now.'));
    return;
  }
  PF.stamp();

  $('q-index').replaceChildren(...data.questions.map((q, i) =>
    el('a', { class: 'q-jump', href: '#' + q.id }, el('span', { class: 'mono' }, PF.pad2(i + 1)), q.q)));

  $('q-list').replaceChildren(...data.questions.map((q, i) => card(q, i)));
  // the index links only work once the cards exist
  if (location.hash) {
    const target = document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView();
  }

  function card(q, i) {
    return el('article', { class: 'q-card', id: q.id },
      el('div', { class: 'q-head' },
        el('span', { class: 'q-num' }, 'Question ' + (i + 1)),
        PF.shareButton(() => ({ title: q.q, text: q.q, url: location.pathname + '#' + q.id }))),
      el('h2', { class: 'q-title' }, q.q),
      el('p', { class: 'q-answer' }, q.answer),
      PF.chart(q.chart),
      el('p', { class: 'q-body' }, q.body),
      q.links && q.links.length ? el('div', { class: 'q-links' }, ...q.links.map(l =>
        el('a', { class: 'q-go', href: l.href }, l.label))) : null);
  }
})();

(async function () {
  const { $, el } = PF;
  let data;
  try {
    data = await PF.json('/data/studies.json');
  } catch (e) {
    $('s-list').replaceChildren(el('p', { class: 'dim' }, 'The studies could not be loaded right now.'));
    return;
  }
  PF.stamp();

  $('s-index').replaceChildren(...data.studies.map((s, i) =>
    el('a', { class: 's-jump', href: '#' + s.id },
      el('span', { class: 's-jump-num mono' }, 'Study ' + (i + 1)),
      el('span', { class: 's-jump-title' }, s.title),
      el('span', { class: 's-jump-answer' }, s.answer))));

  $('s-list').replaceChildren(...data.studies.map((s, i) => study(s, i)));
  if (location.hash) {
    const target = document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView();
  }

  function study(s, i) {
    return el('article', { class: 's-card', id: s.id },
      el('div', { class: 'q-head' },
        el('span', { class: 'q-num' }, 'Study ' + (i + 1)),
        PF.shareButton(() => ({ title: s.title, text: s.title, url: location.pathname + '#' + s.id }))),
      el('h2', { class: 's-title' }, s.title),
      el('p', { class: 'q-answer' }, s.answer),
      el('p', { class: 's-intro' }, s.intro),
      ...s.parts.map((p, j) => el('section', { class: 's-part' },
        el('h3', { class: 's-part-h' }, el('span', { class: 'mono' }, PF.pad2(j + 1)), p.h),
        PF.chart(p.chart),
        el('p', { class: 's-text' }, p.text))),
      el('details', { class: 's-method' },
        el('summary', { class: 'mono' }, 'How this was counted'),
        el('p', null, s.method)));
  }
})();
