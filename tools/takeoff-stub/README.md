# takeoff-stub: "dum mängdning"

A deliberately naive take-off for the Ahlsell & Microsoft AI Blueprint Hackathon. Teams test
against it, demo with it, and beat it. It reads each drawing's text layer, finds the marks that
stand for items and counts them. It uses no vision, no scale and no room logic.

## How it works

1. **Classifies each sheet by its drawing number**, from the file name or else the title block.
   Discipline 46 sheets ending `-001` (Project 3's style, `A-46-4-0050002-001`) are the **legend**:
   each code once, with its specification and the architect's article number. Other discipline 40
   and 46 sheets are **plans** (`A-46-4-0050502-201`, `A-40-1-1091`, `A-46-4-02`), and their
   marks are counted. Everything else (a room-description document, discipline 44) is ignored.
2. **Counts two kinds of mark on the plans**, per sheet:
   - **designation codes** such as `382-21` (Project 3), joined with the legend's specification;
   - **type marks** such as `H1` or `KL3` (Project 4), which name a kind of item.
3. **Scores the result against a reference Bill of Materials** if you give it one: a CSV with
   `designation` and `quantity` columns, such as one derived from a quote. A reference line naming
   several codes (`381-3/381-2`) is compared with the sum of their counts.
4. **Returns the drawings annotated** if asked: each counted mark boxed on its sheet, red for codes
   and blue for type marks, drawn into the page and also added as a Square markup carrying the
   designation (which Bluebeam and other review tools list).

## Run it

Needs `pdftotext` (poppler: `brew install poppler`, `apt install poppler-utils`).

### Verified local setup

Install stable Rust with Cargo from [rustup.rs](https://rustup.rs), Python 3, and Poppler.
On Ubuntu, the PDF dependency is `sudo apt-get install -y poppler-utils`.
After installing Rust, open a new terminal or run `source "$HOME/.cargo/env"`.

From the repository root:

```bash
bash tools/takeoff-stub/scripts/check.sh
```

This builds the release binary using `Cargo.lock`, runs Cargo tests and 22 Python checks
(including real PDFs, annotated exports, API health, JSON, ZIP, and invalid uploads), then
writes scored hospital and health-centre baselines to `tools/takeoff-stub/target/baseline/`.
The API test uses a temporary local server and shuts it down afterwards. These checks require
no API keys, Azure login, or model calls. Generated files and build caches are git-ignored.

The supplied quotes use `drawing_ref`, while the scorer requires `designation`.
`scripts/prepare_reference.py` bridges those formats: it includes `item` and
`item (non-stock)`, skips alternatives, suggestions, services and blank references,
aggregates duplicates exactly, and preserves combined codes such as `381-3/381-2`.
It fails explicitly on invalid selected quantities or missing columns.

```bash
python3 tools/takeoff-stub/scripts/prepare_reference.py \
    project-3-hospital/reference-quote.csv > /tmp/hospital-reference.csv
tools/takeoff-stub/target/release/takeoff-stub run \
    project-3-hospital/drawings/*.pdf --score /tmp/hospital-reference.csv
```

The hospital check reproduces 16 quoted designations, 286 quoted units, 195 counted
and absolute error 103. The converter preserves quote units without converting packs or
area to pieces: the health-centre reference's nonblank designations total **822.04 across
mixed units**, not the older 815-unit figure below. Do not interpret that mixed-unit sum
as a physical item count. The health-centre smoke test checks the documented H1/H2/H3
counts and limitation notes instead. Projects 1 and 2 lack `drawing_ref` and cannot use
this converter without an explicit mapping.

Existing Rust source has pre-existing `cargo fmt --check` differences and a strict
Clippy `type_complexity` warning in `src/main.rs`; this setup does not reformat or
change the starter's extraction behavior.

### Coding-model comparison (2026-10-26)

All six models allowed by this workspace received the same standalone OpenRouter coding
request to implement the quote converter, at low reasoning effort, temperature 0, and a
5,000-token output limit. Generated scripts were inspected and checked locally against
the same 18 tests, including the actual hospital and health-centre quotes. Only synthetic
utility requirements were sent to the models, not PDFs, quote contents, or credentials.

| Model | Passed | Generation time | Upstream inference cost (USD) |
|---|---:|---:|---:|
| GPT-5.4 Nano | 17/18 | 12.60 s | $0.00229 |
| GPT-5.4 Mini | 16/18 | 7.41 s | $0.00642 |
| **GPT-6.1 Sol** | **18/18** | **24.04 s** | **$0.01295** |
| GPT-5.4 | 17/18 | 17.88 s | $0.02054 |
| GPT-5.5 | 17/18 | 12.37 s | $0.04102 |
| GPT-6 Astra | 18/18 | 26.57 s | $0.07242 |

Sol was the cheapest complete pass and its implementation formed the installed utility.
All four non-perfect submissions rounded a high-precision Decimal aggregation; Mini also
rejected valid header-only input. The precision case is a stress test, not typical quote
volume. These are single-task, single-sample results, not evidence of overall coding or
drawing-reading superiority. Costs are the API's `upstream_inference_cost`, not an assertion
of billed spend (the team's BYOK response reported `cost: 0`). An initial run was superseded
after discovering that non-stock items needed explicit inclusion.

Pi's user-level default in this Codespace is `openrouter` / `openai/gpt-6.1-sol`, with
authentication inherited from `OPENROUTER_API_KEY`; no credential is saved in this repo.
Run `pi` from the repository root to start. A tool-free Pi connection test returned `OK`.

### Manual commands

From `tools/takeoff-stub/`:

    cargo build --release
    ./target/release/takeoff-stub run drawings/*.pdf --score reference.csv
    ./target/release/takeoff-stub run drawings/*.pdf --out result/   # takeoff.json + annotated/*.pdf
    ./target/release/takeoff-stub serve --port 8080

Or as a container (the binary plus poppler, 132 MB):

    docker build -t takeoff-stub .
    docker run --rm -p 8080:8080 takeoff-stub

The API:

    GET  /health
    POST /takeoff                  multipart form: one or more `file` parts (PDFs, named by drawing
                                   number), optional `score` part (reference CSV) → JSON
    POST /takeoff?annotated=true   the same → a zip: takeoff.json and annotated/<sheet>-annotated.pdf

    curl localhost:8080/takeoff -F file=@A-46-4-0050002-001.pdf -F file=@A-46-4-0050502-201.pdf
    curl 'localhost:8080/takeoff?annotated=true' -F file=@A-46-4-0050502-201.pdf -o takeoff.zip

The JSON: `method`, `sheets` (file, drawing number, role, marks found), `items` (designation, kind,
specification, count, count per sheet), `notes` (what the stub could not do on this input) and, if
scored, `score`.

## The baseline (2026-10-06)

**Project 3: hospital** (`project-3-hospital`, 17 sheets):

| | |
|---|---|
| Sheets | 15 plans, 1 legend, 1 other |
| Marks found | 43 designation codes, 42 with a specification |
| Scored against the quote | 16 quoted designations, 286 quoted units, 195 counted |
| Absolute error | 103 units, **36%** |

It undercounts and overcounts at once. Each sheet carries a code twice: in the elevation where the
item sits and in the room type's schedule table, so the count mixes placements with schedule rows.
One callout can stand for several items ("2 ST"), and one setting-out drawing can serve several
identical rooms. It also finds codes the quote doesn't cover, because the quote answers for only
part of the drawings.

**Project 4: health centre** (`project-4-health-centre`, 11 drawings and a room description):

| | |
|---|---|
| Sheets | 11 plans, 1 other |
| Marks found | no designation codes; type marks `H1` 10, `H2` 12, `H3` 4 |
| Scored against the quote | 0 of 815 units: the quote's designations are the request's row numbers (`1`, `9A`, `KL1`…), which don't appear on the drawings |

The stub says so in `notes`. Against the contractor's request (which lists shelving types per
room), `H2` matches its 12 rooms; `H1` (10 against 5) and `H3` (4 against 1) overcount, partly
because a type mark also appears in sheet notes. Different practices draw differently, which is
the case's point.
