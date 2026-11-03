"""Score a parse file against the hand labels: python -m glassmap.parse_eval out/parse_<model>.jsonl"""
from __future__ import annotations

import json
import sys

from rapidfuzz import fuzz

from glassmap.config import ROOT

HAND = ROOT / "tests" / "fixtures" / "parse_hand.json"


def norm(s):
    return (s or "").strip().lower()


def type_ok(got, acc):
    g = norm(got)
    return any(g == a or fuzz.ratio(g, a) >= 90 or (a in g and len(a) >= 5) for a in acc)


def brand_ok(got, acc):
    g = norm(got)
    if acc is None:
        return g in ("", "null", "none")
    return any(a in g for a in acc)


def score(path) -> dict:
    hand = {k: v for k, v in json.load(open(HAND, encoding="utf-8")).items() if not k.startswith("_")}
    rows = {json.loads(l)["id"]: json.loads(l) for l in open(path, encoding="utf-8")}
    res = []
    for k, lab in hand.items():
        p = rows[k]["parsed"]
        nums = {a["value"] for a in p.get("article_numbers", [])}
        res.append({"id": k, "type": type_ok(p.get("product_type"), lab["product_type"]),
                    "brand": brand_ok(p.get("brand"), lab["brand"]),
                    "numbers": set(lab["numbers"]) <= nums,
                    "got": (p.get("product_type"), p.get("brand"), sorted(nums))})
    n = len(res)
    return {"n": n, "type": sum(r["type"] for r in res), "brand": sum(r["brand"] for r in res),
            "type_and_brand": sum(r["type"] and r["brand"] for r in res),
            "numbers": sum(r["numbers"] for r in res), "rows": res}


if __name__ == "__main__":
    s = score(sys.argv[1])
    for r in s["rows"]:
        if not (r["type"] and r["brand"] and r["numbers"]):
            print("MISS", r)
    print({k: v for k, v in s.items() if k != "rows"})
