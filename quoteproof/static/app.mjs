const DEFAULT_FILTER = 'all';

export function escapeText(value) {
  return value == null ? '' : String(value);
}

export function normalizeDecimalText(value) {
  const text = String(value ?? '').trim();
  if (!/^\d+(?:\.\d+)?$/.test(text)) return null;
  if (text.length > 1 && text.startsWith('0') && !text.startsWith('0.')) {
    return text.replace(/^0+/, '') || '0';
  }
  return text;
}

export function isValidQuantityText(value) {
  return normalizeDecimalText(value) !== null;
}

export function reviewCounts(review) {
  const counts = { item: 0, pending: 0, reviewed: 0, stale: 0 };
  for (const item of review?.items ?? []) {
    counts.item += 1;
    const status = item.status || 'pending';
    if (status === 'reviewed') counts.reviewed += 1;
    else if (status === 'stale') counts.stale += 1;
    else counts.pending += 1;
  }
  return counts;
}

function itemEvidenceText(item) {
  return [item.designation, item.title, ...(item.evidence ?? []).map((ev) => [ev.description, ev.notes, ev.room, ev.article, ev.code].filter(Boolean).join(' '))]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
}

function itemRank(item) {
  const codes = new Set((item.issues ?? []).map((issue) => issue.code));
  let score = 0;
  if (item.designation === 'H1') score -= 1000;
  if (codes.has('customer_room_mismatch')) score -= 200;
  if (codes.has('missing_link')) score -= 50;
  if (codes.has('text_mention_review')) score -= 40;
  if (codes.has('missing_customer_count')) score -= 10;
  if (item.status === 'stale') score -= 500;
  if (item.status === 'pending') score -= 20;
  return score;
}

export function sortReviewItems(items) {
  return [...(items ?? [])].sort((a, b) => {
    const delta = itemRank(a) - itemRank(b);
    if (delta) return delta;
    const ad = (a.designation ?? a.id).localeCompare(b.designation ?? b.id);
    return ad || itemEvidenceText(a).localeCompare(itemEvidenceText(b));
  });
}

export function filterReviewItems(items, filterText = '', mode = DEFAULT_FILTER) {
  const needle = String(filterText ?? '').trim().toLowerCase();
  return sortReviewItems(items).filter((item) => {
    const status = item.status || 'pending';
    if (mode !== 'all' && status !== mode) return false;
    if (!needle) return true;
    return itemEvidenceText(item).includes(needle) || String(item.id).toLowerCase().includes(needle);
  });
}

export function initialSelectedItemId(review) {
  const h1 = (review?.items ?? []).find((item) => item.designation === 'H1');
  return h1?.id ?? review?.items?.[0]?.id ?? null;
}

export function itemSummary(item) {
  const evidence = item?.evidence ?? [];
  return {
    customer_claims: evidence.filter((ev) => ev.kind === 'customer_count').map(quantityLabel),
    requested_room: new Set(evidence.filter((ev) => ev.kind === 'requested_room').map((ev) => ev.room || ev.locator?.room).filter(Boolean)).size,
    quote_quantities: evidence.filter((ev) => ev.kind === 'quote_line').map(quantityLabel),
    quote_line: evidence.filter((ev) => ev.kind === 'quote_line').length,
    drawing_text: evidence.filter((ev) => ev.kind === 'drawing_text').length,
  };
}

export function sourceHref(sourcePath, locator) {
  const url = `/api/source?path=${encodeURIComponent(sourcePath)}`;
  if (locator?.page) return `${url}#page=${encodeURIComponent(locator.page)}`;
  return url;
}

export function decisionPayload(form) {
  const quantity = normalizeDecimalText(form.quantity);
  if (quantity === null) throw new Error('Quantity must be a nonnegative decimal string.');
  const unit = String(form.unit ?? '').trim();
  const rationale = String(form.rationale ?? '').trim();
  const evidence_ids = Array.isArray(form.evidence_ids) ? form.evidence_ids.filter(Boolean) : [];
  const fingerprint = String(form.fingerprint ?? '').trim();
  if (!unit) throw new Error('Unit is required.');
  if (!rationale) throw new Error('Rationale is required.');
  if (!fingerprint) throw new Error('Fingerprint is required.');
  if (!evidence_ids.length) throw new Error('Select at least one evidence row.');
  return { quantity, unit, rationale, evidence_ids, fingerprint };
}

export function quantityLabel(ev) {
  return `${ev.quantity == null ? 'Quantity not supplied' : String(ev.quantity)}${ev.unit ? ` ${ev.unit}` : ' (no unit)'}`;
}

export function finalExportReady(review) {
  return Array.isArray(review?.items) && review.items.length > 0
    && review.items.every((item) => item.status === 'reviewed');
}

export function createElement(document, tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'className') node.className = value;
    else if (key === 'textContent') node.textContent = value;
    else if (key === 'htmlFor') node.htmlFor = value;
    else if (key.startsWith('aria-') || key === 'role' || key === 'type' || key === 'name' || key === 'value' || key === 'placeholder' || key === 'inputmode' || key === 'href' || key === 'target' || key === 'rel' || key === 'download') node.setAttribute(key, value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) if (child != null) node.append(child);
  return node;
}

export function mountQuoteProofApp({ document, window }) {
  const el = (tag, attrs, ...children) => createElement(document, tag, attrs, ...children);
  const state = {
    review: null,
    selectedId: null,
    filterText: '',
    filterMode: DEFAULT_FILTER,
    busy: false,
    loading: false,
    error: '',
    dirty: false,
    message: '',
  };
  const banner = document.getElementById('feedback');
  const limitations = document.getElementById('limitations');
  const exportState = document.getElementById('export-state');
  const statusLive = document.getElementById('status-live');
  const loadingNode = document.getElementById('loading-state');
  const retryButton = document.getElementById('retry-button');
  const filterInput = document.getElementById('search');
  const filterMode = document.getElementById('filter-mode');
  const listNode = document.getElementById('item-list');
  const detailNode = document.getElementById('detail');
  const summaryNode = document.getElementById('summary-strip');
  const exportButtons = [...document.querySelectorAll('[data-export]')];

  function announce(msg) { statusLive.textContent = msg; }
  function currentItem() { return state.review?.items?.find((item) => item.id === state.selectedId) ?? null; }
  function selectedForm() { return document.getElementById('decision-form'); }

  function renderSummary() {
    const c = reviewCounts(state.review);
    summaryNode.replaceChildren(
      el('div', { className: 'summary-card' }, el('span', { className: 'summary-label', textContent: 'Items' }), el('strong', { textContent: String(c.item) })),
      el('div', { className: 'summary-card' }, el('span', { className: 'summary-label', textContent: 'Pending' }), el('strong', { textContent: String(c.pending) })),
      el('div', { className: 'summary-card' }, el('span', { className: 'summary-label', textContent: 'Reviewed' }), el('strong', { textContent: String(c.reviewed) })),
      el('div', { className: 'summary-card' }, el('span', { className: 'summary-label', textContent: 'Stale' }), el('strong', { textContent: String(c.stale) })),
    );
  }

  function renderList() {
    const filtered = filterReviewItems(state.review?.items, state.filterText, state.filterMode);
    listNode.replaceChildren(...filtered.map((item) => {
      const issues = (item.issues ?? []).map((i) => i.message).slice(0, 2).join(' · ');
      const row = el('button', { className: `item-row ${item.id === state.selectedId ? 'selected' : ''}`, type: 'button' });
      row.disabled = state.busy;
      row.append(
        el('span', { className: 'item-title', textContent: item.designation ? `${item.designation} — ${item.title}` : item.title }),
        el('span', { className: 'item-meta', textContent: `${item.status || 'pending'} · ${itemSummary(item).customer_claims.join('; ') || 'No customer quantity'} / ${itemSummary(item).requested_room} room / ${itemSummary(item).quote_line} quote / ${itemSummary(item).drawing_text} text` }),
        ...(issues ? [el('span', { className: 'item-issues', textContent: issues })] : []),
      );
      row.addEventListener('click', () => selectItem(item.id));
      return row;
    }).filter(Boolean));
  }

  function evidenceRow(ev) {
    const link = el('a', { href: sourceHref(ev.source, ev.locator), target: '_blank', rel: 'noopener noreferrer', textContent: ev.source });
    const locatorData = ev.locator ?? {};
    ev = { ...ev, locator: locatorData };
    const locator = ev.locator.page ? `page ${ev.locator.page}, word ${ev.locator.word}` : ev.locator.line ? `line ${ev.locator.line}` : `row ${ev.locator.row}`;
    const details = [locator, ev.locator.room ? `room ${ev.locator.room}` : '', ev.locator.bbox ? `box ${ev.locator.bbox.join(', ')}` : ''].filter(Boolean).join(' · ');
    return el('li', { className: 'evidence-row' },
      el('div', { className: 'evidence-source' }, link, el('span', { textContent: details })),
      el('strong', { textContent: `${ev.kind} · ${quantityLabel(ev)}` }),
      el('div', { textContent: `Article: ${ev.article || 'not supplied'} · Room: ${ev.room || ev.locator.room || 'not assigned'}` }),
      el('div', { textContent: `Line type: ${ev.line_type || 'not supplied'} · Claimed demand: ${ev.claimed_demand === true ? 'yes' : ev.claimed_demand === false ? 'no' : 'not specified'}` }),
      el('div', { className: 'evidence-desc', textContent: ev.description || '' }),
      ev.notes ? el('div', { className: 'evidence-notes', textContent: ev.notes }) : null,
    );
  }

  function renderDetail() {
    const item = currentItem();
    if (!item) { detailNode.replaceChildren(el('p', { textContent: 'No review item selected.' })); return; }
    const counts = itemSummary(item);
    const decision = item.decision;
    const audit = item.audit ?? [];
    const form = el('form', { id: 'decision-form' });
    form.append(
      el('label', { htmlFor: 'quantity', textContent: 'Quantity' }),
      el('input', { id: 'quantity', name: 'quantity', inputmode: 'decimal', value: decision?.quantity ?? '', placeholder: 'e.g. 5' }),
      el('label', { htmlFor: 'unit', textContent: 'Unit' }),
      el('select', { id: 'unit', name: 'unit' }, ...(state.review?.supported_units ?? []).map((u) => el('option', { value: u, textContent: u }))),
      el('label', { htmlFor: 'rationale', textContent: 'Rationale' }),
      el('textarea', { id: 'rationale', name: 'rationale' }),
      el('div', { className: 'evidence-picks' }, ...(item.evidence ?? []).map((ev) => {
        const input = el('input', { type: 'checkbox', name: 'evidence_ids', value: ev.id, checked: (decision?.evidence_ids ?? []).includes(ev.id) });
        const box = el('label', { className: 'evidence-pick' }, input, el('span', { textContent: `${ev.kind}: ${quantityLabel(ev)} · ${ev.description} · ${ev.room || ev.article || ev.source}` }));
        return box;
      })),
      el('button', { type: 'submit', className: 'primary', textContent: 'Save review decision' }),
    );
    if (decision) {
      form.elements.namedItem('quantity').value = decision.quantity;
      form.elements.namedItem('unit').value = decision.unit;
      form.elements.namedItem('rationale').value = decision.rationale;
    }
    if (item.status === 'stale') form.prepend(el('p', { className: 'warning', textContent: 'Stale review: evidence changed. Inspect current evidence and explicitly re-review; saving sends the current fingerprint, not the old decision fingerprint.' }));
    detailNode.replaceChildren(
      el('section', { className: 'panel' },
        el('h2', { textContent: item.designation ? `${item.designation} · ${item.title}` : item.title }),
        el('p', { textContent: `Human review status: ${item.status || 'pending'}` }),
        el('div', { className: 'comparison' },
          ...[
            ['Customer claim quantities (separate records)', counts.customer_claims.join(' / ') || 'None'],
            ['Named rooms (not verified articles)', String(counts.requested_room)],
            ['Quote quantities (separate lines; no mixed sums)', counts.quote_quantities.join(' / ') || 'None'],
            ['Drawing text mentions (NOT physical quantities)', String(counts.drawing_text)],
          ].map(([label, value]) => el('div', { className: 'summary-card' }, el('span', { className: 'summary-label', textContent: label }), el('strong', { textContent: value })))),
        el('h3', { textContent: 'Explicit human decision' }),
        form,
        el('details', {}, el('summary', { textContent: `Source evidence details (${item.evidence.length})` }),
          el('ul', { className: 'evidence-list' }, ...item.evidence.map(evidenceRow))),
        el('h3', { textContent: 'Issues and limitations' }),
        el('ul', {}, ...(item.issues ?? []).map((issue) => el('li', { textContent: `${issue.code}: ${issue.message}` }))),
        el('h3', { textContent: 'Audit trail' }),
        el('p', { textContent: decision ? `Decision saved ${decision.updated_at}` : 'No decision saved yet.' }),
        el('ul', {}, ...audit.map((entry) => el('li', { textContent: `${entry.created_at}: ${entry.action}` }))),
      ),
    );
    form.addEventListener('submit', saveDecision);
    for (const event of ['input', 'change']) form.addEventListener(event, () => { state.dirty = true; updateControls(); });
  }

  function updateExportButtons() {
    const ready = finalExportReady(state.review);
    for (const btn of exportButtons) {
      if (btn.dataset.export.split(':')[1] === 'final') btn.disabled = !ready || state.dirty || state.busy || state.loading;
      else btn.disabled = !state.review || state.busy || state.loading;
    }
  }

  function updateControls() {
    updateExportButtons();
    for (const control of selectedForm()?.querySelectorAll('input, select, textarea, button') ?? []) control.disabled = state.busy || state.loading;
    for (const row of listNode.querySelectorAll('button')) row.disabled = state.busy || state.loading;
    loadingNode.hidden = !state.loading;
    retryButton.hidden = !state.error;
    retryButton.disabled = state.busy || state.loading;
    banner.hidden = !state.error && !state.message;
    banner.className = state.error ? 'feedback error' : 'feedback success';
    banner.textContent = state.error || state.message;
    announce(banner.textContent);
    const c = reviewCounts(state.review);
    exportState.textContent = `${c.pending + c.stale} unresolved of ${c.item}. ${state.dirty ? 'Unsaved changes: save or discard before final export.' : ''}`;
  }

  function syncUI() {
    renderSummary(); renderList(); renderDetail();
    limitations.replaceChildren(el('h2', { textContent: 'Source limitations' }), el('ul', {}, ...(state.review?.limitations ?? []).map((text) => el('li', { textContent: text }))));
    limitations.hidden = !state.review;
    updateControls();
  }

  function selectItem(id) {
    if (state.busy || state.loading || id === state.selectedId) return;
    if (state.dirty && !window.confirm('Discard unsaved changes and switch review item?')) return;
    state.selectedId = id; state.dirty = false; state.message = '';
    syncUI();
  }

  async function loadReview({ afterSave = false } = {}) {
    if (!afterSave && state.dirty && !window.confirm('Discard unsaved changes and reload?')) return false;
    state.loading = true; state.error = ''; updateControls();
    let loaded = false;
    try {
      const res = await window.fetch('/api/review');
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || `HTTP ${res.status}`);
      state.review = json;
      if (!state.selectedId || !state.review.items.some((item) => item.id === state.selectedId)) {
        state.selectedId = initialSelectedItemId(state.review);
      }
      state.dirty = false;
      state.message = afterSave ? 'Decision saved and current review reloaded.' : 'Review loaded.';
      loaded = true;
    } catch (err) { state.error = `${afterSave ? 'Save succeeded, but reload failed; edits retained. ' : ''}${err.message}`; }
    state.loading = false;
    if (loaded) syncUI(); else updateControls();
    return loaded;
  }

  async function saveDecision(event) {
    event.preventDefault();
    if (state.busy) return;
    const item = currentItem();
    const form = event.currentTarget;
    try {
      state.error = ''; state.message = '';
      const payload = decisionPayload({
        quantity: form.elements.namedItem('quantity').value,
        unit: form.elements.namedItem('unit').value,
        rationale: form.elements.namedItem('rationale').value,
        evidence_ids: [...form.querySelectorAll('input[name="evidence_ids"]:checked')].map((n) => n.value),
        fingerprint: item.fingerprint,
      });
      state.busy = true; updateControls();
      const res = await window.fetch(`/api/decisions/${encodeURIComponent(item.id)}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      const json = await res.json();
      if (!res.ok) throw new Error(res.status === 409 ? `Evidence changed (409). Edits retained. Copy your edits before reloading current evidence, then re-review. ${json.error || ''}` : json.error || `HTTP ${res.status}`);
      await loadReview({ afterSave: true });
    } catch (err) {
      state.error = err.message;
    } finally {
      state.busy = false; updateControls();
    }
  }

  async function doExport(target) {
    const [format, mode] = target.split(':');
    if (state.busy || state.loading || !state.review) return;
    if (mode === 'final' && (state.dirty || !finalExportReady(state.review))) {
      state.error = 'Final export blocked: resolve every item and save or discard unsaved changes.'; updateControls(); return;
    }
    state.error = ''; state.message = ''; state.busy = true; updateControls();
    try {
      const res = await window.fetch(`/api/export?format=${format}&mode=${mode}`);
      const text = await res.text();
      if (!res.ok) throw new Error(JSON.parse(text).error || `HTTP ${res.status}`);
      const blob = new Blob([text], { type: format === 'csv' ? 'text/csv' : 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `quoteproof-${mode}-${format}.${format}`;
      a.click();
      URL.revokeObjectURL(a.href);
      state.message = `${mode === 'final' ? 'Reviewed export' : 'Draft export'} ready.`;
    } catch (err) { state.error = err.message; }
    state.busy = false; updateControls();
  }

  filterInput.addEventListener('input', () => { state.filterText = filterInput.value; renderList(); });
  filterMode.addEventListener('change', () => { state.filterMode = filterMode.value; renderList(); });
  retryButton.addEventListener('click', () => loadReview());
  for (const btn of exportButtons) btn.addEventListener('click', () => doExport(btn.dataset.export));
  window.addEventListener('beforeunload', (event) => { if (state.dirty) { event.preventDefault(); event.returnValue = ''; } });

  return { loadReview, selectItem, state };
}

if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  const app = mountQuoteProofApp({ document, window });
  app.loadReview();
}
