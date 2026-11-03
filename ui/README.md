# Glass catalog-mapping desk (S9)

```sh
python3 -m glassmap.build_ui out/run_gpt-5.4-v2_*.jsonl   # writes ui/data.js and ui/catalog.js
python3 -m glassmap.app_server                             # http://127.0.0.1:8770/ui/
```

Design: Apple-style global top nav (bottom pill nav on narrow screens), big page titles, a scrollable
"lineup" of picture tiles (rendered blueprint pages in `ui/img/`, product illustrations in `ui/icons.js`),
grey "Explore …" sections, and a dark product hero on Impact.

Tabs:
- **Review**: the 76 tender lines with proposal, own-brand alternative, reason, attribute table, ETIM
  classes and confidence band. Accept / Reject / Pick are stored in `localStorage`; "Accept all green";
  "Export quote CSV" in the reference-quote columns.
- **Blueprints**: every project PDF, its type and page count, the lines read from it; opens the PDF.
- **Sources**: the AI Search index (41), ARTIKELLISTA (7,831), the union (7,847), ETIM; a catalog search.
- **Ask**: a chatbot grounded in the selected line, a catalog search for the question and the run's
  evaluation summary (`POST /api/ask`, gpt-5.4-mini by default; cached, cost logged in `out/costs.jsonl`).
- **Impact**: headline metrics, all runs on the same 76 lines, search/reasoning/data split.

The server only serves `ui/` and the project PDFs. It has no login: use private port forwarding only.
A plain `python -m http.server` from the repo root still serves every tab except Ask.
