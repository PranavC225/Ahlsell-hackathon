# Spec: ETIM access module (via bSDD)

## Goal

Build a module that maps an item extracted from a construction blueprint to
**all plausible ETIM product classes**, each with a confidence score in [0, 1]
and an explanation, so the UI can let the user choose. Recall matters more than
precision: return several ranked candidates, never a single forced answer.

The ETIM class code (e.g. `EC011343`) is the join key used later to link to
wholesaler products (Ahlsell export, if obtained, or other catalogues).

Use the project's existing stack and conventions. If none apply, default to
Python 3.12, `uv` for environments, `httpx` for HTTP, `pytest` for tests.

## Background

- **ETIM** is an open product classification standard for electrical, HVAC,
  plumbing and building products. Each *class* (e.g. "Ball valve") has typed
  *features* (properties): alphanumeric (fixed value list), logical
  (true/false), numeric (with unit), or range.
- **bSDD** (buildingSMART Data Dictionary) is a free REST API that hosts ETIM
  10.0 (status: verified) among other dictionaries, with links to IFC entities.
  No auth needed for public content.

## Verified API facts (tested 2026-11-03)

Base URL: `https://api.bsdd.buildingsmart.org/api`
ETIM dictionary URI: `https://identifier.buildingsmart.org/uri/etim/etim/10.0`

1. Text search

   `GET /TextSearch/v1?SearchText=<text>&DictionaryUris=<ETIM_URI>&Limit=<n>`

   Top-level keys: `classes`, `dictionaries`, `properties`, `totalCount`,
   `offset`, `count`. Each entry in `classes`:

   ```json
   {
     "dictionaryUri": "https://identifier.buildingsmart.org/uri/etim/etim/10.0",
     "dictionaryName": "ETIM",
     "name": "Ball valve",
     "referenceCode": "EC011343",
     "uri": "https://identifier.buildingsmart.org/uri/etim/etim/10.0/class/EC011343",
     "classType": "Class",
     "description": "A shut-off valve that uses a rotating ball to control fluid flow.",
     "parentClassName": "Flow control valves",
     "relatedIfcEntityNames": ["IfcValve"]
   }
   ```

2. Class detail with features

   `GET /Class/v1?Uri=<class uri>&IncludeClassProperties=true`

   Keys include `referenceCode`, `synonyms`, `relatedIfcEntityNames`,
   `parentClassReference`, `classProperties`. Each `classProperties` entry has
   at least `name` (e.g. "Housing material"), `propertyCode` (e.g.
   `EF001596`), `dataType` (e.g. `String`), optional units, and optional
   `allowedValues` (list of objects; the value text is expected under `value`,
   e.g. "Brass"). Verify the exact shape of `allowedValues`, numeric data types
   and unit fields against a live response before you rely on them.

3. Other endpoints worth checking in the Swagger docs
   (`https://api.bsdd.buildingsmart.org/swagger`): a paged listing of all classes
   in a dictionary (needed for the bulk index below) and `Dictionary/v1`.

Languages: ETIM in bSDD has English, German and Norwegian; **no Swedish**.
Queries must be in English (see Input below).

## Functional requirements

### R1. Client (`etim/client.py`)
- `search_classes(text: str, limit: int = 10) -> list[EtimClassSummary]`
- `get_class(uri_or_code: str) -> EtimClass` (accepts `EC011343` or full URI)
- Disk cache for all responses (SQLite or JSON files keyed by URL). ETIM 10.0
  is static, so no expiry is needed. Must work offline once warmed.
- Polite defaults: descriptive User-Agent, timeout 15 s, retry with
  exponential backoff on 429/5xx (max 3), concurrency cap of 4.

### R2. Local index (`etim/index.py`)
- One-off script `build_index` that downloads **all ETIM 10.0 classes**
  (code, name, description, parent, synonyms, IFC links, features) into a
  local store. Expect a few thousand classes; it must be resumable.
- Build an embedding index over `name + synonyms + parent + description`.
  Use whatever embedding model the project already uses. Otherwise use a
  small multilingual sentence-transformer that runs locally, so Swedish leftovers
  in the text still embed sensibly.
- At query time, candidate retrieval uses the local index (embedding top-k
  merged with bSDD text search top-k), not live calls per request.

### R3. Matcher (`etim/matcher.py`)

Input (produced by the upstream blueprint extraction step):

```python
@dataclass
class BlueprintItem:
    raw_text: str                 # original, likely Swedish, e.g. "KV DN20 mässing"
    query_en: str                 # English normalised name, e.g. "ball valve"
    attributes: dict[str, Any]    # English ETIM-style keys, e.g.
                                  # {"housing material": "brass", "nominal width (DN)": 20}
    ifc_entity: str | None = None # e.g. "IfcValve" if source is IFC/BIM
```

Output:

```python
@dataclass
class FeatureCheck:
    feature: str                  # ETIM feature name
    code: str                     # e.g. EF001596
    given: Any
    status: Literal["match", "mismatch", "unknown"]

@dataclass
class EtimCandidate:
    code: str                     # EC011343
    name: str
    parent: str | None
    ifc: list[str]
    confidence: float             # 0..1
    text_score: float
    attr_score: float | None
    checks: list[FeatureCheck]
    explanation: str              # one short human-readable sentence

def match(item: BlueprintItem, top_k: int = 10) -> list[EtimCandidate]
```

Scoring (start simple, keep weights in config):
- `text_score`: cosine similarity from the embedding index, normalised to
  0..1; boost if the bSDD text search also returned the class.
- `attr_score`: share of the item's attributes that match, counting only
  attributes the class actually has. Features the class lacks are `unknown`
  and are excluded from the denominator. If nothing is known, `attr_score =
  None` and the attribute weight goes to text instead.
  - Fixed-value features: case-insensitive match, with fuzzy/synonym
    tolerance (e.g. "brass" vs "Brass", "stainless" vs "Stainless steel").
  - Numeric features: match within a tolerance (default ±5 % or exact for DN
    sizes); convert units first.
  - Logical features: exact bool.
- IFC bonus: if `item.ifc_entity` is in the class's `relatedIfcEntityNames`,
  add a small bonus.
- Mismatch penalty: a hard mismatch on a fixed-value feature lowers the score
  but must **not** drop the candidate (the extraction may be wrong).
- `confidence = clamp(w_text * text_score + w_attr * attr_score + bonuses)`,
  default `w_text = 0.6`, `w_attr = 0.4`.
- Return the top_k candidates sorted by confidence. Never return an empty
  list if the index has any similarity > 0.

### R4. Feature-key alignment
Upstream attribute keys won't exactly match ETIM feature names. Provide
`align_attributes(attrs, etim_class) -> dict[feature_code, value]` that maps
keys to features by exact name, then normalised name, then embedding similarity
above a threshold. Unaligned attributes are reported as `unknown`, not dropped
silently.

### R5. Interface
Expose `match()` through whatever interface the project uses (function import,
FastAPI route `POST /etim/match`, or CLI). Also add a CLI for manual testing:

```
uv run python -m etim.cli "ball valve" --attr "housing material=brass" --attr "nominal width (DN)=20"
```

Print: confidence, code, name, parent, and per-feature check results.

## Non-functional
- Query latency under 300 ms with a warm local index (no network on the hot path).
- Deterministic results for the same input and index.
- No secrets required. Do not send user or blueprint data anywhere except bSDD
  search queries (only during index build or fallback).
- No emojis in code or log output.

## Tests
- Unit: scoring maths (unknown handling, numeric tolerance, mismatch penalty,
  weight redistribution when `attr_score is None`).
- Unit: attribute alignment with exact, case-variant and near-synonym keys.
- Integration (marked, skippable offline): `search_classes("ball valve")`
  includes `EC011343`; `get_class("EC011343")` has a feature named
  "Housing material" whose allowed values include "Brass".
- Golden set: a small fixture of 10-20 realistic blueprint items (pipes,
  valves, fittings, cable, sockets, luminaires, radiators) with the expected
  ETIM class in the top 3. Report top-1 and top-3 hit rate.

## Out of scope (for now)
- Mapping ETIM classes to Ahlsell SKUs (separate module; will join on ETIM
  class code plus RSK/E-number where available).
- Scraping any wholesaler site.
- Translating Swedish to English (done upstream by the extraction LLM). If the
  upstream step doesn't yet provide `query_en`, add a thin adapter and flag it.

## Open questions to raise with the team, not decide alone
- Embedding model choice if the project has none yet.
- Whether to also index ETIM Modelling Classes (preview in bSDD) for
  IFC-sourced items.
- Whether candidates below some confidence floor (e.g. 0.2) should be hidden
  in the UI or shown greyed out.

## Delivery order
1. Client + cache, with integration test passing.
2. Bulk index build.
3. Matcher with scoring + unit tests.
4. Attribute alignment.
5. CLI / API route + golden-set report.
