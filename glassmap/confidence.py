"""S5: evidence-based confidence (never the model's self-reported number).

  +0.4  an extracted article number or brand+designation matched exactly
  +0..0.4  share of stated attributes that are `match` for the chosen article
  -0.2  per `mismatch` on a stated dimension or function/product type
  +0.1  the chosen article was found by 2 or more retrieval routes
  -0.15 margin penalty if the runner-up's attribute score is within 10 % of the chosen one
Bands: green >= GREEN, amber >= AMBER, else red; special_order / no_match are always red.
Thresholds were fixed before looking at results (P4, the designated tuning project, has only
4 rows that expect an article, too few to tune on); they are reported frozen.
"""
from __future__ import annotations

import re

GREEN, AMBER = 0.75, 0.45
HARD_KINDS = {"dimension", "function", "product_type"}


def _table(res: dict, role: str) -> list[dict]:
    for e in res.get("evaluated", []):
        if e["role"] == role:
            return e["attributes"]
    return []


def attr_score(attrs: list[dict]) -> float:
    if not attrs:
        return 0.0
    return sum(a["status"] == "match" for a in attrs) / len(attrs)


def exact_identifier_hit(parsed: dict, cand: dict | None) -> bool:
    if not cand:
        return False
    text = f"{cand['name']} {cand.get('description', '')}".upper()
    toks = set(re.findall(r"[0-9A-ZÅÄÖ\-]+", text))
    if cand["article_no"].upper() in {a["value"].upper() for a in parsed.get("article_numbers", [])}:
        return True
    for a in parsed.get("article_numbers", []):
        if a["value"].upper() in toks:
            return True
    generic = {"AHLSELL", "A-COLLECTION", "TYP", "TYPE", "MED", "OCH", "FÖR", "DISPENSER", "VIT", "ROSTFRI"}
    des = (parsed.get("designation") or "").upper()
    # model codes (with digits) and named product families of 4+ letters ("SQUARE", "ELEGANT", "BASIC")
    des_toks = [t for t in re.findall(r"[0-9A-ZÅÄÖ\-]+", des)
                if (re.search(r"\d", t) or len(t) >= 4) and t not in generic]
    brand = [b for b in re.findall(r"[0-9A-ZÅÄÖ\-]+", (parsed.get("brand") or "").upper()) if b not in generic]
    return bool(des_toks) and all(t in toks for t in des_toks) and (not brand or any(b in toks for b in brand))


def confidence(res: dict, parsed: dict, cands: list[dict]) -> dict:
    by_no = {c["article_no"]: c for c in cands}
    chosen = by_no.get(res.get("article_no") or "")
    if res["decision"] in ("special_order", "no_match") or not chosen:
        return {"score": 0.0, "band": "red", "parts": {"reason": res["decision"]}}
    attrs = _table(res, "chosen")
    parts = {}
    parts["identifier"] = 0.4 if exact_identifier_hit(parsed, chosen) else 0.0
    s1 = attr_score(attrs)
    parts["attributes"] = round(0.4 * s1, 3)
    mism = sum(1 for a in attrs if a["status"] == "mismatch" and a["kind"] in HARD_KINDS)
    parts["hard_mismatch"] = -0.2 * mism
    parts["multi_route"] = 0.1 if len(chosen.get("routes_hit", [])) >= 2 else 0.0
    ru = _table(res, "runner_up")
    parts["margin"] = -0.15 if ru and attr_score(ru) >= 0.9 * s1 else 0.0
    score = max(0.0, min(1.0, sum(parts.values())))
    band = "green" if score >= GREEN else "amber" if score >= AMBER else "red"
    return {"score": round(score, 3), "band": band, "parts": parts}
