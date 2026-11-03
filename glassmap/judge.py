"""S5: the judge. Compares candidates attribute by attribute and decides.

Input: raw requirement text, parsed record, up to N fused candidates (catalog text only).
Output (JSON): decision, article_no, own_brand_alternative, runner_up, reasoning,
evaluated (attribute tables for chosen / runner-up / own-brand alternative), missing_info.
"""
from __future__ import annotations

import json

from glassmap import llm
from glassmap.config import MODEL_JUDGE

NON_STOCK = "CÄÄ75"
STATUS = {"type": "string", "enum": ["match", "mismatch", "unknown"]}
KIND = {"type": "string", "enum": ["product_type", "function", "brand", "designation", "dimension", "material",
                                   "colour", "finish", "standard", "compatibility", "mounting", "other"]}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "decision": {"type": "string", "enum": ["exact", "equivalent", "own_brand_equivalent", "special_order", "no_match"]},
        "article_no": {"type": ["string", "null"]},
        "own_brand_alternative": {"type": ["string", "null"]},
        "runner_up": {"type": ["string", "null"]},
        "reasoning": {"type": "string"},
        "evaluated": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "article_no": {"type": "string"},
                "role": {"type": "string", "enum": ["chosen", "runner_up", "own_brand_alternative"]},
                "attributes": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"attribute": {"type": "string"}, "kind": KIND, "required": {"type": "string"},
                                   "catalog_evidence": {"type": "string"}, "status": STATUS},
                    "required": ["attribute", "kind", "required", "catalog_evidence", "status"]}}},
            "required": ["article_no", "role", "attributes"]}},
        "missing_info": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["decision", "article_no", "own_brand_alternative", "runner_up", "reasoning", "evaluated", "missing_info"],
}

SYSTEM = f"""You are a product specialist at Ahlsell, a Swedish wholesaler. A tender line asks for a
product; you pick the orderable Ahlsell article from the candidate list, or say that none fits.

Decide with evidence, using only the candidate catalog text:
- Compare each plausible candidate on every attribute the requirement states: product type and
  function, brand, designation/model, each dimension, material, colour/finish, standards,
  compatibility (what it fits, e.g. rod diameter, glass thickness, refill system), mounting.
- decision:
  * "exact": the named brand+model (or a stated article number) is in the list.
  * "equivalent": no exact item, but a candidate matches function and every stated dimension,
    and the text allows an equivalent ("eller likvärdig") or names no brand.
  * "own_brand_equivalent": the best match is an Ahlsell own brand (A-Collection / Basic) standing
    in for another brand.
  * "special_order": the requirement names a specific product that is not a stock article
    (e.g. a size or model not in the list). Candidates with article number {NON_STOCK} are
    Ahlsell's non-stock/special-order placeholder: if one of them is the best match, choose
    "special_order" and set article_no to null.
  * "no_match": nothing in the list fits the function.
- article_no: the chosen article number exactly as listed (null for special_order/no_match).
- Business rule: when the requirement names a non-Ahlsell brand and an own-brand candidate
  (marked own_brand) matches on function and every stated dimension, put the named-brand
  match in article_no and the own-brand one in own_brand_alternative. Otherwise null.
- runner_up: the second-best candidate's article number, or null.
- evaluated: attribute tables for the chosen article, the runner-up and the own-brand
  alternative (each that exists). One row per stated requirement attribute; status is
  match / mismatch / unknown (unknown when the catalog text does not say). Quote the catalog
  words you relied on in catalog_evidence.
- reasoning: at most 2 sentences a specialist can check quickly.
- missing_info: what the requirement or catalog text does not tell you that would change the choice.
Never invent article numbers. Prefer saying special_order or no_match over a weak guess."""

# v2 (after the first full run): separate the decision from the confidence. The judge decides on
# function; uncertainty is expressed in the attribute table and missing_info, and the
# evidence-based confidence (glassmap/confidence.py) turns it into a band. Written from the
# failure pattern (judge answered no_match while a same-function article was listed), not from
# individual gold rows.
SYSTEM_V2 = SYSTEM.replace(
    "Never invent article numbers. Prefer saying special_order or no_match over a weak guess.",
    """Never invent article numbers.
- Do not refuse because the catalog text is terse: if a candidate has the requested function
  and contradicts none of the stated attributes, choose it ("equivalent" if brand/model differ
  or are unknown) and record the unverifiable attributes as unknown and in missing_info. The
  confidence shown to the specialist is computed from your attribute table, not from the decision.
- Use "no_match" only when no candidate has the requested function, and "special_order" when the
  text names a specific model/size that is clearly absent (or a non-stock placeholder fits best).
- When the requirement names a brand that is not Ahlsell's own (anything other than
  A-Collection / Basic) and a candidate marked own_brand has the same function, always fill
  own_brand_alternative with the best such candidate, and include its attribute table.""")


def system_prompt(version: str) -> str:
    return SYSTEM_V2 if version == "v2" else SYSTEM


def format_candidates(cands: list[dict]) -> str:
    lines = []
    for c in cands:
        tag = " [own_brand]" if c.get("own_brand") else ""
        tag += " [non-stock placeholder]" if c["article_no"] == NON_STOCK else ""
        lines.append(f"- {c['article_no']}: {c['name']} | {c.get('description', '')} | unit {c.get('unit', '')}{tag}")
    return "\n".join(lines)


def judge(raw: str, parsed: dict, cands: list[dict], model: str = MODEL_JUDGE, context: str = "",
          prompt: str = "v1") -> tuple[dict, dict]:
    p = {k: v for k, v in parsed.items() if k != "catalog_names"}
    user = (f"Requirement text:\n{raw}\n\n"
            + (f"Document context: {context}\n\n" if context else "")
            + f"Parsed requirement:\n{json.dumps(p, ensure_ascii=False)}\n\n"
            f"Candidates ({len(cands)}):\n{format_candidates(cands)}")
    msgs = [{"role": "system", "content": system_prompt(prompt)}, {"role": "user", "content": user}]
    out, meta = llm.chat_json(model, msgs, SCHEMA, max_tokens=4000, temperature=None if "gpt-5" in model else 0)
    valid = {c["article_no"] for c in cands}
    for k in ("article_no", "own_brand_alternative", "runner_up"):
        if out.get(k) and out[k] not in valid:
            out.setdefault("warnings", []).append(f"{k} {out[k]} not among candidates; dropped")
            out[k] = None
    if out.get("article_no") == NON_STOCK:
        out["decision"], out["article_no"] = "special_order", None
    if out["decision"] in ("exact", "equivalent", "own_brand_equivalent") and not out.get("article_no"):
        out["decision"] = "no_match"
    return out, meta
