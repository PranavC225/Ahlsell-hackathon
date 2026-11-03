# ETIM access module (via bSDD)

Implements `ETIM_SPEC.md` (R1-R5) for team glass. Maps a tender/blueprint item to ranked
plausible ETIM classes with a confidence in [0, 1] and a one-line explanation.

```sh
python -m etim.index --no-details     # class listing (ETIM 10.0 + Modelling Classes 2025) + embeddings
python -m etim.index --details        # slow, resumable: features for every class (bSDD rate-limits)
python -m etim.cli "ball valve" --attr "housing material=brass" --attr "nominal width (DN)=20"
python -m etim.golden [--warm]        # golden set -> out/etim_golden.md
python -m etim.bridge                 # ETIM as join key on the gold set -> out/etim_bridge.md
python -m pytest tests/test_etim.py   # unit tests (offline) + 1 integration test (skips offline)
```

Team decisions (2026-11-03, open questions in the spec):
- **Embeddings:** `text-embedding-3-large` via OpenRouter (the project's model). Trade-off accepted:
  query text leaves the machine and an uncached query needs a network call, so the <300 ms
  target holds only for cached queries.
- **Modelling Classes** (bSDD preview, `etim-mc/2025`) are indexed alongside ETIM 10.0 (6,171 classes).
- **Low confidence:** candidates below `CONFIDENCE_FLOOR` (0.2) are returned with `below_floor=True`
  for the UI to grey out, never hidden.

Deviations / limitations, stated plainly:
- bSDD answers `429 Too Many Requests` (Retry-After ~4 s) after a few dozen quick calls, so the full
  feature download for 6k classes takes hours. The index is two-phase: listing data (code, name,
  parent, description) is enough for retrieval; class details (features, synonyms, IFC) are fetched
  slowly and cached. On the hot path the matcher only reads the cache; a class without cached
  details scores on text only (`attr_score=None`), as the spec prescribes for "nothing known".
- `from_glassmap()` is the **thin adapter** the spec asks to flag: glassmap's parser gives
  `product_type_en`, and a small table maps Swedish material/colour words to English.
- Numeric features on a class have no values to compare against; a numeric attribute "matches"
  when the class has the feature and the unit is compatible, and mismatches on an incompatible unit.
  Numeric tolerance (±5 %, exact for DN) applies to enumerated values such as "DN 20".
