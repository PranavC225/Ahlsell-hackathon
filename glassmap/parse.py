"""S3: requirement text -> structured record (regex layer + LLM layer, merged).

Regex wins for numbers and dimensions; the LLM wins for product type and brand.
"""
from __future__ import annotations

import re

from glassmap import llm
from glassmap.config import MODEL_MINI

# --------------------------------------------------------------------------- regex layer
ARTNO_RE = re.compile(r"(?<![\w-])(\d{6,10}[A-Z]?)(?![\w-])")
ARTNR_LABEL_RE = re.compile(r"ARTIKELN(?:R|UMMER)\s*[:.]?\s*,?\s*(\d{5,10})", re.I)
LIKV_RE = re.compile(r"eller\s+likv|el\.?\s+likv|\blikv\b|likvärdig", re.I)
DIM_X_RE = re.compile(r"\b(\d{2,4})\s*[xX×]\s*(\d{2,4})(?:\s*[xX×]\s*(\d{1,4}))?\s*(mm|cm)?", re.I)
DIM_LBL_RE = re.compile(r"\b(H|B|D|L|DJ|BREDD|HÖJD|DJUP|LÄNGD)\s*[:=]?\s*(\d{2,4})\s*(mm|cm)?(?!\d)", re.I)
LEN_RE = re.compile(r"\b(\d{3,4})\s*(mm|cm)\b", re.I)
MATERIALS = {"rostfri": "rostfritt stål", "rostfritt": "rostfritt stål", "rfr": "rostfritt stål", "krom": "krom",
             "förkromad": "krom", "blankkrom": "krom", "alu": "aluminium", "aluminium": "aluminium",
             "metall": "metall", "plast": "plast", "glas": "glas", "björk": "björk", "mässing": "mässing",
             "laminat": "laminat", "spånskiva": "spånskiva", "stål": "stål"}
COLOURS = {"vit": "vit", "vitt": "vit", "svart": "svart", "grå": "grå", "silvergrå": "grå", "blå": "blå",
           "krom": "krom", "borstad": "borstad", "polerad": "polerad"}
SCALE = {"mm": 1, "cm": 10, None: 1, "": 1}


def regex_parse(text: str) -> dict:
    t = text
    nums = []
    labelled = set(ARTNR_LABEL_RE.findall(t))
    for n in ARTNO_RE.findall(t.upper()):
        if n not in [x["value"] for x in nums]:
            nums.append({"value": n, "kind": "foreign_artikelnr" if n in labelled else "unknown"})
    dims = {"width": None, "height": None, "depth": None, "length": None}
    for m in DIM_X_RE.finditer(t):
        a, b, c, unit = m.groups()
        f = SCALE.get((unit or "").lower(), 1)
        vals = [int(a) * f, int(b) * f] + ([int(c) * f] if c else [])
        if dims["width"] is None:
            dims["width"], dims["height"] = vals[0], vals[1]
            if len(vals) > 2:
                dims["depth"] = vals[2]
    # "B:600xH:750mm" -> "B:600 H:750mm" so both labelled values are seen
    t_lbl = re.sub(r"(\d)[xX×](?=[A-Za-zÅÄÖ]{1,2}\s*[:=]?\s*\d)", r"\1 ", t)
    lbl = list(DIM_LBL_RE.finditer(t_lbl))
    for m in lbl:
        k, v, unit = m.groups()
        # "D7062" alone is a model code; accept a labelled dim with a separator, a unit, or a sibling label
        has_sep = bool(re.match(r"[A-ZÅÄÖ]+\s*[:=\s]", m.group(0), re.I)) or bool(unit)
        if not (has_sep or len(lbl) >= 2) or int(v) > 3000:
            continue
        v = int(v) * SCALE.get((unit or "").lower(), 1)
        key = {"H": "height", "HÖJD": "height", "B": "width", "BREDD": "width", "D": "depth", "DJ": "depth",
               "DJUP": "depth", "L": "length", "LÄNGD": "length"}[k.upper()]
        dims[key] = dims[key] or v
    if not any(dims.values()):
        m = LEN_RE.search(t)
        if m:
            dims["length"] = int(m.group(1)) * SCALE[m.group(2).lower()]
    low = t.lower()
    words = set(re.findall(r"[a-zåäö]+", low))
    mat = next((v for k, v in MATERIALS.items() if k in words), None)
    col = next((v for k, v in COLOURS.items() if k in words), None)
    return {"article_numbers": nums, "dimensions_mm": dims, "or_equivalent": bool(LIKV_RE.search(t)),
            "material": mat, "colour": col}


# --------------------------------------------------------------------------- LLM layer
NULLSTR = {"type": ["string", "null"]}
NULLINT = {"type": ["integer", "null"]}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "product_type": {"type": "string"},
        "product_type_en": {"type": "string"},
        "brand": NULLSTR,
        "designation": NULLSTR,
        "article_numbers": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"value": {"type": "string"}, "kind": {"type": "string",
                           "enum": ["ahlsell", "supplier", "foreign_artikelnr", "unknown"]}},
            "required": ["value", "kind"]}},
        "dimensions_mm": {"type": "object", "additionalProperties": False,
                          "properties": {k: NULLINT for k in ["width", "height", "depth", "length"]},
                          "required": ["width", "height", "depth", "length"]},
        "material": NULLSTR, "colour": NULLSTR, "finish": NULLSTR,
        "standards": {"type": "array", "items": {"type": "string"}},
        "mounting": NULLSTR,
        "or_equivalent": {"type": "boolean"},
        "other_constraints": {"type": "array", "items": {"type": "string"}},
        "catalog_names": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["product_type", "product_type_en", "brand", "designation", "article_numbers", "dimensions_mm",
                 "material", "colour", "finish", "standards", "mounting", "or_equivalent", "other_constraints",
                 "catalog_names"],
}

SYSTEM = """You read one line of a Swedish construction tender (room description, framework
specification or drawing product table) and extract what product is asked for.
Rules:
- product_type: the Swedish product noun as a wholesaler would name it, singular, lower case
  (e.g. "pappershanddukshållare", "toalettpappershållare", "kroklist", "spegel", "duschvägg").
- product_type_en: the same in English.
- brand: the manufacturer/brand named (e.g. "Katrin", "Byggbeslag", "Tork", "Gustavsberg",
  "Ahlsell A-Collection", "Ahlsell Basic"), else null. A product family ("Square", "Elegant") is not a brand.
- designation: model/type code or family name (e.g. "988113", "BB3407", "Square", "Mini Jumbo T2"), else null.
- article_numbers: every 5-10 digit number that looks like an article number. kind=foreign_artikelnr
  when labelled ARTIKELNR/ARTIKELNUMMER (another wholesaler's number), supplier when it is the brand's
  model number, else unknown.
- dimensions_mm: width/height/depth/length in millimetres when stated (B=width, H=height, D/DJ=depth, L/Längd=length).
- material, colour, finish: in Swedish, short (e.g. "rostfritt stål", "vit", "borstad").
- or_equivalent: true if the text allows "eller likvärdig(t)" / "el likv".
- other_constraints: short Swedish phrases for any other requirement (e.g. "med lås", "självhäftande", "2 krokar").
- catalog_names: 3 short article names, in the UPPER CASE style of a Swedish wholesaler's
  catalog, that a matching product could be listed under. Use the trade noun a catalog uses,
  which often differs from the tender's functional phrase (e.g. "HÅLLARE FÖR ENGÅNGSHANDSKAR"
  is sold as "HANDSKHÅLLARE"; "HÅLLARE FÖR PAPPERSMUGGAR" as "BÄGARDISPENSER"; "SKYDD MOT
  VAGNAR PÅ VÄGG" as "AVVISARLIST"). Include brand/model/size words from the text when present.
Only use what the text says. Do not guess article numbers."""


def llm_parse(text: str, model: str = MODEL_MINI) -> tuple[dict, dict]:
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
    return llm.chat_json(model, msgs, SCHEMA, max_tokens=800)


def merge(rx: dict, lm: dict) -> dict:
    out = dict(lm)
    nums = {n["value"]: n for n in lm.get("article_numbers", [])}
    for n in rx["article_numbers"]:
        if n["value"] in nums:
            if n["kind"] != "unknown":
                nums[n["value"]]["kind"] = n["kind"]
        else:
            nums[n["value"]] = n
    out["article_numbers"] = list(nums.values())
    # regex wins for dimensions: when it found any, its reading replaces the LLM's
    if any(v is not None for v in rx["dimensions_mm"].values()):
        out["dimensions_mm"] = dict(rx["dimensions_mm"])
    else:
        out["dimensions_mm"] = dict(lm.get("dimensions_mm") or {})
    out["or_equivalent"] = rx["or_equivalent"] or bool(lm.get("or_equivalent"))
    out["material"] = lm.get("material") or rx["material"]
    out["colour"] = lm.get("colour") or rx["colour"]
    return out


def parse(text: str, model: str = MODEL_MINI) -> tuple[dict, dict]:
    rx = regex_parse(text)
    lm, meta = llm_parse(text, model)
    return merge(rx, lm), meta
