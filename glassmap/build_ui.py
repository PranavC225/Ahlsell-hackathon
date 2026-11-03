"""S9: build ui/data.js (+ ui/catalog.js) from the best run.

  python -m glassmap.build_ui out/run_<best>.jsonl
  python -m glassmap.app_server            # serves ui/ and the Ask endpoint on http://127.0.0.1:8770/ui/
"""
from __future__ import annotations

import collections
import csv
import json
import subprocess
import sys
from pathlib import Path

from glassmap.catalog import local
from glassmap.config import OUT, ROOT
from glassmap.evaluate import SAME_TEXT, gold_by_id, line_correct, load, rescore, same_text_twins

PROJECTS = {
    "p1": ("project-1-residential", "Residential, houses 2 and 10"),
    "p2": ("project-2-school", "Primary school F-6"),
    "p3": ("project-3-hospital", "Hospital outpatient refit"),
    "p4": ("project-4-health-centre", "New health centre"),
}


def pdf_pages(path: Path) -> int | None:
    try:
        out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if line.startswith("Pages:"):
                return int(line.split()[1])
    except Exception:  # noqa: BLE001
        return None
    return None


def blueprints(rows):
    by_doc = collections.defaultdict(list)
    for r in rows:
        by_doc[r["source_doc"]].append(r["id"])
    out = []
    for key, (pdir, title) in PROJECTS.items():
        docs = []
        for p in sorted((ROOT / pdir).rglob("*.pdf")):
            rel = str(p.relative_to(ROOT))
            kind = ("room description" if "rumsbeskrivning" in p.name else "framework specification" if "rambeskrivning" in p.name
                    else "annotated by specialist" if "annotated" in rel else "setting-out drawing" if "A-46-4" in p.name
                    else "floor plan" if "A-40-1" in p.name else "drawing")
            docs.append({"path": rel, "name": p.name, "kind": kind, "pages": pdf_pages(p), "lines": by_doc.get(rel, [])})
        docs.sort(key=lambda d: (-len(d["lines"]), d["name"]))
        quote = ROOT / pdir / "reference-quote.csv"
        nq = sum(1 for _ in csv.DictReader(open(quote, encoding="utf-8"))) if quote.exists() else 0
        out.append({"key": key, "dir": pdir, "title": title, "docs": docs, "quote_lines": nq,
                    "gold_lines": sum(1 for r in rows if r["project"] == key)})
    return out


def etim_for(run):
    """Top-3 ETIM classes per line (class names only; cached embeddings)."""
    try:
        from etim.matcher import from_glassmap, match
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for o in run:
        item = from_glassmap(o["parsed"], o["requirement_text"])
        item.attributes = {}
        if not item.query_en:
            continue
        try:
            out[o["id"]] = [{"code": c.code, "name": c.name, "parent": c.parent, "confidence": c.confidence}
                            for c in match(item, top_k=3, use_bsdd_search=False)]
        except Exception:  # noqa: BLE001
            pass
    return out


def main(path):
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    run = rescore(load(path))
    name = Path(path).stem.replace("run_", "")
    runs_metrics, metrics = [], {}
    with open(OUT / "report_final.csv") as f:
        for r in csv.DictReader(f):
            runs_metrics.append(r)
            if r["run"] == name:
                metrics = dict(r)
    tax, tax_counts = {}, {}
    if (OUT / "s8_rows.json").exists():
        s8 = json.loads((OUT / "s8_rows.json").read_text())
        tax = {r["id"]: {"label": r["label"], "sub_cause": r["sub_cause"]} for r in s8}
        tax_counts = {"labels": collections.Counter(r["label"] for r in s8),
                      "sub": collections.Counter(f"{r['label']}/{r['sub_cause']}" for r in s8), "n": len(s8)}
    etim = etim_for(run)
    rows = []
    for o in run:
        g = gold[o["id"]]
        descs = dict(zip(g["gold_articles"] + g["acceptable_articles"], g["gold_descriptions"]))
        rows.append({
            "id": o["id"], "project": o["project"], "requirement_text": o["requirement_text"], "context": o["context"],
            "source_doc": o["source_doc"], "source_page": o["source_page"],
            "parsed": {k: o["parsed"].get(k) for k in ("product_type", "product_type_en", "brand", "designation",
                                                         "dimensions_mm", "material", "colour", "or_equivalent")},
            "judge": {k: o["judge"].get(k) for k in ("decision", "article_no", "own_brand_alternative", "runner_up",
                                                       "reasoning", "evaluated", "missing_info")},
            "confidence": o["confidence"],
            "candidates": o["candidates"][:10],
            "etim": etim.get(o["id"], []),
            "eval": {"gold": [{"article_no": a, "description": descs.get(a, "")} for a in g["gold_articles"]],
                     "acceptable": [{"article_no": a, "description": descs.get(a, "")} for a in g["acceptable_articles"]],
                     "special_order": g["expect_special_order"], "correct": line_correct(o, g),
                     "line_type": g["gold_line_type"], "note": g["specialist_note"], "failure": tax.get(o["id"])},
        })
    idx_docs = sum(1 for d in cat.docs if d["source"] == "ai_search_index")
    sources = {
        "catalog_total": len(cat), "artikellista": sum(1 for d in cat.docs if d["source"] == "artikellista"),
        "index_docs": 41, "index_extra": idx_docs, "own_brand": sum(d["own_brand"] for d in cat.docs),
        "quoted_coverage": "90/110", "etim_classes": sum(1 for _ in open(ROOT / "data" / "etim" / "classes.jsonl"))
        if (ROOT / "data" / "etim" / "classes.jsonl").exists() else None,
    }
    data = {"run": name, "metrics": metrics, "runs": runs_metrics, "taxonomy": tax_counts, "rows": rows,
            "blueprints": blueprints(rows), "sources": sources}
    (ROOT / "ui").mkdir(exist_ok=True)
    (ROOT / "ui" / "data.js").write_text("window.GLASS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    catalog = [[d["article_no"], d["name"], d["description"], d["unit"], 1 if d["own_brand"] else 0,
                "i" if d["source"] == "ai_search_index" else "a"] for d in cat.docs]
    (ROOT / "ui" / "catalog.js").write_text("window.GLASS_CATALOG = " + json.dumps(catalog, ensure_ascii=False) + ";\n",
                                            encoding="utf-8")
    print("ui/data.js", len(rows), "rows from", name, "| ui/catalog.js", len(catalog), "articles")


if __name__ == "__main__":
    main(sys.argv[1])
