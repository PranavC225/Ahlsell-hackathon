/* Glass catalog-mapping desk: Review · Blueprints · Sources · Ask · Impact.
   Data: window.GLASS_DATA (ui/data.js), window.GLASS_CATALOG (ui/catalog.js).
   Reviewer decisions live in localStorage. Ask posts to /api/ask (python -m glassmap.app_server). */
(function () {
  'use strict';
  const D = window.GLASS_DATA;
  const KEY = 'glass-review:' + D.run;
  const state = JSON.parse(localStorage.getItem(KEY) || '{}');
  const ui = {
    tab: 'review', selected: D.rows[0] && D.rows[0].id, q: '', band: 'all', project: 'all', evalOn: false,
    askLine: null, askModel: 'gpt-5.4-mini', thread: [], askBusy: false,
    noticeDismissed: localStorage.getItem('glass-ask-notice') === '1', catQ: '', catOwn: false, catSrc: 'all',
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
  const save = () => localStorage.setItem(KEY, JSON.stringify(state));
  const pct = (x) => (x === '' || x == null || x === 'None' || isNaN(Number(x))) ? '–' : Math.round(100 * Number(x)) + ' %';
  const band = (r) => r.confidence.band || 'red';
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

  // ------------------------------------------------------------------ review
  function counts() {
    const c = { green: 0, amber: 0, red: 0 };
    D.rows.forEach((r) => { c[band(r)]++; });
    return c;
  }
  function visibleRows() {
    const q = ui.q.trim().toLowerCase();
    return D.rows.filter((r) => (ui.band === 'all' || band(r) === ui.band) && (ui.project === 'all' || r.project === ui.project) &&
      (!q || JSON.stringify([r.id, r.requirement_text, r.judge.article_no, r.parsed.brand, r.candidates.map((c) => c.name)]).toLowerCase().includes(q)));
  }
  function decide(r, action, no) {
    state[r.id] = { action, article_no: no || null, at: new Date().toISOString() };
    save();
    toast(action === 'accepted' ? 'Accepted ' + no : action === 'rejected' ? 'Rejected proposal for ' + r.id : 'Picked ' + no);
    render();
  }
  function attrTable(ev) {
    if (!ev || !ev.attributes || !ev.attributes.length) return el('p', { class: 'muted' }, 'No attribute table for this article.');
    return el('table', { class: 'attrs' },
      el('thead', {}, el('tr', {}, ['attribute', 'required', 'catalog evidence', 'status'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ev.attributes.map((a) => el('tr', {}, el('td', {}, a.attribute + ' · ' + a.kind), el('td', {}, a.required),
        el('td', {}, a.catalog_evidence), el('td', { class: a.status }, a.status)))));
  }
  function articleBox(r, no, role, label) {
    const c = cand(r, no);
    if (!c) return null;
    const ev = (r.judge.evaluated || []).find((e) => e.role === role);
    return el('div', { class: 'article' },
      label ? el('div', { class: 'eyebrow' }, label) : null,
      el('div', {}, el('span', { class: 'no' }, c.article_no), '  ', c.name, ' | ', c.description || '', ' · ', c.unit || '',
        c.own_brand ? el('span', { class: 'own' }, ' · own brand') : null),
      el('div', { class: 'muted' }, 'found by: ' + (c.routes_hit || []).join(', ')),
      el('details', {}, el('summary', {}, 'Attribute table'), attrTable(ev)));
  }
  function reviewView() {
    const c = counts();
    const reviewed = Object.keys(state).length;
    const tile = (cls, n, label, sub, b) => el('button', { type: 'button', class: 'tile ' + cls + (ui.band === b ? ' active' : ''),
      onclick: () => { ui.band = ui.band === b ? 'all' : b; render(); } }, el('strong', {}, n), el('span', {}, label), el('small', {}, sub));
    const rows = visibleRows();
    if (!rows.find((r) => r.id === ui.selected) && rows[0]) ui.selected = rows[0].id;
    return el('div', {},
      el('div', { class: 'page-head' },
        el('div', {}, el('p', { class: 'eyebrow' }, 'Challenge 4 · catalog mapping'),
          el('h1', { html: 'Tender lines, <em>mapped</em>' }),
          el('p', { class: 'lede' }, 'Each line from the blueprints mapped to an Ahlsell article, with an own-brand alternative, a short reason and an evidence-based confidence band.')),
        el('div', { class: 'actions' },
          el('button', { class: 'btn', type: 'button', onclick: acceptGreen }, 'Accept all green'),
          el('button', { class: 'btn primary', type: 'button', onclick: exportCsv }, 'Export quote CSV'))),
      el('div', { class: 'tiles' },
        tile('green', c.green, 'Green', 'auto-accept candidates', 'green'),
        tile('amber', c.amber, 'Amber', 'needs a look', 'amber'),
        tile('red', c.red, 'Red', "specialist's call", 'red'),
        el('div', { class: 'tile dark' }, el('strong', {}, reviewed + '/' + D.rows.length), el('span', {}, 'Reviewed'), el('small', {}, 'decisions in this browser'))),
      el('div', { class: 'toolbar' },
        el('label', {}, 'Search', el('input', { type: 'search', value: ui.q, placeholder: 'Requirement text, article, brand',
          oninput: (e) => { ui.q = e.target.value; renderList(); } })),
        el('label', {}, 'Band', el('select', { onchange: (e) => { ui.band = e.target.value; render(); } },
          ['all', 'green', 'amber', 'red'].map((b) => el('option', { value: b, selected: ui.band === b }, b === 'all' ? 'All' : b)))),
        el('label', {}, 'Project', el('select', { onchange: (e) => { ui.project = e.target.value; render(); } },
          el('option', { value: 'all' }, 'All'), Object.entries(PROJECT_NAMES).map(([k, v]) => el('option', { value: k, selected: ui.project === k }, v)))),
        el('label', {}, 'Evaluation mode', el('select', { onchange: (e) => { ui.evalOn = e.target.value === 'on'; renderDetail(); } },
          el('option', { value: 'off', selected: !ui.evalOn }, 'Hide specialist answer'), el('option', { value: 'on', selected: ui.evalOn }, 'Show specialist answer'))),
        el('div', { class: 'muted' }, rows.length + ' of ' + D.rows.length + ' lines')),
      el('div', { class: 'workspace' }, el('aside', { class: 'card list', id: 'list', 'aria-label': 'Tender lines' }), el('section', { class: 'card detail', id: 'detail' })));
  }
  function renderList() {
    const box = document.getElementById('list');
    if (!box) return;
    const rows = visibleRows();
    box.replaceChildren(...(rows.length ? rows.map((r) => {
      const s = state[r.id];
      const c = cand(r, r.judge.article_no);
      return el('button', { type: 'button', class: 'row' + (r.id === ui.selected ? ' selected' : ''), onclick: () => { ui.selected = r.id; renderList(); renderDetail(); } },
        el('div', {}, el('span', { class: 'band ' + band(r) }, band(r)), '  ', el('span', { class: 'm' }, r.id)),
        el('div', { class: 't' }, r.requirement_text.slice(0, 95)),
        el('div', { class: 'm' }, c ? c.article_no + ' ' + c.name : r.judge.decision.replace('_', ' ')),
        s ? el('span', { class: 'chip ' + s.action }, s.action + (s.article_no ? ' ' + s.article_no : '')) : null);
    }) : [el('p', { class: 'muted' }, 'No lines match the filters.')]));
  }
  function renderDetail() {
    const box = document.getElementById('detail');
    if (!box) return;
    const r = byId[ui.selected];
    if (!r) { box.replaceChildren(el('p', { class: 'muted' }, 'Select a line.')); return; }
    const j = r.judge, c = r.confidence, s = state[r.id];
    const parts = Object.entries(c.parts || {}).map(([k, v]) => k + ' ' + (typeof v === 'number' ? (v >= 0 ? '+' : '') + v : v)).join(', ');
    const parsed = [r.parsed.product_type, r.parsed.brand, r.parsed.designation,
      Object.entries(r.parsed.dimensions_mm || {}).filter(([, v]) => v).map(([k, v]) => k + ' ' + v).join(' '),
      r.parsed.material, r.parsed.colour, r.parsed.or_equivalent ? 'eller likvärdig' : ''].filter(Boolean).join(' · ');
    box.replaceChildren(...[
      el('div', { class: 'page-head' }, el('h2', {}, r.id, '  ', el('span', { class: 'band ' + band(r) }, band(r) + ' ' + c.score)),
        el('button', { class: 'btn blue', type: 'button', onclick: () => go('ask', { askLine: r.id }) }, '✦ Ask about this line')),
      el('div', { class: 'src' },
        el('div', { class: 'page-head' }, el('span', { class: 'muted' }, r.source_doc + ' · p.' + r.source_page),
          el('a', { href: pdfHref(r.source_doc, r.source_page), target: '_blank', rel: 'noopener' }, 'Open blueprint ↗')),
        el('div', { class: 'req' }, r.requirement_text),
        el('div', { class: 'muted' }, r.context),
        el('div', { class: 'muted' }, 'parsed: ' + parsed),
        r.etim && r.etim.length ? el('div', { class: 'etim', style: 'margin-top:8px' }, r.etim.map((e) => el('span', { class: 'chip', title: e.parent || '' }, el('b', {}, e.code), e.name))) : null),
      el('h3', {}, 'Proposal: ' + j.decision.replace(/_/g, ' ')),
      j.article_no ? articleBox(r, j.article_no, 'chosen') : el('div', { class: 'note' }, el('b', {}, 'No article'), j.decision.replace('_', ' ') + ': the specialist decides.'),
      j.own_brand_alternative ? articleBox(r, j.own_brand_alternative, 'own_brand_alternative', 'Own-brand alternative') : null,
      el('p', {}, el('b', {}, 'Why: '), j.reasoning),
      (j.missing_info || []).length ? el('p', { class: 'muted' }, 'Missing: ' + j.missing_info.join('; ')) : null,
      el('p', { class: 'muted' }, 'Confidence parts: ' + parts),
      el('div', { class: 'actions', style: 'justify-content:flex-start' },
        el('button', { class: 'btn lime', type: 'button', disabled: !j.article_no, title: j.article_no ? 'Accept ' + j.article_no : 'Nothing to accept: pick a candidate below',
          onclick: () => decide(r, 'accepted', j.article_no) }, 'Accept'),
        el('button', { class: 'btn', type: 'button', onclick: () => decide(r, 'rejected') }, 'Reject'),
        s ? el('span', { class: 'chip ' + s.action }, 'Your decision: ' + s.action + (s.article_no ? ' ' + s.article_no : '')) : null),
      el('details', {}, el('summary', {}, 'Other candidates (pick one)'),
        r.candidates.map((cd) => el('div', { class: 'cand' }, el('span', { class: 'no' }, cd.article_no),
          el('span', {}, cd.name + ' | ' + (cd.description || '') + (cd.own_brand ? ' · own brand' : '')),
          el('button', { class: 'btn', type: 'button', onclick: () => decide(r, 'picked', cd.article_no) }, 'Pick')))),
      ui.evalOn ? el('div', { class: 'evalbox' },
        el('b', {}, (r.eval.correct ? '✓ Matches' : '✗ Differs from') + ' the specialist. '),
        r.eval.special_order ? 'Specialist: special order (non-stock). ' : 'Specialist: ' + r.eval.gold.map((g) => g.article_no + ' ' + g.description).join('; ') + '. ',
        r.eval.acceptable.length ? 'Also accepted: ' + r.eval.acceptable.map((g) => g.article_no + ' ' + g.description).join('; ') + '. ' : '',
        r.eval.note ? 'Note: ' + r.eval.note + '. ' : '',
        r.eval.failure ? 'Failure cause: ' + r.eval.failure.label + ' / ' + r.eval.failure.sub_cause : '') : null].filter(Boolean));
  }
  function acceptGreen() {
    let n = 0;
    D.rows.filter((r) => band(r) === 'green' && r.judge.article_no && !state[r.id]).forEach((r) => {
      state[r.id] = { action: 'accepted', article_no: r.judge.article_no, at: new Date().toISOString() }; n++;
    });
    save(); toast(n ? 'Accepted ' + n + ' green lines' : 'No unreviewed green lines'); render();
  }
  function finalArticle(r) {
    const s = state[r.id];
    if (s && s.action === 'picked') return s.article_no;
    if (s && s.action === 'rejected') return null;
    return r.judge.article_no;
  }
  function exportCsv() {
    const cols = ['position', 'drawing_ref', 'article_no', 'description', 'unit', 'quantity', 'line_type', 'specialist_note'];
    const q = (v) => { let t = v == null ? '' : String(v); if (/^[=+\-@]/.test(t)) t = "'" + t; return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
    const lines = [cols.join(',')];
    D.rows.forEach((r, i) => {
      const no = finalArticle(r), c = no ? cand(r, no) : null, s = state[r.id], pos = 5 * (i + 1);
      const lt = !no ? 'item (non-stock)' : (r.judge.decision === 'exact' ? 'item' : 'equivalent (likvärdig)');
      lines.push([pos, r.id, no || '', c ? (c.name + ' ' + (c.description || '')).trim() : r.requirement_text.slice(0, 80), c ? c.unit : 'ST', '', lt,
        (s ? s.action : 'unreviewed') + '; ' + band(r) + ' ' + r.confidence.score].map(q).join(','));
      const ob = r.judge.own_brand_alternative, oc = ob && cand(r, ob);
      if (oc) lines.push(['', r.id, ob, (oc.name + ' ' + (oc.description || '')).trim(), oc.unit, '', 'alternative to pos ' + pos, 'own brand'].map(q).join(','));
    });
    const a = el('a', { href: URL.createObjectURL(new Blob([lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' })), download: 'glass-quote-' + D.run + '.csv' });
    document.body.append(a); a.click(); a.remove();
    toast('Exported ' + D.rows.length + ' lines');
  }

  // ------------------------------------------------------------------ blueprints
  function blueprintsView() {
    return el('div', {},
      el('div', { class: 'page-head' }, el('div', {}, el('p', { class: 'eyebrow' }, 'Source documents'),
        el('h1', { html: 'Blueprints &amp; <em>specifications</em>' }),
        el('p', { class: 'lede' }, 'Every requirement line is cut from these documents. Open a document at the page, or jump to the lines read from it.'))),
      el('div', { class: 'grid2' }, D.blueprints.map((p) => el('div', { class: 'card proj' },
        el('h2', {}, el('span', {}, PROJECT_NAMES[p.key] || p.key), el('span', { class: 'pill-count' }, p.gold_lines + ' lines mapped')),
        el('p', { class: 'muted' }, p.title + ' · ' + p.docs.length + ' PDFs · ' + p.quote_lines + ' quote lines from the specialist'),
        p.docs.map((d) => el('div', { class: 'doc' },
          el('div', {}, el('div', {}, el('b', {}, d.name)), el('div', { class: 'k' }, d.kind + (d.pages ? ' · ' + d.pages + (d.pages === 1 ? ' page' : ' pages') : '')),
            d.lines.length ? el('div', { class: 'linkrow' }, d.lines.map((id) => el('button', { type: 'button', title: byId[id] && byId[id].requirement_text,
              onclick: () => go('review', { selected: id, project: 'all', band: 'all', q: '' }) }, id))) : null),
          el('a', { class: 'btn', href: pdfHref(d.path), target: '_blank', rel: 'noopener' }, 'Open ↗')))))));
  }

  // ------------------------------------------------------------------ sources
  const usedIn = {};
  D.rows.forEach((r) => r.candidates.forEach((c) => { (usedIn[c.article_no] = usedIn[c.article_no] || []).push(r.id); }));
  function sourcesView() {
    const S = D.sources;
    return el('div', {},
      el('div', { class: 'page-head' }, el('div', {}, el('p', { class: 'eyebrow' }, 'Product data'),
        el('h1', { html: 'Where the <em>articles</em> come from' }),
        el('p', { class: 'lede' }, 'The search space behind every proposal, and how much of what specialists actually quoted it contains.'))),
      el('div', { class: 'grid3' },
        el('div', { class: 'card src-card' }, el('div', { class: 'eyebrow' }, 'Azure AI Search · shared index'), el('div', { class: 'big' }, S.index_docs),
          el('p', { class: 'muted' }, 'articles in ahl-catalog/articles. Mostly the cases\' own quoted articles; code CÄÄ75 marks non-stock items.')),
        el('div', { class: 'card src-card' }, el('div', { class: 'eyebrow' }, 'ARTIKELLISTA · packing protocol'), el('div', { class: 'big' }, S.artikellista.toLocaleString('sv-SE')),
          el('p', { class: 'muted' }, 'articles from the school\'s packing protocol: the realistic distractor set.')),
        el('div', { class: 'src-card dark' }, el('div', { class: 'eyebrow', style: 'color:var(--lime)' }, 'Union used for mapping'), el('div', { class: 'big' }, S.catalog_total.toLocaleString('sv-SE')),
          el('p', { style: 'color:#a9b1c7' }, S.quoted_coverage + ' quoted article numbers are in it · ' + S.own_brand + ' own-brand (A-Collection / Basic) articles.'))),
      S.etim_classes ? el('div', { class: 'note' }, el('b', {}, 'ETIM'), S.etim_classes.toLocaleString('sv-SE') + ' ETIM 10.0 + Modelling classes from bSDD classify each line (chips on the Review page). The catalog extract has no ETIM codes yet.') : null,
      el('div', { class: 'card' },
        el('div', { class: 'toolbar', style: 'box-shadow:none;padding:0;grid-template-columns:minmax(200px,1fr) 180px 200px' },
          el('label', {}, 'Search the catalog', el('input', { type: 'search', value: ui.catQ, placeholder: 'e.g. spegel 450x600, tvålautomat, A1021', oninput: (e) => { ui.catQ = e.target.value; renderCatalog(); } })),
          el('label', {}, 'Source', el('select', { onchange: (e) => { ui.catSrc = e.target.value; renderCatalog(); } },
            el('option', { value: 'all' }, 'Both'), el('option', { value: 'a', selected: ui.catSrc === 'a' }, 'ARTIKELLISTA'), el('option', { value: 'i', selected: ui.catSrc === 'i' }, 'AI Search index'))),
          el('label', {}, 'Brand', el('select', { onchange: (e) => { ui.catOwn = e.target.value === 'own'; renderCatalog(); } },
            el('option', { value: 'any' }, 'Any brand'), el('option', { value: 'own', selected: ui.catOwn }, 'Own brand only')))),
        el('div', { class: 'results', id: 'catres' })));
  }
  function renderCatalog() {
    const box = document.getElementById('catres');
    if (!box) return;
    const C = window.GLASS_CATALOG || [];
    const toks = ui.catQ.toLowerCase().split(/\s+/).filter(Boolean);
    const hits = [];
    for (const a of C) {
      if (ui.catOwn && !a[4]) continue;
      if (ui.catSrc !== 'all' && a[5] !== ui.catSrc) continue;
      const t = (a[0] + ' ' + a[1] + ' ' + a[2]).toLowerCase();
      if (toks.every((k) => t.includes(k))) hits.push(a);
      if (hits.length >= 200) break;
    }
    box.replaceChildren(el('p', { class: 'muted' }, (toks.length ? hits.length + (hits.length === 200 ? '+' : '') + ' matches' : 'Showing the first 200 of ' + C.length.toLocaleString('sv-SE') + ' articles')),
      ...hits.map((a) => el('div', { class: 'res' }, el('span', { class: 'no' }, a[0]),
        el('span', {}, a[1] + (a[2] ? ' | ' + a[2] : ''), a[4] ? el('span', { class: 'own' }, ' · own brand') : null,
          usedIn[a[0]] ? el('div', { class: 'linkrow' }, usedIn[a[0]].slice(0, 6).map((id) => el('button', { type: 'button', onclick: () => go('review', { selected: id, band: 'all', project: 'all', q: '' }) }, 'candidate in ' + id))) : null),
        el('span', { class: 'muted' }, a[3]))));
  }

  // ------------------------------------------------------------------ ask (Gemini-inspired)
  const SUGGEST_LINE = ['Why was this article chosen?', 'Is there an own-brand alternative?', 'What would make this green?', 'Which attributes are unverified?'];
  const SUGGEST_FREE = ['Find a 450x600 mirror with safety film', 'Which own-brand towel hooks do we have?', 'Why are hospital lines hard to map?', 'Vilken tvålautomat passar Dispenso 350?'];
  function askView() {
    const line = ui.askLine && byId[ui.askLine];
    const started = ui.thread.length > 0;
    const ctx = line ? el('span', { class: 'ctx-pill' }, 'Context: ' + line.id, el('button', { type: 'button', title: 'Remove line context', onclick: () => { ui.askLine = null; render(); } }, '×')) : null;
    const composer = el('form', { class: 'composer', onsubmit: (e) => { e.preventDefault(); send(); } },
      el('button', { type: 'button', class: 'icon-btn' + (line ? ' on' : ''), title: line ? 'Line context attached' : 'Attach the selected Review line as context',
        onclick: () => { ui.askLine = ui.askLine ? null : ui.selected; render(); } }, '+'),
      el('textarea', { id: 'askbox', rows: 1, placeholder: line ? 'Ask about ' + line.id + '…' : 'Ask about a line, an article or a blueprint',
        onkeydown: (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } },
        oninput: (e) => { e.target.style.height = 'auto'; e.target.style.height = Math.min(160, e.target.scrollHeight) + 'px'; } }),
      el('select', { class: 'model-select', title: 'Model', onchange: (e) => { ui.askModel = e.target.value; } },
        el('option', { value: 'gpt-5.4-mini', selected: ui.askModel === 'gpt-5.4-mini' }, 'gpt-5.4-mini'), el('option', { value: 'gpt-5.4', selected: ui.askModel === 'gpt-5.4' }, 'gpt-5.4')),
      el('button', { type: 'submit', class: 'icon-btn send', title: 'Send', disabled: ui.askBusy }, '↑'));
    const suggestions = el('div', { class: 'suggest' }, (line ? SUGGEST_LINE : SUGGEST_FREE).map((s) => el('button', { type: 'button', onclick: () => send(s) }, s)));
    if (!started) {
      return el('div', { class: 'ask' }, el('div', { class: 'ask-hero' }, el('div', { style: 'width:100%' },
        el('h1', { html: line ? 'What do you want to know about <em>' + esc(line.id) + '</em>?' : 'Where should we <em>start</em>?' }),
        el('div', { class: 'ask-ctx' }, line ? line.requirement_text : 'Grounded in the 7,847-article catalog, the blueprints and this mapping run.'),
        ctx ? el('div', { style: 'margin-top:12px' }, ctx) : null,
        composer, suggestions,
        ui.noticeDismissed ? null : el('div', { class: 'notice' }, el('b', {}, 'You\'re in control of what Ask sees'),
          el('p', {}, 'Ask sends your question, the attached line and matching catalog rows to the selected model via the team\'s OpenRouter key. Answers cite article numbers from that context only; every call is cached and its cost logged in out/costs.jsonl.'),
          el('div', { class: 'actions' }, el('button', { class: 'btn', type: 'button', onclick: () => { ui.noticeDismissed = true; localStorage.setItem('glass-ask-notice', '1'); render(); } }, 'Dismiss'),
            el('button', { class: 'btn solid', type: 'button', onclick: () => go('sources') }, 'See the sources'))))));
    }
    return el('div', { class: 'ask' },
      el('div', { class: 'thread', id: 'thread' }, ui.thread.map(msgView), ui.askBusy ? el('div', { class: 'msg bot' }, el('div', { class: 'av' }, '✦'), el('div', { class: 'body' }, el('span', { class: 'typing' }, el('i'), el('i'), el('i')))) : null),
      el('div', { class: 'composer-dock' }, ctx ? el('div', { style: 'text-align:center' }, ctx) : null, composer,
        el('div', { class: 'suggest' }, el('button', { type: 'button', onclick: () => { ui.thread = []; render(); } }, 'New chat'))));
  }
  function msgView(m) {
    if (m.role === 'user') return el('div', { class: 'msg user' }, el('div', { class: 'av' }, 'S'), el('div', { class: 'body' }, m.content));
    return el('div', { class: 'msg bot' }, el('div', { class: 'av' }, '✦'), el('div', {},
      el('div', { class: 'body', html: md(m.content) }),
      m.cited && m.cited.length ? el('div', { class: 'cites' }, m.cited.map((c) => el('span', { title: c.description }, c.article_no + ' · ' + c.name))) : null,
      m.meta ? el('div', { class: 'meta' }, m.meta) : null));
  }
  async function send(text) {
    const box = document.getElementById('askbox');
    const q = (text || (box && box.value) || '').trim();
    if (!q || ui.askBusy) return;
    const history = ui.thread.map((m) => ({ role: m.role, content: m.content }));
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

  // ------------------------------------------------------------------ impact
  const RUN_LABEL = (n) => n.replace(/_\d{8}-\d{6}$/, '').replace('B0-keyword', 'B0 keyword search').replace('B1-hybrid', 'B1 hybrid search')
    .replace('Bdet-takeoff', 'Rules mapper (tuned on P3/P4)').replace(/^gpt/, 'Pipeline, judge gpt');
  function impactView() {
    const m = D.metrics, t = D.taxonomy || {}, L = t.labels || {};
    const runs = D.runs.slice().sort((a, b) => Number(a.line_acc) - Number(b.line_acc));
    const bar = (label, v, cls, txt) => el('div', { class: 'barrow' }, el('span', {}, label), el('div', {}, el('div', { class: 'bar ' + (cls || ''), style: 'width:' + Math.max(2, 100 * v) + '%' })), el('b', {}, txt));
    return el('div', {},
      el('div', { class: 'page-head' }, el('div', {}, el('p', { class: 'eyebrow' }, 'Measured against the specialists\' own quotes'),
        el('h1', { html: 'What it <em>changes</em>' }),
        el('p', { class: 'lede' }, '76 tender lines from four real projects, each paired with what an Ahlsell specialist quoted.'))),
      el('div', { class: 'tiles' },
        el('div', { class: 'tile dark' }, el('strong', {}, pct(m.line_acc)), el('span', {}, 'Lines right'), el('small', {}, 'best pipeline run')),
        el('div', { class: 'tile green' }, el('strong', {}, pct(m.auto_cov)), el('span', {}, 'Auto-accept'), el('small', {}, 'at ' + pct(m.auto_prec) + ' precision')),
        el('div', { class: 'tile blue' }, el('strong', {}, pct(m.special_flagged)), el('span', {}, 'Special orders flagged'), el('small', {}, 'instead of guessed')),
        el('div', { class: 'tile' }, el('strong', {}, '$' + Number(m.cost_per_line || 0).toFixed(3)), el('span', {}, 'per line'), el('small', {}, Number(m.latency_per_line || 0).toFixed(1) + ' s model time'))),
      el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h2', {}, 'Line accuracy by approach'),
          runs.map((r) => bar(RUN_LABEL(r.run), Number(r.line_acc), r.run === D.run ? 'lime' : r.run.startsWith('B') ? 'light' : '', pct(r.line_acc)))),
        el('div', { class: 'card' }, el('h2', { html: 'Why lines fail: <span class="serif">search, reasoning or data?</span>' }),
          ['data', 'search', 'reasoning'].map((k) => bar(k, (L[k] || 0) / (t.n || 1), k === 'data' ? '' : 'light', (L[k] || 0) + ' / ' + (t.n || 0))),
          el('div', { class: 'note' }, el('b', {}, 'So what'), 'Most misses are missing data (articles not in the extract, specialist conventions, vocabulary gaps), not model intelligence: gpt-5.5 does not beat gpt-5.4.'))),
      el('div', { class: 'card', style: 'margin-top:16px' }, el('h2', {}, 'All runs, same 76 lines'),
        el('table', { class: 'metrics' }, el('thead', {}, el('tr', {}, ['Approach', 'Line acc.', 'Top-1 (answer in catalog)', 'Recall@20', 'Special flagged', 'Green precision', '$ / line'].map((h) => el('th', {}, h)))),
          el('tbody', {}, D.runs.map((r) => el('tr', { class: r.run === D.run ? 'best' : '' }, el('td', {}, RUN_LABEL(r.run)), el('td', {}, pct(r.line_acc)), el('td', {}, pct(r.top1_in_catalog)),
            el('td', {}, pct(r.recall20)), el('td', {}, pct(r.special_flagged)), el('td', {}, pct(r.green_acc)), el('td', {}, Number(r.cost_per_line).toFixed(4))))))));
  }

  // ------------------------------------------------------------------ router
  const VIEWS = { review: reviewView, blueprints: blueprintsView, sources: sourcesView, ask: askView, impact: impactView };
  function render() {
    const tab = (location.hash || '#review').slice(1);
    ui.tab = VIEWS[tab] ? tab : 'review';
    document.body.classList.toggle('ask-mode', ui.tab === 'ask');
    document.querySelectorAll('.bottom-nav button').forEach((b) => {
      b.classList.toggle('active', b.dataset.tab === ui.tab);
      b.setAttribute('aria-current', b.dataset.tab === ui.tab ? 'page' : 'false');
    });
    $view.replaceChildren(VIEWS[ui.tab]());
    if (ui.tab === 'review') { renderList(); renderDetail(); }
    if (ui.tab === 'sources') renderCatalog();
  }
  document.querySelectorAll('.bottom-nav button').forEach((b) => b.addEventListener('click', () => go(b.dataset.tab)));
  window.addEventListener('hashchange', () => { render(); window.scrollTo(0, 0); });
  window.addEventListener('load', () => { if (ui.tab === 'sources') renderCatalog(); });
  render();
})();
