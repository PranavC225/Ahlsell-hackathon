# Execution plan: Challenge 4, catalog mapping (team glass)

**Reader:** an AI coding agent (or engineer) executing this plan step by step in the team
Codespace `/workspaces/ahl-team-glass`. Each step has Inputs, Actions, Outputs and a
**Done when** check. Do not skip a Done-when check. Do the steps in order unless a step says it
can run in parallel.

**Hack day:** Tue 3 Nov 2026, 08:30 to 17:00. A 5-minute video is due in the afternoon. The
time boxes below assume a 08:30 start; if you start later, cut from the bottom (S9, S10
stretch items) and never from S1, S5 or S6.

---

## 0. What we are proving

**Challenge 4 (from the capability brief):** map each requirement in a tender document to an
orderable Ahlsell article. A strong result:

1. **Finds the article** from a supplier, Ahlsell or competitor article number, a brand, or
   free text only.
2. **Proposes defensible equivalents** where another brand is named, preferring Ahlsell's
   own brands (*A-Collection*, *Basic*), with function, dimensions, standards and
   compatibility lined up, not category alone.
3. **Says why:** every choice carries reasoning a specialist can accept or reject quickly.
4. **Knows when it doesn't know:** weak matches are flagged.

The jury scores one question: *How valuable did you find the team's solution and the insights
generated?* One bullet done well and **measured** beats all of them done loosely. A
measured failure is a valid result.

**Our pitch:** a small, company-specific language model ("smolLM") for Ahlsell, starting with
catalog mapping. The proof we can give in one day is not "we trained a small model that beats
GPT"; it is:

> Catalog mapping decomposes into steps. We measured, on real tender lines with the
> specialist's own answers, which steps a small model does as well as a frontier model, and
> which steps fail because of missing *data* rather than missing *intelligence*. That tells
> Ahlsell what a smolLM must be trained on and where it pays off.

Every step below produces evidence for that sentence.

**Answer one of Ahlsell's open questions with numbers:** *Is "or equivalent" a search, a
reasoning or a data problem?* Step S8 classifies every failure into exactly those three
buckets.

---

## 1. Facts already verified in this repo (do not re-derive)

- **Ground truth exists:** `project-*/reference-quote.csv`. Columns `section, drawing_ref,
  position, article_no, description, unit, quantity, line_type, specialist_note`.
  Line types across the four quotes: 150 `item` (some marked `item (non-stock)` with blank
  `article_no`), 10 `alternative to pos N`, 7 `suggestion`, 3 `equivalent (likvärdig)`,
  3 `service`.
- **Project 3 (hospital) is the best gold source.** Its drawings' product tables carry the PTS
  code, a brand plus designation and often a foreign article number, e.g.
  `382-21 HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988113, METALL VIT ARTIKELNR: 22007992`.
  The quote's `drawing_ref` carries the same PTS code (`382-21` maps to
  `4029743401 HANDDUKSSKÅP M LÅS KATRIN 988113 VIT METALL` and `496434 ... KATRIN ROSTFRI
  988366`). `pdftotext -layout` extracts this text cleanly.
- **Project 4 (health centre):** the room description (`rumsbeskrivning.pdf`) uses codes
  (`KL1`..`KL5`, `H1`..`H3`) and item numbers; the quote's `drawing_ref` holds the same codes
  and numbers. Text is extractable with `pdftotext`. Contains "eller likvärdigt" phrases.
  KL lines in the quote are `item (non-stock)` with no article number: these are natural
  **"should abstain or flag as special order"** test cases.
- **Project 1 (residential):** quote has explicit alternatives (`alternative to pos 65` etc.),
  own-brand swaps (`GBG SQUARE` vs `VIVO ... A-COLL`) and `equivalent (likvärdig)` lines.
  No `drawing_ref`; join requirement text to quote lines by product type and section
  (house). Room descriptions are `H02-02-...pdf`, `H10-02-...pdf`; the annotated one shows
  what the specialist highlighted.
- **Project 2 (school):** brands and types in `rambeskrivning.pdf` chapter 46.B; quote lines
  are mostly quantity 1; has `suggestion` lines like "specified S1 is discontinued".
  `packing-protocol-example.xlsx` sheet `Indata-Mängd` has 469 quoted articles with five
  technical description lines and a unit: **use it as extra product data**.
- **Environment:** 4 CPUs, 15 GB RAM, **no GPU**. `pandas` and `pdftotext` are installed;
  `openpyxl`, `openai`, `azure-*` packages are not (install in S0).
- **Env vars present:** `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `AHL_BOM_KEY`.
  **Not present:** `AZURE_SEARCH_KEY`, `AZURE_DOCUMENT_INTELLIGENCE_KEY`, `AZURE_SEARCH_ENDPOINT`.
  The organisers' web page mentions those keys and a host `ahl-search.search.windows.net`
  with index `catalog`, but the repo README and `hello-world.sh` use
  **`https://ahl-catalog.search.windows.net`, index `articles`, with Entra sign-in
  (`az login`, bearer token for resource `https://search.azure.com`)**. Treat the README as
  authoritative and verify in S0.
- **Models via OpenRouter:** `gpt-5.4-nano`, `gpt-5.4-mini`, `gpt-5.4`, `gpt-5.5`,
  `gpt-6.1-sol`, `gpt-6-astra`, `text-embedding-3-large`. **$50 total budget.** Check the
  exact OpenRouter model slugs with `GET $OPENROUTER_BASE_URL/models` before use.
- `quoteproof/` in the repo contains only `__pycache__` and an SQLite file, no source. Do not
  depend on it.

---

## 2. Ground rules (apply to every step)

1. **Never write keys or tokens to files, logs or git.** Read them from env at runtime.
2. **Prefix everything created on shared Azure services with `glass-`** (e.g. index
   `glass-articles-ext`).
3. **Budget:** cache every LLM and embedding call on disk (key = hash of model + prompt).
   Log spend per step to `out/costs.jsonl`. Stop and report if total spend passes $35.
   Default to `gpt-5.4-mini`; use `gpt-5.5` or above only where a step says so.
4. **No leakage:** the gold `article_no` and quote `description` must never appear in a prompt
   or in a query built by the pipeline. The pipeline sees only the requirement text and the
   catalog. Enforce with a unit test in S6.
5. **Use the material for the hackathon only. Do not try to identify the real projects.**
6. **Commit after each step** on a branch `glass/catalog-mapping` (not `main`), message
   `S<n>: <what>`.

---

## 3. Repository layout to create

```
glassmap/
  __init__.py
  config.py          endpoints, model names, paths, budget guard
  llm.py             OpenRouter client with disk cache + cost logging
  catalog.py         Azure AI Search client (Entra token), local catalog cache
  extract/
    p3_hospital.py   requirement rows from project 3 product tables
    p4_health.py     requirement rows from project 4 room description
    p1_residential.py
    p2_school.py
  parse.py           requirement text -> structured attributes (S3)
  retrieve.py        candidate generation, multi-route (S4)
  judge.py           attribute comparison, decision, reasoning (S5)
  confidence.py      evidence-based confidence score (S5)
  evaluate.py        metrics and reports (S6)
  smol/              small-model experiments (S7)
data/
  gold/gold.jsonl    the evaluation set (S1)
  catalog/           cached catalog docs, extra product data (S2)
out/                 run outputs, reports, costs (git-ignored except reports)
tests/
ui/                  the review page (S9)
```

---

## 4. Steps

### S0. Environment and access check (08:30, 20 min)

**Actions**
1. `pip install openai openpyxl azure-identity azure-search-documents rapidfuzz pymupdf`
2. Confirm `az account show` succeeds. If not, ask the human to run
   `az login --tenant 2029bfe1-6e65-4f30-a0bb-703d2772f496` (interactive; do not attempt it
   yourself).
3. Run `./hello-world.sh`; all five checks should pass.
4. With `DefaultAzureCredential`, call `GET https://ahl-catalog.search.windows.net/indexes/articles?api-version=2024-07-01`
   and record the real field list (names, types, which are searchable/filterable/vector).
   Then run `POST .../indexes/articles/docs/search` with `{"search":"*","count":true,"top":3}`
   and record the document count and three sample docs.
5. If step 4 fails, try `ahl-search.search.windows.net` index `catalog` the same way. Write
   which one works into `glassmap/config.py`.
6. `GET $OPENROUTER_BASE_URL/models` and record exact slugs of the models listed in section 1.
   Send one 10-token chat request to `gpt-5.4-nano` and one embedding request.

**Outputs:** `out/s0_env.md` (field list, doc count, sample docs, model slugs, which endpoint
works).

**Done when:** a keyword search for `SPEGEL SÄKERHETSFOLIE` returns at least one hit and you
know whether the index has a vector field and what its dimension is.

---

### S1. Build the gold evaluation set (08:50, 90 min) — the most important step

Each gold row is one **requirement** (what the tender document says) paired with what the
specialist quoted.

**Schema (`data/gold/gold.jsonl`, one JSON object per line):**

```json
{
  "id": "p3-382-21",
  "project": "p3",
  "source_doc": "project-3-hospital/drawings/A-46-4-0050502-201.pdf",
  "source_page": 1,
  "requirement_text": "HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988113, METALL VIT ARTIKELNR: 22007992",
  "context": "PTS 382-21, setting-out drawing, room type ...",
  "route": ["brand_designation", "foreign_article_no"],
  "or_equivalent": false,
  "gold_articles": ["4029743401"],
  "acceptable_articles": ["496434"],
  "gold_line_type": "item",
  "expect_special_order": false,
  "specialist_note": ""
}
```

- `route` labels (one or more): `ahlsell_article_no`, `supplier_article_no`,
  `foreign_article_no` (a number that is neither, e.g. another wholesaler's), `brand_designation`,
  `brand_only`, `free_text`.
- `gold_articles`: the quoted `item`/`suggestion`/`equivalent` article(s) for that requirement.
- `acceptable_articles`: `alternative to pos N` lines for the same position, plus other
  articles the specialist quoted for the same code.
- `expect_special_order: true` when the quote line is `item (non-stock)` with blank
  `article_no`. The correct system behaviour is to flag, not to invent an article.
- Exclude `service` lines.

**Actions, in this order (stop adding projects when time runs out; P3 + P4 is enough):**
1. **P3:** `pdftotext -layout` every `project-3-hospital/drawings/*.pdf`. Regex for
   `^\s*(3\d\d-\d+)\s+(.+)` inside product-table regions; merge continuation lines (e.g.
   `ARTIKELNR:` on the next line). Deduplicate by PTS code across sheets, keeping the longest
   text. Join to `reference-quote.csv` on `drawing_ref`. Open two sheets as images
   (`pdftoppm -r 80 -png`) and check the regex output by eye.
2. **P4:** `pdftotext -layout project-4-health-centre/rumsbeskrivning.pdf`. Extract the
   numbered item descriptions and the KL/H type descriptions (page 11 has shelving types).
   Join to the quote on `drawing_ref` (item numbers `1`..`29`, `9A`, `KL1`..`KL5`).
   Lines with empty `drawing_ref` (curtain rail, angle bracket) are joined by hand if their
   requirement text can be found, otherwise skipped and listed in the report.
3. **P1:** extract fittings requirements from both room descriptions (search for product
   words: `hatthylla`, `spegel`, `duschvägg`, `handdukskrok`, `toalettpappershållare`,
   `postbox`, `inspektionslucka`, `likvärdig`). Join to quote lines by product type and house.
   This is a manual-assist join: use `gpt-5.4-mini` to propose the pairing, then a human or
   a second careful pass verifies each pair. Mark rows `"join": "llm_proposed"` vs
   `"verified"`.
4. **P2 (optional):** chapter 46.B of `rambeskrivning.pdf`, same approach as P1.
5. Load `packing-protocol-example.xlsx` sheet `Indata-Mängd` into
   `data/catalog/indata_mangd.jsonl` (article number, five description lines, unit). This is
   product data, not gold.

**Outputs:** `data/gold/gold.jsonl`, `out/s1_gold_report.md` (row counts per project, per
route, per line type, number of special-order rows, rows skipped and why).

**Done when:** at least **40 gold rows** with at least 15 from P3, every row has
`requirement_text` taken from a document (not from the quote), and 10 random rows were checked
against the PDF by eye. Record the check in the report.

---

### S2. Catalog layer and leakage audit (10:20, 30 min; can run in parallel with S1)

**Actions**
1. Implement `catalog.py`: `get_by_article_no(no)`, `keyword(q, top, filter)`,
   `hybrid(q, vector, top, filter)` against the index found in S0. Cache all responses.
2. **Coverage audit:** for every distinct `article_no` in all four quotes, call
   `get_by_article_no`. Report how many are in the index. The README calls the index "a
   read-only index of the cases' articles"; if it holds only the quoted articles, retrieval
   is artificially easy. **Measure the index size and say so in the final results.** If it
   is small (under ~5,000 docs), also report results with distractors: add the
   `Indata-Mängd` articles and any other team-buildable data as a separate local index and
   evaluate against the union.
3. **Own-brand flag:** define `is_own_brand(doc)` = brand field or name contains
   `A-COLLECTION`, `A-COLL`, `BASIC` (case-insensitive). Report how many catalog docs are
   own-brand.
4. **Foreign-number lookup:** test whether numbers like `988113`, `22007992`, `748100` are
   findable by keyword in name/description fields (supplier designations often live in the
   article name, e.g. `KATRIN 988113`).

**Outputs:** `out/s2_catalog_audit.md` (index size, gold coverage %, own-brand count,
foreign-number findability).

**Done when:** you can state in one sentence how big the search space is and what share of
gold articles are in it.

---

### S3. Requirement parser (10:50, 40 min)

Turn free requirement text into a structured record. This is the first step the smolLM
experiment (S7) will try to replace.

**Schema (`parse.py` output):**
```json
{
  "product_type": "pappershanddukshållare",
  "product_type_en": "paper towel dispenser",
  "brand": "Katrin",
  "designation": "988113",
  "article_numbers": [{"value": "22007992", "kind": "unknown"}],
  "dimensions_mm": {"width": null, "height": null, "depth": null, "length": null},
  "material": "metall",
  "colour": "vit",
  "finish": null,
  "standards": [],
  "mounting": null,
  "or_equivalent": false,
  "other_constraints": ["med lås"]
}
```

**Actions**
1. Regex layer first (deterministic, free): article-number-like tokens (6 to 10 digits,
   optional letter suffix), dimensions (`450X600`, `H900 B300`, `1200 MM`, `L715`),
   `eller likvärdig(t)`/`likv.`, known material/colour words (`rostfri`, `RFR`, `krom`,
   `vit`, `svart`, `alu`).
2. LLM layer (`gpt-5.4-mini`, JSON schema / structured output, temperature 0) fills the rest
   and normalises the product type to a Swedish lemma plus English.
3. Merge: regex wins for numbers and dimensions; LLM wins for product type and brand.

**Done when:** on 15 hand-checked gold rows, brand and product type are right in at least 13
and every article number in the text is captured.

---

### S4. Candidate generation, multi-route (11:30, 40 min)

Mirror the five routes the specialists use. Run all that apply, take the union, keep
provenance (which route found each candidate).

1. **Exact number route:** each extracted article number → `get_by_article_no`; also keyword
   search the number as text (catches supplier designations inside names).
2. **Brand + designation route:** keyword `"<brand> <designation>"`, and `"<designation>"` alone.
3. **Type + attributes route:** keyword with product type + dimensions + material.
4. **Semantic route:** hybrid search with the `text-embedding-3-large` embedding of the
   normalised requirement (if the index has vectors; otherwise embed catalog docs locally
   and cache).
5. **Own-brand route:** the semantic query again, filtered to own-brand docs (or post-filtered
   if the field is not filterable), so an A-Collection/Basic option is always considered.

Return the top 20 deduplicated candidates with `routes_hit` per candidate.

**Done when:** **recall@20** (any gold or acceptable article in the 20) is measured on the
whole gold set (excluding special-order rows) and written to `out/s4_recall.md` with a per-route
breakdown. If recall@20 < 80 %, look at the misses before moving on: misses here are
**search problems**, record them for S8.

---

### S5. Judge, reasoning and confidence (12:10, 60 min including lunch)

For each requirement, given the parsed record and up to 10 candidates (top by a simple
fused rank), decide.

**Judge prompt (`gpt-5.4` by default; compare `gpt-5.5` in S6):** for each candidate, produce
an attribute table: product type, brand, designation, each dimension, material, colour,
standards, compatibility (e.g. "fits D-rod 19 to 25 mm", "4 mm glass"). Each cell is
`match | mismatch | unknown`, with the catalog text that supports it. Then output:

```json
{
  "decision": "exact | equivalent | own_brand_equivalent | special_order | no_match",
  "article_no": "4029743401",
  "own_brand_alternative": "…or null",
  "reasoning": "≤ 2 sentences a specialist can check",
  "attribute_table": [...],
  "missing_info": ["mounting height not stated"]
}
```

**Business rule:** when the requirement names a non-Ahlsell brand and an own-brand candidate
matches on function and every stated dimension, return both: the named-brand match as
`article_no` and the own-brand one as `own_brand_alternative` (this mirrors how the
specialist writes `alternative to pos N`).

**Confidence (`confidence.py`) must not be the model's self-reported number.** Compute it from
evidence:
- +0.4 if an extracted article number or brand+designation matched exactly
- + share of stated attributes that are `match` (0 to 0.4)
- −0.2 per `mismatch` on a stated dimension or function
- +0.1 if the top candidate was found by 2 or more routes
- − margin penalty if the second candidate's attribute score is within 10 % of the first

Map to three bands: **green** ≥ 0.75 (auto-accept candidate), **amber** 0.45 to 0.75 (review),
**red** < 0.45 or `special_order`/`no_match` (specialist decides). Tune the thresholds on P4
only, then report them frozen on P3/P1 (avoid tuning on the test set).

**Done when:** the full pipeline runs end to end on all gold rows and writes
`out/run_<model>_<timestamp>.jsonl`, cost under $5 for one full run.

---

### S6. Evaluation (13:10, 45 min) — the numbers for the video

`evaluate.py` reads a run file and `gold.jsonl` and writes `out/report_<run>.md` plus a CSV.

**Metrics (report overall, per project, per route, per `or_equivalent`):**
1. **Top-1 accuracy:** chosen `article_no` ∈ gold ∪ acceptable.
2. **Strict top-1:** chosen ∈ gold only.
3. **Recall@5 / @20** of candidate generation.
4. **Own-brand rate:** on rows where the specialist quoted an own-brand article or alternative,
   share where we proposed an own-brand article.
5. **Special-order handling:** on `expect_special_order` rows, share flagged red/`special_order`
   instead of a confident wrong article.
6. **Calibration:** accuracy within each band (green should be ≥ 95 % correct), and a
   precision-vs-coverage curve (sort by confidence; plot accuracy of the top x %). **The
   headline number: "X % of lines can be auto-accepted at Y % precision".**
7. **Cost and latency** per line.

**Baselines (all evaluated on the same gold rows):**
- **B0 naive:** keyword search with the raw requirement text, take top 1.
- **B1 embedding only:** hybrid search, take top 1.
- **B2 full pipeline with `gpt-5.4-nano`** as judge.
- **B3 full pipeline with `gpt-5.4`.**
- **B4 full pipeline with `gpt-5.5`** (only if budget allows).

**Leakage test (`tests/test_no_leakage.py`):** assert no prompt or search query logged during
a run contains any gold `article_no` that was not present in the requirement text itself.

**Done when:** one table with B0 to B3 on the same rows, calibration bands, and the headline
number exist in `out/report_final.md`.

---

### S7. smolLM evidence (13:55, 75 min) — the pitch proof

Goal: show *which steps* a small model can own, and that its weakness is data, not reasoning.
Pick the experiments in this order; stop when time runs out.

**7a. Small vs large on each step (cheap, required).** Re-run S3 (parser) and S5 (judge)
with `gpt-5.4-nano` vs `gpt-5.4`/`gpt-5.5`, holding everything else fixed. Report the per-step
accuracy gap. Expected story: the parser gap is small, the judge gap is larger on
`or_equivalent` rows.

**7b. A real open small model on the parser step (required if 7a runs).** On CPU with
`llama.cpp` (`pip install llama-cpp-python`) load a quantised GGUF of
`HuggingFaceTB/SmolLM2-1.7B-Instruct` (Q4_K_M, about 1 GB) or `Qwen2.5-1.5B-Instruct` if
SmolLM2 fails JSON output. Use a JSON grammar to force the S3 schema. Run it on all gold
requirement texts. Report field-level accuracy vs the `gpt-5.4-mini` parser and the
tokens/second on 4 CPUs. This is the concrete "runs on a laptop, no data leaves Ahlsell"
point.

**7c. Distillation data, not training (required).** Show that the training data for a
company smolLM can be generated: from catalog docs, have `gpt-5.4-mini` write 3 realistic
tender-style requirement texts per article (with and without brand, with "eller likvärdigt",
with a dimension only), for ~300 articles excluding every gold article. Save as
`data/synthetic/pairs.jsonl`. Report cost per 1,000 pairs. This is the dataset a smolLM would
be fine-tuned on; the jury needs to see that it is cheap and correct to make. Hand-check 20.

**7d. Fine-tune (stretch, only with a GPU).** There is no GPU in the Codespace. If a team
member has Colab/Kaggle GPU access, LoRA-fine-tune `SmolLM2-360M-Instruct` on `pairs.jsonl`
for the parser or a pairwise "does candidate satisfy requirement" classifier, and evaluate on
gold P3. If not, do not attempt CPU training; state it as the next step in the pitch.

**Output:** `out/s7_smol.md` with a table: step × model → accuracy, cost/line, latency, and
whether it runs locally.

**Done when:** the table has at least the parser row for one open small model and the judge
row for nano vs a large model.

---

### S8. Error analysis: search, reasoning or data? (15:10, 30 min)

For every wrong or red row in the best run, assign exactly one cause:

- **Search problem:** the right article was not in the candidates (S4 recall miss).
- **Reasoning problem:** the right article was in the candidates and the catalog text held
  the information needed, but the judge picked wrong.
- **Data problem:** the catalog text lacks the attribute needed to decide (no dimension, no
  standard, no compatibility info), or the article is not in the catalog, or the requirement
  itself is ambiguous.

Have `gpt-5.4` propose the label with evidence, then a human confirms each. Produce counts
overall and for `or_equivalent` rows, and 3 concrete examples per bucket with the requirement
text, our answer, the specialist's answer and the missing attribute.

**Output:** `out/s8_failure_taxonomy.md`. This is the direct, argued answer to Ahlsell's open
question and feeds the smolLM pitch: if "data" dominates, the product is a catalog
enrichment plus a small model, not a bigger model.

---

### S9. Review page (parallel with S7/S8 by a second person or agent, 60 min)

A single static HTML page in `ui/` generated from the best run file (no server needed):

- One row per requirement: requirement text, source sheet/page, chosen article, own-brand
  alternative, confidence band colour, two-sentence reasoning.
- Expand a row to see the attribute table (match/mismatch/unknown with catalog evidence) and
  the other top candidates.
- Accept / reject / pick-other buttons that write to `localStorage` and can export a CSV in the
  reference-quote column format (`position, drawing_ref, article_no, description, unit,
  quantity, line_type, specialist_note`).
- A top bar with the headline metrics from S6.

**Done when:** the page opens in the Codespace port preview and shows all gold rows from one
run.

---

### S10. Video and pitch (15:40, 60 min)

5-minute video structure:

1. **0:00 to 0:30, the problem:** a specialist maps tender text such as
   `KATRIN 988113 … ARTIKELNR 22007992` to an Ahlsell article, for hundreds of lines, and must
   offer an own-brand equivalent whenever another brand is named.
2. **0:30 to 2:00, the demo:** the review page. Show one green exact match, one own-brand
   equivalent with its attribute table, one red special-order flag (a KL hook rail).
3. **2:00 to 3:15, the numbers:** baselines table; headline "X % of lines auto-accepted at
   Y % precision"; recall@20; special-order handling. State the catalog size from S2
   honestly.
4. **3:15 to 4:15, the insight:** the search/reasoning/data split from S8 and what it means
   for "or equivalent".
5. **4:15 to 5:00, the smolLM pitch:** the per-step table from S7. A small company model can
   own parsing (runs locally, measured), the judge needs better catalog attributes more than a
   bigger model; the synthetic training data costs $N per 1,000 pairs. Next: fine-tune on
   Ahlsell's full catalog and specialists' accept/reject clicks from the review page.

Write the script into `out/video_script.md`. Every number in the script must come from a
report file; cite the file next to each number.

---

## 5. Cut list if late

Cut in this order: S9 polish → 7d → 7c → P1/P2 in S1 → B4 baseline. **Never cut** S1 (P3+P4),
S5 confidence, S6 metrics, S8 taxonomy: without them there is no measured result.

## 6. Final deliverables checklist

- [ ] `data/gold/gold.jsonl` and `out/s1_gold_report.md`
- [ ] `out/s2_catalog_audit.md` (index size, coverage, own-brand count)
- [ ] `out/report_final.md` with B0 to B3, calibration bands, headline number
- [ ] `out/s7_smol.md` per-step small-vs-large table
- [ ] `out/s8_failure_taxonomy.md` search/reasoning/data counts with examples
- [ ] `ui/index.html` review page
- [ ] `out/video_script.md`, every number cited to a report
- [ ] Total spend in `out/costs.jsonl` under $40; no secrets in git (`git grep -nE 'sk-|Bearer '`
      returns nothing)
