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
      node.textContent = 'Data from Jolpica and OpenF1, updated ' + PF.dayTime(meta.updated);
    } catch (e) { /* keep the plain credit */ }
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
