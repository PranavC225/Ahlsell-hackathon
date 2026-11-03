"""Golden-set report for the ETIM matcher: top-1 / top-3 hit rate -> out/etim_golden.md

  python -m etim.golden [--warm]   (--warm first fetches class details for the candidates, slowly)
"""
from __future__ import annotations

import json
import sys
import time

from etim.matcher import BlueprintItem, index, match
from glassmap.config import OUT, ROOT

FIX = ROOT / "tests" / "fixtures" / "etim_golden.json"


def warm(items, k=10):
    """Fetch details for the top-k candidates of every item, one at a time (bSDD rate limit)."""
    from etim.client import BsddClient
    cl = BsddClient()
    idx = index()
    codes = []
    for it in items:
        for c in match(BlueprintItem(**{k2: it[k2] for k2 in ("raw_text", "query_en")}), top_k=k, use_bsdd_search=False):
            codes.append(c.code)
        codes += it["expected"]
    codes = [c for c in dict.fromkeys(codes) if not cl.cached_class(idx.classes[idx.by_code[c]].uri)]
    print("warming", len(codes), "classes", flush=True)
    for c in codes:
        try:
            cl.get_class(idx.classes[idx.by_code[c]].uri, retries=10)
        except Exception as e:  # noqa: BLE001
            print("FAIL", c, str(e)[:60], flush=True)
        time.sleep(1.0)


def main(do_warm=False):
    items = json.load(open(FIX, encoding="utf-8"))["items"]
    if do_warm:
        warm(items)
    rows, t1, t3, lat = [], 0, 0, []
    for it in items:
        t0 = time.time()
        res = match(BlueprintItem(raw_text=it["raw_text"], query_en=it["query_en"], attributes=it.get("attributes", {}),
                                  ifc_entity=it.get("ifc_entity")), top_k=5)
        lat.append(time.time() - t0)
        codes = [c.code for c in res]
        h1 = codes[:1] and codes[0] in it["expected"]
        h3 = any(c in it["expected"] for c in codes[:3])
        t1 += bool(h1)
        t3 += bool(h3)
        rows.append(f"| {it['raw_text']} | {it['query_en']} | {', '.join(it['expected'])} | "
                    + "; ".join(f"{c.code} {c.name} ({c.confidence:.2f})" for c in res[:3]) + f" | {'yes' if h1 else 'no'} | {'yes' if h3 else 'no'} |")
    n = len(items)
    lat_sorted = sorted(lat)
    L = ["# ETIM matcher: golden set", "",
         f"Index: {len(index()):,} classes (ETIM 10.0 + ETIM Modelling Classes 2025, from bSDD). Embeddings: "
         "text-embedding-3-large (team decision). Hit = an expected class in the top 3.", "",
         f"**top-1: {t1}/{n} ({100*t1/n:.0f} %), top-3: {t3}/{n} ({100*t3/n:.0f} %)**. "
         f"Latency per query (warm caches): median {1000*lat_sorted[n//2]:.0f} ms, max {1000*lat_sorted[-1]:.0f} ms.", "",
         "| raw text | query_en | expected | top 3 (confidence) | top-1 | top-3 |", "|---|---|---|---|---|---|", *rows]
    (OUT / "etim_golden.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:6]))


if __name__ == "__main__":
    main("--warm" in sys.argv)
