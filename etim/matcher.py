"""R3 + R4: rank all plausible ETIM classes for a blueprint/tender item.

Recall over precision: several ranked candidates with a confidence in [0, 1] and a one-line
explanation each; never a single forced answer, never empty if any similarity > 0.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from rapidfuzz import fuzz

from etim import config
from etim.client import BsddClient, EtimClass, EtimFeature

# --------------------------------------------------------------------------- data types


@dataclass
class BlueprintItem:
    raw_text: str
    query_en: str
    attributes: dict[str, Any] = field(default_factory=dict)
    ifc_entity: str | None = None


@dataclass
class FeatureCheck:
    feature: str
    code: str
    given: Any
    status: Literal["match", "mismatch", "unknown"]


@dataclass
class EtimCandidate:
    code: str
    name: str
    parent: str | None
    ifc: list[str]
    confidence: float
    text_score: float
    attr_score: float | None
    checks: list[FeatureCheck]
    explanation: str
    below_floor: bool = False
    dictionary: str = ""


# --------------------------------------------------------------------------- R4 alignment


def norm_key(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\(.*?\)", " ", s)                  # drop "(DN)", "(mm)"
    s = re.sub(r"[^a-z0-9åäöüé]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _embed(texts: list[str]) -> np.ndarray:
    from glassmap.llm import embed
    return embed(config.EMBED_MODEL, texts)


def align_attributes(attrs: dict[str, Any], etim_class: EtimClass, use_embeddings: bool = True,
                     embedder=_embed) -> tuple[dict[str, tuple[EtimFeature, Any]], list[str]]:
    """Map attribute keys to the class's features: exact name, then normalised name, then
    embedding similarity above ALIGN_THRESHOLD. Returns ({feature_code: (feature, value)}, unaligned_keys)."""
    feats = etim_class.features
    by_name = {f.name: f for f in feats}
    by_norm = {}
    for f in feats:
        by_norm.setdefault(norm_key(f.name), f)
    aligned: dict[str, tuple[EtimFeature, Any]] = {}
    pending = []
    for k, v in attrs.items():
        f = by_name.get(k) or by_norm.get(norm_key(k))
        if f is None:
            # near-synonym by token containment ("material" -> "Housing material" only if unique)
            hits = [g for g in feats if norm_key(k) and norm_key(k) in norm_key(g.name)]
            f = hits[0] if len(hits) == 1 else None
        if f is not None and f.code not in aligned:
            aligned[f.code] = (f, v)
        else:
            pending.append(k)
    unaligned = []
    if pending and feats and use_embeddings:
        names = [f.name for f in feats]
        E = embedder(pending + names)
        q, F = E[: len(pending)], E[len(pending):]
        S = q @ F.T
        for i, k in enumerate(pending):
            j = int(np.argmax(S[i]))
            if S[i, j] >= config.ALIGN_THRESHOLD and feats[j].code not in aligned:
                aligned[feats[j].code] = (feats[j], attrs[k])
            else:
                unaligned.append(k)
    else:
        unaligned = pending
    return aligned, unaligned


# --------------------------------------------------------------------------- feature checks
UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = NUM_RE.search(str(v))
    return float(m.group(0).replace(",", ".")) if m else None


def _unit(v) -> str | None:
    m = re.search(r"\b(mm|cm|m|bar|°c|w|v|a|l)\b", str(v).lower())
    return m.group(1) if m else None


def check_value(f: EtimFeature, given: Any) -> Literal["match", "mismatch", "unknown"]:
    dt = (f.data_type or "").lower()
    if dt == "boolean":
        if isinstance(given, bool):
            return "match"
        s = str(given).strip().lower()
        return "match" if s in ("true", "false", "yes", "no", "ja", "nej") else "mismatch"
    if f.allowed_values:
        g = str(given).strip().lower()
        gn = _num(given)
        for a in f.allowed_values:
            al = a.lower()
            if g == al or (len(g) >= 3 and (g in al or al in g)) or fuzz.token_set_ratio(g, al) >= 90:
                return "match"
            an = _num(a)
            if gn is not None and an is not None:
                if "dn" in f.name.lower() or "dn" in al:
                    if gn == an or f"dn {int(gn)}" == al:
                        return "match"
                elif an and abs(gn - an) / abs(an) <= config.NUMERIC_TOL:
                    return "match"
        return "mismatch"
    if dt in ("real", "integer", "number"):
        n = _num(given)
        if n is None:
            return "mismatch"
        gu, fu = _unit(given), (f.units[0].lower() if f.units else None)
        if gu and fu and gu != fu and not (gu in UNIT_MM and fu in UNIT_MM):
            return "mismatch"            # incompatible unit (e.g. mm given for a bar feature)
        return "match"                   # a numeric value of a compatible kind for a feature the class has
    return "unknown"                     # free-text feature: nothing to compare against


# --------------------------------------------------------------------------- matcher
_index = None
_client = None


def index():
    global _index
    if _index is None:
        from etim.index import EtimIndex
        _index = EtimIndex()
    return _index


def client():
    global _client
    if _client is None:
        _client = BsddClient()
    return _client


def text_norm(cos: float) -> float:
    """Cosine of text-embedding-3-large between short texts lives roughly in [0.15, 0.75]."""
    return float(min(1.0, max(0.0, (cos - 0.15) / 0.6)))


def match(item: BlueprintItem, top_k: int = 10, k_embed: int = 30, k_search: int = 10,
          use_bsdd_search: bool = True, embedder=_embed) -> list[EtimCandidate]:
    idx = index()
    qtext = item.query_en.strip() or item.raw_text
    qv = embedder([qtext])[0]
    pool = dict(idx.nearest(qv, k_embed))           # idx -> cosine
    in_search = set()
    if use_bsdd_search and item.query_en.strip():
        try:
            for s in client().search_classes(item.query_en, k_search):
                if s.code in idx.by_code:
                    i = idx.by_code[s.code]
                    in_search.add(i)
                    pool.setdefault(i, float(idx.E[i] @ qv))
        except Exception:  # noqa: BLE001 - offline / bSDD down: embedding-only
            pass
    out = []
    for i, cos in pool.items():
        c = idx.full(i) if item.attributes else idx.classes[i]
        ts = text_norm(cos) + (config.BSDD_SEARCH_BOOST if i in in_search else 0.0)
        ts = min(1.0, ts)
        aligned, unaligned = align_attributes(item.attributes, c, embedder=embedder) if item.attributes else ({}, [])
        checks = [FeatureCheck(f.name, code, v, check_value(f, v)) for code, (f, v) in aligned.items()]
        checks += [FeatureCheck(k, "", item.attributes[k], "unknown") for k in unaligned]
        known = [ch for ch in checks if ch.status != "unknown"]
        attr = (sum(ch.status == "match" for ch in known) / len(known)) if known else None
        mism = sum(ch.status == "mismatch" for ch in known)
        bonus = config.IFC_BONUS if item.ifc_entity and item.ifc_entity in c.ifc else 0.0
        if attr is None:
            conf = ts + bonus
        else:
            conf = config.W_TEXT * ts + config.W_ATTR * attr + bonus - config.MISMATCH_PENALTY * mism
        conf = round(float(min(1.0, max(0.0, conf))), 4)
        bits = [f"text {ts:.2f}" + (" (also in bSDD search)" if i in in_search else "")]
        if attr is not None:
            bits.append(f"{sum(ch.status == 'match' for ch in known)}/{len(known)} stated attributes fit")
        if mism:
            bits.append(f"{mism} mismatch")
        if bonus:
            bits.append(f"IFC {item.ifc_entity}")
        expl = f"{c.name} ({c.parent or 'no parent'}): " + ", ".join(bits) + "."
        out.append(EtimCandidate(code=c.code, name=c.name, parent=c.parent, ifc=c.ifc, confidence=conf,
                                 text_score=round(ts, 4), attr_score=None if attr is None else round(attr, 4),
                                 checks=checks, explanation=expl, below_floor=conf < config.CONFIDENCE_FLOOR,
                                 dictionary=c.dictionary))
    out.sort(key=lambda x: (-x.confidence, x.code))
    return out[:top_k]


# --------------------------------------------------------------------------- adapter (flagged)
SV_EN = {"rostfritt stål": "stainless steel", "rostfri": "stainless steel", "krom": "chrome", "vit": "white",
         "svart": "black", "aluminium": "aluminium", "plast": "plastic", "glas": "glass", "mässing": "brass",
         "metall": "metal", "björk": "birch", "laminat": "laminate"}


def from_glassmap(parsed: dict, raw_text: str) -> BlueprintItem:
    """THIN ADAPTER (flagged per spec): glassmap's S3 parser output -> BlueprintItem. query_en is the
    parser's product_type_en; Swedish material/colour words are mapped by a small table."""
    attrs: dict[str, Any] = {}
    if parsed.get("material"):
        attrs["material"] = SV_EN.get(parsed["material"].lower(), parsed["material"])
    if parsed.get("colour"):
        attrs["colour"] = SV_EN.get(parsed["colour"].lower(), parsed["colour"])
    for k, v in (parsed.get("dimensions_mm") or {}).items():
        if v:
            attrs[k] = f"{v} mm"
    return BlueprintItem(raw_text=raw_text, query_en=parsed.get("product_type_en") or "", attributes=attrs)
