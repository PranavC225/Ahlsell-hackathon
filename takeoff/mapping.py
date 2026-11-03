"""Catalog mapping: a requirement as written in the documents -> an orderable
Ahlsell article, with the reasons, the alternatives and an honest confidence.

Two product-data sources, both from the hackathon pack (see data/catalog/):
* `ahlsell-articles.csv`: 7 831 articles from the packing protocol's ARTIKELLISTA
  (article number, two description lines, unit). The broad catalog.
* `ai-search-articles.json`: the 41 articles in the shared AI Search index,
  which are the ones the cases' quotes used. Marked `in_case_index`; the
  non-stock ones (placeholder number "CÄÄ75") are kept as special-order items.

Matching is deterministic and explainable. The architect writes a *function*
("HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988366, ROSTFRI BORSTAD"); the catalog
names a *product* ("HANDDUKSSKÅP M LÅS | KATRIN ROSTFRI 988366"). The matcher:

1. maps the functional phrase to catalog product nouns (CLASS_SYNONYMS),
2. pulls the hard attributes out of the spec: supplier model numbers, size,
   length, hook count, colour and finish, brand,
3. scores every candidate carrying one of the nouns, rewarding agreement on each
   attribute and penalising conflicts, so a stainless cabinet never outranks the
   white one the spec asked for,
4. labels the result: `number` (the supplier's model number is in the catalog
   text), `attributes` (type and a measurable attribute agree, nothing
   conflicts), `equivalent` (right product, different brand: the "eller
   likvärdigt" case), `plausible` (type and finish agree, nothing better) or
   `weak`, which the reviewer must look at. Specs with no recognisable product
   type are `none`: handed to the specialist, not guessed.

A few specialist conventions are encoded as named rules (SPECIALIST_RULES), each
shown in the reasons when it fires. An optional second pass can hand the top
candidates to a language model for a reasoned verdict (`takeoff.llm_rerank`);
that spends team credit and goes through the approval gate.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from .requirements import Requirement

DATA = Path(__file__).resolve().parent.parent / "data" / "catalog"

# Architect's functional phrase -> nouns Ahlsell uses in article names.
CLASS_SYNONYMS: dict[str, list[str]] = {
    "HÅLLARE FÖR SOPPÅSAR": ["PAPPERSKORG"],
    "HÅLLARE FÖR FLYTANDE TVÅL": ["TVÅLAUTOMAT", "TVÅLDISPENSER", "DISPENSER TVÅL", "DISPENSER TORK TVÅL"],
    "HÅLLARE FÖR TVÅL/HANDDESINFEKTION": ["TVÅLAUTOMAT"],
    "HÅLLARE FÖR HANDDESINFEKTION": ["TVÅLAUTOMAT", "VÄGGFÄSTE"],
    "HÅLLARE FÖR PAPPERSHANDDUKAR": ["HANDDUKSSKÅP", "DISPENSER TORK", "HANDDUKSHÅLLARE"],
    "HÅLLARE FÖR TOALETTPAPPER": ["TOALETTPAPPERSHÅLLARE", "TOALETTPAPPERHÅLLARE", "TOAPAPPERSHÅLLARE"],
    "RESERVPAPPERSHÅLLARE": ["RESERVPAPPERSHÅLLARE"],
    "HÅLLARE FÖR SANITETSPÅSAR": ["SANITETSPÅSHÅLLARE"],
    "HÅLLARE FÖR KRÄKPÅSE": ["KRÄKPÅSE"],
    "HÅLLARE FÖR ENGÅNGSHANDSKAR": ["HANDSKHÅLLARE"],
    "HÅLLARE FÖR BORSTE": ["REDSKAPSHÅLLARE"],
    "TOALETTBORSTSTÄLL": ["TOALETTBORSTSTÄLL", "TOALETTBORSTÄLL"],
    "TOALETTARMSTÖD": ["TOALETTARMSTÖD"],
    "HYLLPLAN VID TVÄTTSTÄLL": ["BADRUMSHYLLA", "AVLASTNINGSHYLLA"],
    "HYLLA FÄLLBAR": ["AVLASTNINGSHYLLA", "KONSOL"],
    "HYLLSEKTION": ["HYLLPLAN", "KONSOL"],
    "SPEGEL": ["SPEGEL"],
    "KROKLIST": ["KROKLIST"],
    "KROK": ["SKOLKROK", "KROK"],
    "DRAGHANDTAG": ["BADKARSHANDTAG", "VÄGGHANDTAG", "DRAGHANDTAG"],
    "SKYLT": ["SKYLT"],
    "WHITEBOARD": ["WB-TAVLA", "WHITEBOARD", "SKRIVTAVLA"],
    "GARDINSKENA": ["GARDINSKENA"],
    "SOPSÄCKSHÅLLAR": ["SOPSÄCKSHÅLLARE", "SÄCKHÅLLARE"],
    "TVÄTTSÄCKSHÅLLARE": ["TVÄTTSÄCKSHÅLLARE", "SÄCKHÅLLARE"],
}

# Words the architect uses -> the word the catalog uses for the same thing.
TERM_SYNONYMS: dict[str, str] = {
    "ARMBÅGSFATTNING": "ARMREGLAGE",
    "ARMBÅGSREGLAGE": "ARMREGLAGE",
    "HANDDESINFEKTION": "DESINFEKTION",
    "ROSTFRITT": "RFR",
    "ROSTFRI": "RFR",
    "ROSTFRIA": "RFR",
    "KROMAD": "KROM",
    "BLANKKROMAD": "KROM",
    "FÖRKROMAD": "KROM",
    "SÄKERHETSGLAS": "SÄKERHETSFOLIE",
}

# Colour / material vocabulary: words inside a group agree; different groups conflict.
FINISH_GROUPS: dict[str, list[str]] = {
    "white": ["VIT", "VITT", "VITA"],
    "stainless": ["RFR", "ROSTFRI", "ROSTFRITT", "ROSTFRIA", "RF"],
    "chrome": ["KROM", "CH", "CH1", "KROMAD", "BLANKKROMAD", "FÖRKROMAD"],
    "blue": ["BLÅ"],
    "black": ["SVART"],
    "birch": ["BJÖRK", "BJ"],
    "pine": ["FURU"],
    "oak": ["EK"],
    "alu": ["ALU", "ALUMINIUM"],
}
# Surface texture is a second, independent family.
TEXTURE_GROUPS: dict[str, list[str]] = {
    "brushed": ["BORSTAD", "BORST", "MATTBORSTAD", "MATTBORST", "SATIN", "MATT"],
    "polished": ["POL", "POLERAT", "POLERAD", "BLANK", "BLANKPOLERAD"],
}
BRANDS = ["KATRIN", "TORK", "SMEDBO", "HABO", "ESSEM", "BYGGBESLAG", "BESLAGSBODEN", "A-COLLECTION", "BASIC", "GAIUS", "ARCTIC", "FUTURA", "OPTIMA", "INTRA", "ELFA", "COOL LINE", "DISPENSO", "FEMETT", "CEDERROTH", "LINTEX", "SVENSKBOXEN", "KÅBE", "LINIDO"]
# Functional features: a specialist treats these as hard requirements, above colour.
FEATURE_TERMS = {"ARMREGLAGE", "FÄLLBAR", "UPPFÄLLBAR", "UPPFÄLLBART", "LOCK", "LÅS", "SJÄLVHÄFTANDE", "SÄKERHETSFOLIE", "DISPENSER", "KONSOL", "INFÄLLD"}
NOISE = {"FÖR", "MED", "OCH", "INKL", "I", "PÅ", "TILL", "AV", "ENL", "ENLIGT", "ARTIKELNR", "ARTIKELNUMMER", "MONTERAS", "ÖFG", "ST", "MM", "TYP", "SB", "SB2", "M", "UTAN", "X"}

# Companion articles a specialist adds without being asked (the reference quote did too).
COMPANIONS: dict[str, tuple[str, str]] = {
    "SPEGEL": ("307998", "mirror clips, one pack per mirror (SPEGELKLAMMER); the quote adds them to every mirror line"),
}

# Named specialist conventions. Each: (name, applies-to test on the spec, candidate test, bonus, reason).
SPECIALIST_RULES = [
    ("disinfectant dispensers are blue", lambda spec: "HANDDESINFEKTION" in spec and "TVÅL/" not in spec,
     lambda art: "blue" in art.finishes, 8, "convention: hand-disinfectant dispensers are blue, soap dispensers white"),
    ("soap dispensers are white", lambda spec: "FLYTANDE TVÅL" in spec,
     lambda art: "white" in art.finishes, 8, "convention: soap dispensers white, disinfectant blue"),
    ("mirrors get safety film", lambda spec: spec.startswith("SPEGEL"),
     lambda art: "SÄKERHETSFOLIE" in art.text, 4, "public buildings: mirror with safety film"),
]


# --------------------------------------------------------------------------- catalog


@dataclass
class Article:
    article_no: str
    name: str
    description: str
    unit: str
    in_case_index: bool = False
    non_stock: bool = False
    text: str = ""
    tokens: set[str] = field(default_factory=set)
    numbers: set[str] = field(default_factory=set)
    dims: set[tuple[int, int]] = field(default_factory=set)
    lengths: set[int] = field(default_factory=set)
    hooks: int | None = None
    finishes: set[str] = field(default_factory=set)
    textures: set[str] = field(default_factory=set)
    brands: set[str] = field(default_factory=set)

    @property
    def label(self) -> str:
        return f"{self.name} {self.description}".strip()


class Catalog:
    def __init__(self, data_dir: Path = DATA):
        self.articles: dict[str, Article] = {}
        with (data_dir / "ahlsell-articles.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                self._add(Article(r["article_no"], r["name"], r["description"], r["unit"]))
        idx = json.loads((data_dir / "ai-search-articles.json").read_text(encoding="utf-8"))
        non_stock = 0
        for a in idx["articles"]:
            no = a["article_number"]
            if no in self.articles:
                self.articles[no].in_case_index = True
            elif no == "CÄÄ75":
                # The index's placeholder for special-order articles with no Ahlsell number.
                non_stock += 1
                self._add(Article(f"special-order-{non_stock}", a["name"], a.get("description") or "", a.get("unit") or "ST", in_case_index=True, non_stock=True))
            else:
                self._add(Article(no, a["name"], a.get("description") or "", a.get("unit") or "ST", in_case_index=True))
        self._df = Counter(t for a in self.articles.values() for t in a.tokens)
        self._n = len(self.articles)

    def _add(self, a: Article) -> None:
        a.text = a.label.upper()
        f = extract_features(a.text)
        a.tokens, a.numbers, a.dims, a.lengths, a.hooks, a.finishes, a.textures, a.brands = f
        self.articles[a.article_no] = a

    def idf(self, token: str) -> float:
        return math.log((self._n + 1) / (self._df.get(token, 0) + 1)) + 1

    def __len__(self) -> int:
        return len(self.articles)


# --------------------------------------------------------------------------- features

# A model number: 4+ digits, or letters+digits (B440K, BB971, D7062, A366, CL236), not a
# dimension (H600, B350), not a length followed by MM, and not an architect's object code.
NUMBER_RE = re.compile(r"(?<![A-Z0-9-])(?:[A-Z]{1,3}\d{2,}[A-Z]{0,2}\d?|\d{4,}[A-Z]{0,2})(?![A-Z0-9-])")
DIM_RE = re.compile(r"\b(\d{2,4})\s*X\s*(\d{2,4})(?:\s*X\s*\d{1,3})?\s*(?:MM)?\b")
HB_RE = re.compile(r"\b([HBLD])\s*[=:]?\s*(\d{2,4})\b")
LEN_RE = re.compile(r"\b(?:L[:=]?\s*)?(\d{3,4})\s*M?M\b|\bL[:=]\s*(\d{3,4})\b")
HOOKS_RE = re.compile(r"\b(\d{1,2})\s*(?:ST\s*)?(?:SKOL)?KROK(?:AR)?\b")


def tokenize(text: str) -> set[str]:
    out = set()
    for t in re.findall(r"[0-9A-ZÅÄÖ][0-9A-ZÅÄÖ/.-]*", text.upper()):
        t = t.strip(".-")
        if t and t not in NOISE:
            out.add(TERM_SYNONYMS.get(t, t))
    return out


def extract_features(text: str):
    text = text.upper()
    tokens = tokenize(text)
    dims: set[tuple[int, int]] = set()
    for a, b in DIM_RE.findall(text):
        dims.add(tuple(sorted((int(a), int(b)))))
    hb = {k: int(v) for k, v in HB_RE.findall(text)}
    if "B" in hb and ("H" in hb or "D" in hb):
        dims.add(tuple(sorted((hb["B"], hb.get("H", hb.get("D"))))))
    lengths = {int(a or b) for a, b in LEN_RE.findall(text)}
    if "B" in hb and "H" not in hb and "D" not in hb:
        lengths.add(hb["B"])
    if "L" in hb:
        lengths.add(hb["L"])
    numbers = set()
    for n in NUMBER_RE.findall(text):
        if re.fullmatch(r"\d+MM?", n):
            continue
        if re.fullmatch(r"[HBLD]\d{2,4}", n) and int(n[1:]) <= 3000:
            continue  # a dimension (H600, B350), not a model number (D7062)
        if n.isdigit() and int(n) in lengths:
            continue
        numbers.add(n)
    m = HOOKS_RE.search(text)
    hooks = int(m.group(1)) if m else None
    raw = set(re.findall(r"[0-9A-ZÅÄÖ]+", text))
    finishes = {g for g, words in FINISH_GROUPS.items() if raw & set(words)}
    textures = {g for g, words in TEXTURE_GROUPS.items() if raw & set(words)}
    brands = {b for b in BRANDS if re.search(rf"(?<![A-Z]){re.escape(b)}(?![A-Z])", text)}
    return tokens, numbers, dims, lengths, hooks, finishes, textures, brands


def product_classes(spec: str) -> list[tuple[str, list[str]]]:
    """(phrase, synonyms) for every functional phrase found, most specific first."""
    spec = spec.upper()
    hits = [(p, s) for p, s in CLASS_SYNONYMS.items() if re.search(rf"(?<![A-ZÅÄÖ]){re.escape(p)}", spec)]
    hits.sort(key=lambda h: (spec.find(h[0]), -len(h[0])))
    kept: list[tuple[str, list[str]]] = []
    for p, s in hits:
        if not any(p in k or k in p for k, _ in kept):
            kept.append((p, s))
    return kept


def _dims_close(a: tuple[int, int], b: tuple[int, int], tol: float = 0.10) -> bool:
    return all(abs(x - y) <= tol * max(x, y) for x, y in zip(a, b))


# --------------------------------------------------------------------------- scoring


class Candidate(BaseModel):
    article_no: str
    name: str
    unit: str
    score: float
    reasons: list[str]
    conflicts: list[str]
    in_case_index: bool = False
    non_stock: bool = False


class Mapping(BaseModel):
    code: str
    spec: str
    in_scope: bool
    scope_note: str = ""
    product_class: str | None = None
    attributes: dict = Field(default_factory=dict)
    label: str  # number | attributes | equivalent | plausible | weak | none | out-of-scope
    confidence: float
    chosen: Candidate | None = None
    alternatives: list[Candidate] = Field(default_factory=list)
    companions: list[Candidate] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)
    or_equivalent: bool = False
    note: str = ""
    llm: dict | None = None


def _conflict(a: set[str], b: set[str]) -> bool:
    return bool(a) and bool(b) and not (a & b)


def score_article(spec: str, feats, classes, art: Article, catalog: Catalog):
    tokens, numbers, dims, lengths, hooks, finishes, textures, brands = feats
    score, reasons, conflicts = 0.0, [], []

    nouns = list(classes[0][1])  # the first (earliest, most specific) phrase decides the product type
    hit = [n for n in nouns if re.search(rf"(?<![A-ZÅÄÖ]){re.escape(n)}", art.text)]
    if not hit:
        return -1, [], ["different product type"]
    score += 20
    reasons.append(f"product type: {hit[0]}")
    if art.name.upper().startswith(hit[0].split()[0]):
        score += 5  # the noun is what the article *is*
    elif re.search(rf"(?:\bF\b|\bFÖR\b|\bTILL\b)\s+{re.escape(hit[0])}", art.text):
        score -= 12  # "... F TVÅLAUTOMAT": an accessory for the product, not the product
        conflicts.append(f"accessory for a {hit[0].lower()}, not the product itself")

    common = numbers & art.numbers
    if common:
        score += 50
        reasons.append("model number in catalog text: " + ", ".join(sorted(common)))

    if dims:
        if dims & art.dims:
            score += 15
            reasons.append("size " + "x".join(map(str, next(iter(dims & art.dims)))))
        elif any(_dims_close(d, a) for d in dims for a in art.dims):
            score += 8
            reasons.append("size within 10 %: spec " + ", ".join("x".join(map(str, d)) for d in dims) + " vs " + ", ".join("x".join(map(str, d)) for d in art.dims))
        elif art.dims:
            score -= 15
            conflicts.append("size differs: spec " + ", ".join("x".join(map(str, d)) for d in dims) + " vs " + ", ".join("x".join(map(str, d)) for d in art.dims))
    if lengths and not dims:
        if lengths & art.lengths:
            score += 10
            reasons.append(f"length {next(iter(lengths & art.lengths))} mm")
        elif art.lengths:
            score -= 10
            conflicts.append(f"length differs: spec {sorted(lengths)} vs {sorted(art.lengths)}")
    if hooks is not None and art.hooks is not None:
        if hooks == art.hooks:
            score += 10
            reasons.append(f"{hooks} hooks")
        else:
            score -= 10
            conflicts.append(f"hooks differ: spec {hooks} vs {art.hooks}")

    if finishes & art.finishes:
        score += 4 * len(finishes & art.finishes)
        reasons.append("finish: " + ", ".join(sorted(finishes & art.finishes)))
    if _conflict(finishes, art.finishes):
        score -= 6
        conflicts.append(f"finish differs: spec {sorted(finishes)} vs {sorted(art.finishes)}")
    if textures & art.textures:
        score += 3
    elif _conflict(textures, art.textures):
        score -= 3
        conflicts.append(f"surface differs: spec {sorted(textures)} vs {sorted(art.textures)}")

    if brands & art.brands:
        score += 8
        reasons.append("brand: " + ", ".join(sorted(brands & art.brands)))
    elif brands and art.brands:
        score -= 2
        conflicts.append(f"brand differs: spec {sorted(brands)} vs {sorted(art.brands)}")

    feats_spec = tokens & FEATURE_TERMS
    feats_art = art.tokens & FEATURE_TERMS
    if feats_spec & feats_art:
        score += 10 * len(feats_spec & feats_art)
        reasons.append("feature: " + ", ".join(sorted(feats_spec & feats_art)))
    if feats_spec - feats_art:
        score -= 6
        conflicts.append("missing feature: " + ", ".join(sorted(feats_spec - feats_art)))

    for name, applies, test, bonus, why in SPECIALIST_RULES:
        if applies(spec) and test(art):
            score += bonus
            reasons.append(why)

    phrase_words = {w for p, _ in classes for w in tokenize(p)} | {w for n in nouns for w in n.split()}
    rest = (tokens & art.tokens) - set(nouns) - phrase_words - FEATURE_TERMS - numbers - {str(l) for l in lengths} - {str(hooks)}
    if rest:
        score += min(sum(min(catalog.idf(t), 6) for t in rest), 12)
        reasons.append("also matches: " + ", ".join(sorted(rest)[:5]))
    if art.in_case_index:
        score += 3
        reasons.append("previously quoted for these cases (AI Search index)")
    return score, reasons, conflicts


def _candidate(art: Article, s: float, reasons, conflicts) -> Candidate:
    return Candidate(article_no=art.article_no, name=art.label, unit=art.unit, score=round(s, 1), reasons=reasons, conflicts=conflicts, in_case_index=art.in_case_index, non_stock=art.non_stock)


def map_requirement(req: Requirement, catalog: Catalog, top: int = 5) -> Mapping:
    spec = req.spec.upper()
    feats = extract_features(spec)
    tokens, numbers, dims, lengths, hooks, finishes, textures, brands = feats
    classes = product_classes(spec)
    attrs = {"numbers": sorted(numbers), "dims": ["x".join(map(str, d)) for d in sorted(dims)], "lengths": sorted(lengths), "hooks": hooks, "finishes": sorted(finishes), "textures": sorted(textures), "brands": sorted(brands)}
    base = dict(code=req.code, spec=req.spec, in_scope=req.in_scope, scope_note=req.scope_note, attributes=attrs, or_equivalent=req.or_equivalent,
                product_class=classes[0][0] if classes else None, sources=[s.model_dump() for s in req.sources])

    if not req.in_scope:
        return Mapping(**base, label="out-of-scope", confidence=0.0, note=req.scope_note)
    if not classes:
        return Mapping(**base, label="none", confidence=0.0, note="no recognisable product type in the specification: specialist decides")

    scored = []
    for art in catalog.articles.values():
        s, reasons, conflicts = score_article(spec, feats, classes, art, catalog)
        if s > 0:
            scored.append(_candidate(art, s, reasons, conflicts))
    scored.sort(key=lambda c: (-c.score, c.non_stock, c.article_no))
    if not scored:
        return Mapping(**base, label="none", confidence=0.0, note=f"no catalog article of type {classes[0][0]}: specialist decides (special order?)")

    best, rest = scored[0], scored[1:top]
    margin = best.score - (rest[0].score if rest else 0)
    measured = any(r.startswith(("size", "length", "feature")) or r.endswith("hooks") for r in best.reasons)
    brand_ok = any(r.startswith("brand") for r in best.reasons)
    if any(r.startswith("model number") for r in best.reasons):
        label, conf = "number", 0.95 if not best.conflicts else 0.8
    elif measured and not best.conflicts:
        label, conf = "attributes", round(min(0.85, 0.6 + margin / 60), 2)
    elif brands and not brand_ok and not best.conflicts and best.score >= 24:
        label, conf = "equivalent", round(min(0.7, 0.45 + margin / 60), 2)
    elif not best.conflicts and best.score >= 26 and margin >= 3:
        label, conf = "plausible", round(min(0.6, 0.4 + margin / 60), 2)
    else:
        label, conf = "weak", round(max(0.15, min(0.4, best.score / 100)), 2)

    note = ""
    if label == "equivalent":
        note = f"specified brand {', '.join(sorted(brands))}; proposed article is a different brand" + (" (eller likvärdigt stated in the documents)" if req.or_equivalent else " (check that or-equivalent is allowed)")
    elif label == "weak":
        note = "weak match: " + ("; ".join(best.conflicts) if best.conflicts else "little evidence beyond the product type")
    elif label == "plausible":
        note = "type and finish agree; no size or model number to confirm"
    if best.non_stock:
        note = (note + "; " if note else "") + "special-order article (no Ahlsell stock number)"

    companions = []
    for phrase, (no, why) in COMPANIONS.items():
        if classes[0][0] == phrase and no in catalog.articles:
            companions.append(_candidate(catalog.articles[no], 0, [why], []))

    return Mapping(**base, label=label, confidence=conf, chosen=best, alternatives=rest, companions=companions, note=note)


def map_requirements(reqs: list[Requirement], catalog: Catalog | None = None) -> list[Mapping]:
    catalog = catalog or Catalog()
    return [map_requirement(r, catalog) for r in reqs]


# --------------------------------------------------------------------------- evaluation


def _desc_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[0-9A-ZÅÄÖ]+", s.upper()) if len(w) > 1}


class EvalLine(BaseModel):
    code: str
    quoted_articles: list[str]
    quoted_descriptions: list[str]
    our_top1: str | None
    our_top1_name: str | None = None
    our_top3: list[str]
    hit1: bool
    hit3: bool
    label: str


def evaluate(mappings: list[Mapping], reference_quote: str | Path) -> dict:
    """Compare against the specialist's quote, keyed on drawing_ref codes. A quoted
    line without an article number (special order) counts as hit when our chosen
    special-order article's description matches the quoted text."""
    quoted: dict[str, list[tuple[str, str]]] = defaultdict(list)
    with Path(reference_quote).open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for code in (r.get("drawing_ref") or "").split("/"):
                code = code.strip()
                if code:
                    quoted[code].append((r["article_no"], r["description"]))
    by_code: dict[str, list[Mapping]] = defaultdict(list)
    for m in mappings:
        by_code[m.code].append(m)

    def matches(cand: Candidate | None, arts: list[str], descs: list[str]) -> bool:
        if cand is None:
            return False
        if cand.article_no in arts:
            return True
        if cand.non_stock:
            cw = _desc_words(cand.name)
            return any(len(cw & _desc_words(d)) / max(1, len(_desc_words(d))) >= 0.7 for d in descs)
        return False

    lines: list[EvalLine] = []
    for code, entries in sorted(quoted.items()):
        arts = [a for a, _ in entries if a]
        descs = [d for _, d in entries]
        ms = by_code.get(code, [])
        chosen = [m.chosen for m in ms if m.chosen]
        top3: list[Candidate] = []
        for m in ms:
            if m.chosen:
                top3.extend([m.chosen, *m.alternatives[:2]])
        lines.append(EvalLine(code=code, quoted_articles=arts, quoted_descriptions=descs,
                              our_top1=chosen[0].article_no if chosen else None, our_top1_name=chosen[0].name if chosen else None,
                              our_top3=[c.article_no for c in top3[:3]],
                              hit1=any(matches(c, arts, descs) for c in chosen), hit3=any(matches(c, arts, descs) for c in top3),
                              label=ms[0].label if ms else "not found"))
    return {
        "quoted_codes": len(lines),
        "codes_found_in_documents": sum(1 for l in lines if l.label != "not found"),
        "hit_at_1": sum(l.hit1 for l in lines),
        "not_in_documents": [l.code for l in lines if l.label == "not found"],
        "hit_at_3": sum(l.hit3 for l in lines),
        "lines": [l.model_dump() for l in lines],
    }
