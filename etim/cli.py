"""R5 CLI:  python -m etim.cli "ball valve" --attr "housing material=brass" --attr "nominal width (DN)=20"
Prints confidence, code, name, parent and per-feature checks. Candidates below the confidence
floor are marked (greyed out in the UI)."""
from __future__ import annotations

import argparse
import time

from etim import config
from etim.matcher import BlueprintItem, match


def parse_value(v: str):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rank plausible ETIM classes for an item")
    ap.add_argument("query_en")
    ap.add_argument("--raw", default="")
    ap.add_argument("--attr", action="append", default=[], help="key=value (English ETIM-style key)")
    ap.add_argument("--ifc", default=None)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--no-bsdd", action="store_true", help="embedding index only (no bSDD text search)")
    a = ap.parse_args(argv)
    attrs = dict((k.strip(), parse_value(v.strip())) for k, v in (x.split("=", 1) for x in a.attr))
    t0 = time.time()
    res = match(BlueprintItem(raw_text=a.raw or a.query_en, query_en=a.query_en, attributes=attrs, ifc_entity=a.ifc),
                top_k=a.top, use_bsdd_search=not a.no_bsdd)
    dt = time.time() - t0
    for c in res:
        flag = "  (below floor)" if c.below_floor else ""
        print(f"{c.confidence:.2f}  {c.code}  {c.name}  [{c.parent}]{flag}")
        for ch in c.checks:
            print(f"        {ch.status:8s} {ch.feature} ({ch.code}) given={ch.given!r}")
    print(f"-- {len(res)} candidates in {1000*dt:.0f} ms (floor {config.CONFIDENCE_FLOOR})")


if __name__ == "__main__":
    main()
