"""S7b: the S3 parser step on a small open model, on CPU, with a JSON-schema grammar.

  python -m glassmap.smol.local_parse <gguf path> [n_threads]

Same regex layer + merge as glassmap/parse.py; only the LLM layer is replaced. Nothing leaves
the machine. Writes out/parse_<model>.jsonl (same format as run_parse) and prints tokens/s.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from glassmap.config import DATA, OUT
from glassmap.parse import merge, regex_parse

NULLSTR = {"anyOf": [{"type": "string"}, {"type": "null"}]}
NULLINT = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "properties": {
        "product_type": {"type": "string"},
        "product_type_en": {"type": "string"},
        "brand": NULLSTR,
        "designation": NULLSTR,
        "article_numbers": {"type": "array", "items": {"type": "string"}},
        "dimensions_mm": {"type": "object", "properties": {k: NULLINT for k in ["width", "height", "depth", "length"]},
                          "required": ["width", "height", "depth", "length"]},
        "material": NULLSTR,
        "colour": NULLSTR,
        "or_equivalent": {"type": "boolean"},
    },
    "required": ["product_type", "product_type_en", "brand", "designation", "article_numbers", "dimensions_mm",
                 "material", "colour", "or_equivalent"],
}
SYSTEM = """Extract the product asked for in one line of a Swedish construction tender. Return JSON.
product_type: Swedish product noun, singular, lower case (e.g. "tvåldispenser", "kroklist", "spegel").
product_type_en: the same in English. brand: manufacturer named in the text, else null.
designation: model or type code or family name (e.g. "988113", "BB3407", "Square"), else null.
article_numbers: every 5-10 digit article number in the text. dimensions_mm: width/height/depth/length in mm.
material, colour: short Swedish words or null. or_equivalent: true if "eller likvärdig" / "likv" is present."""


def main(gguf: str, n_threads: str = "4"):
    from llama_cpp import Llama
    name = Path(gguf).stem.lower()
    llm = Llama(model_path=gguf, n_ctx=2048, n_threads=int(n_threads), verbose=False, seed=0)
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    out, toks, secs = [], 0, 0.0
    for r in gold:
        t0 = time.time()
        res = llm.create_chat_completion(
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": r["requirement_text"]}],
            response_format={"type": "json_object", "schema": SCHEMA}, temperature=0, max_tokens=300)
        dt = time.time() - t0
        n = res["usage"]["completion_tokens"]
        toks, secs = toks + n, secs + dt
        try:
            lm = json.loads(res["choices"][0]["message"]["content"])
            lm["article_numbers"] = [{"value": str(v), "kind": "unknown"} for v in lm.get("article_numbers", [])]
            ok = True
        except Exception:  # noqa: BLE001
            lm, ok = {"product_type": "", "brand": None, "article_numbers": [], "dimensions_mm": {}}, False
        parsed = merge(regex_parse(r["requirement_text"]), lm)
        out.append({"id": r["id"], "requirement_text": r["requirement_text"], "parsed": parsed, "usd": 0.0,
                    "latency_s": round(dt, 2), "cached": False, "valid_json": ok, "completion_tokens": n})
        print(r["id"], round(dt, 1), parsed.get("product_type"), "|", parsed.get("brand"), flush=True)
    path = OUT / f"parse_{name}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    stats = {"model": name, "rows": len(out), "valid_json": sum(o["valid_json"] for o in out),
             "completion_tokens": toks, "seconds": round(secs, 1), "tokens_per_s": round(toks / secs, 1),
             "s_per_line": round(secs / len(out), 2), "threads": int(n_threads)}
    (OUT / f"s7b_{name}_stats.json").write_text(json.dumps(stats, indent=1))
    print(stats)


if __name__ == "__main__":
    main(*sys.argv[1:])
