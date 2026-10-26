# QuoteProof local review desk

Requires Python 3.10+, installed Poppler `pdftotext`, and a modern browser. No Python
or Node runtime packages, model keys, login, telemetry, or runtime model calls.

From the repository root:

```sh
python3 -m quoteproof
# optional: --port 8766 --db /explicit/path/reviews.sqlite3
```

Open the printed URL (default http://127.0.0.1:8765). Ctrl-C closes the server.
`--port 0` chooses a free port; `--repo-root` is a CLI/test input-root override,
not a browser parameter. The default database is `quoteproof/.local/reviews.sqlite3`.
To reset ONLY that local review history, stop the app and explicitly run:

```sh
rm -- quoteproof/.local/reviews.sqlite3
```

This is an unauthenticated, local single-user prototype. Use **private forwarding
only** in Codespaces, never public forwarding or internet deployment. No CORS is
provided; mutations with an Origin must match the serving Host using http/https.
This is not a production security boundary or a concurrent multi-user product.

## Checks

```sh
bash scripts/check.sh
# Optional browser integration: requires separately available Playwright and Chromium
node tests/browser-smoke.cjs
# If supplied by the coordinator: NODE_PATH=/explicit/playwright/location node tests/browser-smoke.cjs
```

The browser smoke fails clearly when its optional dependency is absent; it never
installs anything. Optional screenshots: `node tests/browser-smoke.cjs --screenshot /absolute/session/path/desktop.png`
(captures initial desktop and companion `desktop-mobile.png`, outside the repo).
It launches and cleans up its own loopback app and temporary DB.
The existing starter check is separate and unchanged: `bash tools/takeoff-stub/scripts/check.sh`.

## Honest demo

H1 shows the actual customer claim **5 ST**, **4 named rooms**, and **10 drawing
text mentions**. Those are different evidence kinds, not three interchangeable
physical counts. Inspect the source details and PDF link. Attempt an invalid save
and observe retained edits; choose an explicit quantity/unit, select evidence and
write a rationale such as “Demo assumption, use customer claim pending specialist
verification.” Save, inspect the audit, and reload to demonstrate persistence.
Download draft JSON: all unresolved items remain present. Final export stays blocked
until every item, including opaque unlinked entries, has a current decision.
Do not bulk approve the real project just to unlock an export.

Evidence is recomputed for review, save and every export, using content hashes rather
than timestamps. Changes make old decisions stale; their history remains visible,
but they cannot supply current export quantities. Decision upsert and immutable audit
append share one SQLite transaction. JSON exports preserve the full ledger; CSV
has one row per item, explicit units, full source evidence, global limitations and
spreadsheet-safe free text. Final means a **reviewed snapshot**, not an independently
verified measurement or article order.

No geometry inference, article matching, room proximity, pack conversion, Bluebeam
round-trip or mixed-unit totals are implemented. Missing Typrum and unextracted room
description remain limitations. Poppler text mentions can repeat notes/elevations.
Hospital remains an unchanged regression baseline (17 sheets, 16 designations,
286 quoted units, 195 counted, absolute error 103), not an accuracy improvement.
No prize, extraction accuracy gain or specialist time saving is claimed. Coding-model
selection concerns implementation work only; product behavior is deterministic and
makes no runtime model calls.

API details: [CONTRACT.md](CONTRACT.md). Only `/`, `/index.html`, `/styles.css`,
`/app.mjs` are static routes; no favicon or directory fallback. `GET /health` reports
listener readiness, not successful evidence extraction. Input/database failures are
visible JSON errors rather than empty successful reviews.
