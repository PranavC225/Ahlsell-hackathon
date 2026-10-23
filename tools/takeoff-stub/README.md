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
