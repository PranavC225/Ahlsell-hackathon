"""S4: multi-route candidate generation over the local catalog union.

Routes (provenance kept per candidate):
  number     exact article number lookup + the number/designation as a token inside names
  brand_des  keyword "<brand> <designation>" and "<designation>"
  type_attr  keyword product type + dimensions + material/colour
  catalog_name  keyword + embedding of 3 catalog-style names the parser proposes
  semantic   text-embedding-3-large of the normalised requirement
  own_brand  semantic + type keyword restricted to A-Collection / Basic docs
Fusion: reciprocal-rank fusion over routes (k=60); top 20 returned.
"""
from __future__ import annotations

import re

from glassmap.catalog import LocalCatalog, local
from glassmap.config import EMBED_MODEL
from glassmap.llm import embed, log_prompt

RRF_K = 60
ROUTE_WEIGHT = {"number": 2.0, "brand_des": 1.5, "type_attr": 1.0, "catalog_name": 1.0, "semantic": 1.0,
                "own_brand": 0.5}


def designation_variants(des: str) -> list[str]:
    """Supplier designations as they appear in Ahlsell names: 'BB3407' is sold as 'A3407',
    'Base 200' as 'BASE 200'. Pure string variants, no product knowledge."""
    out = []
    for tok in re.findall(r"[A-ZÅÄÖ]*\d+[A-Z]?", des.upper()):
        out.append(tok)
        m = re.fullmatch(r"BB(\d+)", tok)
        if m:
            out += [f"A{m.group(1)}", m.group(1)]
    return list(dict.fromkeys(out))


def normalised_query(p: dict, raw: str) -> str:
    dims = " ".join(f"{k} {v}" for k, v in (p.get("dimensions_mm") or {}).items() if v)
    parts = [p.get("product_type") or "", p.get("brand") or "", p.get("designation") or "",
             p.get("material") or "", p.get("colour") or "", dims, raw]
    return " | ".join(x for x in parts if x)


def candidates(raw: str, parsed: dict, top: int = 20, cat: LocalCatalog | None = None) -> list[dict]:
    cat = cat or local()
    routes: dict[str, list] = {r: [] for r in ROUTE_WEIGHT}
    queries = []

    # 1. exact numbers and designation tokens
    toks = [a["value"] for a in parsed.get("article_numbers", [])]
    if parsed.get("designation"):
        toks += designation_variants(parsed["designation"])
    for t in dict.fromkeys(toks):
        queries.append(f"number:{t}")
        for d in cat.get_by_article_no(t) + cat.token_hits(t):
            routes["number"].append(d)

    # 2. brand + designation
    if parsed.get("designation"):
        for q in [f"{parsed.get('brand') or ''} {parsed['designation']}".strip(), parsed["designation"]]:
            queries.append(q)
            routes["brand_des"] += [d for d, _ in cat.keyword(q, top=15)]

    # 3. type + attributes
    dims = [str(v) for v in (parsed.get("dimensions_mm") or {}).values() if v]
    q3 = " ".join([parsed.get("product_type") or ""] + dims + [parsed.get("material") or "", parsed.get("colour") or ""]).strip()
    if q3:
        queries.append(q3)
        routes["type_attr"] = [d for d, _ in cat.keyword(q3, top=20)]

    # 3b. catalog-style names proposed by the parser (bridges tender phrase -> catalog noun)
    names = [n for n in parsed.get("catalog_names", []) if n.strip()][:3]
    if names:
        nv = embed(EMBED_MODEL, names)
        per = [[d for d, _ in cat.keyword(n, top=10)] + [d for d, _ in cat.semantic(v, top=10)] for n, v in zip(names, nv)]
        routes["catalog_name"] = [d for grp in zip(*per) for d in grp]  # interleave
        queries += names

    # 4. semantic, 5. own brand
    nq = normalised_query(parsed, raw)
    queries.append(nq)
    qv = embed(EMBED_MODEL, [nq])[0]
    routes["semantic"] = [d for d, _ in cat.semantic(qv, top=30)]
    ob = [d for d, _ in cat.semantic(qv, top=5, own_brand_only=True)]
    if parsed.get("product_type"):
        ob += [d for d, _ in cat.keyword(parsed["product_type"], top=5, own_brand_only=True)]
    routes["own_brand"] = ob

    for q in queries:
        log_prompt("search", q)

    score: dict[int, float] = {}
    hit: dict[int, list[str]] = {}
    for r, docs in routes.items():
        seen = set()
        rank = 0
        for d in docs:
            if d["idx"] in seen:
                continue
            seen.add(d["idx"])
            score[d["idx"]] = score.get(d["idx"], 0) + ROUTE_WEIGHT[r] / (RRF_K + rank)
            hit.setdefault(d["idx"], []).append(r)
            rank += 1
    order = sorted(score, key=lambda i: -score[i])[:top]
    return [{**cat.docs[i], "rrf": round(score[i], 5), "routes_hit": hit[i]} for i in order]
