"""S4: run candidate generation on all gold rows, measure recall@k -> out/s4_recall.md.

Run: python -m glassmap.run_retrieve
"""
from __future__ import annotations

import collections
import json

from glassmap.catalog import local
from glassmap.config import DATA, OUT
from glassmap.retrieve import candidates

CANDS = OUT / "s4_candidates.jsonl"


def load_parsed(model_slug="gpt-5.4-mini"):
    return {json.loads(l)["id"]: json.loads(l)["parsed"] for l in open(OUT / f"parse_{model_slug}.jsonl", encoding="utf-8")}


def answer_set(r):
    return set(r["gold_articles"]) | set(r["acceptable_articles"])


def main():
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    parsed = load_parsed()
    cat = local()
    _ = cat.emb  # embed the catalog once (cached)
    out = []
    for r in gold:
        c = candidates(r["requirement_text"], parsed[r["id"]], top=20, cat=cat)
        out.append({"id": r["id"], "candidates": [{k: d[k] for k in ("article_no", "name", "description", "unit",
                                                                       "source", "own_brand", "rrf", "routes_hit")} for d in c]})
    with open(CANDS, "w", encoding="utf-8") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")

    by_id = {o["id"]: o["candidates"] for o in out}
    rows = [r for r in gold if not r["expect_special_order"]]
    in_cat = [r for r in rows if any(cat.get_by_article_no(a) for a in answer_set(r))]

    def rec(rs, k, route=None):
        n = 0
        for r in rs:
            cs = by_id[r["id"]][:k]
            if route:
                cs = [c for c in cs if route in c["routes_hit"]]
            n += any(c["article_no"] in answer_set(r) for c in cs)
        return n

    L = ["# S4: candidate generation recall", "",
         f"Catalog: local union of {len(cat):,} articles (see s2). Rows: {len(rows)} gold rows that expect an "
         f"article (special-order rows excluded); **{len(in_cat)}** of them have a gold/acceptable article in the catalog.", "",
         "| subset | rows | recall@1 | recall@5 | recall@10 | recall@20 |", "|---|---|---|---|---|---|"]
    for name, rs in [("all answerable rows", rows), ("gold article in catalog", in_cat)]:
        L.append(f"| {name} | {len(rs)} | " + " | ".join(f"{rec(rs, k)} ({100*rec(rs, k)/max(1,len(rs)):.0f} %)" for k in (1, 5, 10, 20)) + " |")
    L += ["", "## Per route (gold found by this route within the fused top 20, catalog subset)", "",
          "| route | rows found | share |", "|---|---|---|"]
    for route in ["number", "brand_des", "type_attr", "catalog_name", "semantic", "own_brand"]:
        n = rec(in_cat, 20, route)
        L.append(f"| {route} | {n} | {100*n/max(1,len(in_cat)):.0f} % |")
    L += ["", "## Per project (catalog subset, recall@20)", "", "| project | rows | recall@20 |", "|---|---|---|"]
    for p in sorted({r["project"] for r in in_cat}):
        rs = [r for r in in_cat if r["project"] == p]
        L.append(f"| {p} | {len(rs)} | {rec(rs, 20)} ({100*rec(rs, 20)/len(rs):.0f} %) |")
    misses = [r for r in in_cat if not any(c["article_no"] in answer_set(r) for c in by_id[r["id"]])]
    L += ["", f"## Misses in the catalog subset ({len(misses)}): search problems for S8", ""]
    for r in misses:
        top = by_id[r["id"]][0]
        L.append(f"- `{r['id']}`: \"{r['requirement_text'][:110]}\" (gold {', '.join(sorted(answer_set(r)))}); "
                 f"top-1 was {top['article_no']} {top['name']}")
    notcat = [r for r in rows if r not in in_cat]
    L += ["", f"## Gold not in catalog ({len(notcat)}): data problems by construction", ""]
    L += [f"- `{r['id']}` (gold {', '.join(r['gold_articles'])})" for r in notcat]
    (OUT / "s4_recall.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:8]))


if __name__ == "__main__":
    main()
