# TakeOff — blueprint → order-ready Bill of Materials

Solution for the **Ahlsell × Microsoft AI Blueprint Hackathon** ("turn blueprints into business
opportunities"). It reads a multi-discipline construction drawing package the way an estimator does
and produces a room-by-room, defensible, order-ready BOM with full traceability back to the sheets,
plus a sign-off UI for the sales rep.

```
document package ──► triage ──► extraction ──► association ──► calibration ──► catalog mapping ──► BOM
 (A/VS/EL/RB/F)      which      symbols,       labels→symbols   mm/px from      bundles, attribute   room-by-room,
                     pages      labels, dims,  symbols→rooms    dimension       scoring, "eller      evidence, ERP
                     matter     runs, notes    dims→values      consensus,      likvärdig"           order, packing
                                (Claude        (deterministic,  outlier         substitutions        lists, sign-off
                                 vision)        auditable)       rejection
```

## Quick start

```bash
uv sync --extra dev
uv run takeoff gen                                   # synthetic sample package + ground truth
uv run takeoff run data/packages/blasippan-lgh1201   # pipeline → out/bom.json, bom.csv, erp_order.json
uv run takeoff eval data/packages/blasippan-lgh1201  # score vs ground truth
uv run takeoff serve                                 # review UI on http://127.0.0.1:8000
uv run pytest
```

Set `ANTHROPIC_API_KEY` to run triage and extraction with Claude vision (`claude-opus-5-5` by
default, override with `TAKEOFF_MODEL`). Without credentials the pipeline runs in **reference
mode**: triage and extraction come from the ground-truth sidecars the generator writes, and every
downstream stage (association, calibration, catalog mapping, reconciliation, BOM, UI) runs for real.
That keeps the demo deterministic and lets the deterministic stages be tested in isolation.

## What the capability layer does

| Hackathon challenge                       | Where                                            | How                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| ----------------------------------------- | ------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Triage of multi-discipline packages       | `takeoff/triage.py`                            | Classifies every page (architectural / plumbing / electrical / HVAC / room schedule / other) from the title block, drops irrelevant sheets (the F-401 facade), finds the room schedule.                                                                                                                                                                                                                                                                                |
| Room-spec reconciliation                  | `takeoff/reconcile.py`                         | Parses the rumsbeskrivning, counts fixtures per room on the drawings, reports *missing on drawing*, *more than specified*, *not in schedule*. Schedule-only items become low-confidence placeholder BOM lines.                                                                                                                                                                                                                                                   |
| Symbol detection + floating-label binding | `takeoff/extract.py`, `takeoff/associate.py` | Claude returns raw geometry only (symbols, tags, leader endpoints). Binding is deterministic: leader-line endpoint beats proximity, label prefix (`WC-`, `GB-`, `RAD-`) must agree with symbol type, global greedy assignment so two tags can't claim one fixture. Every binding carries a reason string shown in the UI.                                                                                                                                        |
| Scale calibration + unannotated runs      | `takeoff/calibrate.py`                         | Each dimension string is one mm/px sample; median consensus with 6 % outlier rejection, cross-checked against the scale bar and sibling sheets. Pipe/cable polylines that are never dimensioned are measured, split by room, given a waste factor and rounded to stock units; bends become fittings.                                                                                                                                                                   |
| Catalog mapping + "or equivalent"         | `takeoff/catalog.py`, `data/catalog.json`    | Symbols expand through bundles (a WC needs a fixing kit, connector and stop valve). Attributes read off the drawing (`600x1000`, `IP44`, `200 L`) and spec notes (brand, model, `typ 21`) score candidates. If the specified article is out of stock and the spec says *eller likvärdig*, the best in-stock article that preserves the specified article's hard attributes is substituted, with the differences listed. No substitution without permission. |
| Traceability                              | `takeoff/bom.py`, `app/`                     | Every line keeps evidence (page, symbol bbox or run polyline, binding reason). The viewer highlights it; the ERP export carries the references.                                                                                                                                                                                                                                                                                                                        |

## The sample package (and its traps)

`tools-mvp/gen_sample.py` renders a five-sheet package for a Swedish apartment (A-101 architect plan,
VS-201 plumbing/heating, EL-301 electrical, RB-001 room schedule as text and image, F-401 facade)
with ground truth. It contains deliberate problems the pipeline must handle:

* a mistyped dimension (`4 800` written over a 4 200 mm span) → rejected by calibration, shown in red
* floating labels placed nearer the wrong fixture (GB-1 beside the shower, GB-2 beside the washing machine) → resolved via leader lines
* 31 undimensioned pipe/cable runs → measured to within 1 %
* `Gustavsberg Nautic 1500 eller likvärdig` while that article is out of stock → substituted with a floor-standing equivalent, not the wall-hung one
* the schedule lists a radiator the laundry drawing lacks; the kitchen drawing has four sockets where the schedule says three → both flagged

In reference mode the evaluation is exact (precision/recall 1.0, 39/39 labels bound, 0 % scale
error); with Claude vision `takeoff eval` reports the real detector numbers against the same truth.

## App layer

`uv run takeoff serve` opens a reviewer tool:

* sheet viewer with toggleable overlays (rooms with computed area, symbols coloured by binding
  status, label→symbol links, runs by system, rejected dimensions)
* BOM grouped by room with confidence bars, substitution badges, approve/reject per line and a
  running approved total
* "Why this article": the match reasons, the originally specified article, alternatives with
  attribute differences, and evidence links that jump to the sheet
* click a fixture or a run on the sheet to filter the BOM to the lines it generated
* offers tab: upsell suggestions derived from the blueprint (`takeoff/suggest.py`): towel radiator for wet rooms without one, thermostatic mixer upgrade, larger water heater when many rooms draw hot water, IP44 sockets in wet rooms, change orders for fixtures drawn but not scheduled
* discrepancies tab, scale & triage tab, pipeline log
* exports: CSV and an ERP order payload (`/api/export/<pkg>.json`) with room-by-room packing lists,
  optionally approved lines only; `POST /api/upload` accepts a new package

## Layout

```
takeoff/      pipeline package (models, llm, triage, extract, associate, calibrate, catalog, reconcile, bom, suggest, evaluate, pipeline, cli)
app/          FastAPI server + single-file review UI
tools-mvp/    synthetic package generator
data/         demo catalog (fictional SKUs/prices) and packages
tests/        21 tests covering every stage on the sample package
```

## Known limits / next steps

* Claude vision calls are implemented against the current SDK (`messages.parse` with a strict
  schema) but were not exercised in this environment (no credentials). Expect to tune the
  extraction prompt and add a second pass that crops each room at higher resolution for dense sheets.
* The catalog is a 62-article demo. Plugging in Ahlsell's real article master would replace
  `data/catalog.json` and the attribute keys in `catalog.py`.
* Run allocation to rooms is geometric; vertical risers and wall-chased runs would need an
  installation-height heuristic.
* Schedules in PDF/table form need the vision path (`parse_room_schedule` already supports images).

## Credit guardrail

The team shares one model budget (OpenRouter, BoM API), so nothing spends it without a human yes:

* **In code** (`takeoff/spend.py`): building a paid client or sending a paid request goes through
  `spend.approve()`. In a terminal it shows service, purpose and estimate and waits for `yes`;
  anywhere else (the web server, CI, Claude Code) it refuses and the pipeline falls back to
  reference mode. Approve one non-interactive run with `TAKEOFF_APPROVE_SPEND=yes takeoff ...`
  (per command; never `export` it). Every decision is logged to `.takeoff/spend-ledger.jsonl`.
* **In Claude Code** (`.claude/settings.json` → `.claude/hooks/guard-paid.sh`): any shell command
  touching a paid endpoint, a credit key, the approval switch or `hello-world.sh` triggers a
  permission prompt, in every permission mode. The hook fails closed.

New code that calls OpenRouter or the BoM API must call `spend.approve()` before the request.
