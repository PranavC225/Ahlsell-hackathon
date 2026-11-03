# Catalog mapping review page (S9)

Static page, no server logic. Styles are taken from the team's QuoteProof review desk
(`quoteproof/static/styles.css`, branch feat/quoteproof-review-desk).

```sh
python -m glassmap.build_ui out/run_<best>.jsonl   # writes ui/data.js
python -m http.server 8770                         # from the repo root, then open /ui/ in the port preview
```

- One row per gold requirement: text, source sheet/page (PDF link), proposal, own-brand alternative,
  confidence band, reasoning; attribute table and other candidates on expand.
- Accept / Reject / Pick other are stored in `localStorage`; "Accept all green" is the auto-accept flow.
- "Export quote CSV" writes the reference-quote columns (own-brand alternatives as `alternative to pos N`).
- "Evaluation mode" shows the specialist's quoted answer and the S8 failure cause (demo only).
