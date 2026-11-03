"""ETIM as the join key for the vocabulary gap found in S8.

For every gold row whose answer is in the catalog, classify (a) the tender requirement (via the S3
parser's product_type_en) and (b) the specialist's catalog article (its Swedish catalog text run
through the same parser) into ETIM classes, and check whether they share a class. Reported
separately for the S8 vocabulary-gap search misses, where tender text and catalog text share no
words. -> out/etim_bridge.md
  GLASS_STEP=ETIM-bridge python -m etim.bridge
"""
from __future__ import annotations

import json

from etim.matcher import from_glassmap, match
from glassmap.catalog import doc_text, local
from glassmap.config import DATA, OUT
from glassmap.parse import parse
from glassmap.taxonomy import VOCAB_GAP


def top_classes(parsed, raw, k=3):
    item = from_glassmap(parsed, raw)
    item.attributes = {}
    return match(item, top_k=k, use_bsdd_search=False)


def main():
    cat = local()
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    parsed = {json.loads(l)["id"]: json.loads(l)["parsed"] for l in open(OUT / "parse_gpt-5.4-mini.jsonl", encoding="utf-8")}
    rows = []
    for g in gold:
        arts = [a for a in g["gold_articles"] if cat.get_by_article_no(a)]
        if g["expect_special_order"] or not arts:
            continue
        d = cat.get_by_article_no(arts[0])[0]
        ap, _ = parse(doc_text(d))
        rq = top_classes(parsed[g["id"]], g["requirement_text"])
        ac = top_classes(ap, doc_text(d))
        r1 = rq[0].code if rq else None
        a1 = ac[0].code if ac else None
        share3 = bool({c.code for c in rq} & {c.code for c in ac})
        rows.append({"id": g["id"], "gap": g["id"] in VOCAB_GAP, "req": g["requirement_text"][:70], "art": doc_text(d)[:60],
                     "req_cls": f"{r1} {rq[0].name if rq else ''}", "art_cls": f"{a1} {ac[0].name if ac else ''}",
                     "top1_same": r1 == a1, "top3_overlap": share3})
    def rate(rs, k):
        return f"{sum(r[k] for r in rs)}/{len(rs)}"
    gap = [r for r in rows if r["gap"]]
    L = ["# ETIM as the join key: does the tender line land in the same ETIM class as the article the specialist chose?", "",
         "Requirement → ETIM via the parser's English product type; catalog article → ETIM via the same parser on the "
         "Swedish catalog text. Matcher: etim/matcher.py (attributes off, classification only).", "",
         "| subset | rows | same top-1 class | top-3 overlap |", "|---|---|---|---|",
         f"| all gold rows with the answer in the catalog | {len(rows)} | {rate(rows, 'top1_same')} | {rate(rows, 'top3_overlap')} |",
         f"| S8 vocabulary-gap search misses | {len(gap)} | {rate(gap, 'top1_same')} | {rate(gap, 'top3_overlap')} |", "",
         "Reading: where the tender says \"HÅLLARE FÖR FLYTANDE TVÅL\" and the catalog says \"TVÅLAUTOMAT\", text search "
         "fails, but both sides can be put in the same ETIM class. An ETIM class code on every Ahlsell article (Ahlsell's "
         "own product data has it; our 7.8k-article extract does not) would turn these search misses into a filter.", "",
         "| id | vocab gap | requirement | requirement class | article | article class | same top-1 | top-3 overlap |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['id']} | {'yes' if r['gap'] else ''} | {r['req']} | {r['req_cls']} | {r['art']} | {r['art_cls']} | "
                 f"{'yes' if r['top1_same'] else 'no'} | {'yes' if r['top3_overlap'] else 'no'} |")
    (OUT / "etim_bridge.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[4:8]))


if __name__ == "__main__":
    main()
