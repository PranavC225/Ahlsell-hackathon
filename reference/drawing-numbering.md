# Decoding a Swedish drawing number

Swedish construction drawings follow a standardised numbering scheme based on **SS 32202:2011**,
**SS 32271:2016** and **Bygghandling 90**. The number tells you the discipline, the content and
the type of view before you open the file. That solves much of the page-classification
problem.

## The positions

```
A  -  46  -  4  -  0001
|     |      |     +-- building / floor / part (project-specific)
|     |      +-------- presentation type (view)
|     +--------------- content
+--------------------- discipline
```

**Worked example:** `A-46-4-0001` decodes as architect (A), room completion (46), setting-out
drawing (4), sheet 0001.

## Discipline (position 1)

| Code | Discipline |
|---|---|
| **A** | **Architect**. This case only uses A-drawings |
| I | Interior architect |
| K | Structural |
| E | Electrical |
| V / VS | HVAC / plumbing |
| M, L | Site, landscape |
| BR | Fire |
| AK | Acoustics |

## Content (position 2)

| Code | Content |
|---|---|
| 40 | Room formation, composite drawings (most floor plans) |
| 41 | Roofs |
| 42 | External walls |
| 43 | Internal room-forming parts (partitions, ceilings) |
| 44 | Internal finishes |
| 45 | Building completions |
| **46** | **Room completion (rumskomplettering)**: where fittings, hooks, mirrors and the like are shown |
| 49 | Other |

## Presentation type (position 3)

| Code | View |
|---|---|
| 0 | Composite |
| **1** | **Plan** |
| 2 | Section |
| 3 | Elevation |
| **4** | **Setting-out drawing (uppställningsritning)** |
| 5 | Schedule |
| 6 | Detail |

## Remaining positions

The rest varies by architect and project. Typically it gives building (A, B …), floor (two
digits, 01 = lowest usable floor) and part or sheet number. In the school set every number
carries a project prefix, as in `700100-A-40-1-A121`.

## Useful for this case

- **`A-40-1-*`:** floor plans. Room names, room numbers, and which type of bathroom, WC or
  changing room sits where.
- **`A-46-4-*`:** setting-out drawings. The rooms where fittings are placed, with item
  numbers and a legend.
- The standard governs the **number**, not the **symbols**. What an architect draws for a
  hook or a mirror varies between practices and projects.
