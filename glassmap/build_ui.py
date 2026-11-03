"""S9: build ui/data.js from the best run (the page itself is static: ui/index.html).

  python -m glassmap.build_ui out/run_<best>.jsonl
Open with:  python -m http.server -d ui 8770   (or open ui/index.html directly)
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from glassmap.catalog import local
from glassmap.config import OUT, ROOT
from glassmap.evaluate import SAME_TEXT, gold_by_id, line_correct, load, rescore, same_text_twins


def main(path):
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    run = rescore(load(path))
    name = Path(path).stem.replace("run_", "")
    metrics = {}
    with open(OUT / "report_final.csv") as f:
        for r in csv.DictReader(f):
            if r["run"] == name:
                metrics = {k: v for k, v in r.items()}
    tax = {}
    if (OUT / "s8_rows.json").exists():
        tax = {r["id"]: {"label": r["label"], "sub_cause": r["sub_cause"]} for r in json.loads((OUT / "s8_rows.json").read_text())}
    rows = []
    for o in run:
        g = gold[o["id"]]
        descs = dict(zip(g["gold_articles"] + g["acceptable_articles"], g["gold_descriptions"]))
        rows.append({
            "id": o["id"], "project": o["project"], "requirement_text": o["requirement_text"], "context": o["context"],
            "source_doc": o["source_doc"], "source_page": o["source_page"],
            "parsed": {k: o["parsed"].get(k) for k in ("product_type", "brand", "designation", "dimensions_mm",
                                                         "material", "colour", "or_equivalent")},
            "judge": {k: o["judge"].get(k) for k in ("decision", "article_no", "own_brand_alternative", "runner_up",
                                                       "reasoning", "evaluated", "missing_info")},
            "confidence": o["confidence"],
            "candidates": o["candidates"][:10],
            "eval": {"gold": [{"article_no": a, "description": descs.get(a, "")} for a in g["gold_articles"]],
                     "acceptable": [{"article_no": a, "description": descs.get(a, "")} for a in g["acceptable_articles"]],
                     "special_order": g["expect_special_order"], "correct": line_correct(o, g),
                     "line_type": g["gold_line_type"], "note": g["specialist_note"], "failure": tax.get(o["id"])},
        })
    data = {"run": name, "metrics": metrics, "rows": rows}
    (ROOT / "ui").mkdir(exist_ok=True)
    (ROOT / "ui" / "data.js").write_text("window.GLASS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print("ui/data.js", len(rows), "rows from", name)


if __name__ == "__main__":
    main(sys.argv[1])
