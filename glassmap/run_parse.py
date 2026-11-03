"""Parse every gold requirement with a given model; write out/parse_<model>.jsonl."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from glassmap.config import DATA, OUT, MODEL_MINI
from glassmap.parse import parse


def main(model: str = MODEL_MINI):
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda r: parse(r["requirement_text"], model), gold))
    path = OUT / f"parse_{model.split('/')[-1]}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for r, (p, meta) in zip(gold, res):
            f.write(json.dumps({"id": r["id"], "requirement_text": r["requirement_text"], "parsed": p,
                                "usd": meta["usd"], "latency_s": meta.get("latency_s"), "cached": meta["cached"]},
                               ensure_ascii=False) + "\n")
    print(path, "usd", round(sum(m["usd"] for _, m in res if not m["cached"]), 4))


if __name__ == "__main__":
    main(*sys.argv[1:])
