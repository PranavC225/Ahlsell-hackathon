## QuoteProof prototype

[QuoteProof local review desk](quoteproof/README.md): evidence comparison, human decisions,
immutable audit history and gated draft/final exports. From the repository root:

```sh
python3 -m quoteproof
bash scripts/check.sh
```

Open the printed local URL; Ctrl-C stops the app. Use private forwarding only.
The separate unchanged starter regression is `bash tools/takeoff-stub/scripts/check.sh`.

---

# Ahlsell & Microsoft AI Blueprint Hackathon: kick-off pack

*Topped up during the hack as more material arrives.*

## The challenge: turn blueprints into business opportunities

Turn a construction floor plan into an accurate, order-ready Bill of Materials, traceable to the
drawing it came from. The core is **linking drawing elements to Ahlsell articles, and a correct,
structured take-off** (*mängdning*).

- **Capability teams** crack the take-off: classifying document packages and reconciling room
  specifications, detecting symbols and binding floating labels and dimensions to the right
  fixture, measuring runs that are never dimensioned, and mapping requirements to orderable
  Ahlsell articles.
- **App teams** show what it makes possible: review and traceability, feedback, rules and
  context, built on the BoM API (below), which turns drawings and a request into a quantified
  Bill of Materials.

The full case is in `case/from-drawing-to-quote.md`, and the layer briefs (`app-layer` and
`capability-layer`) set out the challenges, resources and judging criteria in full.

## How you connect

Everything runs on your 2Hero account (`https://app.2hero.dev`). Do these steps once, before hack day.

1. **Accept your invitation & open `app.2hero.dev`.** An email from `2hero.dev` invites you to the
   Ahlsell programme. Follow the link, create your account with the invited email address, and
   enrol an authenticator app (TOTP) on your phone. When you log in to `https://app.2hero.dev`, you
   land on **Programs** — click **Ahlsell AI Pitch Hackathon** to see your **Team** card at the top
   and your **Resources** card (**Azure**, **GitHub**, **OpenRouter**, **APIs provided**) below it.
2. **Connect GitHub & open your Codespace (or clone locally).** Under **Resources → GitHub**, click
   **Sign in with GitHub** to link your personal GitHub account, then click **your invitation** to
   accept collaborator access to your team's repository (`2hero-programs/ahl-team-<slug>`). Click
   **Open your Codespace** to launch VS Code in your browser in ~25 seconds:
   - **All 4 project datasets (`project-1-residential/` through `project-4-health-centre/`), `reference/`, `case/`, `tools/takeoff-stub/`, and `hello-world.sh` are already inside your team repository.**
   - **`$OPENROUTER_API_KEY` and `$AHL_BOM_KEY` are already set automatically in your Codespace environment.**
   - Working on your own laptop instead? Clone your team repo (`git clone https://github.com/2hero-programs/ahl-team-<slug>`) or download the pack from Azure Blob Storage (`az storage blob download-batch --account-name ahlhandout -s handout -d . --auth-mode login`), and copy your team key from **Resources → OpenRouter** on `app.2hero.dev`.
3. **Sign in to Azure & check your access.** In your terminal, sign in to Azure with your
   `<username>@member.2hero.dev` address (shown under **Resources → Azure**) and run
   `./hello-world.sh`:

       az login --tenant 2029bfe1-6e65-4f30-a0bb-703d2772f496
       # In Codespaces, OPENROUTER_API_KEY is already set. On your own laptop:
       # export OPENROUTER_API_KEY=<your key from app.2hero.dev → Resources → OpenRouter>
       ./hello-world.sh

   It checks your Azure sign-in, the handout container (`ahlhandout/handout`), the AI models,
   Document Intelligence and AI Search, and tells you what to fix if anything fails.
4. **Connect to the BoM API.** Your team's key authenticates calls to
   `https://takeoff.2hero.dev/api/v1/bom` (already in `$AHL_BOM_KEY` in Codespaces, or copy it from
   **Resources → OpenRouter** on `app.2hero.dev`). See *The BoM API* below.
5. **Join Discord.** Ask for help in `#support` or tag `@2Hero`; your team also has a private
   channel.

## What's in the pack

```
case/
  from-drawing-to-quote.md              the case, as Ahlsell describes it
project-1-residential/   Two apartment buildings (hus 2 and hus 10)
  H02-02-rumsbeskrivning-hus-2.pdf      room description, house 2
  H10-02-rumsbeskrivning-hus-10.pdf     room description, house 10
  drawings/                             35 architect drawings (A-drawings)
  annotated/                            what a specialist highlights, 3 files
  reference-quote.csv                   what the specialist actually quoted
project-2-school/        A primary school (F-6)
  rumsbeskrivning.pdf                   room description, 79 pages
  rambeskrivning.pdf                    framework specification, 102 pages (chapter 46.B = fittings)
  drawings/A-binder.pdf                 35 drawing sheets: legend, plans, setting-out drawings
  annotated/A-binder-annotated.pdf      the same binder with the specialist's notes and questions
  reference-quote.csv                   what the specialist quoted
  packing-protocol-example.xlsx         per-room packing spec, the quote's "second life"
project-3-hospital/      Hospital outpatient unit refit
  drawings/                             17 setting-out drawings, each with a product table (PTS codes)
  reference-quote.csv                   what the specialist quoted, linked to the PTS codes
project-4-health-centre/ New health centre
  rumsbeskrivning.pdf                   room description, 156 pages
  drawings/                             11 drawings: plans and setting-out drawings
  customer-request.md                   the customer's request as it arrived
  customer-count.csv                    the customer's own count
  reference-quote.csv                   what the specialist quoted back
reference/
  drawing-numbering.md                  how to decode a Swedish drawing number
tools/takeoff-stub/                     a deliberately naive take-off to test against and to beat
bluebeam.md                             how an app fits Bluebeam Revu: markups in the PDF and back
hello-world.sh                          checks your Azure sign-in, the handout, models, Document Intelligence and AI Search
```

### Project 1: two apartment buildings

**Task:** identify and count hardware and fixed fittings, and specify them per room and per
apartment. Example products: hat racks and walk-in-wardrobe fittings, bathroom fittings,
curtain fittings, post boxes and newspaper holders, door mats, inspection hatches. Where
another brand is specified, also find suitable alternatives from Ahlsell's assortment.

**Desired result:** a clear quantity and article specification per room and apartment.

**Where to look:**
- **`A-40-1-*`:** floor plans. Room names, apartment numbers and the bathroom type used in
  each apartment.
- **`A-46-4-*`:** setting-out drawings (*uppställningsritningar*). One per bathroom type,
  with numbered items, a legend, and a product table giving mounting height.
- **Room descriptions:** what goes into each room type, with brand and "or equivalent"
  (*eller likvärdigt*).

### Project 2: school

**Task:** identify and count hardware and fixed fittings, and specify them per room. Example
products: WC and accessible-WC (RWC) fittings, whiteboards, hooks, notice boards. Same rule
on alternatives.

**Desired result:** a clear quantity and article specification per room.

**Where to look:**
- **Binder, page 2:** the legend. Codes such as `WBxxxx` (whiteboard, width in mm), `KR`
  (hook), `AT1a` (notice board size) and `GKR` are what you search for on the plans.
- **Binder, plans:** codes placed per room.
- **Binder, last pages:** setting-out drawings for WC and RWC types, with numbered item
  lists (*1. SPEGEL, 3. PAPP.KORG …*).
- **`rumsbeskrivning.pdf`:** per room, under *Ö* (other).
- **`rambeskrivning.pdf`, chapter 46.B:** brands and types for whiteboards, notice boards
  and the rest.

### Project 3: hospital

No room description, only drawings. Each `A-46-4-*` sheet is a setting-out drawing for a
room type (patient WC, staff RWC and so on). Each has a table listing every fitting with a
**PTS object code** (`382-2`, `381-3`…), a description and a quantity per room type. The
quote's `drawing_ref` column carries the same codes, so every quote line traces back to the
drawings. The task is the same as project 1: what goes where, and how many.

### Project 4: health centre

The most complete request. It has the customer's email, the customer's own count, a 156-page
room description, plans and setting-out drawings. The room description lists hook rails
(`KL1` to `KL5`), shelving (`H1` to `H3`) and the products per room. The quote's
`drawing_ref` holds those codes and the item numbers from the setting-out drawings. Compare
the customer's count with the specialist's quote to see how a count becomes an article list.

## The annotated files: start here

The `annotated/` files are the closest thing to a specification of the job. A specialist
marked up the documents the way they would on a real request. Yellow highlights mark what
has to be counted. In the school binder, the red notes are the questions a specialist asks
of every request, for example:

- *Hur många av de gulmarkerade artiklarna finns i byggnaden? Vilka rum? Antal?*
  How many of the highlighted items are in the building? Which rooms? How many?
- *I vilka rum finns FM10a resp. FM10b?* Which rooms contain FM10a and FM10b?
- *Olika mått på whiteboard. Vilka mått ska sitta i resp. rum?* Whiteboards come in
  different sizes. Which size goes in which room?
- *Whiteboard måste kontrollmätas på ritningar.* Whiteboards must be measured off the
  drawings.

In project 1, `A-46-4-0001-annotated.pdf` shows a bathroom setting-out drawing with the
legend items and product-table rows to count highlighted. `-b` is a second take on the same
sheet.

## The reference quotes

`reference-quote.csv` is what the specialist actually sent, with prices removed. Columns:

| Column | Meaning |
|---|---|
| `section` | Quote section, projects 1 and 2. Project 1 splits by house and product group |
| `drawing_ref` | Projects 3 and 4: the object code or item number on the drawing or in the room description |
| `position` | Line number in the quote. Blank for an alternative offered on the line above |
| `article_no` | Ahlsell article number. Blank for non-stock items ordered specially |
| `description` | Article text as quoted, in Swedish |
| `unit` | `ST` piece, `FRP` pack, `M` metre, `M2` square metre |
| `quantity` | Quoted quantity |
| `line_type` | `item`, `alternative to pos N`, `suggestion` (specialist's proposal where the spec was unclear or discontinued), `equivalent (likvärdig)`, `service` |
| `specialist_note` | The specialist's note on the line |

**Use these as a baseline, not an answer key.**

- **Project 1:** quantities are totals per house, not per room or apartment. Producing the
  per-room breakdown is the job.
- **Project 2:** quantities are mostly `1`. That quote is a priced list of the chosen
  products, not a quantity take-off. The specialist says it also contains items the
  customer never asked about, and it covers a sports hall that is not in these drawings.
- **Projects 3 and 4:** quantities are building totals. In project 4 they match the
  customer's own count (`customer-count.csv`).
- **All:** the documents almost certainly contain more in scope than the quotes answered
  for.

Comparing your output to the quote is still the fastest way to see whether you are finding
the right products.

## The packing protocol

`project-2-school/packing-protocol-example.xlsx` is a real *beredningsprotokoll* for the
school. Many customers buy a packing service, so the quoted articles are packed and labelled
per room. Each `Specifikation` sheet has one row per article and one column per room
(`A1110`, `A2301` …), with quantities in the cells. It also contains the following:

- **Specialist comments:** cell comments such as *"FINNS EJ PÅ RITNING"* (not on the
  drawing) where the documents disagreed.
- **`Indata-Mängd`:** the full quoted article list with technical descriptions (469 rows, 5
  description lines, unit). Usable as product data.
- **`Kommentarer för utveckling`:** a hidden sheet with Ahlsell's own open questions about
  the format.

Today this is filled in by hand from the same drawings. If your take-off already knows
*which room* every item belongs to, this sheet is close to free. That is the "second life"
of a structured result.

## Product data

Ahlsell's public assortment is at [ahlsell.se](https://www.ahlsell.se). Article numbers in
the quotes can be searched there. *A-Collection* and *Basic* are Ahlsell's own ranges. When
a document names another brand "or equivalent", the specialist's job is to offer an
own-brand match where one exists.

## Your tools

- **AI models:** your key on `app.2hero.dev` (**Your key** card) reaches Azure-hosted models
  (`gpt-5.4-mini`, `gpt-5.4`, `gpt-5.5`, `gpt-6.1-sol`, `gpt-6-astra`, `gpt-5.4-nano`,
  `text-embedding-3-large`) through OpenRouter. It has a $50 spending limit. A `402` means your
  remaining limit is too small for the request: lower `max_tokens`.
- **Azure AI Document Intelligence**, shared: `https://ahl-docintel.cognitiveservices.azure.com/`.
  Sign in with your 2Hero account (Entra ID); no keys. Prefix any custom model with your team.
- **Azure AI Search**, shared: a read-only index of the cases' articles, and a service where your
  team builds its own indexes. Prefix everything you create with your team.
- **The naive take-off:** `tools/takeoff-stub/`, see its README. On project 3 (hospital) it counts
  195 units against the quote's 286, a 36% error. On project 4 (health centre) it finds nothing.
  Beat it.

## The BoM API

Send drawings and the request-for-quote package; get back a quantified Bill of Materials as JSON,
each line traced to the sheet and page it came from. A model reads every sheet and then joins
them, so a request takes a while: about 1.5 minutes for one sheet, about 15 minutes for the 17
project-3 hospital sheets. You start a job and poll it.

- **App teams** build on the BoM API as a strong first draft of the take-off.
- **Capability teams** use it as a reference to beat, not as their result: capability teams are
  judged on what their own approach reads and how they measured it.

In Codespaces, `$AHL_BOM_KEY` is already set in your environment. On your own laptop, copy your key
from **Resources → OpenRouter** on `app.2hero.dev` (where all service endpoints are also listed
under **APIs provided**); keep it out of your repository.

    # On your own laptop (already set in Codespaces):
    export AHL_BOM_KEY=<your key from app.2hero.dev>

    # Start a job: one `drawing` part per PDF, and the request's files as `rfq` parts
    curl -s -H "Authorization: Bearer $AHL_BOM_KEY" \
      -F drawing=@A-46-4-0050502-201.pdf -F rfq=@request.pdf \
      https://takeoff.2hero.dev/api/v1/bom
    # → 202 {"job": "<id>", "status": "running", ...}

    # Poll every 10–30 seconds until it is done
    curl -s -H "Authorization: Bearer $AHL_BOM_KEY" https://takeoff.2hero.dev/api/v1/bom/<id>
    # → 202 while running; 200 with the BoM when done; "status": "failed" with the error

    # Your team's credit
    curl -s -H "Authorization: Bearer $AHL_BOM_KEY" https://takeoff.2hero.dev/api/v1/usage

**The answer.** `lines` (code or type, text, quantity, unit, floor, room, scope, and the sheets and
pages it was read from), `notes` (what could not be read, or was counted on an assumption), and
`usage` (what this request cost and what your team has left). Treat it as a strong first draft,
not the answer key.

To show the BoM where specialists review it, as markups in Bluebeam Revu, see `bluebeam.md`.

**Credit.** Each team has $50 of model spend until the final, about 115 new sheets. Sending
exactly the same files again returns the earlier result at no cost, whoever sent them first, so
the pack's cases cost nothing once any team has run them. Ask in `#support` if your team runs out.

| Status | Means |
|---|---|
| `401` | Unknown or revoked key |
| `402` | Not enough credit left for this request; nothing was sent to the model |
| `404` | Unknown job; a running job is lost if the service restarts, so send the files again |
| `413` | More than 60 sheets, or more than 50 MB, in one request |
| `422` | No `drawing` part, or a file that cannot be read |
| `429` | Your team already has two jobs running; wait for one to finish |

## About the data & ground rules

These are real projects. Names, addresses, property designations, project numbers, companies,
people, logos and images are removed or replaced with invented ones, such as *Kvarteret Lärkan*,
*Exempelskolan*, *Exempelsjukhuset*, *Ny vårdbyggnad*, *Exempel Arkitekter AB* and *Exempelstad*.
The architect's project prefix in the school drawing numbers is replaced with `700100`.

- Please do not try to identify the real projects.
- Use the material for the hackathon only.
- Prefix everything you create on shared services with your team name.

## Swedish glossary

| Swedish | English |
|---|---|
| sakvaror | hardware and fixed fittings, the product area of this case |
| rumsbeskrivning | room description: finishes and fittings per room |
| rambeskrivning | framework specification: requirements and product types per building part |
| uppställningsritning | setting-out drawing (elevations of a room with items placed) |
| planritning | floor plan |
| mängdning / mängdförteckning | quantity take-off / bill of quantities |
| offert / anbud | quote / tender |
| enl. / enligt | according to |
| eller likvärdigt / likv. | or equivalent |
| tillval | optional extra |
| kroklist, hylla, gardinskena | hook rail, shelf, curtain rail |
| beredningsprotokoll / sampack | packing specification / co-packing per room |
| RWC / WC | accessible toilet / toilet |
| hatthylla, krok, spegel | hat rack, hook, mirror |
| toalettpappershållare | toilet-roll holder |
| inspektionslucka | inspection hatch |
| postbox, torkmatta | post box, door mat |
| öfg (över färdigt golv) | above finished floor |

