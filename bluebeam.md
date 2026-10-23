# Working with Bluebeam

Ahlsell's specialists do their take-off in **Bluebeam Revu**: they count and measure on the PDF and
keep their markups in Revu's *Markups List*. If your app should fit how they work today, it should
put its results where they look, the markups on the drawing, and read their corrections back from
there. This note says which routes are realistic on a hack day and which are not.

## The route that works: markups in the PDF

Revu lists the standard PDF annotations on a sheet (rectangles, clouds, polygons, text boxes) as
markups, with columns for Subject, Comment, Author, Status and more. So the simplest Bluebeam
integration needs no Bluebeam API:

1. **Write** your take-off into the drawing as annotations: one per counted item, placed over it.
2. The specialist **opens the PDF in Revu**, sees every item boxed and listed, filters and sorts the
   Markups List by subject, deletes what is wrong, adds what is missing, changes statuses.
3. **Read** the saved PDF back and compare its annotations with what you wrote: that difference is
   the specialist's feedback, line by line.

**Start from the naive take-off.** `tools/takeoff-stub/` already does step 1:
`takeoff-stub run drawings/*.pdf --out result/` (or `POST /takeoff?annotated=true`) writes
`annotated/<sheet>-annotated.pdf`, each mark drawn as a box and added as a `Square` annotation
whose comment is the designation (`382-21`), author `takeoff-stub`. Open one in Revu and you see
them in the Markups List. `src/annotate.rs` shows how, including the coordinate mapping for
rotated sheets, which is where boxes usually go wrong.

**Set these on each annotation** so the Markups List is useful and the round trip works:

| PDF key | Revu column | Put there |
|---|---|---|
| `/Subj` | Subject | The designation or type (`382-21`, `H1`): Revu groups and counts by subject |
| `/Contents` | Comment | The specification, Ahlsell article, room, and why it was counted |
| `/T` | Author | Your app's name, so its markups are told apart from the specialist's |
| `/NM` | (none) | A unique id per item, so you can match each markup after the round trip |
| `/C` | Colour | One colour per kind or confidence |

In Python, PyMuPDF writes and reads all of these (`page.add_rect_annot`, `annot.set_info`,
`page.annots()`); in .NET, PdfPig or iText; the stub uses Rust's `lopdf`.

## Where the boxes come from

The BoM API answers with lines traced to the **file and page** they were read from, not to a
position on the page. To place a markup, find the position yourself: search the page's text layer
for the line's code (`pdftotext -bbox`, PyMuPDF's `page.search_for`), as the stub does. The
drawings are vector PDFs with text, not scans, so this works for codes and type marks; for symbols
without text you need your own detection.

## Getting the specialist's changes back

- **The PDF itself** (recommended): read the annotations after Revu has saved it. Markups the
  specialist deleted are missing, new ones carry the specialist's author, and edited ones should still carry your `/NM` (try it on one sheet first).
- **Markup Summary**: Revu exports the Markups List as **CSV or XML** (Markups List → Summary).
  Easy to parse, but check in your Revu version which columns it includes before relying on it.
- **FDF**: Revu imports and exports markups as FDF, for exchanging markups without the drawing.
  XFDF is not documented as supported.

Custom columns (cost code, room, article) and Revu's *count* and *length* measurement markups use
Bluebeam's own extensions to the PDF format. You can read what Revu writes, but write plain
annotations yourself: they are portable and every PDF viewer shows them.

## Routes that do not fit a hack day

| Route | Why not now |
|---|---|
| **Bluebeam Cloud / Studio API** | OAuth app registered in Bluebeam's developer portal; a new app runs in a sandbox until Bluebeam approves production access, and it needs a Bluebeam account and Studio projects with the drawings. Worth describing in your pitch as the next step, not building |
| **A Revu plugin or script** | Needs Revu installed and licensed on Windows, and its automation is not available in every edition. Out of reach unless your team already has that set up |
| **MCP** | We know of no Bluebeam MCP server, and Revu does not act as an MCP client. An MCP server of your own can expose your take-off to an assistant (find the items on this sheet, explain this line), and its output can still be the annotated PDF above |

If you have Revu, demo the round trip in it. If you do not, any PDF viewer that shows annotations
(Acrobat Reader, the browser's viewer, Okular) shows the same file and the same markups.
