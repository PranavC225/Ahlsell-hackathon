/* Glass catalog-mapping review page. Static: reads window.GLASS_DATA (ui/data.js), keeps
   reviewer decisions in localStorage, exports a CSV in the reference-quote column format. */
(function () {
  const D = window.GLASS_DATA;
  const KEY = 'glass-review:' + D.run;
  const state = JSON.parse(localStorage.getItem(KEY) || '{}');
  const $ = (id) => document.getElementById(id);
  let selected = D.rows[0] && D.rows[0].id;

  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') n.className = v;
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null) n.append(c.nodeType ? c : document.createTextNode(String(c)));
    return n;
  };
  const save = () => localStorage.setItem(KEY, JSON.stringify(state));
  const candByNo = (row, no) => row.candidates.find((c) => c.article_no === no);
  const pct = (x) => (x === '' || x == null || x === 'None') ? '-' : Math.round(100 * Number(x)) + ' %';
  const band = (row) => row.confidence.band || 'red';

  function finalArticle(row) {
    const s = state[row.id];
    if (s && s.action === 'picked') return s.article_no;
    if (s && s.action === 'rejected') return null;
    return row.judge.article_no;
  }

  function summary() {
    const m = D.metrics || {};
    const cards = [
      ['Auto-accept (green)', pct(m.auto_cov), 'of lines, at ' + pct(m.auto_prec) + ' precision'],
      ['Line accuracy', pct(m.line_acc), 'all ' + (m.rows || '') + ' gold lines'],
      ['Special orders flagged', pct(m.special_flagged), 'non-stock lines not guessed'],
      ['Reviewed here', Object.keys(state).length + ' / ' + D.rows.length, 'decisions in this browser'],
    ];
    $('summary-strip').replaceChildren(...cards.map(([l, v, s]) =>
      el('div', { class: 'summary-card' }, el('span', { class: 'summary-label' }, l), el('strong', {}, v), el('span', { class: 'state' }, s))));
    $('run-note').textContent = 'Run ' + D.run + '. Metrics from out/report_final.md, measured against the specialists’ own quotes. ' +
      'The confidence band is computed from evidence (identifier match, attribute table, route agreement, margin), not self-reported by the model.';
  }

  function visible() {
    const q = $('search').value.trim().toLowerCase();
    const b = $('band').value, p = $('project').value;
    return D.rows.filter((r) => (b === 'all' || band(r) === b) && (p === 'all' || r.project === p) &&
      (!q || JSON.stringify([r.requirement_text, r.judge.article_no, r.parsed.brand, r.candidates.map((c) => c.name)]).toLowerCase().includes(q)));
  }

  function list() {
    const rows = visible();
    $('item-list').replaceChildren(...rows.map((r) => {
      const s = state[r.id];
      const chosen = candByNo(r, r.judge.article_no);
      return el('button', { class: 'item-row' + (r.id === selected ? ' selected' : ''), role: 'listitem', type: 'button',
        onclick: () => { selected = r.id; render(); } },
        el('span', {}, el('span', { class: 'band ' + band(r) }, band(r)), ' ', el('span', { class: 'item-meta' }, r.id)),
        el('span', { class: 'item-title' }, r.requirement_text.slice(0, 90)),
        el('span', { class: 'item-meta' }, chosen ? chosen.article_no + ' ' + chosen.name : r.judge.decision.replace('_', ' ')),
        s ? el('span', { class: 'state ' + s.action }, s.action + (s.article_no ? ' ' + s.article_no : '')) : null);
    }));
  }

  function attrTable(ev) {
    if (!ev || !ev.attributes || !ev.attributes.length) return el('p', { class: 'item-meta' }, 'No attribute table.');
    return el('table', { class: 'attrs' },
      el('thead', {}, el('tr', {}, el('th', {}, 'attribute'), el('th', {}, 'required'), el('th', {}, 'catalog evidence'), el('th', {}, 'status'))),
      el('tbody', {}, ev.attributes.map((a) => el('tr', {}, el('td', {}, a.attribute + ' (' + a.kind + ')'), el('td', {}, a.required),
        el('td', {}, a.catalog_evidence), el('td', { class: a.status }, a.status)))));
  }

  function articleBox(row, no, role) {
    const c = candByNo(row, no);
    if (!c) return null;
    const ev = (row.judge.evaluated || []).find((e) => e.role === role);
    return el('div', { class: 'article' },
      el('div', {}, el('span', { class: 'no' }, c.article_no), ' ', c.name, ' | ', c.description || '', ' · ', c.unit || '',
        c.own_brand ? el('span', { class: 'own' }, ' · own brand') : null),
      el('div', { class: 'item-meta' }, 'found by: ' + (c.routes_hit || []).join(', ')),
      el('details', {}, el('summary', {}, 'Attribute table'), attrTable(ev)));
  }

  function decide(row, action, article_no) {
    state[row.id] = { action, article_no: article_no || null, at: new Date().toISOString() };
    save(); render();
  }

  function detail() {
    const r = D.rows.find((x) => x.id === selected);
    if (!r) { $('detail').replaceChildren(el('p', {}, 'No line selected.')); return; }
    const j = r.judge, c = r.confidence;
    const evalOn = $('evalmode').value === 'on';
    const parts = Object.entries(c.parts || {}).map(([k, v]) => k + ' ' + (typeof v === 'number' ? (v >= 0 ? '+' : '') + v : v)).join(', ');
    const s = state[r.id];
    $('detail').replaceChildren(el('div', { class: 'panel' },
      el('h2', {}, r.id, ' ', el('span', { class: 'band ' + band(r) }, band(r) + ' ' + c.score)),
      el('div', { class: 'evidence-row' },
        el('div', { class: 'evidence-source' }, el('span', {}, r.source_doc + ' p.' + r.source_page),
          el('a', { href: '../' + r.source_doc + '#page=' + r.source_page, target: '_blank' }, 'open PDF')),
        el('p', {}, el('strong', {}, r.requirement_text)),
        el('p', { class: 'item-meta' }, r.context),
        el('p', { class: 'item-meta' }, 'parsed: ' + [r.parsed.product_type, r.parsed.brand, r.parsed.designation,
          Object.entries(r.parsed.dimensions_mm || {}).filter(([, v]) => v).map(([k, v]) => k + ' ' + v).join(' '),
          r.parsed.material, r.parsed.colour, r.parsed.or_equivalent ? 'eller likvärdig' : ''].filter(Boolean).join(' · '))),
      el('h3', {}, 'Proposal: ' + j.decision.replace(/_/g, ' ')),
      j.article_no ? articleBox(r, j.article_no, 'chosen') : el('p', { class: 'warning' }, 'No article committed: ' + j.decision.replace('_', ' ') + '. The specialist decides.'),
      j.own_brand_alternative ? el('div', {}, el('h3', {}, 'Own-brand alternative'), articleBox(r, j.own_brand_alternative, 'own_brand_alternative')) : null,
      el('p', {}, el('strong', {}, 'Why: '), j.reasoning),
      (j.missing_info || []).length ? el('p', { class: 'item-meta' }, 'Missing: ' + j.missing_info.join('; ')) : null,
      el('p', { class: 'item-meta' }, 'Confidence parts: ' + parts),
      el('div', { class: 'actions' },
        el('button', { class: 'primary', type: 'button', disabled: j.article_no ? null : 'disabled', onclick: () => decide(r, 'accepted', j.article_no) }, 'Accept'),
        el('button', { type: 'button', onclick: () => decide(r, 'rejected') }, 'Reject'),
        s ? el('span', { class: 'state ' + s.action }, 'Your decision: ' + s.action + (s.article_no ? ' ' + s.article_no : '')) : null),
      el('details', {}, el('summary', {}, 'Other candidates (pick one)'),
        r.candidates.map((cd) => el('div', { class: 'cand-row' }, el('span', { class: 'no' }, cd.article_no),
          el('span', {}, cd.name + ' | ' + (cd.description || '') + (cd.own_brand ? ' · own brand' : '')),
          el('button', { type: 'button', onclick: () => decide(r, 'picked', cd.article_no) }, 'Pick')))),
      evalOn ? el('div', { class: 'evalbox' },
        el('strong', {}, (r.eval.correct ? 'Matches' : 'Differs from') + ' the specialist. '),
        r.eval.special_order ? 'Specialist: special order (non-stock). ' :
          'Specialist: ' + r.eval.gold.map((g) => g.article_no + ' ' + g.description).join('; ') + '. ',
        r.eval.acceptable.length ? 'Also accepted: ' + r.eval.acceptable.map((g) => g.article_no + ' ' + g.description).join('; ') + '. ' : '',
        r.eval.note ? 'Note: ' + r.eval.note + '. ' : '',
        r.eval.failure ? 'Failure cause (S8): ' + r.eval.failure.label + ' / ' + r.eval.failure.sub_cause : '') : null));
  }

  function exportCsv() {
    const cols = ['position', 'drawing_ref', 'article_no', 'description', 'unit', 'quantity', 'line_type', 'specialist_note'];
    const esc = (v) => { let t = v == null ? '' : String(v); if (/^[=+\-@]/.test(t)) t = "'" + t; return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
    const lines = [cols.join(',')];
    D.rows.forEach((r, i) => {
      const no = finalArticle(r);
      const c = no ? candByNo(r, no) : null;
      const s = state[r.id];
      const lt = !no ? 'item (non-stock)' : (r.judge.decision === 'exact' ? 'item' : r.judge.decision === 'own_brand_equivalent' || r.judge.decision === 'equivalent' ? 'equivalent (likvärdig)' : 'item');
      lines.push([5 * (i + 1), r.id, no || '', c ? (c.name + ' ' + (c.description || '')).trim() : r.requirement_text.slice(0, 80),
        c ? c.unit : 'ST', '', lt, (s ? s.action : 'unreviewed') + '; ' + band(r) + ' ' + r.confidence.score].map(esc).join(','));
      const ob = r.judge.own_brand_alternative;
      if (ob && candByNo(r, ob)) {
        const oc = candByNo(r, ob);
        lines.push(['', r.id, ob, (oc.name + ' ' + (oc.description || '')).trim(), oc.unit, '', 'alternative to pos ' + 5 * (i + 1), 'own brand'].map(esc).join(','));
      }
    });
    const blob = new Blob([lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' });
    const a = el('a', { href: URL.createObjectURL(blob), download: 'glass-quote-' + D.run + '.csv' });
    document.body.append(a); a.click(); a.remove();
  }

  function render() { summary(); list(); detail(); }
  ['search', 'band', 'project', 'evalmode'].forEach((id) => $(id).addEventListener('input', render));
  $('export').addEventListener('click', exportCsv);
  $('accept-green').addEventListener('click', () => {
    D.rows.filter((r) => band(r) === 'green' && r.judge.article_no && !state[r.id]).forEach((r) => {
      state[r.id] = { action: 'accepted', article_no: r.judge.article_no, at: new Date().toISOString() };
    });
    save(); render();
  });
  render();
})();
