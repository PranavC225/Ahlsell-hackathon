# Glass catalog-mapping desk (S9)

**Default release (hosted):** https://ahlglasswebc9a419.z1.web.core.windows.net/
Azure Storage static website in `rg-ahl-glass` (account `ahlglasswebc9a419`, container `$web`). The app is
served at the base URL only. Static hosting: every tab works except Ask, which needs the Python server
(`python -m glassmap.app_server`). The site is public.

## Deploying

```sh
bash scripts/deploy-ui.sh        # uploads ui/ to the root of $web, removes any stray /ui/ copy, checks the URLs
```

Rules, so the hosted copy never drifts again:
- Deploy from a commit, not from a dirty tree (the script refuses uncommitted changes in `ui/`).
- `ui/` goes to the **root** of the container: `-d '$web' -s ui`. Never `-d '$web/ui'` or a `--destination-path`;
  that created a second copy at `/ui/` on 2026-11-03, which was taken down the same afternoon.
- `/ui/` and anything below it redirect to the main page (same `#tab`): `deploy/ui-redirect.html` is uploaded as
  `ui/index.html`, and `deploy/404.html` is the site's error document. Static hosting has no server-side redirects,
  so these are meta-refresh/JavaScript redirects; the 404 page is served with status 404, as Azure requires.
- Rebuild `ui/data.js` and `ui/catalog.js` first when catalog data changed (`python -m glassmap.build_ui --refresh-catalog`).
- Auth: the script uses the account key (`--auth-mode key`, needs permission to read it). Set `GLASS_WEB_AUTH=login`
  if you hold Storage Blob Data Contributor on the account.

History: first deployed by a teammate 2026-11-03 11:52 UTC (commit d35d82c); redeployed 13:50 UTC (commit 2edcf3d) with
the product export; `/ui/` duplicate removed, deploys consolidated on the base URL and `/ui/` redirected right after.

```sh
python3 -m glassmap.build_ui out/run_gpt-5.4-v2_*.jsonl   # writes ui/data.js and ui/catalog.js
python3 -m glassmap.build_ui --refresh-catalog              # new catalog data only: rebuilds ui/catalog.js + Sources counters
python3 -m glassmap.app_server                             # http://127.0.0.1:8770/  (app at the root, /ui/ redirects)
```

Design: Apple-style global top nav (bottom pill nav on narrow screens), big page titles, a scrollable
"lineup" of picture tiles (rendered blueprint pages in `ui/img/`, product illustrations in `ui/icons.js`),
grey "Explore …" sections.

Tabs:
- **Review**: the 76 tender lines with proposal, own-brand alternative, reason, attribute table, ETIM
  classes and confidence band (Ready / Check / Decide). Accepting a suggestion or choosing another article
  moves the line to Ready; rejecting keeps it where it is. Decisions live in memory only: reloading the page
  returns every line to its default state. "Accept all ready lines"; "Export decisions (CSV)" downloads the
  lines acted on (decision, article, source, confidence, time) as a local file.
- **Review → project → rooms** (health centre for now): clicking the project lists its rooms (by floor), each with
  the fittings the room description asks for and how many ("2 st"; no count = 1, marked *assumed*; "(Vb)" =
  supplied by the client). A room page shows the floor plan with the room marked (zoom, drag), links each item to
  its tender line, and a "Totals across rooms" table compares the room sums with the customer's count and the
  specialist's quote. Data: `glassmap/rooms.py` (parser + plan positions), built into `ui/data.js`.
- **Blueprints**: every project PDF, its type and page count, the lines read from it; opens the PDF.
- **Sources**: Ahlsell's product exports in `data/catalog/products/` (two gzipped JSONL files from 2026-11-03:
  construction incl. hardware and fittings, 13,195 articles, and bathroom/kitchen plumbing, 29,926 articles; brand,
  E-nummer, RSK-nummer, ETIM features, measures, pictures, links; field guide in the folder's README), the shared
  AI Search index (the same exports plus 23 index-only articles), ARTIKELLISTA (7,831) and their union (46,136).
  The catalog search matches name, description, brand, article, E- and RSK-nummer and category, with brand chips,
  an "In Ahlsell's exports" filter, product pictures and links to ahlsell.se. `ui/catalog.js` is large, so the
  Sources tab fetches it on first use. The exports are not Ahlsell's whole catalogue: an article you cannot find
  may still exist. The export files are not in git; fetch them with
  `az storage blob download-batch --account-name ahlhandout -s handout -d data/catalog --pattern 'products/*' --auth-mode login`
  and run `python3 -m glassmap.build_ui --refresh-catalog`.
- **Ask**: a chatbot grounded in the selected line, a catalog search for the question and the run's
  evaluation summary (`POST /api/ask`, gpt-5.4-mini by default; cached, cost logged in `out/costs.jsonl`).
- **Ask → + → Blueprint from the library**: a sheet with the blueprint library (the sample furniture plan
  `ui/library/sample-living-room.pdf`, plus the projects' floor plans and setting-out drawings). Picking the sample
  renders it as a clickable 3D room in the chat (`ui/room3d.js`, layout in `ui/library/library.js`; scripted
  mock-up, no model call, so it also works on the static site). Fittings link to Ahlsell articles, furniture to an
  IKEA search. Other blueprints answer that they cannot be built yet (vision reading is the next step).
- **Building** (replaces Impact): an interactive 3D model (three.js, vendored in `ui/vendor/three/`, MIT).
  A building shell textured with the elevation drawing; zooming in turns the walls to glass and reveals a
  schematic installation model (heating, return, cold water, drainage, ventilation, vent pipes, units).
  Drag to rotate, scroll to zoom, right-drag to move; legend chips isolate one system; play/pause turntable.
  Clicking the building opens a 3D living room (modelled in code, no stock photo). Its fittings are
  modelled after the Ahlsell articles they link to and open a panel with the article, picture and "Buy at
  ahlsell.se" link plus similar products (`glassmap/build_ui.py` ROOM_ITEMS, Ahlsell's product export).
  Furniture Ahlsell does not sell (chair, sofa, rug) links to an IKEA search, labelled as an external shop.
  Source images: `ui/img/building/`. The headline numbers remain in `out/report_final.md`.

The server only serves `ui/` and the project PDFs. It has no login: use private port forwarding only.
A plain `python -m http.server` from the repo root still serves every tab except Ask.
