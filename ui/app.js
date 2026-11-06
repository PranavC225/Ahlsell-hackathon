/* Glass catalog-mapping desk: Review · Blueprints · Sources · Ask · Building (3D).
   Data: window.GLASS_DATA (ui/data.js); window.GLASS_CATALOG (ui/catalog.js) is fetched on demand by the Sources tab.
   Reviewer decisions live in memory only: a reload returns every line to its default state.
   Ask posts to /api/ask (python -m glassmap.app_server). */
(function () {
  'use strict';
  const D = window.GLASS_DATA;
  const KEY = 'glass-review:' + D.run;
  const state = {};                              // line id -> { action, article_no, at }; never persisted
  try { localStorage.removeItem(KEY); } catch (e) { /* older builds stored decisions here */ }
  const ui = {
    tab: 'review', selected: D.rows[0] && D.rows[0].id, q: '', band: 'all', project: 'all', evalOn: false,
    askLine: null, askModel: 'gpt-5.4-mini', thread: [], askBusy: false,
    noticeDismissed: localStorage.getItem('glass-ask-notice') === '1', askMenu: false, libraryOpen: false, libQ: '', catQ: '', catOwn: false, catSrc: 'all', catBrand: '',
    reviewing: false, bpProject: null, cat: 'all', roomProject: null, room: null, roomFloor: 'all', roomQ: '', roomAll: false, roomPlan: null,
  };
  const $view = document.getElementById('view');
  const byId = Object.fromEntries(D.rows.map((r) => [r.id, r]));
  const PROJECT_NAMES = { p1: 'P1 residential', p2: 'P2 school', p3: 'P3 hospital', p4: 'P4 health centre' };

  // ------------------------------------------------------------------ helpers
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;              // skip absent / false attributes (e.g. disabled)
      if (k === 'class') n.className = v;
      else if (k === 'html') n.innerHTML = v;
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? '' : v);
    }
    for (const c of kids.flat(Infinity)) if (c != null && c !== false) n.append(c.nodeType ? c : document.createTextNode(String(c)));
    return n;
  }
  const save = () => {};                         // intentionally no persistence (see header)
  const pct = (x) => (x === '' || x == null || x === 'None' || isNaN(Number(x))) ? '–' : Math.round(100 * Number(x)) + ' %';
  const band = (r) => r.confidence.band || 'red';                 // confidence band from the run
  const acted = (r) => state[r.id] && state[r.id].action !== 'rejected';
  const status = (r) => (acted(r) ? 'green' : band(r));            // what the reviewer sees: accepted/chosen lines are ready
  const decided = () => D.rows.filter((r) => state[r.id]);
  const cand = (r, no) => r.candidates.find((c) => c.article_no === no);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pdfHref = (doc, page) => '/' + doc.split('/').map(encodeURIComponent).join('/') + (page ? '#page=' + page : '');
  function toast(msg) {
    const t = el('div', { class: 'toast', role: 'status' }, msg);
    document.body.append(t);
    setTimeout(() => t.remove(), 1800);
  }
  function md(text) {   // tiny, safe markdown: escape first, then **bold**, `code`, lists, paragraphs
    const lines = esc(text).split('\n');
    let html = '', inList = false;
    for (const raw of lines) {
      const l = raw.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
      const m = l.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/);
      if (m) { if (!inList) { html += '<ul>'; inList = true; } html += '<li>' + m[1] + '</li>'; continue; }
      if (inList) { html += '</ul>'; inList = false; }
      if (l.trim()) html += '<p>' + l + '</p>';
    }
    return html + (inList ? '</ul>' : '');
  }
  function go(tab, opts) {
    Object.assign(ui, opts || {});
    if (location.hash !== '#' + tab) location.hash = tab; else render();
  }

  // ------------------------------------------------------------------ shared, plain-language building blocks
  const PROJECTS = [
    { key: 'p1', name: 'Apartments', sub: 'Houses 2 and 10', icon: 'house' },
    { key: 'p2', name: 'School', sub: 'Primary school F-6', icon: 'school' },
    { key: 'p3', name: 'Hospital', sub: 'Outpatient refit', icon: 'hospital' },
    { key: 'p4', name: 'Health centre', sub: 'New build', icon: 'health' },
  ];
  const BAND_TEXT = {
    green: { label: 'Ready to accept', short: 'Ready', hint: 'Strong evidence. A quick look and accept.' },
    amber: { label: 'Worth a check', short: 'Check', hint: 'Probably right, but some details could not be verified.' },
    red: { label: 'Needs your decision', short: 'Decide', hint: 'Weak match, special order, or nothing found. You decide.' },
  };
  const DECISION_TEXT = { exact: 'Exact match', equivalent: 'Equivalent product', own_brand_equivalent: 'Ahlsell own-brand equivalent',
    special_order: 'Special order', no_match: 'No match found' };
  const ICONS = {
    house: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    school: '<path d="M2 9 12 4l10 5-10 5z"/><path d="M6 11v5c0 1.5 3 3 6 3s6-1.5 6-3v-5"/><path d="M22 9v6"/>',
    hospital: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M12 7v6M9 10h6"/><path d="M9 21v-4h6v4"/>',
    health: '<path d="M20.8 8.6a5 5 0 0 0-8.8-3.2 5 5 0 0 0-8.8 3.2c0 5.4 8.8 11 8.8 11s8.8-5.6 8.8-11z"/><path d="M12 9v5M9.5 11.5h5"/>',
    check: '<path d="M20 6 9 17l-5-5"/>', eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    hand: '<path d="M12 22a8 8 0 0 0 8-8V8a2 2 0 0 0-4 0V5a2 2 0 0 0-4 0v1a2 2 0 0 0-4 0v8l-1.5-1.5a2 2 0 0 0-3 2.6L8 19a8 8 0 0 0 4 3z"/>',
    doc: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
    plan: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 10h8v11M11 14h10"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    cloud: '<path d="M17.5 19a4.5 4.5 0 1 0-1-8.9A6 6 0 0 0 5 12a4 4 0 0 0 1 7.9z"/>', list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    layers: '<path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>', tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    sparkle: '<path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/>', back: '<path d="M15 18l-6-6 6-6"/>',
  };
  const icon = (name, size) => el('span', { class: 'svg', html: `<svg width="${size || 28}" height="${size || 28}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>` });
  function hero(iconName, title, sub) {
    return el('div', { class: 'hero' }, el('div', { class: 'hero-badge' }, icon(iconName, 52)), el('h1', { class: 'hero-title' }, title), el('p', { class: 'hero-sub' }, sub));
  }
  function projectPicker(onPick, countOf) {
    return el('div', { class: 'picker' }, PROJECTS.map((p) => el('button', { type: 'button', class: 'pick', onclick: () => onPick(p.key) },
      el('span', { class: 'pick-ico' }, icon(p.icon, 40)), el('span', { class: 'pick-name' }, p.name), el('span', { class: 'pick-sub' }, countOf(p.key)))));
  }
  function crumb(parts, onBack) {
    return el('div', { class: 'crumb' }, el('button', { type: 'button', class: 'back', onclick: onBack }, icon('back', 18), 'Back'),
      parts.map((t, i) => el('span', { class: i === parts.length - 1 ? 'here' : '' }, t)));
  }
  const projName = (k) => (PROJECTS.find((p) => p.key === k) || { name: k }).name;

  // Apple-style building blocks: big left-aligned page title, a horizontal "lineup" of picture tiles
  const IC = window.GLASS_ICONS;
  const catOf = {};
  D.rows.forEach((r) => { catOf[r.id] = IC.categorise(r); });
  const catName = (k) => (IC.cats.find((c) => c.key === k) || { name: k }).name;
  function productArt(cat, cls) { return el('span', { class: 'product-art ' + (cls || ''), html: IC.svg(cat) }); }
  function paperArt(src, cls) { return src ? el('span', { class: 'paper-art ' + (cls || '') }, el('img', { src, alt: '', loading: 'lazy' })) : productArt('other', cls); }
  function pageTitle(title, sub) {
    return el('header', { class: 'page-title' }, el('h1', {}, title), sub ? el('p', {}, sub) : null);
  }
  function lineup(items, label) {
    const track = el('div', { class: 'lineup-track' }, items.map((it) => el('button', { type: 'button', class: 'lineup-item' + (it.active ? ' active' : ''), onclick: it.onclick, title: it.title || it.name },
      el('span', { class: 'lineup-pic' }, it.pic), el('span', { class: 'lineup-name' }, it.name), it.tag ? el('span', { class: 'lineup-tag ' + (it.tagCls || '') }, it.tag) : null)));
    const scroll = (d) => track.scrollBy({ left: d * track.clientWidth * 0.8, behavior: 'smooth' });
    return el('nav', { class: 'lineup', 'aria-label': label || 'Choose' },
      el('button', { type: 'button', class: 'lineup-arrow left', 'aria-label': 'Scroll left', onclick: () => scroll(-1) }, '‹'),
      track,
      el('button', { type: 'button', class: 'lineup-arrow right', 'aria-label': 'Scroll right', onclick: () => scroll(1) }, '›'));
  }
  function band2(title, ...kids) {   // full-width light-grey section like Apple's "Explore the lineup."
    return el('section', { class: 'band-section' }, el('h2', { class: 'band-title' }, title), ...kids);
  }
  const projectThumb = (k) => (D.blueprints.find((p) => p.key === k) || {}).thumb;
  function projectLineup(onPick, tagOf, activeKey) {
    return lineup(PROJECTS.map((p) => ({ name: p.name, pic: paperArt(projectThumb(p.key)), tag: tagOf(p.key), active: activeKey === p.key, onclick: () => onPick(p.key) })), 'Projects');
  }
  function categoryLineup(onPick, rows, activeKey) {
    const by = {};
    rows.forEach((r) => { (by[catOf[r.id]] = by[catOf[r.id]] || []).push(r); });
    return lineup(IC.cats.filter((c) => by[c.key]).map((c) => {
      const ready = by[c.key].filter((r) => status(r) === 'green').length;
      return { name: c.name, pic: productArt(c.key), active: activeKey === c.key, onclick: () => onPick(c.key),
        tag: ready ? ready + ' ready' : by[c.key].length + (by[c.key].length === 1 ? ' line' : ' lines'), tagCls: ready ? 'new' : '' };
    }), 'Product types');
  }

  // ------------------------------------------------------------------ review
  function counts(project) {
    const c = { green: 0, amber: 0, red: 0 };
    D.rows.forEach((r) => { if (!project || project === 'all' || r.project === project) c[status(r)]++; });
    return c;
  }
  function visibleRows() {
    const q = ui.q.trim().toLowerCase();
    return D.rows.filter((r) => (ui.band === 'all' || status(r) === ui.band) && (ui.project === 'all' || r.project === ui.project) &&
      (!ui.cat || ui.cat === 'all' || catOf[r.id] === ui.cat) &&
      (!q || JSON.stringify([r.id, r.requirement_text, r.judge.article_no, r.parsed.brand, r.candidates.map((c) => c.name)]).toLowerCase().includes(q)));
  }
  function decide(r, action, no) {
    state[r.id] = { action, article_no: no || null, at: new Date().toISOString() };
    save();
    toast(action === 'accepted' ? 'Accepted ' + no : action === 'rejected' ? 'Rejected the suggestion' : 'Chose ' + no);
    render();
  }
  function attrTable(ev) {
    if (!ev || !ev.attributes || !ev.attributes.length) return el('p', { class: 'muted' }, 'No attribute table for this article.');
    return el('table', { class: 'attrs' },
      el('thead', {}, el('tr', {}, ['What was asked', 'Required', 'Catalog says', 'Result'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ev.attributes.map((a) => el('tr', {}, el('td', {}, a.attribute), el('td', {}, a.required),
        el('td', {}, a.catalog_evidence), el('td', { class: a.status }, a.status === 'match' ? 'matches' : a.status === 'mismatch' ? 'differs' : 'unknown')))));
  }
  function startReview(opts) {
    Object.assign(ui, { reviewing: true, q: '' }, opts);
    const rows = visibleRows();
    if (!rows.find((r) => r.id === ui.selected) && rows[0]) ui.selected = rows[0].id;
    go('review');
  }
  // ------------------------------------------------------------------ rooms (project -> rooms -> items with quantities)
  const ROOMS = D.rooms || {};
  const FLOOR_NAMES = { 0: 'Floor 0', 1: 'Floor 1', 2: 'Floor 2', 3: 'Floor 3' };
  function openProject(k) {
    if (ROOMS[k]) { Object.assign(ui, { roomProject: k, room: null, roomFloor: 'all', roomQ: '', reviewing: false }); go('review'); window.scrollTo(0, 0); }
    else startReview({ project: k, band: 'all', cat: 'all' });
  }
  function qtyBadge(it) {
    return el('span', { class: 'qty' + (it.assumed ? ' assumed' : '') , title: it.assumed ? 'No count in the document: 1 per room assumed' : 'Count stated in the room description' },
      el('b', {}, it.qty), el('small', {}, it.assumed ? 'st · assumed' : 'st'));
  }
  function roomCountSummary(r) {
    const n = r.items.reduce((a, it) => a + it.qty, 0);
    return r.items.length ? r.items.length + (r.items.length === 1 ? ' item' : ' items') + ' · ' + n + ' pcs' : 'No fittings listed';
  }
  function projectRoomsView() {
    const P = ROOMS[ui.roomProject];
    const floors = [...new Set(P.rooms.map((r) => r.floor))].filter((f) => f != null).sort();
    const planFor = (f) => { const r = P.rooms.find((x) => x.floor === f && x.plans.length); return r ? P.plans[r.plans[0].plan] : null; };
    const q = (ui.roomQ || '').toLowerCase();
    const shown = P.rooms.filter((r) => (ui.roomFloor === 'all' || r.floor === ui.roomFloor) && (ui.roomAll || r.items.length) &&
      (!q || (r.code + ' ' + r.name + ' ' + r.items.map((i) => i.text).join(' ')).toLowerCase().includes(q)));
    const withItems = P.rooms.filter((r) => r.items.length).length;
    const fmt = (v) => (v == null ? '–' : Number.isInteger(v) ? v : v.toFixed(1));
    return el('div', {},
      crumb(['Review', projName(ui.roomProject)], () => { ui.roomProject = null; render(); }),
      pageTitle(projName(ui.roomProject), P.rooms.length + ' rooms in the room description · ' + withItems + ' with fittings. Pick a room to see what it needs and where it is.'),
      lineup([{ name: 'All floors', pic: productArt('other'), active: ui.roomFloor === 'all', tag: P.rooms.filter((r) => r.items.length).length + ' rooms', onclick: () => { ui.roomFloor = 'all'; render(); } }]
        .concat(floors.map((f) => { const pl = planFor(f); return { name: FLOOR_NAMES[f] || 'Floor ' + f, pic: paperArt(pl && pl.img), active: ui.roomFloor === f,
          tag: P.rooms.filter((r) => r.floor === f && r.items.length).length + ' rooms', tagCls: 'new', onclick: () => { ui.roomFloor = f; render(); } }; })), 'Floors'),
      el('div', { class: 'bar-simple' },
        el('input', { type: 'search', class: 'search-sm', value: ui.roomQ || '', placeholder: 'Find a room or item', oninput: (e) => { ui.roomQ = e.target.value; const g = document.getElementById('room-grid'); if (g) { render(); const i = document.querySelector('.bar-simple input'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); } } }),
        el('button', { type: 'button', class: 'chip-btn' + (ui.roomAll ? ' on' : ''), onclick: () => { ui.roomAll = !ui.roomAll; render(); } }, 'Include rooms without fittings'),
        el('button', { type: 'button', class: 'btn pill-outline', onclick: () => startReview({ project: ui.roomProject, band: 'all', cat: 'all' }) }, 'See all tender lines')),
      el('div', { class: 'room-grid', id: 'room-grid' }, shown.map((r) => el('button', { type: 'button', class: 'room-card', onclick: () => { ui.room = r.code; render(); window.scrollTo(0, 0); } },
        el('div', { class: 'room-code' }, r.code, r.plans.length ? el('span', { class: 'pin', title: 'Located on the floor plan' }, '◉') : null),
        el('div', { class: 'room-name' }, r.name),
        el('div', { class: 'muted' }, roomCountSummary(r)),
        el('div', { class: 'room-chips' }, r.items.slice(0, 4).map((it) => el('span', { class: 'chip' + (it.line_id ? ' mapped' : '') }, it.qty + '× ' + it.text.replace(/\s*\(Vb\)/i, '').slice(0, 26))),
          r.items.length > 4 ? el('span', { class: 'chip' }, '+' + (r.items.length - 4)) : null)))),
      band2('Totals across rooms.',
        el('p', { class: 'muted' }, 'Fittings we can tie to a tender line, summed over the rooms, next to the customer\'s own count and what the specialist quoted.'),
        el('div', { class: 'card' }, el('table', { class: 'metrics' },
          el('thead', {}, el('tr', {}, ['Item', 'Rooms', 'From the room description', "Customer's count", 'Specialist quoted', ''].map((h) => el('th', {}, h)))),
          el('tbody', {}, P.totals.map((t) => {
            const diff = t.quoted != null && t.qty !== t.quoted;
            return el('tr', {}, el('td', {}, t.label), el('td', {}, t.rooms),
              el('td', {}, el('b', {}, fmt(t.qty)), t.assumed ? el('small', { class: 'muted' }, ' (' + t.assumed + ' assumed)') : null),
              el('td', {}, fmt(t.customer)), el('td', {}, fmt(t.quoted), diff ? el('span', { class: 'flag' }, ' differs') : null),
              el('td', {}, el('button', { type: 'button', class: 'btn', onclick: () => startReview({ project: ui.roomProject, band: 'all', cat: 'all', selected: t.line_id }) }, 'Open line')));
          })))),
        el('p', { class: 'muted', style: 'margin-top:12px' }, 'Where the room description is short of the counts (e.g. KL1), some rooms name the hook rail without a count, or the rest is listed in the client\'s Typrum standard, which is not in the pack.')));
  }
  function roomView() {
    const P = ROOMS[ui.roomProject];
    const idx = P.rooms.findIndex((r) => r.code === ui.room);
    const r = P.rooms[idx];
    const list = P.rooms.filter((x) => x.items.length || ui.roomAll);
    const li = list.findIndex((x) => x.code === r.code);
    const nav = (d) => { const n = list[li + d]; if (n) { ui.room = n.code; render(); } };
    if (!ui.roomPlan || !r.plans.find((p) => p.plan === ui.roomPlan)) ui.roomPlan = r.plans[0] && r.plans[0].plan;
    const pl = r.plans.find((p) => p.plan === ui.roomPlan);
    const plan = pl && P.plans[pl.plan];
    const items = r.items.map((it) => {
      const row = it.line_id && byId[it.line_id];
      const c = row && cand(row, row.judge.article_no);
      return el('div', { class: 'room-item' },
        qtyBadge(it),
        el('div', {},
          el('div', { class: 'art-name' }, it.text),
          it.by_client ? el('span', { class: 'chip' }, 'Supplied by the client (Vb)') : null,
          row ? el('div', { class: 'muted' }, el('span', { class: 'dot-band ' + band(row) }), ' ',
            c ? 'Suggested: ' + c.name + ' · ' + c.article_no : DECISION_TEXT[row.judge.decision]) : el('div', { class: 'muted' }, 'Not mapped to a tender line yet'),
        ),
        row ? el('button', { type: 'button', class: 'btn pill-outline', onclick: () => startReview({ project: ui.roomProject, band: 'all', cat: 'all', selected: row.id }) }, 'Open line')
          : el('button', { type: 'button', class: 'btn', onclick: () => go('sources', { catQ: it.text.split(/[ ,]/)[0].toLowerCase() }) }, 'Search catalog'));
    });
    return el('div', {},
      crumb(['Review', projName(ui.roomProject), r.code + ' ' + r.name], () => { ui.room = null; render(); }),
      el('div', { class: 'room-head' },
        el('div', {}, el('h1', { class: 'room-title' }, r.name), el('p', { class: 'muted' }, 'Room ' + r.code + (r.floor != null ? ' · floor ' + r.floor : '') + ' · ' + roomCountSummary(r) + ' · room description p. ' + r.page + ' ',
          el('a', { href: pdfHref(P.source, r.page), target: '_blank', rel: 'noopener' }, 'open ↗'))),
        el('div', { class: 'actions' },
          el('button', { type: 'button', class: 'btn', disabled: li <= 0, onclick: () => nav(-1) }, '‹ Previous room'),
          el('button', { type: 'button', class: 'btn', disabled: li >= list.length - 1, onclick: () => nav(1) }, 'Next room ›'))),
      el('div', { class: 'room-layout' },
        el('section', { class: 'card room-items' }, el('div', { class: 'block-label' }, 'What this room needs'),
          items.length ? items : el('p', { class: 'muted' }, 'The room description lists no fittings for this room.')),
        el('section', { class: 'card plan-card' },
          el('div', { class: 'plan-head' }, el('div', { class: 'block-label' }, 'Where it is'),
            r.plans.length > 1 ? el('div', { class: 'seg' }, r.plans.map((p) => el('button', { type: 'button', class: 'seg-btn' + (p.plan === ui.roomPlan ? ' on' : ''), onclick: () => { ui.roomPlan = p.plan; render(); } }, P.plans[p.plan].name))) : null),
          plan ? planViewer(plan, pl, r.code)
            : r.fallback_plan ? [el('div', { class: 'note' }, el('b', {}, 'Note'), 'Room ' + r.code + ' is not labelled on the drawings. Showing the floor plan its neighbouring rooms are on.'),
              planViewer(P.plans[r.fallback_plan], null, r.code)]
            : el('p', { class: 'muted' }, 'This room is not on the floor plans in the pack.'),
          (plan || P.plans[r.fallback_plan]) ? el('p', { class: 'muted' }, 'Drawing ' + (plan || P.plans[r.fallback_plan]).name + ' · ',
            el('a', { href: pdfHref((plan || P.plans[r.fallback_plan]).drawing, (plan || P.plans[r.fallback_plan]).page), target: '_blank', rel: 'noopener' }, 'Open the drawing ↗')) : null)));
  }
  function planViewer(plan, pl, code) {
    const st = { s: pl ? 2.4 : 1, x: 0, y: 0 };
    const img = el('img', { src: plan.img, alt: 'Floor plan ' + plan.name, draggable: 'false' });
    const marker = pl ? el('div', { class: 'plan-marker', style: `left:${pl.x * 100}%;top:${pl.y * 100}%` }, el('span', {}, code)) : el('span');
    const inner = el('div', { class: 'plan-inner' }, img, marker);
    const vp = el('div', { class: 'plan-viewport' }, inner);
    const apply = () => { inner.style.transform = `translate(${st.x}px, ${st.y}px) scale(${st.s})`; if (pl) marker.style.transform = `translate(-50%, -50%) scale(${1 / st.s})`; };
    const center = () => {   // put the room in the middle of the viewport
      if (!pl) { st.x = 0; st.y = (vp.clientHeight - inner.offsetHeight) / 2; apply(); return; }
      const w = vp.clientWidth, h = inner.offsetHeight || vp.clientHeight;
      st.x = w / 2 - pl.x * w * st.s; st.y = vp.clientHeight / 2 - pl.y * h * st.s; apply();
    };
    img.addEventListener('load', center);
    setTimeout(center, 60);
    const zoom = (f) => { const w = vp.clientWidth / 2, h = vp.clientHeight / 2; const ns = Math.min(8, Math.max(1, st.s * f)); st.x = w - (w - st.x) * ns / st.s; st.y = h - (h - st.y) * ns / st.s; st.s = ns; apply(); };
    vp.addEventListener('wheel', (e) => { e.preventDefault(); zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15); }, { passive: false });
    let drag = null;
    vp.addEventListener('pointerdown', (e) => { drag = { x: e.clientX - st.x, y: e.clientY - st.y }; vp.setPointerCapture(e.pointerId); vp.classList.add('dragging'); });
    vp.addEventListener('pointermove', (e) => { if (drag) { st.x = e.clientX - drag.x; st.y = e.clientY - drag.y; apply(); } });
    vp.addEventListener('pointerup', () => { drag = null; vp.classList.remove('dragging'); });
    return el('div', { class: 'plan-wrap' }, vp,
      el('div', { class: 'plan-tools' },
        el('button', { type: 'button', 'aria-label': 'Zoom in', onclick: () => zoom(1.4) }, '+'),
        el('button', { type: 'button', 'aria-label': 'Zoom out', onclick: () => zoom(1 / 1.4) }, '−'),
        el('button', { type: 'button', 'aria-label': 'Show the whole plan', onclick: () => { st.s = 1; st.x = 0; st.y = 0; apply(); } }, '⤢'),
        pl ? el('button', { type: 'button', 'aria-label': 'Back to the room', onclick: () => { st.s = 2.4; center(); } }, '◉') : null));
  }

  function reviewView() {
    if (ui.reviewing) return reviewWorkspace();
    if (ui.roomProject && ui.room) return roomView();
    if (ui.roomProject) return projectRoomsView();
    return reviewHome();
  }
  function reviewHome() {
    const c = counts('all');
    const reviewed = Object.keys(state).length;
    const task = (b, ic) => el('button', { type: 'button', class: 'task task-' + b, onclick: () => startReview({ band: b, project: 'all', cat: 'all' }) },
      el('span', { class: 'task-ico' }, icon(ic, 30)), el('span', { class: 'task-num' }, c[b]), el('span', { class: 'task-title' }, BAND_TEXT[b].label),
      el('span', { class: 'task-hint' }, BAND_TEXT[b].hint));
    return el('div', {},
      pageTitle('Review', 'Check the article we suggest for each tender line.'),
      projectLineup((k) => openProject(k), (k) => ROOMS[k] ? ROOMS[k].rooms.filter((r) => r.items.length).length + ' rooms' : D.rows.filter((r) => r.project === k).length + ' lines'),
      band2('Browse by product type.', categoryLineup((k) => startReview({ cat: k, project: 'all', band: 'all' }), D.rows)),
      band2('Work by how sure we are.', el('div', { class: 'tasks' }, task('green', 'check'), task('amber', 'eye'), task('red', 'hand')),
        el('div', { class: 'steps' },
          el('div', { class: 'step' }, el('b', {}, '1'), el('span', {}, 'Read what the document asks for.')),
          el('div', { class: 'step' }, el('b', {}, '2'), el('span', {}, 'Look at the article we suggest and why.')),
          el('div', { class: 'step' }, el('b', {}, '3'), el('span', {}, 'Accept it, choose another, or ask.'))),
        el('div', { class: 'home-foot' }, el('span', { class: 'muted' }, reviewed + ' of ' + D.rows.length + ' lines reviewed · decisions are kept until you reload the page'),
          exportButton())));
  }
  function reviewWorkspace() {
    const parts = ['Review', ui.project === 'all' ? 'All projects' : projName(ui.project)];
    if (ui.cat && ui.cat !== 'all') parts.push(catName(ui.cat));
    if (ui.band !== 'all') parts.push(BAND_TEXT[ui.band].label);
    const scope = D.rows.filter((r) => (ui.project === 'all' || r.project === ui.project) && (!ui.cat || ui.cat === 'all' || catOf[r.id] === ui.cat));
    const c = { green: 0, amber: 0, red: 0 };
    scope.forEach((r) => { c[status(r)]++; });
    const seg = (b, label) => el('button', { type: 'button', class: 'seg-btn' + (ui.band === b ? ' on' : ''), onclick: () => { ui.band = b; render(); } }, label);
    return el('div', {},
      crumb(parts, () => { ui.reviewing = false; render(); }),
      el('div', { class: 'bar-simple' },
        el('div', { class: 'seg' }, seg('all', 'All · ' + scope.length), seg('green', BAND_TEXT.green.short + ' · ' + c.green), seg('amber', BAND_TEXT.amber.short + ' · ' + c.amber), seg('red', BAND_TEXT.red.short + ' · ' + c.red)),
        el('input', { type: 'search', class: 'search-sm', value: ui.q, placeholder: 'Find a line', oninput: (e) => { ui.q = e.target.value; renderList(); } }),
        ui.cat && ui.cat !== 'all' ? el('button', { type: 'button', class: 'chip-btn on', onclick: () => { ui.cat = 'all'; render(); } }, catName(ui.cat) + '  ×') : null,
        ui.band === 'green' ? el('button', { class: 'btn lime', type: 'button', onclick: acceptGreen }, 'Accept all ready lines') : null,
        exportButton()),
      el('div', { class: 'workspace' }, el('aside', { class: 'card list', id: 'list', 'aria-label': 'Tender lines' }), el('section', { class: 'card detail', id: 'detail' })));
  }
  function renderList() {
    const box = document.getElementById('list');
    if (!box) return;
    const rows = visibleRows();
    box.replaceChildren(...(rows.length ? rows.map((r) => {
      const s = state[r.id];
      const c = cand(r, r.judge.article_no);
      return el('button', { type: 'button', class: 'row row-pic' + (r.id === ui.selected ? ' selected' : ''), onclick: () => { ui.selected = r.id; renderList(); renderDetail(); } },
        productArt(catOf[r.id], 'xs'),
        el('div', {},
          el('div', { class: 'row-top' }, el('span', { class: 'dot-band ' + status(r), title: acted(r) ? 'Ready: ' + state[r.id].action : BAND_TEXT[band(r)].label }), el('span', { class: 't' }, r.requirement_text.slice(0, 64) + (r.requirement_text.length > 64 ? '…' : ''))),
          el('div', { class: 'm' }, c ? '→ ' + c.name : '→ ' + DECISION_TEXT[r.judge.decision]),
          s ? el('span', { class: 'chip ' + s.action }, s.action === 'accepted' ? '✓ Accepted' : s.action === 'rejected' ? '✗ Rejected' : '✓ Chose ' + s.article_no) : null));
    }) : [el('p', { class: 'muted' }, 'No lines here.')]));
  }
  function renderDetail() {
    const box = document.getElementById('detail');
    if (!box) return;
    const r = byId[ui.selected];
    if (!r || !visibleRows().includes(r)) { box.replaceChildren(el('div', { class: 'empty' }, icon('list', 40), el('p', {}, 'Pick a line on the left.'))); return; }
    const j = r.judge, s = state[r.id], b = band(r);
    const chosen = cand(r, j.article_no), own = j.own_brand_alternative && cand(r, j.own_brand_alternative);
    const docKind = r.source_doc.includes('rumsbeskrivning') ? 'Room description' : r.source_doc.includes('rambeskrivning') ? 'Framework specification' : 'Drawing';
    const ev = (role) => (j.evaluated || []).find((e) => e.role === role);
    const parts = Object.entries(r.confidence.parts || {}).map(([k, v]) => k.replace('_', ' ') + ' ' + (typeof v === 'number' ? (v >= 0 ? '+' : '') + v : v)).join(', ');
    const href = pdfHref(r.source_doc, r.source_page);
    box.replaceChildren(...[
      acted(r)
        ? el('div', { class: 'status green' }, el('span', { class: 'dot-band green' }), 'Ready', el('span', { class: 'muted' }, ' · You ' + (s.action === 'accepted' ? 'accepted ' : 'chose ') + s.article_no + '. This line now counts as ready.'))
        : el('div', { class: 'status ' + b }, el('span', { class: 'dot-band ' + b }), BAND_TEXT[b].label, el('span', { class: 'muted' }, ' · ' + (s ? 'You rejected the suggestion. ' : '') + BAND_TEXT[b].hint)),
      el('section', { class: 'block block-split' },
        el('div', {},
          el('div', { class: 'block-label' }, 'What the document asks for'),
          el('p', { class: 'ask-text' }, r.requirement_text),
          el('p', { class: 'muted' }, docKind + ' · page ' + r.source_page + ' · ', el('a', { href, target: '_blank', rel: 'noopener' }, 'Open the document ↗'))),
        r.page_img ? el('a', { class: 'page-peek', href, target: '_blank', rel: 'noopener', title: 'Open page ' + r.source_page }, el('img', { src: r.page_img, alt: 'Page ' + r.source_page + ' of ' + r.source_doc, loading: 'lazy' })) : null),
      el('section', { class: 'block suggestion block-split' },
        el('div', {},
          el('div', { class: 'block-label' }, 'Our suggestion · ' + DECISION_TEXT[j.decision]),
          chosen ? el('div', {}, el('p', { class: 'art-name' }, chosen.name, chosen.description ? el('span', { class: 'muted' }, ' · ' + chosen.description) : null),
            el('p', { class: 'muted' }, 'Article ' + chosen.article_no + ' · unit ' + (chosen.unit || '–'), chosen.own_brand ? el('span', { class: 'own' }, ' · Ahlsell own brand') : null))
            : el('p', { class: 'art-name' }, j.decision === 'special_order' ? 'This looks like a special-order item, not a stock article.' : 'We could not find a matching article.'),
          el('p', {}, el('b', {}, 'Why: '), j.reasoning),
          own ? el('div', { class: 'also' }, el('b', {}, 'Also consider (Ahlsell own brand): '), own.name + ' · ' + own.article_no) : null),
        productArt(catOf[r.id], 'md')),
      el('div', { class: 'decide' },
        el('button', { class: 'btn pill-blue big', type: 'button', disabled: !j.article_no, onclick: () => decide(r, 'accepted', j.article_no) }, 'Accept suggestion'),
        el('button', { class: 'btn pill-outline big', type: 'button', onclick: () => { const d = document.getElementById('others'); d.open = true; d.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }, 'Choose another'),
        el('button', { class: 'btn big', type: 'button', onclick: () => decide(r, 'rejected') }, 'Reject'),
        el('button', { class: 'btn big', type: 'button', onclick: () => go('ask', { askLine: r.id }) }, '✦ Ask')),
      s ? el('p', { class: 'chip ' + s.action }, 'Your decision: ' + (s.action === 'picked' ? 'chose ' : s.action + ' ') + (s.article_no || '')) : null,
      el('details', { id: 'others', class: 'more' }, el('summary', {}, 'Other possible articles (' + r.candidates.length + ')'),
        r.candidates.map((cd) => el('div', { class: 'cand' }, el('span', { class: 'no' }, cd.article_no),
          el('span', {}, cd.name + (cd.description ? ' · ' + cd.description : ''), cd.own_brand ? el('span', { class: 'own' }, ' · own brand') : null),
          el('button', { class: 'btn', type: 'button', onclick: () => decide(r, 'picked', cd.article_no) }, 'Choose')))),
      el('details', { class: 'more' }, el('summary', {}, 'Details for experts'),
        el('p', { class: 'muted' }, 'Line ' + r.id + ' · ' + r.source_doc + ' · ' + r.context),
        el('p', { class: 'muted' }, 'Read as: ' + [r.parsed.product_type, r.parsed.brand, r.parsed.designation, r.parsed.material, r.parsed.colour].filter(Boolean).join(' · ')),
        chosen ? el('div', {}, el('h4', {}, 'How the suggestion compares'), attrTable(ev('chosen')), el('p', { class: 'muted' }, 'Found by: ' + (chosen.routes_hit || []).join(', '))) : null,
        own ? el('div', {}, el('h4', {}, 'Own-brand alternative'), attrTable(ev('own_brand_alternative'))) : null,
        (j.missing_info || []).length ? el('p', { class: 'muted' }, 'Not verifiable from the catalog: ' + j.missing_info.join('; ')) : null,
        el('p', { class: 'muted' }, 'Confidence ' + r.confidence.score + ': ' + parts),
        r.etim && r.etim.length ? el('div', { class: 'etim' }, r.etim.map((e) => el('span', { class: 'chip', title: e.parent || '' }, el('b', {}, e.code), e.name))) : null,
        el('label', { class: 'toggle' }, el('input', { type: 'checkbox', checked: ui.evalOn, onchange: (e) => { ui.evalOn = e.target.checked; renderDetail(); document.querySelectorAll('details.more')[1].open = true; } }), ' Show what the specialist quoted (evaluation)'),
        ui.evalOn ? el('div', { class: 'evalbox' },
          el('b', {}, (r.eval.correct ? '✓ Matches' : '✗ Differs from') + ' the specialist. '),
          r.eval.special_order ? 'Specialist: special order (non-stock). ' : 'Specialist: ' + r.eval.gold.map((g) => g.article_no + ' ' + g.description).join('; ') + '. ',
          r.eval.note ? 'Note: ' + r.eval.note + '. ' : '',
          r.eval.failure ? 'Failure cause: ' + r.eval.failure.label + ' / ' + r.eval.failure.sub_cause : '') : null),
    ].filter(Boolean));
  }
  function acceptGreen() {
    let n = 0;
    D.rows.filter((r) => band(r) === 'green' && r.judge.article_no && !state[r.id] && (ui.project === 'all' || r.project === ui.project)).forEach((r) => {
      state[r.id] = { action: 'accepted', article_no: r.judge.article_no, at: new Date().toISOString() }; n++;
    });
    save(); toast(n ? 'Accepted ' + n + ' ready lines' : 'All ready lines are already reviewed'); render();
  }
  function finalArticle(r) {
    const s = state[r.id];
    if (s && s.action === 'picked') return s.article_no;
    if (s && s.action === 'rejected') return null;
    return r.judge.article_no;
  }
  function exportButton() {
    const n = decided().length;
    return el('button', { class: 'btn pill-outline', type: 'button', disabled: !n, title: n ? 'Download the ' + n + ' lines you acted on' : 'Accept, choose or reject a line first',
      onclick: exportCsv }, 'Export decisions (CSV)' + (n ? ' · ' + n : ''));
  }
  function exportCsv() {
    const rows = decided();
    if (!rows.length) { toast('No decisions to export yet'); return; }
    const cols = ['position', 'project', 'line_id', 'requirement', 'source_document', 'page', 'decision', 'article_no', 'article_name', 'description',
      'unit', 'quantity', 'line_type', 'suggested_article_no', 'confidence_band', 'confidence_score', 'decided_at'];
    const q = (v) => { let t = v == null ? '' : String(v); if (/^[=+\-@]/.test(t)) t = "'" + t; return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
    const lines = [cols.join(',')];
    rows.forEach((r, i) => {
      const s = state[r.id], no = finalArticle(r), c = no ? cand(r, no) : null;
      const lt = !no ? (s.action === 'rejected' ? 'rejected' : 'item (non-stock)') : (no === r.judge.article_no && r.judge.decision === 'exact' ? 'item' : 'equivalent (likvärdig)');
      lines.push([5 * (i + 1), projName(r.project), r.id, r.requirement_text, r.source_doc, r.source_page, s.action === 'picked' ? 'chose another' : s.action,
        no || '', c ? c.name : '', c ? (c.description || '') : '', c ? (c.unit || '') : '', '', lt, r.judge.article_no || '', band(r), r.confidence.score, s.at].map(q).join(','));
    });
    const url = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' }));
    const a = el('a', { href: url, download: 'glass-decisions-' + new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-') + '.csv' });
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast('Exported ' + rows.length + (rows.length === 1 ? ' decision' : ' decisions'));
  }


  // ------------------------------------------------------------------ blueprints
  function docKindOf(d) {
    return /room description|framework/.test(d.kind) ? 'spec' : d.kind === 'setting-out drawing' ? 'setout' : 'other';
  }
  function docCard(p, d) {
    return el('article', { class: 'doc-tile' },
      el('a', { class: 'doc-pic', href: pdfHref(d.path), target: '_blank', rel: 'noopener', title: 'Open ' + d.name }, paperArt(d.thumb, 'lg')),
      el('div', { class: 'doc-meta' },
        el('div', { class: 'lineup-tag ' + (d.lines.length ? 'new' : '') }, d.lines.length ? d.lines.length + (d.lines.length === 1 ? ' line read' : ' lines read') : d.kind),
        el('h3', {}, d.name.replace(/\.pdf$/, '')),
        el('p', { class: 'muted' }, d.kind.charAt(0).toUpperCase() + d.kind.slice(1) + (d.pages ? ' · ' + d.pages + (d.pages === 1 ? ' page' : ' pages') : '')),
        el('div', { class: 'doc-actions' },
          d.lines.length ? el('button', { class: 'btn pill-blue', type: 'button', onclick: () => startReview({ project: p.key, band: 'all', cat: 'all', selected: d.lines[0] }) }, 'Review its lines') : null,
          el('a', { class: 'btn pill-outline', href: pdfHref(d.path), target: '_blank', rel: 'noopener' }, 'Open'))));
  }
  function blueprintsView() {
    if (!ui.bpProject) {
      const docs = D.blueprints.flatMap((p) => p.docs.filter((d) => d.lines.length).map((d) => [p, d]));
      return el('div', {},
        pageTitle('Blueprints', 'The drawings and descriptions every tender line comes from.'),
        projectLineup((k) => { ui.bpProject = k; render(); window.scrollTo(0, 0); }, (k) => {
          const p = D.blueprints.find((x) => x.key === k); return p ? p.docs.length + ' documents' : '';
        }),
        band2('Explore the documents we read.', el('div', { class: 'doc-grid' }, docs.map(([p, d]) => docCard(p, d)))));
    }
    const p = D.blueprints.find((x) => x.key === ui.bpProject);
    const used = p.docs.filter((d) => d.lines.length), rest = p.docs.filter((d) => !d.lines.length);
    return el('div', {},
      crumb(['Blueprints', projName(p.key)], () => { ui.bpProject = null; render(); }),
      pageTitle(projName(p.key), p.title + ' · ' + p.gold_lines + ' tender lines · ' + p.quote_lines + ' lines in the specialist\'s quote'),
      lineup(p.docs.map((d) => ({ name: d.name.replace(/\.pdf$/, ''), pic: paperArt(d.thumb), tag: d.lines.length ? d.lines.length + (d.lines.length === 1 ? ' line' : ' lines') : '', tagCls: 'new',
        onclick: () => window.open(pdfHref(d.path), '_blank', 'noopener') })), 'Documents'),
      band2('Where the lines come from.', used.length ? el('div', { class: 'doc-grid' }, used.map((d) => docCard(p, d))) : el('p', { class: 'muted' }, 'No lines were read from this project\'s documents.'),
        rest.length ? el('details', { class: 'more' }, el('summary', {}, 'Other documents in this project (' + rest.length + ')'), el('div', { class: 'doc-grid' }, rest.map((d) => docCard(p, d)))) : null));
  }

  // ------------------------------------------------------------------ sources
  const usedIn = {};
  D.rows.forEach((r) => r.candidates.forEach((c) => { (usedIn[c.article_no] = usedIn[c.article_no] || []).includes(r.id) || usedIn[c.article_no].push(r.id); }));
  const n = (x) => (x == null ? '–' : Number(x).toLocaleString('sv-SE'));
  let PFX = { url: '', img: '' };
  const full = (s, pre) => (!s ? '' : /^https?:/.test(s) ? s : pre + s);
  // ui/catalog.js holds tens of thousands of rows: fetched on first use, then indexed once (lowercase haystack per row).
  let CAT = null, CAT_HAY = null, catLoading = null;
  function loadCatalog() {
    if (CAT) return Promise.resolve(CAT);
    if (catLoading) return catLoading;
    catLoading = new Promise((resolve, reject) => {
      const sc = document.createElement('script');
      sc.src = 'catalog.js'; sc.async = true;
      sc.onload = () => {
        CAT = window.GLASS_CATALOG || [];
        PFX = window.GLASS_CATALOG_PREFIX || PFX;
        CAT_HAY = CAT.map((a) => (a[0] + ' ' + a[1] + ' ' + a[2] + ' ' + (a[6] || '') + ' ' + (a[7] || '') + ' ' + (a[8] || '') + ' ' + (a[9] || '')).toLowerCase());
        resolve(CAT);
      };
      sc.onerror = () => { catLoading = null; reject(new Error('catalog.js failed to load')); };
      document.head.append(sc);
    });
    return catLoading;
  }
  // One box on top (the union we search) fed by the source boxes below it, arrows pointing up into it.
  function srcTree(top, leaves) {
    const k = leaves.length, W = 1000, H = 110;
    const lines = leaves.map((_, i) => {
      const x0 = Math.round(((i + 0.5) / k) * W);                       // centre of leaf i
      const x1 = k === 1 ? 500 : Math.round(345 + (i * 310) / (k - 1));  // along the bottom edge of the top box
      return '<line x1="' + x0 + '" y1="' + H + '" x2="' + x1 + '" y2="10" marker-end="url(#srcArrow)"/>';
    }).join('');
    const svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="xMidYMid meet" fill="none" stroke="currentColor" stroke-width="1.6">'
      + '<defs><marker id="srcArrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="userSpaceOnUse">'
      + '<path d="M1 1 L11 6 L1 11" fill="none" stroke="currentColor" stroke-width="1.6"/></marker></defs>' + lines + '</svg>';
    return el('div', { class: 'src-tree' },
      el('div', { class: 'src-tree-top' }, top),
      el('div', { class: 'src-tree-arrows', 'aria-hidden': 'true', html: svg }),
      el('div', { class: 'tasks src-tree-leaves' }, leaves));
  }
  function sourcesView() {
    const S = D.sources, P = S.products || null;
    const card = (ic, num, title, text, cls) => el('div', { class: 'src-tile ' + (cls || '') }, el('span', { class: 'task-ico' }, icon(ic, 30)),
      el('div', { class: 'src-num' }, num), el('div', { class: 'task-title' }, title), el('p', { class: 'task-hint' }, text));
    const step = (ic, text) => el('div', { class: 'step' }, el('b', {}, icon(ic, 22)), el('span', {}, text));
    const scrollRes = () => { const r = document.getElementById('catres'); if (r) r.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    return el('div', {},
      pageTitle('Sources', 'Every suggestion is picked from Ahlsell product data. Search it yourself.'),
      lineup(IC.cats.filter((c) => c.q).map((c) => ({ name: c.name, pic: productArt(c.key), active: ui.catQ === c.q,
        onclick: () => { ui.catQ = ui.catQ === c.q ? '' : c.q; render(); scrollRes(); } })), 'Product types'),
      el('div', { class: 'search-hero' }, icon('search', 22),
        el('input', { type: 'search', id: 'catq', value: ui.catQ, placeholder: 'Search ' + n(S.catalog_total) + ' articles: name, brand, article, E- or RSK-nummer',
          oninput: (e) => { ui.catQ = e.target.value; renderCatalog(); } })),
      el('div', { class: 'chips-row' },
        el('button', { type: 'button', class: 'chip-btn' + (ui.catOwn ? ' on' : ''), onclick: () => { ui.catOwn = !ui.catOwn; render(); } }, 'Ahlsell own brand only'),
        P ? el('button', { type: 'button', class: 'chip-btn' + (ui.catSrc === 'p' ? ' on' : ''), title: 'Only articles in Ahlsell\'s ' + P.date + ' exports (with brand, E/RSK, ETIM, pictures)',
          onclick: () => { ui.catSrc = ui.catSrc === 'p' ? 'all' : 'p'; render(); } }, 'In Ahlsell\'s exports') : null),
      P && P.top_brands ? el('div', { class: 'chips-row brands' }, el('span', { class: 'muted brands-label' }, 'Brand'),
        P.top_brands.slice(0, 10).map(([b, k]) => el('button', { type: 'button', class: 'chip-btn' + (ui.catBrand === b ? ' on' : ''), title: n(k) + ' articles',
          onclick: () => { ui.catBrand = ui.catBrand === b ? '' : b; render(); scrollRes(); } }, b))) : null,
      el('div', { id: 'catres' }),
      band2('What we search in.',
        srcTree(
          card('db', n(S.catalog_total), 'Articles we search', 'The three sources below combined. It holds ' + S.quoted_coverage + ' of the articles specialists actually quoted.', 'dark'),
          [P ? card('tag', n(P.articles), 'Ahlsell product exports', (P.files && P.files.length ? P.files.map((f) => f.label + ' (' + n(f.articles) + ')').join(' · ') : P.category) + '. Exported ' + P.date + ' with brand, E-nummer, RSK-nummer, ETIM features, measures, pictures and links to ahlsell.se.', 'new') : null,
           card('cloud', n(S.index_docs), 'Shared search index', 'The hackathon\'s Azure AI Search index: the same exports plus special-order articles from the quotes. Brand, E-nummer and RSK-nummer are searchable there too.'),
           card('list', n(S.artikellista), 'Article list', 'From a real packing protocol: a broad slice of Ahlsell\'s range' + (P ? ', ' + n(P.overlap_artikellista) + ' of them also in the export' : '') + '.')].filter(Boolean)),
        el('div', { class: 'steps' },
          P ? step('hand', 'Still not Ahlsell\'s whole catalogue. An article you cannot find here may still exist: soap and paper dispensers, for example, are outside the exports.') : null,
          P ? step('tag', n(P.brands) + ' brands. ' + n(P.e_number) + ' articles carry an E-nummer and ' + n(P.rsk_number) + ' an RSK-nummer; ' + n(P.etim_features) + ' have ETIM features and ' + n(P.images) + ' a picture.') : null,
          step('tag', n(S.own_brand) + ' articles are Ahlsell own brand (A-Collection or Basic). We suggest them when another brand is named.'),
          S.etim_classes ? step('sparkle', 'Each line is also sorted into a standard product class (ETIM, ' + n(S.etim_classes) + ' classes).') : null,
          step('hand', 'Items marked CÄÄ75 are not stocked: they are special orders.'))));
  }
  function renderCatalog() {
    const box = document.getElementById('catres');
    if (!box) return;
    const toks = ui.catQ.toLowerCase().split(/\s+/).filter(Boolean);
    const brand = (ui.catBrand || '').toLowerCase();
    if (!toks.length && !ui.catOwn && !brand && ui.catSrc === 'all') { box.replaceChildren(); return; }
    if (!CAT) {
      box.replaceChildren(el('div', { class: 'card results' }, el('p', { class: 'muted' }, 'Loading the catalog…')));
      loadCatalog().then(() => renderCatalog(), () => box.replaceChildren(el('div', { class: 'card results' }, el('p', { class: 'muted' }, 'The catalog could not be loaded. Reload the page.'))));
      return;
    }
    const hits = [];
    for (let i = 0; i < CAT.length; i++) {
      const a = CAT[i];
      if (ui.catOwn && !a[4]) continue;
      if (ui.catSrc === 'p' && !a[12]) continue;
      if (brand && (a[6] || '').toLowerCase() !== brand) continue;
      const t = CAT_HAY[i];
      if (toks.every((k) => t.includes(k))) hits.push(a);
      if (hits.length >= 60) break;
    }
    const catFor = (a) => IC.categorise({ parsed: { product_type: a[1] }, requirement_text: a[1] + ' ' + a[2] });
    box.replaceChildren(el('div', { class: 'card results' },
      el('p', { class: 'muted' }, hits.length ? (hits.length === 60 ? 'First 60 matches' : hits.length + (hits.length === 1 ? ' match' : ' matches')) : 'No articles match. Try fewer words, or an article, E- or RSK-nummer.'),
      hits.map((a) => {
        const lines = usedIn[a[0]] || [];
        const img = full(a[11], PFX.img), url = full(a[10], PFX.url);
        const ids = [a[7] ? 'E ' + a[7] : null, a[8] ? 'RSK ' + a[8] : null].filter(Boolean).join(' · ');
        return el('div', { class: 'res res-pic' },
          img ? el('img', { class: 'res-img', src: img, alt: '', loading: 'lazy', onerror: (e) => { e.target.replaceWith(productArt(catFor(a), 'xs')); } }) : productArt(catFor(a), 'xs'),
          el('div', {}, el('div', { class: 'art-name' }, a[1], a[6] ? el('span', { class: 'brand' }, a[6]) : null),
            el('div', { class: 'muted' }, (a[2] ? a[2] + ' · ' : '') + 'Article ' + a[0] + ' · unit ' + a[3] + (ids ? ' · ' + ids : '') + (a[9] ? ' · ' + a[9] : ''),
              a[4] ? el('span', { class: 'own' }, ' · own brand') : null, a[0] === 'CÄÄ75' ? el('span', { class: 'own' }, ' · special order') : null,
              url ? [' · ', el('a', { href: url, target: '_blank', rel: 'noopener' }, 'ahlsell.se ↗')] : null)),
          lines.length ? el('button', { class: 'btn pill-outline', type: 'button', title: lines.join(', '), onclick: () => startReview({ project: 'all', band: 'all', cat: 'all', selected: lines[0], q: '' }) },
            'Suggested for ' + lines.length + (lines.length === 1 ? ' line' : ' lines')) : el('span'));
      })));
  }

  // ------------------------------------------------------------------ ask (Gemini-inspired)
  const SUGGEST_LINE = ['Why was this article chosen?', 'Is there an own-brand alternative?', 'What would make this green?', 'Which attributes are unverified?'];
  const SUGGEST_FREE = ['Find a 450x600 mirror with safety film', 'Which own-brand towel hooks do we have?', 'Why are hospital lines hard to map?', 'Vilken tvålautomat passar Dispenso 350?'];
  function askView() {
    const line = ui.askLine && byId[ui.askLine];
    const started = ui.thread.length > 0;
    const ctx = line ? el('span', { class: 'ctx-pill' }, 'Context: ' + line.id, el('button', { type: 'button', title: 'Remove line context', onclick: () => { ui.askLine = null; render(); } }, '×')) : null;
    const composer = el('form', { class: 'composer', onsubmit: (e) => { e.preventDefault(); send(); } },
      el('div', { class: 'plus-wrap' },
        el('button', { type: 'button', class: 'icon-btn' + (line || ui.askMenu ? ' on' : ''), title: 'Add a blueprint or a review line', 'aria-haspopup': 'menu',
          onclick: () => { ui.askMenu = !ui.askMenu; render(); } }, '+'),
        ui.askMenu ? el('div', { class: 'plus-menu', role: 'menu' },
          el('button', { type: 'button', role: 'menuitem', onclick: () => { ui.askMenu = false; ui.libraryOpen = true; render(); } }, el('b', {}, 'Blueprint from the library'), el('small', {}, 'Pick a plan and see it as a 3D room')),
          el('button', { type: 'button', role: 'menuitem', onclick: () => { ui.askMenu = false; ui.askLine = ui.askLine ? null : ui.selected; render(); } },
            el('b', {}, ui.askLine ? 'Remove the review line' : 'Selected review line'), el('small', {}, ui.askLine ? ui.askLine : 'Ask about the line open in Review'))) : null),
      el('textarea', { id: 'askbox', rows: 1, placeholder: line ? 'Ask about ' + line.id + '…' : 'Ask about a line, an article or a blueprint',
        onkeydown: (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } },
        oninput: (e) => { e.target.style.height = 'auto'; e.target.style.height = Math.min(160, e.target.scrollHeight) + 'px'; } }),
      el('select', { class: 'model-select', title: 'Model', onchange: (e) => { ui.askModel = e.target.value; } },
        el('option', { value: 'gpt-5.4-mini', selected: ui.askModel === 'gpt-5.4-mini' }, 'gpt-5.4-mini'), el('option', { value: 'gpt-5.4', selected: ui.askModel === 'gpt-5.4' }, 'gpt-5.4')),
      el('button', { type: 'submit', class: 'icon-btn send', title: 'Send', disabled: ui.askBusy }, '↑'));
    const suggestions = el('div', { class: 'suggest' }, (line ? SUGGEST_LINE : SUGGEST_FREE).map((s) => el('button', { type: 'button', onclick: () => send(s) }, s)));
    const library = ui.libraryOpen ? libraryModal() : null;
    if (!started) {
      return el('div', { class: 'ask' }, library, el('div', { class: 'ask-hero' }, el('div', { style: 'width:100%' },
        el('h1', { html: line ? 'What do you want to know about <em>' + esc(line.id) + '</em>?' : 'Where should we <em>start</em>?' }),
        el('div', { class: 'ask-ctx' }, line ? line.requirement_text : 'Grounded in the ' + n(D.sources.catalog_total) + '-article Ahlsell catalog, the blueprints and this mapping run.'),
        ctx ? el('div', { style: 'margin-top:12px' }, ctx) : null,
        composer, suggestions,
        ui.noticeDismissed ? null : el('div', { class: 'notice' }, el('b', {}, 'You\'re in control of what Ask sees'),
          el('p', {}, 'Ask sends your question, the attached line and matching catalog rows to the selected model via the team\'s OpenRouter key. Answers cite article numbers from that context only; every call is cached and its cost logged in out/costs.jsonl.'),
          el('div', { class: 'actions' }, el('button', { class: 'btn', type: 'button', onclick: () => { ui.noticeDismissed = true; localStorage.setItem('glass-ask-notice', '1'); render(); } }, 'Dismiss'),
            el('button', { class: 'btn solid', type: 'button', onclick: () => go('sources') }, 'See the sources'))))));
    }
    return el('div', { class: 'ask' }, library,
      el('div', { class: 'thread', id: 'thread' }, ui.thread.map(msgView), ui.askBusy ? el('div', { class: 'msg bot' }, el('div', { class: 'av' }, '✦'), el('div', { class: 'body' }, el('span', { class: 'typing' }, el('i'), el('i'), el('i')))) : null),
      el('div', { class: 'composer-dock' }, ctx ? el('div', { style: 'text-align:center' }, ctx) : null, composer,
        el('div', { class: 'suggest' }, el('button', { type: 'button', onclick: () => { ui.thread.forEach((m) => m.viewer && m.viewer.dispose()); ui.thread = []; render(); } }, 'New chat'))));
  }
  // ---- blueprint library + rendered rooms (scripted layout for the sample; other plans: not yet)
  const LIB = window.GLASS_LIBRARY || { samples: [] };
  function libraryItems() {
    const items = LIB.samples.map((x) => ({ ...x, group: 'Samples' }));
    (D.blueprints || []).forEach((p) => p.docs.filter((d) => /floor plan|setting-out|drawing/.test(d.kind)).forEach((d) => items.push({
      id: d.path, name: d.name.replace(/\.pdf$/, ''), kind: d.kind.charAt(0).toUpperCase() + d.kind.slice(1), pdf: d.path, thumb: d.thumb, group: projName(p.key) })));
    return items;
  }
  function libraryModal() {
    const q = (ui.libQ || '').toLowerCase();
    const items = libraryItems().filter((x) => !q || (x.name + ' ' + x.kind + ' ' + x.group).toLowerCase().includes(q));
    const groups = [...new Set(items.map((x) => x.group))];
    const close = () => { ui.libraryOpen = false; render(); };
    return el('div', { class: 'lib-overlay', onclick: (e) => { if (e.target === e.currentTarget) close(); } },
      el('div', { class: 'lib-sheet', role: 'dialog', 'aria-label': 'Blueprint library' },
        el('div', { class: 'lib-head' }, el('h2', {}, 'Blueprint library'), el('button', { type: 'button', class: 'panel-close', 'aria-label': 'Close', onclick: close }, '×')),
        el('p', { class: 'muted' }, 'Choose a plan. Ask builds it as a 3D room you can click through to Ahlsell products.'),
        el('input', { type: 'search', class: 'search-sm', placeholder: 'Find a blueprint', value: ui.libQ || '', oninput: (e) => { ui.libQ = e.target.value; render(); const i = document.querySelector('.lib-sheet input'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } } }),
        el('div', { class: 'lib-body' }, groups.map((gname) => el('section', {},
          el('h3', {}, gname),
          el('div', { class: 'lib-grid' }, items.filter((x) => x.group === gname).map((x) => el('button', { type: 'button', class: 'lib-item', onclick: () => pickBlueprint(x) },
            el('span', { class: 'lib-thumb' }, x.thumb ? el('img', { src: x.thumb, alt: '', loading: 'lazy' }) : null),
            el('b', {}, x.name), el('small', {}, x.kind + (x.layout ? ' · ready to render' : ''))))))))));
  }
  function pickBlueprint(x) {
    ui.libraryOpen = false; ui.libQ = '';
    ui.thread.push({ role: 'user', content: 'Render this blueprint as a 3D room: ' + x.name, attach: x });
    if (x.layout) {
      const its = x.layout.items.filter((i) => i.key);
      const counts = {};
      its.forEach((i) => { counts[i.label] = (counts[i.label] || 0) + 1; });
      ui.thread.push({ role: 'assistant', kind: 'room', bp: x,
        content: '**' + x.name + '** as a 3D room: ' + x.layout.room.width + ' × ' + x.layout.room.depth + ' m, ' + x.layout.doors.length + ' doors, ' + its.length + ' items. ' +
          'Click any item to see where to buy it. Ahlsell articles: the mirror, picture hooks for the art, door handles, door stops and the window handle. The furniture links to an external shop.',
        meta: 'Layout: ' + (x.layout.source === 'scripted' ? 'prepared for this sample (scripted mock-up)' : x.layout.source) });
    } else {
      ui.thread.push({ role: 'assistant', content: 'I can\'t build a 3D room from **' + x.name + '** yet. In this mock-up only the sample plan has a prepared layout; reading other plans with a vision model is the next step. You can still open the drawing: ' + x.name + '.', link: x.pdf });
    }
    render();
    setTimeout(() => window.scrollTo(0, document.body.scrollHeight), 50);
  }
  function roomNode(m) {
    if (m.node) return m.node;
    const stage = el('div', { class: 'ask-room-stage' });
    const hover = el('span', { class: 'room-hover' }, '');
    const panel = el('aside', { class: 'product-panel' });
    const tools = el('div', { class: 'ask-room-tools' },
      el('button', { type: 'button', class: 'btn', onclick: () => m.viewer && m.viewer.reset() }, 'Reset view'),
      el('button', { type: 'button', class: 'btn', onclick: () => m.viewer && m.viewer.topView() }, 'Plan view'),
      el('a', { class: 'btn', href: m.bp.pdf, target: '_blank', rel: 'noopener' }, 'Open blueprint ↗'));
    m.node = el('div', { class: 'ask-room' }, stage, el('div', { class: 'ask-room-hint' }, 'Drag to look around · scroll to zoom · click an item'), hover, panel, tools);
    import('./room3d.js').then((mod) => {
      m.viewer = mod.mountRoom(stage, m.bp.layout, { autoRotate: true,
        onItem: (key) => showProduct(key, panel), onHover: (label) => { hover.textContent = label || ''; } });
    }).catch((e) => { stage.replaceChildren(el('p', { class: 'muted', style: 'padding:30px' }, '3D view could not start: ' + e.message)); });
    return m.node;
  }
  function msgView(m) {
    if (m.role === 'user') return el('div', { class: 'msg user' }, el('div', { class: 'av' }, 'S'), el('div', { class: 'body' },
      m.attach ? el('div', { class: 'attach' }, m.attach.thumb ? el('img', { src: m.attach.thumb, alt: '' }) : null, el('span', {}, el('b', {}, m.attach.name), el('br'), el('small', {}, m.attach.kind))) : null,
      m.content));
    if (m.kind === 'room') return el('div', { class: 'msg bot' }, el('div', { class: 'av' }, '✦'), el('div', {},
      el('div', { class: 'body', html: md(m.content) }), roomNode(m), m.meta ? el('div', { class: 'meta' }, m.meta) : null));
    return el('div', { class: 'msg bot' }, el('div', { class: 'av' }, '✦'), el('div', {},
      el('div', { class: 'body', html: md(m.content) }),
      m.link ? el('a', { class: 'btn pill-ghost', href: m.link, target: '_blank', rel: 'noopener', style: 'margin-top:8px' }, 'Open the drawing ↗') : null,
      m.cited && m.cited.length ? el('div', { class: 'cites' }, m.cited.map((c) => el('span', { title: c.description }, c.article_no + ' · ' + c.name))) : null,
      m.meta ? el('div', { class: 'meta' }, m.meta) : null));
  }
  async function send(text) {
    const box = document.getElementById('askbox');
    const q = (text || (box && box.value) || '').trim();
    if (!q || ui.askBusy) return;
    const history = ui.thread.map((m) => ({ role: m.role, content: m.content }));   // rendered rooms are sent as their text summary
    ui.thread.push({ role: 'user', content: q });
    ui.askBusy = true; render();
    try {
      const res = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, line_id: ui.askLine, model: ui.askModel, history }) });
      const ct = res.headers.get('content-type') || '';
      if (!ct.includes('json')) throw new Error('Ask needs the app server. Stop the plain http.server and run: python3 -m glassmap.app_server');
      const d = await res.json();
      if (!res.ok) throw new Error(d.error || 'request failed');
      ui.thread.push({ role: 'assistant', content: d.answer, cited: d.cited, meta: d.model + (d.cached ? ' · cached' : ' · $' + d.usd) });
    } catch (e) {
      ui.thread.push({ role: 'assistant', content: '**Could not answer.** ' + e.message });
    } finally {
      ui.askBusy = false; render();
      const t = document.getElementById('thread'); if (t) window.scrollTo(0, document.body.scrollHeight);
      const b = document.getElementById('askbox'); if (b) b.focus();
    }
  }

  // ------------------------------------------------------------------ building (3D, Vision-Pro-style stage)
  let viewer3d = null;
  const SYSTEM_LIST = [
    ['heating', 'Heating', '#e4337a', ''], ['return', 'Heating return', '#f2c230', ''], ['water', 'Cold water', '#2f6fe0', 'ventil'],
    ['drain', 'Drainage', '#b8742a', 'rör'], ['vent', 'Ventilation', '#5fc9c0', 'ventilation'], ['stack', 'Vent pipes', '#6cc04a', ''],
    ['units', 'Units & radiators', '#8c8f96', 'pump'],
  ];
  function tilt(card) {   // gentle 3D tilt on hover, like a product turntable
    card.addEventListener('mousemove', (e) => {
      const r = card.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      card.style.transform = `perspective(900px) rotateY(${x * 10}deg) rotateX(${-y * 8}deg) translateZ(0)`;
    });
    card.addEventListener('mouseleave', () => { card.style.transform = ''; });
    return card;
  }
  function buildingView() {
    const stage = el('div', { class: 'stage', id: 'stage3d', 'aria-label': '3D building model. Drag to rotate, scroll to zoom, right-drag to move.' });
    const hint = el('div', { class: 'stage-hint', id: 'stage-hint' }, 'Click the building to step inside · scroll to see the pipes · drag to rotate');
    const roomBar = el('div', { class: 'room-bar' },
      el('button', { type: 'button', class: 'btn pill-outline', onclick: () => viewer3d && viewer3d.exitRoom() }, '‹ Back to building'),
      el('span', { class: 'room-hover', id: 'room-hover' }, ''));
    const panel = el('aside', { class: 'product-panel', id: 'product-panel', 'aria-live': 'polite' });
    const seg = (m, label) => el('button', { type: 'button', class: 'seg-btn' + (m === 'auto' ? ' on' : ''), 'data-mode': m, onclick: (e) => {
      if (!viewer3d) return;
      viewer3d.setMode(m);
      e.currentTarget.parentElement.querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('on', b === e.currentTarget));
    } }, label);
    const play = el('button', { type: 'button', class: 'play-btn', id: 'play3d', 'aria-label': 'Pause rotation', onclick: () => { if (viewer3d) setPlay(viewer3d.togglePlay()); } }, '❚❚');
    const legend = el('div', { class: 'stage-legend', id: 'legend3d' }, SYSTEM_LIST.map(([k, name, color]) =>
      el('button', { type: 'button', class: 'legend-chip', 'data-sys': k, onclick: (e) => {
        if (!viewer3d) return;
        const on = viewer3d.isolate(k);
        document.querySelectorAll('.legend-chip').forEach((b) => b.classList.toggle('on', b.dataset.sys === on));
      } }, el('i', { style: 'background:' + color }), name)));
    const card = (img, title, text) => tilt(el('figure', { class: 'vision-card' }, el('img', { src: img, alt: title, loading: 'lazy' }),
      el('figcaption', {}, el('b', {}, title), el('span', {}, text))));
    return el('div', {},
      pageTitle('Building', 'Click the building to step into a room and shop its fittings. Zoom in to see the pipes.'),
      el('section', { class: 'stage-wrap', id: 'stage-wrap' }, stage, hint, roomBar, panel,
        el('div', { class: 'stage-top' }, el('div', { class: 'seg' }, seg('auto', 'Zoom to reveal'), seg('shell', 'Building'), seg('inside', 'Installations'))),
        legend,
        el('div', { class: 'stage-actions' },
          el('button', { type: 'button', class: 'btn pill-outline', onclick: () => viewer3d && viewer3d.zoomInside() }, 'Look inside'),
          el('button', { type: 'button', class: 'btn', onclick: () => { if (!viewer3d) return; viewer3d.reset(); document.querySelectorAll('.legend-chip').forEach((b) => b.classList.remove('on')); } }, 'Reset view'),
          play)),
      band2('From drawing to model.',
        el('div', { class: 'vision-row' },
          card('img/building/elevation.jpg', 'Elevation', 'The facade drawing the 3D shell is textured with.'),
          card('img/building/installations.jpg', 'Installations', 'Heating, water, drainage and ventilation: the systems inside the walls.')),
        el('p', { class: 'muted', style: 'text-align:center;margin-top:18px' }, 'The 3D model is an illustration built from these two images; pipe routes are schematic.'),
        el('div', { class: 'chips-row' }, SYSTEM_LIST.filter((s) => s[3]).map(([, name, , q]) =>
          el('button', { type: 'button', class: 'chip-btn', onclick: () => go('sources', { catQ: q }) }, 'Find ' + name.toLowerCase() + ' articles')))));
  }
  const ROOM = D.room || {};
  function showProduct(key, panelEl) {
    const panel = panelEl || document.getElementById('product-panel');
    if (!panel) return;
    const it = key && ROOM[key];
    if (!it) { panel.classList.remove('open'); panel.replaceChildren(); return; }
    const [main, ...similar] = it.products;
    panel.replaceChildren(...[
      el('button', { type: 'button', class: 'panel-close', 'aria-label': 'Close', onclick: () => showProduct(null, panel) }, '×'),
      el('div', { class: 'eyebrow' }, it.label),
      it.note ? el('p', { class: 'muted' }, it.note) : null,
      main ? el('div', { class: 'prod-main' },
        main.image ? el('img', { src: main.image, alt: main.name, loading: 'lazy', referrerpolicy: 'no-referrer' }) : null,
        el('h3', {}, main.name),
        el('p', { class: 'muted' }, main.short_description),
        el('p', { class: 'muted' }, (main.brand ? main.brand + ' · ' : '') + 'Article ' + main.article_number, main.own_brand ? el('span', { class: 'own' }, ' · Ahlsell own brand') : null),
        el('a', { class: 'btn pill-blue', href: main.url, target: '_blank', rel: 'noopener' }, 'Buy at ahlsell.se ↗'))
        : (it.external || []).length ? el('div', { class: 'prod-main' }, (it.external || []).map((x) => el('div', { class: 'ext' },
          el('span', { class: 'lineup-tag new' }, 'External shop · not Ahlsell'),
          el('h3', {}, 'Similar ' + it.label.toLowerCase() + ' at ' + x.shop),
          el('p', { class: 'muted' }, 'Search: "' + x.query + '"'),
          el('a', { class: 'btn pill-outline', href: x.url, target: '_blank', rel: 'noopener' }, 'Find similar at ' + x.shop + ' ↗'))))
        : el('p', {}, 'No matching Ahlsell article.'),
      similar.length ? el('div', { class: 'prod-similar' }, el('div', { class: 'block-label' }, 'Similar products'),
        similar.map((p) => el('a', { class: 'sim', href: p.url, target: '_blank', rel: 'noopener' },
          p.image ? el('img', { src: p.image, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer' }) : el('span'),
          el('span', {}, el('b', {}, p.name), el('br'), el('small', {}, p.short_description)), el('span', { class: 'go' }, '↗')))) : null].filter(Boolean));
    panel.classList.add('open');
  }
  function setPlay(playing) {
    const b = document.getElementById('play3d');
    if (b) { b.textContent = playing ? '❚❚' : '▶'; b.setAttribute('aria-label', playing ? 'Pause rotation' : 'Play rotation'); }
  }
  function mountBuilding() {
    const stage = document.getElementById('stage3d');
    if (!stage) return;
    import('./building3d.js').then((m) => {
      if (!document.body.contains(stage)) return;
      viewer3d = m.mount(stage, { onChange: (s) => {
        if ('playing' in s) setPlay(s.playing);
        const h = document.getElementById('stage-hint');
        if (s.reveal && h && viewer3d && viewer3d.view !== 'room') h.textContent = s.reveal === 'inside' ? 'Inside the walls: tap a system below to isolate it · scroll out to see the building' : 'Click the building to step inside · scroll to see the pipes · drag to rotate';
        if (s.view) {
          const wrap = document.getElementById('stage-wrap');
          if (wrap) wrap.classList.toggle('in-room', s.view === 'room');
          if (h) h.textContent = s.view === 'room' ? 'Click a fitting to see where to buy it · drag to look around · scroll to move closer' : 'Click the building to step inside · scroll to see the pipes · drag to rotate';
          if (s.view !== 'room') showProduct(null);
        }
        if ('hover' in s) { const r = document.getElementById('room-hover'); if (r) r.textContent = s.hover && ROOM[s.hover] ? ROOM[s.hover].label : ''; }
      }, onItem: (key) => showProduct(key) });
    }).catch((e) => { stage.replaceChildren(el('p', { class: 'muted', style: 'padding:40px;text-align:center' }, '3D view could not start: ' + e.message)); });
  }

  // ------------------------------------------------------------------ router
  const VIEWS = { review: reviewView, blueprints: blueprintsView, sources: sourcesView, ask: askView, building: buildingView };
  function render() {
    let tab = (location.hash || '#review').slice(1);
    if (tab === 'impact') tab = 'building';
    ui.tab = VIEWS[tab] ? tab : 'review';
    if (viewer3d) { viewer3d.dispose(); viewer3d = null; }
    document.body.classList.toggle('ask-mode', ui.tab === 'ask');
    document.body.classList.toggle('dark-nav', ui.tab === 'ask');
    document.querySelectorAll('[data-tab]').forEach((b) => {
      b.classList.toggle('active', b.dataset.tab === ui.tab);
      b.setAttribute('aria-current', b.dataset.tab === ui.tab ? 'page' : 'false');
    });
    $view.replaceChildren(VIEWS[ui.tab]());
    if (ui.tab === 'review' && ui.reviewing) { renderList(); renderDetail(); }
    if (ui.tab === 'sources') { loadCatalog().catch(() => {}); renderCatalog(); }
    if (ui.tab === 'building') mountBuilding();
  }
  document.querySelectorAll('[data-tab]').forEach((b) => b.addEventListener('click', () => {
    if (b.dataset.tab === ui.tab) { if (ui.tab === 'review') { ui.reviewing = false; ui.roomProject = null; ui.room = null; } if (ui.tab === 'blueprints') ui.bpProject = null; }
    go(b.dataset.tab);
  }));
  const navSearch = document.getElementById('nav-search');
  if (navSearch) navSearch.addEventListener('click', () => { go('sources'); setTimeout(() => { const q = document.getElementById('catq'); if (q) q.focus(); }, 50); });
  window.addEventListener('hashchange', () => { render(); window.scrollTo(0, 0); });
  window.addEventListener('load', () => { if (ui.tab === 'sources') renderCatalog(); });
  render();
})();
