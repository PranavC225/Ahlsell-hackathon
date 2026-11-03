# QuoteProof API contract — schema 1.0

Phase 3 implements `engine.build_review(repo_root: pathlib.Path) -> dict`, the local
HTTP review desk, SQLite decisions/audit, and gated exports. Start with
`python3 -m quoteproof`; see README.md for private-only use and checks.
Run tests: `python3 -m unittest discover -s quoteproof/tests -v`.
Python 3.10+ and installed Poppler `pdftotext` are required. No Python dependencies.

## Review

The JSON object contains `schema_version` (`"1.0"`), `project`
(`"project-4-health-centre"`), `supported_units`, `sources`, `items`, `summary`,
and a string array `limitations`. Summary counts records and review items, never a
mixed-unit commercial total or a measured physical count.

Each item contains:
- `id`: `designation:<explicit code/ref>`, `customer:<SHA256(group,label)>` for
  uncoded claims, or `quote:<position>` for blank references (row fallback).
- `designation`: explicit source designation or null for opaque entries.
- `title`: source description; not an equivalence assertion.
- `evidence`: records with `id`, `kind`, allowlisted repo-relative `source`,
  structured `locator`, exact decimal-string `quantity` or null, supported `unit`
  or null, and `description`. Optional explicit fields include `code`, `room`,
  `drawing_ref`, `group`, `article`, `position`, `notes`, `line_type`, `claimed_demand`.
- `issues`: `{code,severity,message}`; warnings are review prompts, not confidence scores.
- `fingerprint`: SHA256 over canonical complete evidence and SHA256 hashes of all
  sources used by that item. Even a source edit outside a locator conservatively
  invalidates its decisions. IDs depend on identity/locators, not quantity or notes.

Kinds are `customer_count` (CSV claim), `requested_room` (one email room assignment),
`quote_line` (commercial quantity), and `drawing_text` (exact H/KL text mention).
CSV locators use `row` (physical end line, header is line 1); email locators use
`line` and `room`; PDF locators use one-based `page`, `word` index and `bbox`
(`[xMin,yMin,xMax,yMax]` decimal strings in Poppler page coordinates).
PDF mentions have null quantity/unit, not ST=1. Customer and room claims use ST
as count-of-claimed-entry units, not confirmation that each room means one article.
Only quote line types `item` and `item (non-stock)` have `claimed_demand=true`.
Offered equivalents (`equivalent (likvärdig)`), alternatives, suggestions and services
remain visible evidence with `claimed_demand=false`, not automatic additive demand.

Issues distinguish `customer_room_mismatch`, `text_mention_review`, `missing_link`,
`missing_customer_count`, `missing_quote_line`, `unit_difference`, and ambiguous
customer claims. Missing linkage is never repaired by description similarity.
Opaque entries remain in scope and must allow manual decisions. All review items
require decisions for final export, even if they have no discrepancy.

Only ST, FRP, M and M2 are supported explicit decision/commercial units. Never add
across kinds or units, convert packs, turn mirror area into pieces, or label matching
customer/quote quantities verified. No geometry or room inference is performed.
Missing Typrum is an explicit limitation. The room-description PDF is available but
not extracted. Evidence is not a training label or ground truth.

Missing files, rejected sources, malformed CSV/quantity/email/XML and failed/missing
Poppler raise `EvidenceError`; CLI prints a useful error to stderr and exits 1.
No empty-success fallback. Fixed `ALLOWED_SOURCES` and `source_path` define source
access; reject arbitrary paths and symlink escapes. Do not log document content on errors.

## HTTP surface

Static GET routes are only `/`, `/index.html`, `/styles.css`, `/app.mjs` (JavaScript
MIME); no favicon or directory serving. `GET /health` returns `{status:"ok"}` for
listener readiness. Unsupported methods and invalid/duplicate query options return
JSON errors. PUT requires application/json and a Content-Length at most 64KiB;
unknown fields and duplicate JSON keys are rejected. Rationale is limited to 4000
characters. Origin, when supplied on PUT, must exactly match http/https serving Host.
No CORS headers are emitted.

- `GET /api/review`: the review object above, with each item additionally containing
  `decision` (schema below or null), `status` (`pending`, `reviewed`, `stale`), and
  `audit` (array of that item's history entries). Pending means no decision;
  stale means stored fingerprint differs from current evidence; reviewed means a
  valid current decision. These are human review states, not measured accuracy.
- `PUT /api/decisions/{item_id}`: JSON `{quantity,unit,rationale,evidence_ids,fingerprint}`. The required
  fingerprint is the item's current evidence fingerprint from GET review, including
  when explicitly re-reviewing a stale decision. A mismatch returns 409; reload the
  current evidence and re-review before resubmitting.
  Return 200 with `{decision,status,audit}`. Validate item existence (404), exact
  nonnegative finite decimal string, unit membership, nonblank rationale, nonempty
  evidence ID array and all evidence IDs belonging to this item (400 for invalid
  input, including missing/invalid fingerprint). Opaque items are valid targets.
  Server validates the supplied fingerprint against current evidence and supplies
  the decision timestamp. All HTTP errors use JSON `{error:string}`. Clients must
  retain unsaved edits on validation, conflict, server, or network errors.
- `GET /api/export?format=json|csv&mode=draft|final`: invalid options are 400.
  Final returns 409 if any item is unresolved or stale. Draft always identifies
  unresolved/stale items. Both preserve evidence provenance, limitations and human
  responsibility; CSV must not flatten away units or imply measured item counts.
- `GET /api/source?path=<encoded allowlisted repo-relative source>`: serve the actual
  asset bytes with appropriate content type, not a placeholder. Reject nonallowlisted
  paths (400); missing allowlisted asset is 404. Validate decoded path via source_path.
- `GET /api/audit`: `{audit:[...]}` ordered append-only decision history.

Decision schema: `{item_id,quantity,unit,rationale,evidence_ids,fingerprint,updated_at}`.
`quantity` is a decimal string; `updated_at` is server-generated UTC ISO-8601.
Audit entries: `{id,item_id,action,decision,created_at}` with monotonically increasing
integer ID, action `decision_saved`, and a full immutable decision snapshot.
Overwrites append history, never rewrite it. Evidence is recomputed before review,
PUT and every export. SQLite uses a connection per operation and an atomic upsert
plus audit append. No audit editing/deleting API exists. No fake starter endpoints,
Bluebeam integration or authentication is implemented. Final exports are reviewed
snapshots, not independently verified article/measurement orders. Draft JSON includes
mode, generated_at, disclaimer, unresolved_ids and the complete review/audit. CSV
has one row per item with explicit decision quantity/unit (blank if unresolved),
status, rationale, evidence IDs, full evidence JSON, fingerprint, mode, limitations
and disclaimer. Formula-leading free-text CSV cells are apostrophe-prefixed.
