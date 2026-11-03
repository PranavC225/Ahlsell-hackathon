import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

import {
  createElement,
  itemSummary,
  decisionPayload,
  filterReviewItems,
  finalExportReady,
  initialSelectedItemId,
  isValidQuantityText,
  normalizeDecimalText,
  reviewCounts,
  sortReviewItems,
  sourceHref,
} from '../static/app.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../..');
const review = JSON.parse(execFileSync('python3', ['-c', `from quoteproof import engine; from pathlib import Path; import json; print(json.dumps(engine.build_review(Path(${JSON.stringify(root)})), ensure_ascii=False))`], { encoding: 'utf8' }));

test('real-shape helpers handle review data', () => {
  const counts = reviewCounts(review);
  assert.equal(counts.item, review.items.length);
  assert.equal(initialSelectedItemId(review), 'designation:H1');
  assert.equal(finalExportReady(review), false);
});

test('sorting and filtering preserve H1 and discrepancies', () => {
  const sorted = sortReviewItems(review.items);
  assert.equal(sorted[0].id, 'designation:H1');
  const pending = filterReviewItems(review.items, 'spegel', 'pending');
  assert.ok(pending.some((item) => item.title.toLowerCase().includes('spegel')));
  assert.ok(pending.length > 0);
});

test('distinct evidence summaries and units remain separate', () => {
  const h1 = review.items.find((item) => item.id === 'designation:H1');
  const h1Counts = {
    customer: h1.evidence.filter((ev) => ev.kind === 'customer_count').length,
    rooms: h1.evidence.filter((ev) => ev.kind === 'requested_room').length,
    text: h1.evidence.filter((ev) => ev.kind === 'drawing_text').length,
  };
  assert.deepEqual(h1Counts, { customer: 1, rooms: 4, text: 10 });
  const summary = itemSummary(h1);
  assert.deepEqual(summary.customer_claims, ['5 ST']);
  assert.equal(summary.requested_room, 4);
  assert.equal(summary.drawing_text, 10);
  const q7 = review.items.find((item) => item.id === 'designation:7');
  const units = [...new Set(q7.evidence.filter((ev) => ev.unit).map((ev) => ev.unit))];
  assert.deepEqual(units, ['M2']);
});

test('quantity validation is text-based and rejects arithmetic formats', () => {
  assert.equal(normalizeDecimalText('005.20'), '5.20');
  assert.equal(isValidQuantityText('12.5'), true);
  for (const bad of ['NaN', '1e2', '-1', '', '1,2']) {
    assert.equal(isValidQuantityText(bad), false);
    assert.throws(() => decisionPayload({ quantity: bad, unit: 'ST', rationale: 'x', evidence_ids: ['a'], fingerprint: 'f' }));
  }
});

test('final readiness requires nonempty data and strictly reviewed statuses', () => {
  for (const data of [null, {}, { items: [] }, ...['pending', 'stale', 'unknown', undefined].map((status) => ({ items: [{ status }] }))]) {
    assert.equal(finalExportReady(data), false);
  }
  assert.equal(finalExportReady({ items: [{ status: 'reviewed' }] }), true);
  assert.equal(finalExportReady({ items: [{ status: 'reviewed' }, { status: 'stale' }] }), false);
});

test('mixed status counts treat unknown states as unresolved', () => {
  assert.deepEqual(reviewCounts({ items: ['pending', 'reviewed', 'stale', 'unknown', undefined].map((status) => ({ status })) }),
    { item: 5, pending: 3, reviewed: 1, stale: 1 });
});

test('quantity summaries keep exact strings and units without numeric conversion', () => {
  const summary = itemSummary({ evidence: [
    { kind: 'customer_count', quantity: '0005.00', unit: 'ST' },
    { kind: 'customer_count', quantity: null },
    { kind: 'quote_line', quantity: '999999999999999999999.123', unit: 'M2' },
    { kind: 'quote_line', quantity: '2', unit: 'FRP' },
    { kind: 'requested_room', room: 'A' }, { kind: 'requested_room', locator: { room: 'A' } },
    { kind: 'drawing_text', quantity: null },
  ] });
  assert.deepEqual(summary.customer_claims, ['0005.00 ST', 'Quantity not supplied (no unit)']);
  assert.deepEqual(summary.quote_quantities, ['999999999999999999999.123 M2', '2 FRP']);
  assert.equal(summary.requested_room, 1);
  assert.equal(summary.drawing_text, 1);
  assert.ok(!JSON.stringify(summary).includes('NaN'));
  assert.deepEqual(itemSummary(null).customer_claims, []);
});

test('element helper uses injected document and skips null children (minimal stub, not browser DOM)', () => {
  const children = [];
  const doc = { createElement(tag) { return { tag, setAttribute() {}, append(child) { children.push(child); } }; } };
  const node = createElement(doc, 'div', {}, null, undefined, 'text');
  assert.equal(node.tag, 'div');
  assert.deepEqual(children, ['text']);
});

test('source url escaping keeps encoded paths safe', () => {
  const url = sourceHref('project-4-health-centre/drawings/A-40-1-1091.pdf', { page: 3 });
  assert.equal(url, '/api/source?path=project-4-health-centre%2Fdrawings%2FA-40-1-1091.pdf#page=3');
});
