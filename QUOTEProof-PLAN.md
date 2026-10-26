# QuoteProof: evidence before estimates

## Winning hypothesis

The hackathon asks whether a specialist would use the result, what we learned, whether
we challenged the framing, and whether there is a credible path to real use.
We cannot promise a prize. Our differentiator is a **reviewable contradiction ledger**,
not another unverifiable AI-generated quantity table.

Project 4 demonstrates the problem without inventing accuracy: H1 has a customer count
of 5, four named rooms in the customer's email, and 10 occurrences in the naive drawing
text baseline. A room, a text occurrence, a pack, and a physical item are not interchangeable.
The product must make this distinction visible instead of merging them into a fake truth.

## Product and scope

Build a local-first Project 4 review desk:

1. Read actual customer-count CSV, email table, reference quote and PDF text marks.
2. Present evidence by designation, with its source, kind, unit, and limitations.
3. Prioritize discrepancies and missing evidence, not model confidence percentages.
4. Let a specialist explicitly decide quantity and unit, with rationale and evidence links.
5. Persist decisions and an append-only audit trail; export traceable review data.
6. Block an "order-ready" export until every in-scope review item has a valid decision.
   A draft export must always identify unresolved items. Human decisions are not proof
   of measured accuracy or verified article equivalence.

Hospital remains a separate regression baseline: 17 sheets, 16 quoted designations,
286 quoted units, 195 counted, absolute error 103. It is not a demo of improved extraction.

## Architecture decisions

- Python 3 standard-library backend, SQLite persistence, HTML/CSS/JavaScript frontend:
  minimal installation, no frontend build chain or runtime model spend.
- Bind to 127.0.0.1 by default. This is a single-user hackathon prototype, not an
  authenticated multi-tenant service. No cloud deployments or shared-resource changes.
- An evidence record has a stable ID, designation, source-relative path, locator
  (CSV row, email line/room or PDF page/box), kind, quantity/count, unit, and explanation.
- Separate customer claims, requested room assignments, quoted commercial quantities,
  and drawing text occurrences. Do not aggregate different units or treat repeated
  text as independently verified placements.
- Read PDF text through installed Poppler (`pdftotext -bbox`); preserve page and
  bounding-box provenance. No room assignment by proximity or unsupported geometry.
- Use exact decimal strings for commercial quantities; no model arithmetic.
- Parse actual files at startup or via an explicit refresh. Do not hard-code the demo
  findings. Missing prerequisites/inputs and extraction errors must fail visibly.
- Source access is allowlisted to the provided Project 4 assets, with no arbitrary
  filesystem reads. Local data, model keys and tokens never appear in logs or responses.
- Decisions include item ID, exact nonnegative finite quantity, explicit supported unit,
  rationale, evidence IDs, timestamp and evidence fingerprint. Stale decisions must
  not pass final export after the underlying evidence changes.
- No fabricated Ahlsell articles, room allocations, pack conversions, equivalence
  recommendations, PDF placement accuracy, or Bluebeam integration claims.
- Traceable JSON/CSV exports come first. Bluebeam round-trip and article-search
  integration are future work, not pretend integrations.

## Delivery gates and micro-commits

| Phase | Pi model | Deliverable | Coordinator verification |
|---|---|---|---|
| 0 | Coordinator only | This architecture and a draft PR; starter setup committed separately | Diff scope, branch and PR |
| 1 | GPT-6.1 Sol | Evidence ingestion/reconciliation engine, real-data and synthetic tests | Source provenance, unit separation, H1 evidence and no silent failures |
| 2 | GPT-5.4 Mini | Bounded review UI against the established API contract | Browser workflow where tooling is available; API tests and JS syntax checks regardless |
| 3 | GPT-6.1 Sol | Persistence, audit, export gates, local server, startup and demo instructions | HTTP integration, stale-decision gate, invalid inputs, restart persistence, complete export |
| 4 | Pi as needed | Defect fixes in small commits | Full tests, hospital baseline, final diff, updated PR |

Pi writes application code and application tests. The coordinator supplies requirements,
reviews code and outputs, runs independent checks, requests repairs, and creates commits.
No blind auto-commits, no unattended deployment, and no merge without user approval.
Prefer smaller models for bounded tasks; use Sol for domain logic and repairs when
cheap attempts fail. The earlier one-task benchmark supports this allocation but does
not establish general model superiority.

## Acceptance and honest demo

- One documented command starts the desk without model keys or Azure login.
- Display the H1 5 / 4 / 10 tension with honest labels and actual file locators.
- Preserve KL non-stock quote items and mixed commercial units.
- Review decisions survive restart; changing a decision leaves an audit entry.
- An incomplete/stale review cannot produce a final order-ready export.
- Draft and final exports preserve provenance, limitations, and human responsibility.
- Source PDFs open from the review desk; no arbitrary files are accessible.
- Tests check synthetic edge cases and actual Project 4 inputs.
- The existing starter checks still reproduce the hospital baseline unchanged.
- Demonstrate: discrepancy -> inspect evidence -> explicit human decision -> audit ->
  export gate, with unresolved work and assumptions visible.
- Report achieved functionality separately from future work. A small local demo is
  not evidence of extraction accuracy gains or measured specialist time savings.

## Delivery evidence (2026-10-26)

Delivered on `feat/quoteproof-review-desk`, PR #1, without merging:

| Gate | Result |
|---|---|
| Phase 1 | Pi Sol implemented the real-input evidence ledger; coordinator corrected equivalent-offer demand semantics through Pi |
| Phase 2 | Pi Mini drafted the interface; coordinator rejected workflow defects and Pi Sol repaired them before the UI commit |
| Phase 3 | Pi Sol implemented SQLite, HTTP, traceable snapshots, audit and export gates; coordinator required lifecycle/atomicity repairs |
| Automated checks | 16 QuoteProof Python tests, 9 frontend tests, 22 unchanged starter tests; all passed, plus JavaScript/shell syntax checks |
| Actual browser | Chromium smoke passed desktop/mobile, H1 5/4/10, rejected-save edit retention (409/500), persistence, dirty navigation, draft download and PDF source access |
| Regression | Hospital remains 195 counted / 286 quoted, absolute error 103; no extraction improvement claimed |
| Data safety | Browser checks use temporary review DBs; test source changes happen only in copied temporary datasets |

Run `python3 -m quoteproof` from the repository root. See `quoteproof/README.md`
and `quoteproof/CONTRACT.md`. No service is left running by validation.

The default real review has 50 items. None has been bulk-approved for a demo.
Final export success is tested on a synthetic fixture; real-project final exports
correctly remain blocked without actual human review. All current human decisions
remain assumptions accountable to a specialist, not verified procurement orders.

The browser runner uses separately installed optional Playwright and Chromium;
they are test tooling, not application dependencies. The coordinator used Playwright
1.48.2 because the current release did not support this Codespace's Ubuntu 20 runtime.
The earlier standalone model benchmark is not proof of general model capability:
the cheap UI phase needed Sol repairs, and the coordinator verified those repairs.

Remaining non-goals: automatic geometry/room extraction, article equivalence,
Bluebeam round-trip, production authentication/multi-user deployment, and measured
specialist time savings. The next product gate is a specialist trying the discrepancy
workflow and comparing time/errors with their existing process, not adding more AI
without evidence.
