"""S5: end-to-end run on all gold rows -> out/run_<judge>_<timestamp>.jsonl

  python -m glassmap.pipeline [judge_model] [parser_model] [n_candidates]

The pipeline sees only requirement_text and document context, never gold fields.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from glassmap.catalog import local
from glassmap.config import DATA, MODEL_JUDGE, MODEL_MINI, OUT
from glassmap.confidence import confidence
from glassmap.judge import judge
from glassmap.parse import parse
from glassmap.retrieve import candidates

PIPELINE_FIELDS = ("id", "project", "requirement_text", "context", "source_doc", "source_page")
PROMPT = os.environ.get("GLASS_PROMPT", "v1")


def run_row(row: dict, judge_model: str, parser_model: str, n_cands: int, cat) -> dict:
    t0 = time.time()
    inp = {k: row[k] for k in PIPELINE_FIELDS}  # the only fields the pipeline may see
    parsed, pmeta = parse(inp["requirement_text"], parser_model)
    cands = candidates(inp["requirement_text"], parsed, top=20, cat=cat)
    jc = cands[:n_cands]
    res, jmeta = judge(inp["requirement_text"], parsed, jc, judge_model, context=inp["context"], prompt=PROMPT)
    conf = confidence(res, parsed, jc)
    keep = ("article_no", "name", "description", "unit", "own_brand", "routes_hit", "rrf")
    return {**inp, "parsed": parsed, "candidates": [{k: c.get(k) for k in keep} for c in cands],
            "judge": res, "confidence": conf,
            "cost_usd": round((0 if pmeta["cached"] else pmeta["usd"]) + (0 if jmeta["cached"] else jmeta["usd"]), 6),
            "cost_usd_uncached": round(pmeta["usd"] + jmeta["usd"], 6),
            "latency_s": round((pmeta.get("latency_s") or 0) + (jmeta.get("latency_s") or 0), 2),
            "wall_s": round(time.time() - t0, 2), "judge_model": judge_model, "parser_model": parser_model, "prompt": PROMPT}


def main(judge_model: str = MODEL_JUDGE, parser_model: str = MODEL_MINI, n_cands: str = "20"):
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    cat = local()
    _ = cat.emb
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(lambda r: run_row(r, judge_model, parser_model, int(n_cands), cat), gold))
    ts = time.strftime("%Y%m%d-%H%M%S")
    tag = "" if PROMPT == "v1" else f"-{PROMPT}"
    path = OUT / f"run_{judge_model.split('/')[-1]}{tag}_{ts}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(path, "new spend $", round(sum(o["cost_usd"] for o in out), 4),
          "full-run cost $", round(sum(o["cost_usd_uncached"] for o in out), 4))
    return path


if __name__ == "__main__":
    main(*sys.argv[1:])
