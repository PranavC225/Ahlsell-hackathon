"""S2: catalog coverage and leakage audit -> out/s2_catalog_audit.md.

Run: python -m glassmap.audit
"""
from __future__ import annotations

import json

from glassmap.catalog import AzureSearch, LocalCatalog, is_own_brand
from glassmap.config import DATA, OUT
from glassmap.extract.common import quote_rows

PROJECTS = ["project-1-residential", "project-2-school", "project-3-hospital", "project-4-health-centre"]


def main():
    az = AzureSearch()
    idx_docs = az.all_docs()
    cat = LocalCatalog()
    quoted = {}
    for p in PROJECTS:
        for q in quote_rows(p):
            if q["article_no"]:
                quoted.setdefault(q["article_no"], set()).add(p.split("-")[1])
    in_idx = {n for n in quoted if az.get_by_article_no(n)}
    in_art = {n for n in quoted if any(d["source"] == "artikellista" for d in cat.get_by_article_no(n))}
    in_union = {n for n in quoted if cat.get_by_article_no(n)}
    gold = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
    gold_nos = {a for r in gold for a in r["gold_articles"] + r["acceptable_articles"]}
    gold_rows_answerable = [r for r in gold if not r["expect_special_order"]]
    gold_rows_in_union = [r for r in gold_rows_answerable
                          if any(cat.get_by_article_no(a) for a in r["gold_articles"] + r["acceptable_articles"])]
    idx_only_quoted = sum(1 for d in idx_docs if d["article_number"] in quoted)
    own_union = sum(d["own_brand"] for d in cat.docs)
    own_idx = sum(is_own_brand(d) for d in idx_docs)

    foreign = ["988113", "988366", "22007992", "748100", "BB68366", "B440K", "BB3407", "D7062", "730210", "A1021"]
    frows = []
    for t in foreign:
        a = az.keyword(t, top=5)
        loc = cat.token_hits(t)
        frows.append(f"| `{t}` | {len(a)} | {', '.join(d['article_number'] + ' ' + d['name'] for d in a[:2]) or '-'} | "
                     f"{len(loc)} | {', '.join(d['article_no'] + ' ' + d['name'] for d in loc[:2]) or '-'} |")

    missing_union = sorted(set(quoted) - in_union)
    L = ["# S2: catalog audit", "",
         f"**In one sentence:** the shared AI Search index holds **{len(idx_docs)} articles**, of which "
         f"{idx_only_quoted} are quoted articles, so on its own it is not a search space; the realistic search space "
         f"is the union with the school's ARTIKELLISTA, **{len(cat):,} articles**, which contains "
         f"**{len(in_union)}/{len(quoted)} ({100*len(in_union)/len(quoted):.0f} %)** of all distinct quoted article numbers "
         f"and the gold/acceptable article of **{len(gold_rows_in_union)}/{len(gold_rows_answerable)}** answerable gold rows.", "",
         "## Index and coverage", "",
         "| catalog | docs | distinct quoted article_no found (of %d) |" % len(quoted), "|---|---|---|",
         f"| AI Search `articles` (shared) | {len(idx_docs)} | {len(in_idx)} |",
         f"| ARTIKELLISTA (P2 packing protocol) | {sum(d['source']=='artikellista' for d in cat.docs):,} | {len(in_art)} |",
         f"| **union (used for evaluation)** | **{len(cat):,}** | **{len(in_union)}** |", "",
         f"Gold article numbers (gold + acceptable): {len(gold_nos)}; in union: {sum(1 for a in gold_nos if cat.get_by_article_no(a))}.", "",
         "Caveat for every later number: ARTIKELLISTA is the article list of one specialist's packing "
         "protocol, i.e. a fittings-heavy slice of Ahlsell's range (~7.8k of a range in the hundreds of "
         "thousands). Retrieval here is easier than against the full article master; distractors are "
         "realistic (many mirrors, hooks, dispensers) but not exhaustive.", "",
         f"Quoted article numbers missing from the union ({len(missing_union)}): " + ", ".join(f"`{n}`" for n in missing_union), "",
         "## Own brand", "",
         f"`is_own_brand` = name/description contains A-COLLECTION, A-COLL or BASIC: **{own_union}** docs in the union "
         f"({100*own_union/len(cat):.1f} %), {own_idx} in the shared index.", "",
         "## Foreign / supplier number findability", "",
         "Supplier designations live inside article names (e.g. `KATRIN 988113`). Tender `ARTIKELNR:` numbers "
         "(e.g. 22007992) are another wholesaler's numbers and are not in Ahlsell text.", "",
         "| token | AI Search hits | top hits | union token hits | top hits |", "|---|---|---|---|---|", *frows, ""]
    (OUT / "s2_catalog_audit.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:3]))


if __name__ == "__main__":
    main()
