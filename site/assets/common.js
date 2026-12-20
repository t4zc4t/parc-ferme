// shared helpers
const PF = {
  $: id => document.getElementById(id),
  nth: n => n + (['th', 'st', 'nd', 'rd'][(n % 100 - 20) % 10] || ['th', 'st', 'nd', 'rd'][n % 100] || 'th'),

  // el('td', {class: 'num'}, 'text', childNode, ...)
  el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') node.className = v;
      // cssText, the CSP blocks style attributes
      else if (k === 'style') node.style.cssText = v;
      else node.setAttribute(k, v);
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid === null || kid === undefined || kid === '') continue;
      node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return node;
  },

  async json(path) {
    const res = await fetch(path, { cache: 'no-cache' });
    if (!res.ok) throw new Error(path + ' ' + res.status);
    return res.json();
  },

  pad2: n => String(n).padStart(2, '0'),

  // first names hide on phones
  name(full) {
    const parts = String(full).split(' ');
    const last = parts.pop();
    return parts.length
      ? [PF.el('span', { class: 'fn' }, parts.join(' ') + ' '), last]
      : [last];
  },

  // no 0% or 100% until it's actually settled
  chance(t) {
    if (t.clinched || (t.note || '').startsWith('Champion')) return 'Champion';
    if (!t.alive) return 'Out';
    if (t.prob >= 0.995) return '>99%';
    if (t.prob < 0.005) return '<1%';
    return Math.round(t.prob * 100) + '%';
  },

  top3(t) {
    if (t.top3Locked) return 'Locked';
    if (!t.top3Alive) return 'Out';
    if (t.top3 >= 0.995) return '>99%';
    if (t.top3 < 0.005) return '<1%';
    return Math.round(t.top3 * 100) + '%';
  },

  // "A", "A and B", "A, B and C"
  listJoin(names) {
    return names.length < 3 ? names.join(' and ') : names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1];
  },
  driverLink(id, ...kids) {
    return PF.el('a', { href: PF.driverHref(id), class: 'dlink' }, ...kids);
  },

  // every driver since 1950 has a page now
  grid: null,
  async loadGrid() {
    try {
      PF.grid = new Set((await PF.json('/data/drivers.json')).drivers.map(d => d.id));
    } catch (e) { /* keep plain driver links */ }
  },
  driverHref(id) {
    return '/drivers/' + encodeURIComponent(id);
  },

  // footer: last data change
  async stamp() {
    const node = PF.$('updated');
    if (!node) return;
    try {
      const meta = await PF.json('/data/meta.json');
      node.textContent = 'Updated ' + PF.dayTime(meta.updated);
    } catch (e) { /* leave it empty */ }
  },

  dayTime(iso) {
    return new Date(iso).toLocaleString(undefined, {
      weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'
    });
  },

  time(iso) {
    return new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  },

  // done/live/upcoming, done here so the data doesn't change with time
  // a result means it's over, whatever the clock says
  status(session, now) {
    if (session.top3 && session.top3.length) return 'done';
    const start = Date.parse(session.start), end = Date.parse(session.end);
    return now >= end ? 'done' : now >= start ? 'live' : 'upcoming';
  },

  // a weekend is over once the race has a winner, or the two hour race limit has passed
  RACE_LIMIT: 2 * 3600e3,
  weekendOver(round, now) {
    return !!round.winner || now > Date.parse(round.race) + PF.RACE_LIMIT;
  },

  // reload when the site gets new data, checked every few minutes while the tab is open
  watch() {
    let seen = null;
    const check = async () => {
      if (document.hidden) return;
      try {
        const meta = await PF.json('/data/meta.json');
        if (seen && meta.updated !== seen) location.reload();
        seen = meta.updated;
      } catch (e) { /* try again next time */ }
    };
    check();
    setInterval(check, 3 * 60e3);
  },

  nextSession(schedule, now) {
    for (const r of schedule.rounds) {
      for (const s of r.sessions) {
        if (Date.parse(s.end) > now) return { round: r, session: s };
      }
    }
    return null;
  },

  // a track outline as an svg, from the path the trivia and circuit files carry
  trackSvg(d, cls) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 100 100');
    svg.setAttribute('class', 'track-svg ' + (cls || ''));
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', d);
    svg.append(path);
    return svg;
  },

  // share sheet on phones, copy the link elsewhere
  shareButton(get, label) {
    const btn = PF.el('button', { type: 'button', class: 'btn btn-quiet share-btn' }, label || 'Share');
    btn.addEventListener('click', async () => {
      const { title, text, url } = get();
      const link = new URL(url || location.href, location.origin).href;
      if (navigator.share && matchMedia('(pointer: coarse)').matches) {
        try { await navigator.share({ title, text, url: link }); } catch (e) { /* closed */ }
        return;
      }
      try {
        await navigator.clipboard.writeText(link);
        PF.toast('Link copied');
      } catch (e) {
        PF.toast('Copy the link from the address bar');
      }
    });
    return btn;
  },

  toast(text) {
    let box = document.getElementById('toast');
    if (!box) {
      box = PF.el('div', { id: 'toast', class: 'toast', role: 'status', 'aria-live': 'polite' });
      document.body.append(box);
    }
    box.textContent = text;
    box.classList.add('show');
    clearTimeout(PF.toastTimer);
    PF.toastTimer = setTimeout(() => box.classList.remove('show'), 1800);
  },

  fail(target, colspan, text) {
    target.textContent = '';
    target.append(PF.el('tr', { class: 'empty' }, PF.el('td', { colspan }, text)));
  }
};

// a side column shorter than the page next to it follows the scroll instead of leaving a blank strip
(function () {
  const wide = window.matchMedia('(min-width: 981px)');
  function place() {
    const head = document.querySelector('.top');
    const gap = (head ? head.offsetHeight : 0) + 16;
    document.querySelectorAll('[data-stick]').forEach(side => {
      side.style.top = wide.matches ? Math.min(gap, window.innerHeight - side.offsetHeight - 16) + 'px' : '';
    });
  }
  const watch = () => {
    place();
    if ('ResizeObserver' in window) {
      const ro = new ResizeObserver(place);
      document.querySelectorAll('[data-stick]').forEach(side => ro.observe(side));
    }
  };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', watch) : watch();
  window.addEventListener('resize', place);
  wide.addEventListener('change', place);
})();

// the menu on phones, a map of the site in the footer and a quick way back up
(function () {
  const ready = fn => document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', fn) : fn();
  ready(() => {
    const { el } = PF;
    const top = document.querySelector('.top-row'), nav = top && top.querySelector('nav');
    if (nav && !top.querySelector('.menu-btn')) {
      nav.id = nav.id || 'main-nav';
      const btn = el('button', { type: 'button', class: 'menu-btn', 'aria-expanded': 'false', 'aria-controls': nav.id },
        el('span', { class: 'menu-icon', 'aria-hidden': 'true' }, el('i'), el('i'), el('i')), el('span', { class: 'menu-word' }, 'Menu'));
      const shut = () => { top.classList.remove('menu-open'); btn.setAttribute('aria-expanded', 'false'); };
      btn.addEventListener('click', () => btn.setAttribute('aria-expanded', String(top.classList.toggle('menu-open'))));
      document.addEventListener('keydown', e => { if (e.key === 'Escape' && top.classList.contains('menu-open')) { shut(); btn.focus(); } });
      document.addEventListener('click', e => { if (top.classList.contains('menu-open') && !top.contains(e.target)) shut(); });
      top.append(btn);
    }

    const foot = document.querySelector('footer');
    if (foot && !foot.querySelector('.foot-map')) {
      const here = location.pathname.replace(/\/$/, '') || '/';
      const group = (name, links) => el('div', { class: 'foot-group' }, el('p', { class: 'foot-h' }, name),
        el('ul', null, ...links.map(([text, href]) => el('li', null,
          el('a', Object.assign({ href }, href === here ? { 'aria-current': 'page' } : {}), text)))));
      foot.prepend(el('div', { class: 'wrap foot-map' },
        el('div', { class: 'foot-brand' },
          el('a', { class: 'brand-name', href: '/' }, 'PARC FERMÉ'),
          el('p', null, 'Standings, results, replays and ratings, every season since 1950.')),
        group('This season', [['Standings', '/standings'], ['Races and replays', '/races'], ['Car or driver', '/ratings'], ['Season wrapped', '/standings#wrapped'], ['Next year\'s grid', '/grid']]),
        group('Since 1950', [['Drivers', '/drivers'], ['Teams', '/teams'], ['Circuits', '/circuits'], ['Compare drivers', '/compare']]),
        group('Read', [['Analysis', '/analysis'], ['Trivia', '/#trivia'], ['RSS feed', '/feed.xml']])));
    }

    if (!document.querySelector('.to-top')) {
      const up = el('button', { type: 'button', class: 'to-top', 'aria-label': 'Back to the top', hidden: '' }, '↑');
      up.addEventListener('click', () => window.scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
      document.body.append(up);
      let ticking = false;
      window.addEventListener('scroll', () => {
        if (ticking) return;
        ticking = true;
        requestAnimationFrame(() => { up.hidden = window.scrollY < window.innerHeight * 1.5; ticking = false; });
      }, { passive: true });
    }
  });
})();

// long lists turn pages in place instead of growing the page: the box keeps the
// height of its first page, and the last card of a row stretches over any gap
(function () {
  const { el } = PF;
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const icon = d => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 16 16');
    svg.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', d);
    svg.append(p);
    return svg;
  };
  const items = list => [...list.children].filter(n => !n.hidden);

  function fill(list) {
    if (!('fill' in list.dataset)) return;
    [...list.children].forEach(n => { n.style.gridColumn = ''; });
    const shown = items(list).filter(n => !n.classList.contains('pg-off'));
    const cols = getComputedStyle(list).gridTemplateColumns.split(' ').filter(Boolean).length;
    // a card that already spans the row starts the count again
    const wide = shown.map(n => n.classList.contains('leader-wide')).lastIndexOf(true);
    const left = (shown.length - wide - 1) % cols;
    if (cols > 1 && left) shown[shown.length - 1].style.gridColumn = 'span ' + (cols - left + 1);
  }

  function show(list, at, step) {
    // items spread evenly over the pages, so none repeats and no page is half empty
    const s = list._pg, all = items(list);
    // card grids page by whole rows, so only the very last row can come up short
    const cols = 'fill' in list.dataset ? getComputedStyle(list).gridTemplateColumns.split(' ').filter(Boolean).length : 1;
    const unit = cols > 1 && s.per >= cols ? cols : 1;
    const rows = Math.ceil(all.length / unit), per = Math.max(1, Math.floor(s.per / unit)), pages = Math.ceil(rows / per);
    at = Math.max(0, Math.min(at, pages - 1));
    const base = Math.floor(rows / pages), extra = rows % pages;
    const from = (at * base + Math.min(at, extra)) * unit, size = Math.min((base + (at < extra ? 1 : 0)) * unit, all.length - from);
    all.forEach((n, i) => {
      const on = i >= from && i < from + size;
      n.classList.toggle('pg-off', !on);
      n.classList.remove('pgn', 'pgp');
      if (on && step && !still.matches) {
        n.style.setProperty('--k', i - from);
        void n.offsetWidth;
        n.classList.add(step > 0 ? 'pgn' : 'pgp');
      }
    });
    s.at = at;
    s.prev.disabled = at === 0;
    s.next.disabled = at >= pages - 1;
    s.now.textContent = (from + 1) + '–' + (from + size);
    s.of.textContent = 'of ' + all.length;
    fill(list);
  }

  function page(list, per) {
    const box = list.closest('.table-box') || (list.tagName === 'TBODY' && list.closest('table')) || list;
    const all = items(list);
    const old = list._pg;
    let pg = old && old.pg.isConnected ? old.pg : null;
    // same rows redrawn (a row picked, a round moved) stays on its page
    const keep = old && old.total === all.length && old.per === per;
    if (!keep) box.style.minHeight = '';
    [...list.children].forEach(n => n.classList.remove('pg-off', 'pgn', 'pgp'));
    if (all.length <= per) {
      if (pg) pg.remove();
      list._pg = null;
      fill(list);
      return;
    }
    if (!pg) {
      const btn = (step, label, d) => el('button', { type: 'button', 'data-step': step, 'aria-label': label }, icon(d));
      pg = el('div', { class: 'pager' }, btn(-1, 'Previous', 'M10 3 5 8l5 5'),
        el('span', { class: 'pg-at' }), el('span', { class: 'pg-of' }), btn(1, 'Next', 'm6 3 5 5-5 5'));
      pg.addEventListener('click', e => {
        const b = e.target.closest('button');
        const s = list._pg;
        if (!b || !s) return;
        // the first page sets the height, a short last page never shrinks the card
        if (!box.style.minHeight) box.style.minHeight = box.offsetHeight + 'px';
        show(list, s.at + +b.dataset.step, +b.dataset.step);
      });
      box.after(pg);
    }
    const [prev, now, of, next] = pg.children;
    list._pg = { per, pg, prev, now, of, next, total: all.length, at: 0 };
    show(list, keep ? Math.min(old.at, Math.ceil(all.length / per) - 1) : 0, 0);
  }

  function watch(list) {
    if (list._watched) return;
    list._watched = true;
    const run = () => page(list, +(small.matches && list.dataset.perSm || list.dataset.per) || Infinity);
    // rows filtered with hidden count as a change too
    new MutationObserver(recs => { if (recs.some(r => r.type === 'childList' ? r.target === list : r.target.parentNode === list)) run(); })
      .observe(list, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
    run();
  }
  PF.paged = watch;
  const small = matchMedia('(max-width: 640px)');
  small.addEventListener('change', () => document.querySelectorAll('[data-per-sm]').forEach(n => n._pg !== undefined && page(n, +(small.matches && n.dataset.perSm || n.dataset.per) || Infinity)));

  const ready = fn => document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', fn) : fn();
  ready(() => document.querySelectorAll('[data-per], [data-fill]').forEach(watch));
  let t;
  window.addEventListener('resize', () => {
    clearTimeout(t);
    t = setTimeout(() => document.querySelectorAll('[data-fill]').forEach(fill), 120);
  });
})();

// tab cards: sibling sections share one card, one tab each, the card stays as tall as its tallest tab
(function () {
  function setup(card) {
    const seg = card.querySelector('.tab-seg');
    const panes = [...card.querySelectorAll('.tab-panes > [data-tab]')];
    let cur = null;
    const btns = panes.map(p => {
      const b = PF.el('button', { type: 'button', class: 'seg-btn', 'aria-pressed': 'false' }, p.dataset.tab);
      b.addEventListener('click', () => show(p));
      seg.append(b);
      return b;
    });
    function show(p) {
      cur = p;
      panes.forEach((q, i) => {
        q.classList.toggle('tab-off', q !== p);
        btns[i].classList.toggle('on', q === p);
        btns[i].setAttribute('aria-pressed', String(q === p));
      });
    }
    function sync() {
      panes.forEach((q, i) => { if (btns[i].hidden !== q.hidden) btns[i].hidden = q.hidden; });
      const none = panes.every(q => q.hidden);
      if (card.hidden !== none) card.hidden = none;
      if (!cur || cur.hidden) { const first = panes.find(q => !q.hidden); if (first) show(first); }
    }
    const mo = new MutationObserver(sync);
    panes.forEach(q => mo.observe(q, { attributes: true, attributeFilter: ['hidden'] }));
    sync();
    // a link to a section inside the card opens its tab
    function fromHash() {
      const id = decodeURIComponent(location.hash.slice(1));
      const target = id && document.getElementById(id);
      const p = target && panes.find(q => q.contains(target));
      if (p) { show(p); if (!card.hidden) card.scrollIntoView(); }
    }
    window.addEventListener('hashchange', fromHash);
    const once = new MutationObserver(() => { if (!card.hidden) { once.disconnect(); fromHash(); } });
    card.hidden ? once.observe(card, { attributes: true, attributeFilter: ['hidden'] }) : fromHash();
  }
  const go = () => document.querySelectorAll('[data-tabs]').forEach(setup);
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', go) : go();
})();

// dropdowns: every <select> gets our own picker on top, the select stays underneath so page code keeps working
(() => {
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  function build(sel) {
    if (sel.dataset.xsel) return;
    sel.dataset.xsel = '1';
    const wrap = PF.el('div', { class: 'xsel' });
    const btn = PF.el('button', { type: 'button', class: ('xsel-btn ' + sel.className).trim(), 'aria-haspopup': 'listbox', 'aria-expanded': 'false', 'aria-label': sel.getAttribute('aria-label') || '' },
      PF.el('span', { class: 'xsel-val' }), PF.el('span', { class: 'xsel-car', 'aria-hidden': 'true' }));
    const menu = PF.el('div', { class: 'xsel-menu', role: 'listbox', hidden: '' });
    const find = PF.el('input', { class: 'xsel-find', type: 'search', placeholder: 'Search', 'aria-label': 'Search', autocomplete: 'off', spellcheck: 'false' });
    const list = PF.el('div', { class: 'xsel-list' });
    menu.append(find, list);
    sel.parentNode.insertBefore(wrap, sel);
    wrap.append(sel, btn, menu);
    sel.classList.add('xsel-native');
    sel.tabIndex = -1;
    let items = [], at = -1;
    const label = () => { const o = sel.options[sel.selectedIndex]; btn.querySelector('.xsel-val').textContent = o ? o.textContent : ''; btn.disabled = sel.disabled || !sel.options.length; };
    function render(q) {
      const want = norm(q);
      list.replaceChildren();
      items = [...sel.options].filter(o => !o.hidden && (!want || norm(o.textContent).includes(want))).map(o => {
        const it = PF.el('div', { class: 'xsel-o' + (o.selected ? ' on' : ''), role: 'option', 'aria-selected': String(o.selected), 'data-v': o.value }, o.textContent);
        list.append(it);
        return it;
      });
      if (!items.length) list.append(PF.el('div', { class: 'xsel-none' }, 'Nothing found'));
      at = Math.max(0, items.findIndex(i => i.classList.contains('on')));
      mark();
    }
    const mark = () => items.forEach((it, i) => {
      it.classList.toggle('act', i === at);
      if (i !== at) return;
      if (it.offsetTop < list.scrollTop) list.scrollTop = it.offsetTop;
      else if (it.offsetTop + it.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = it.offsetTop + it.offsetHeight - list.clientHeight;
    });
    function open(on) {
      menu.hidden = !on;
      btn.setAttribute('aria-expanded', String(on));
      wrap.classList.toggle('open', on);
      if (on) {
        find.value = '';
        find.hidden = sel.options.length < 9;
        render('');
        (find.hidden ? btn : find).focus();
      }
    }
    function pick(v) {
      open(false);
      btn.focus();
      if (sel.value === v) return;
      sel.value = v;
      sel.dispatchEvent(new Event('change', { bubbles: true }));
      label();
    }
    btn.addEventListener('click', () => open(menu.hidden));
    list.addEventListener('click', e => { const it = e.target.closest('.xsel-o'); if (it) pick(it.dataset.v); });
    find.addEventListener('input', () => render(find.value));
    wrap.addEventListener('keydown', e => {
      if (menu.hidden) {
        if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key) && e.target === btn) { e.preventDefault(); open(true); }
        return;
      }
      if (e.key === 'Escape') { e.preventDefault(); open(false); btn.focus(); }
      else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = Math.min(items.length - 1, Math.max(0, at + (e.key === 'ArrowDown' ? 1 : -1))); mark(); }
      else if (e.key === 'Enter') { e.preventDefault(); if (items[at]) pick(items[at].dataset.v); }
      else if (e.key === 'Tab') open(false);
      else if (find.hidden && e.key.length === 1) {
        const i = items.findIndex(it => norm(it.textContent).startsWith(norm(e.key)));
        if (i >= 0) { at = i; mark(); }
      }
    });
    document.addEventListener('click', e => { if (!wrap.contains(e.target)) open(false); });
    // page code fills or changes the select later: keep the button in step
    new MutationObserver(label).observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'] });
    sel.addEventListener('change', label);
    // a value set from code (season arrows, links) shows too
    const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
    Object.defineProperty(sel, 'value', { configurable: true, get() { return desc.get.call(this); }, set(v) { desc.set.call(this, v); label(); } });
    label();
  }
  const go = () => {
    document.querySelectorAll('select').forEach(build);
    new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
      if (n.nodeType !== 1) return;
      if (n.matches('select')) build(n); else n.querySelectorAll?.('select').forEach(build);
    }))).observe(document.body, { childList: true, subtree: true });
  };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', go) : go();
})();

// no right click or dev tools keys outside fields, and a warning for anyone told to paste code into the console
(() => {
  const field = t => t && t.closest && t.closest('input, textarea, [contenteditable="true"]');
  document.addEventListener('contextmenu', e => { if (!field(e.target)) e.preventDefault(); });
  document.addEventListener('keydown', e => {
    const k = (e.key || '').toLowerCase(), cs = (e.ctrlKey || e.metaKey) && e.shiftKey;
    if (e.key === 'F12' || (cs && ['i', 'j', 'c', 'k'].includes(k)) || ((e.ctrlKey || e.metaKey) && !e.shiftKey && ['u', 's'].includes(k) && !field(e.target))) e.preventDefault();
  });
  console.log('%cStop', 'color:#C8283C;font:700 40px sans-serif');
  console.log('%cPasting code here can hand your browser to someone else. If someone told you to paste something here, it is a scam.', 'font:15px sans-serif');
})();
