"""S7c: distillation data for a company smolLM. For ~300 catalog articles (no gold or acceptable
article, no twin of one, no non-stock placeholder), gpt-5.4-mini writes 3 tender-style requirement
texts each: (a) with brand/model, (b) generic + "eller likvärdigt", (c) function + a dimension only.
Each pair is (requirement_text -> article_no), i.e. the training data for the parser/retriever/judge.

  python -m glassmap.smol.synth [n_articles]
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from glassmap import llm
from glassmap.catalog import doc_text, local
from glassmap.config import DATA, MODEL_MINI, OUT

SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {"texts": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "properties": {"style": {"type": "string", "enum": ["brand_model", "or_equivalent", "dimension_only"]},
                             "text": {"type": "string"}},
              "required": ["style", "text"]}}},
          "required": ["texts"]}
SYSTEM = """You write lines of Swedish construction tender documents (rumsbeskrivning, rambeskrivning,
product tables on setting-out drawings) that an architect would write when the product below is
what should be delivered. Write exactly 3 lines:
1. style brand_model: names the brand/manufacturer and model or designation as the catalog text shows them.
2. style or_equivalent: describes the product by function and key attributes and ends with
   "eller likvärdigt" (may name a brand as an example).
3. style dimension_only: names the function and one stated dimension or size, no brand.
Write like an architect, not like a catalog: functional phrases ("Hållare för ...", "... ska vara ..."),
mixed case or UPPER CASE table style, Swedish. Never include the Ahlsell article number. Do not invent
attributes the catalog text does not support."""


def main(n: str = "300"):
    cat = local()
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    banned = {a for r in gold for a in r["gold_articles"] + r["acceptable_articles"]}
    banned_text = {doc_text(d).upper() for a in banned for d in cat.get_by_article_no(a)}
    pool = [d for d in cat.docs if d["article_no"] not in banned and d["article_no"] != "CÄÄ75"
            and doc_text(d).upper() not in banned_text and d["source"] == "artikellista"]
    random.seed(42)
    sample = random.sample(pool, int(n))

    def one(d):
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Catalog article: {doc_text(d)} (unit {d['unit']})"}]
        out, meta = llm.chat_json(MODEL_MINI, msgs, SCHEMA, max_tokens=600)
        return d, out, meta

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, sample))
    (DATA / "synthetic").mkdir(parents=True, exist_ok=True)
    pairs = 0
    usd = sum(m["usd"] for _, _, m in res)
    with open(DATA / "synthetic" / "pairs.jsonl", "w", encoding="utf-8") as f:
        for d, out, _ in res:
            for t in out["texts"]:
                f.write(json.dumps({"requirement_text": t["text"], "style": t["style"], "article_no": d["article_no"],
                                    "catalog_text": doc_text(d), "own_brand": d["own_brand"]}, ensure_ascii=False) + "\n")
                pairs += 1
    stats = {"articles": len(res), "pairs": pairs, "usd": round(usd, 4), "usd_per_1000_pairs": round(1000 * usd / pairs, 3),
             "model": MODEL_MINI}
    (OUT / "s7c_synth_stats.json").write_text(json.dumps(stats, indent=1))
    print(stats)


if __name__ == "__main__":
    main(*sys.argv[1:])
