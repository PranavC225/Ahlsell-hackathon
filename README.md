# Glass: matching tender lines to Ahlsell articles

Team Glass's entry to the Ahlsell & Microsoft AI Blueprint Hackathon (2026, hosted with 2Hero), Challenge 4: from a floor plan to an order-ready Bill of Materials. Third place.

For every tender line, Glass suggests an Ahlsell article, offers an own-brand alternative when one exists, explains the match in plain language, and marks the line "Needs your decision" when it is not sure. A specialist approves every line.

Pipeline: `parse` (tender line to structured request), `retrieve` (candidate articles, using ETIM classification via bSDD), `judge` (an LLM picks among candidates and writes the reason), `confidence` (likely vs. "Needs your decision"). Code lives in `glassmap/`, `takeoff/`, `quoteproof/` and `ui/`.

Team: Pranav Chandode (team lead), Basile Rommes, Morteza Rastgoo, Peder Linder.

## Data not included

This is a public, code-only copy of the team's `Pranav` branch. The organisers' material was provided for the hackathon only, so it has been removed from the files and from the git history:

- the four tender projects (drawings, room descriptions, reference quotes, packing protocol) and the case brief
- the Ahlsell catalogue exports and everything derived from them (`data/catalog/`, `data/synthetic/`, `data/gold/`, `ui/catalog.js`, `ui/data.js`, rendered drawing images, evaluation outputs in `out/` and `results/`)

The UI and the evaluation scripts will not run without that data. The ETIM class list (`data/etim/classes.jsonl`, public bSDD data) is kept.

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
