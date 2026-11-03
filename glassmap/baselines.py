"""S6 baselines, written as run files in the pipeline's format.

  B0     keyword search (char n-gram TF-IDF over the catalog union) with the raw requirement text, top 1
  B1     hybrid search (RRF of keyword + text-embedding-3-large of the raw text), top 1
  Bdet   the team's deterministic mapper from branch catalog-mapping (takeoff.mapping). Caveat: its
         synonym table and specialist rules were written while looking at P3/P4 quotes, so on those
         projects it is partly tuned on the test set.
Run: python -m glassmap.baselines
"""
from __future__ import annotations

import json
import time

import numpy as np

from glassmap.catalog import local
from glassmap.config import DATA, EMBED_MODEL, OUT
from glassmap.llm import embed, log_prompt
from glassmap.pipeline import PIPELINE_FIELDS

NON_STOCK = "CÄÄ75"


def _row(inp, top, score, method, cands):
    if top and top["article_no"] == NON_STOCK:
        judge = {"decision": "special_order", "article_no": None, "own_brand_alternative": None, "reasoning": method}
    else:
        judge = {"decision": "exact" if top else "no_match", "article_no": top["article_no"] if top else None,
                 "own_brand_alternative": None, "reasoning": method}
    return {**inp, "candidates": cands, "judge": judge,
            "confidence": {"score": round(float(score), 4), "band": None}, "cost_usd": 0.0, "latency_s": 0.0,
            "judge_model": method}


def keep(d):
    return {k: d.get(k) for k in ("article_no", "name", "description", "unit", "own_brand")}


def b0(gold, cat):
    out = []
    for r in gold:
        inp = {k: r[k] for k in PIPELINE_FIELDS}
        log_prompt("search", inp["requirement_text"])
        hits = cat.keyword(inp["requirement_text"], top=20)
        out.append(_row(inp, hits[0][0] if hits else None, hits[0][1] if hits else 0, "B0-keyword", [keep(d) for d, _ in hits]))
    return out


def b1(gold, cat):
    out = []
    vecs = embed(EMBED_MODEL, [r["requirement_text"] for r in gold])
    for r, v in zip(gold, vecs):
        inp = {k: r[k] for k in PIPELINE_FIELDS}
        kw = [d for d, _ in cat.keyword(inp["requirement_text"], top=30)]
        sem = cat.semantic(v, top=30)
        sc = {}
        for lst in (kw, [d for d, _ in sem]):
            for rank, d in enumerate(lst):
                sc[d["idx"]] = sc.get(d["idx"], 0) + 1 / (60 + rank)
        order = sorted(sc, key=lambda i: -sc[i])[:20]
        top = cat.docs[order[0]] if order else None
        # confidence proxy: cosine of the top semantic hit
        out.append(_row(inp, top, sem[0][1] if sem else 0, "B1-hybrid", [keep(cat.docs[i]) for i in order]))
    return out


def bdet(gold):
    from takeoff.mapping import Catalog, map_requirement
    from takeoff.requirements import Requirement
    tc = Catalog()
    out = []
    for r in gold:
        inp = {k: r[k] for k in PIPELINE_FIELDS}
        code = r.get("drawing_ref") or r["id"]
        m = map_requirement(Requirement(project=r["project"], code=code, spec=inp["requirement_text"]), tc)
        ch = m.chosen
        if ch is None or m.label in ("none", "out-of-scope"):
            judge = {"decision": "no_match", "article_no": None}
        elif ch.non_stock:
            judge = {"decision": "special_order", "article_no": None}
        else:
            judge = {"decision": "equivalent" if m.label == "equivalent" else "exact", "article_no": ch.article_no}
        judge.update({"own_brand_alternative": None, "reasoning": m.note or m.label, "label": m.label})
        cands = ([{"article_no": ch.article_no, "name": ch.name}] if ch else []) + \
                [{"article_no": a.article_no, "name": a.name} for a in m.alternatives]
        conf = 0.0 if judge["decision"] in ("no_match", "special_order") else m.confidence
        out.append({**inp, "candidates": cands, "judge": judge, "confidence": {"score": conf, "band": None},
                    "cost_usd": 0.0, "latency_s": 0.0, "judge_model": "Bdet-takeoff"})
    return out


def main():
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    cat = local()
    ts = time.strftime("%Y%m%d-%H%M%S")
    for name, rows in [("B0-keyword", b0(gold, cat)), ("B1-hybrid", b1(gold, cat)), ("Bdet-takeoff", bdet(gold))]:
        p = OUT / f"run_{name}_{ts}.jsonl"
        with open(p, "w", encoding="utf-8") as f:
            for o in rows:
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
        print(p)


if __name__ == "__main__":
    main()
