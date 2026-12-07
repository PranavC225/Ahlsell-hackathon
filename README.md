# Glass: matching tender lines to Ahlsell articles

Team Glass's entry to the Ahlsell & Microsoft AI Blueprint Hackathon (2026, hosted with 2Hero), Challenge 4: from a floor plan to an order-ready Bill of Materials. Third place.

For every tender line, Glass suggests an Ahlsell article, offers an own-brand alternative when one exists, explains the match in plain language, and marks the line "Needs your decision" when it is not sure. A specialist approves every line.

Pipeline: `parse` (tender line to structured request), `retrieve` (candidate articles, using ETIM classification via bSDD), `judge` (an LLM picks among candidates and writes the reason), `confidence` (likely vs. "Needs your decision"). Code lives in `glassmap/`, `takeoff/`, `quoteproof/` and `ui/`.

Team: Pranav Chandode (team lead), Basile Rommes, Morteza Rastgoo, Peder Linder.

## Results

Evaluated on 76 tender lines from the four hackathon projects, each with the article a specialist actually quoted (the gold answer). 53 of the lines have their answer in the catalogue snapshot (7,847 articles); 14 are special orders that should not be matched to a stock article. Runs from 3 November 2026.

![Line accuracy of Glass and three baselines](docs/img/results-accuracy.png)

![Accuracy against LLM cost per line](docs/img/results-cost.png)

| Run | Line accuracy | Top-1, answer in catalogue (53) | Special orders flagged (14) | "Ready to accept" lines, precision | LLM cost per line |
|---|---|---|---|---|---|
| Keyword search (B0) | 22% | 15% | 9 | 0 | $0 |
| Hybrid search (B1) | 26% | 21% | 9 | 11, 9% | $0 |
| Team's rules mapper (Bdet) | 38% | 34% | 11 | 7, 86% | $0 |
| Glass, gpt-5.4-nano | 34% | 25% | 13 | 7, 43% | $0.0023 |
| Glass, gpt-5.4-nano, prompt v2 | 33% | 30% | 9 | 8, 63% | $0.0024 |
| Glass, gpt-5.4 | 49% | 45% | 13 | 9, 67% | $0.0141 |
| **Glass, gpt-5.4, prompt v2** | **50%** | **47%** | **13** | **10, 70%** | **$0.0151** |
| Glass, gpt-5.5 | 49% | 45% | 13 | 11, 73% | $0.0524 |

How to read it:

- **Line accuracy** counts a line as right when Glass commits to the gold article, an article the team marked as an acceptable equivalent when building the gold set (for example the sibling line of a variant in the same quote, see `glassmap/extract/`), or one with identical catalogue text; or, for a special order, when Glass declines to pick a stock article (`glassmap/evaluate.py`, `line_correct`).
- The best run gets half the lines right and 13 of 14 special orders flagged. It puts 13% of lines in "Ready to accept", and 70% of those are right. The rest go to a specialist with the evidence and a reason, which is the intended use: Glass speeds up review, it does not replace it.
- gpt-5.5 costs 3.7 times as much per line as gpt-5.4 and scores the same.
- Retrieval is the ceiling: the judge sees the top 20 candidates, and the right article is among them for 72% of in-catalogue lines.
- The rules mapper (Bdet) was written by the team while looking at quotes from two of the four projects, so it is partly tuned on the test set (see `glassmap/baselines.py`).

## The review UI

The screenshots below show the real UI loaded with **invented demo data** (16 made-up tender lines, 19 made-up articles numbered `DEMO-...`, brands Nordfix, Linvik, Brukab). They show what a reviewer sees, not how well Glass performs; see Results for that.

Review home: lines grouped by project, by product type and by how sure Glass is.

![Review home with invented demo data](docs/img/demo-review-home.png)

A "Ready to accept" line: the requirement, the suggested article, the reason and an own-brand alternative.

![A ready-to-accept line with invented demo data](docs/img/demo-review-ready.png)

A "Needs your decision" line: Glass flags a special order instead of forcing a match.

![A special-order line with invented demo data](docs/img/demo-review-decide.png)

Sources: search the catalogue the suggestions come from.

![Catalogue search with invented demo data](docs/img/demo-sources.png)

### Run the demo UI

Needs only Python 3. From the repository root:

```sh
python3 scripts/make_demo_data.py
cp ui/demo/data.js ui/demo/catalog.js ui/
python3 -m http.server 8000 --directory ui
```

Open http://localhost:8000/. Review, Blueprints and Sources work with the demo data. The Building tab needs drawing renders that are not included, and Ask needs the app server and an API key.

### Redraw the result charts

```sh
python3 scripts/plot_results.py     # needs matplotlib; writes docs/img/results-*.png
```

The script holds only the aggregate numbers from the evaluation reports.

## Reproducing the evaluation

The full evaluation cannot be rerun from this repository alone. It needs the organisers' tender projects and catalogue exports (not included, see below) and used the hackathon's Azure AI Search index (`glassmap/config.py`), which was available during the event only. With that data in `data/` and the project folders in place, the steps were:

```sh
pip install -e . openai numpy rapidfuzz requests
export OPENROUTER_API_KEY=...

python -m glassmap.gold                      # build data/gold/gold.jsonl from the four projects
python -m glassmap.run_retrieve              # retrieval recall
python -m glassmap.baselines                 # B0, B1, Bdet run files
python -m glassmap.pipeline openai/gpt-5.4   # Glass run: out/run_<judge>_<timestamp>.jsonl
python -m glassmap.evaluate out/run_*.jsonl  # out/report_final.md and out/report_final.csv
python -m glassmap.build_ui out/run_<best>.jsonl   # ui/data.js and ui/catalog.js from real data
```

The pipeline sees only the requirement text and document context, never the gold fields.

## Data not included

This is a public, code-only copy of the team's `Pranav` branch. The organisers' material was provided for the hackathon only, so it has been removed from the files and from the git history:

- the four tender projects (drawings, room descriptions, reference quotes, packing protocol) and the case brief
- the Ahlsell catalogue exports and everything derived from them (`data/catalog/`, `data/synthetic/`, `data/gold/`, `ui/catalog.js`, `ui/data.js`, rendered drawing images, evaluation outputs in `out/` and `results/`)

The ETIM class list (`data/etim/classes.jsonl`, public bSDD data) is kept. Everything in `ui/demo/` is invented by `scripts/make_demo_data.py` and is not organiser or Ahlsell data.

## QuoteProof prototype

[QuoteProof local review desk](quoteproof/README.md): evidence comparison, human decisions,
immutable audit history and gated draft/final exports. From the repository root:

```sh
python3 -m quoteproof
bash scripts/check.sh
```

Open the printed local URL; Ctrl-C stops the app. Use private forwarding only.
The separate unchanged starter regression is `bash tools/takeoff-stub/scripts/check.sh`.
