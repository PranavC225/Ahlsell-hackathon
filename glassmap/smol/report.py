"""S7: per-step small-vs-large table -> out/s7_smol.md

  python -m glassmap.smol.report
"""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path

from glassmap.catalog import local
from glassmap.config import OUT
from glassmap.evaluate import SAME_TEXT, gold_by_id, metrics, load, rescore, same_text_twins
from glassmap.parse_eval import score

PARSERS = [("gpt-5.4-nano", "OpenRouter", "no"), ("gpt-5.4-mini", "OpenRouter", "no"), ("gpt-5.4", "OpenRouter", "no"),
           ("smollm2-1.7b-instruct-q4_k_m", "llama.cpp, 4 CPU", "**yes**"),
           ("qwen2.5-1.5b-instruct-q4_k_m", "llama.cpp, 4 CPU", "**yes**")]


def latest(pattern):
    fs = sorted(glob.glob(str(OUT / pattern)))
    return fs[-1] if fs else None


def main():
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    L = ["# S7: which steps can a small model own?", "",
         "Same gold rows (76), same retrieval, same catalog; only the model in one step changes.", "",
         "## Step 1: parsing (requirement text -> structured record)", "",
         "Scored on the 20 hand-labelled rows (`tests/fixtures/parse_hand.json`). Article numbers come from the shared",
         "regex layer, so every parser captures them; the model has to get product type and brand right.", "",
         "| parser | where it runs | product type | brand | type and brand | valid JSON | $ / line | s / line | runs locally |",
         "|---|---|---|---|---|---|---|---|---|"]
    for name, where, loc in PARSERS:
        p = OUT / f"parse_{name}.jsonl"
        if not p.exists():
            L.append(f"| {name} | {where} | not run | | | | | | {loc} |")
            continue
        s = score(p)
        rows = [json.loads(l) for l in open(p, encoding="utf-8")]
        valid = sum(r.get("valid_json", True) for r in rows)
        usd = sum(r.get("usd", 0) for r in rows) / len(rows)
        lat = [r.get("latency_s") or 0 for r in rows]
        stats = OUT / f"s7b_{name}_stats.json"
        if stats.exists():
            st = json.loads(stats.read_text())
            lat_s = f"{st['s_per_line']:.1f} ({st['tokens_per_s']} tok/s)"
        else:
            lat_s = f"{sum(lat)/len(lat):.1f}"
        L.append(f"| {name} | {where} | {s['type']}/20 | {s['brand']}/20 | **{s['type_and_brand']}/20** | {valid}/{len(rows)} | "
                 f"{usd:.4f} | {lat_s} | {loc} |")

    L += ["", "## Step 2: judging (pick the article from 20 candidates, attribute table, decision)", "",
          "Parser fixed (gpt-5.4-mini), candidates fixed; judge model varies. Prompt v1 and v2 (see glassmap/judge.py).", "",
          "| judge | prompt | line acc (76) | top-1 answerable (62) | top-1, answer in catalog (53) | or-equivalent rows: line acc | special-order flagged | green precision | $ / line | s / line |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    oreq = {i for i, g in gold.items() if g["or_equivalent"]}
    for pat, model, prompt in [("run_gpt-5.4-nano_2*.jsonl", "gpt-5.4-nano", "v1"), ("run_gpt-5.4-nano-v2_*.jsonl", "gpt-5.4-nano", "v2"),
                               ("run_gpt-5.4_2*.jsonl", "gpt-5.4", "v1"), ("run_gpt-5.4-v2_*.jsonl", "gpt-5.4", "v2"),
                               ("run_gpt-5.5_2*.jsonl", "gpt-5.5", "v1")]:
        f = latest(pat)
        if not f:
            continue
        run = rescore(load(f))
        m = metrics(run, gold, cat)
        mo = metrics(run, gold, cat, oreq)
        gp = "-" if m["green_acc"] is None else f"{100*m['green_acc']:.0f} % ({m['green_n']})"
        L.append(f"| {model} | {prompt} | {100*m['line_acc']:.0f} % | {100*m['top1']:.0f} % | {100*m['top1_in_catalog']:.0f} % | "
                 f"{100*mo['line_acc']:.0f} % | {100*m['special_flagged']:.0f} % | {gp} | {m['cost_per_line']:.4f} | {m['latency_per_line']:.1f} |")

    synth = OUT / "s7c_synth_stats.json"
    if synth.exists():
        s = json.loads(synth.read_text())
        L += ["", "## Step 3: distillation data (S7c)", "",
              f"`data/synthetic/pairs.jsonl`: **{s['pairs']} pairs** (requirement text → article) from {s['articles']} catalog "
              f"articles, none of them a gold/acceptable article or a twin of one. Cost **${s['usd']:.2f}**, i.e. "
              f"**${s['usd_per_1000_pairs']:.2f} per 1,000 pairs** with {s['model']}.", "",
              "Hand check of 20 random pairs: 20/20 faithful to the catalog text (no invented attributes); 14/20 read like a",
              "real tender line; 5/20 `brand_model` lines copy the catalog text almost verbatim (too easy as training data:",
              "filter or rewrite those); 1/20 `dimension_only` line has no dimension. Fix for a real run: reject lines with",
              ">80 % token overlap with the catalog text and validate the style constraint.", ""]
    L += ["## Reading", "",
          "- **Parsing is a small-model step.** gpt-5.4-nano matches gpt-5.4 (19/20) at about 1/14 of the cost. Off-the-shelf",
          "  1.5-1.7B open models on 4 CPUs run fully locally (~11 tok/s, 9-12 s/line) but get only 2-6/20: they mangle",
          "  Swedish product nouns and miss brands. The gap is domain data, which is what `pairs.jsonl` is for.",
          "- **Judging gains from tiny -> mid, not mid -> large.** nano 34 % vs gpt-5.4 50 % line accuracy, while gpt-5.5",
          "  (49 %) adds nothing at 3.5x the cost. Combined with S8 (55 % of errors are data, 8 % reasoning), the ceiling",
          "  is catalog data and specialist conventions, not model size.", ""]
    L += ["## 7d: fine-tuning", "",
          "Not attempted: no GPU in the Codespace and no team GPU account was confirmed. Next step: LoRA on",
          "SmolLM2-360M/1.7B or Qwen2.5-1.5B with `pairs.jsonl` for the parser and a pairwise \"does the candidate",
          "satisfy the requirement\" classifier, evaluated on gold P3.", ""]
    (OUT / "s7_smol.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
