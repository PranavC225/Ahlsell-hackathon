"""Stage 5 - mapping generic requirements to orderable catalog articles.

Inputs are *requirements*: a functional category (from the symbol bundle),
attributes read from the drawing (e.g. radiator 600x1000, socket IP44) and
spec hints from notes / room schedule ("Gustavsberg Nautic 1500, eller
likvärdig"). Output is a ranked, explained match with defensible
"or equivalent" substitutions when the specified article is unavailable.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .models import LABEL_PREFIX_TO_TYPE, Article, ArticleMatch, SubstitutionOption, SymbolType

DEFAULT_CATALOG = Path(__file__).resolve().parent.parent / "data" / "catalog.json"

_EQUIV = re.compile(r"(eller\s+likv[äa]rdig|or\s+equivalent|or\s+equal|motsvarande)", re.I)
_NOTE_ALIASES = {
    "wc": SymbolType.TOILET,
    "ts": SymbolType.WASHBASIN,
    "tvättställ": SymbolType.WASHBASIN,
    "du": SymbolType.SHOWER,
    "dusch": SymbolType.SHOWER,
    "db": SymbolType.KITCHEN_SINK,
    "diskbänk": SymbolType.KITCHEN_SINK,
    "gb": SymbolType.FLOOR_DRAIN,
    "golvbrunn": SymbolType.FLOOR_DRAIN,
    "vvb": SymbolType.WATER_HEATER,
    "radiator": SymbolType.RADIATOR,
    "radiatorer": SymbolType.RADIATOR,
    "htr": SymbolType.TOWEL_RADIATOR,
    "handdukstork": SymbolType.TOWEL_RADIATOR,
    "uttag": SymbolType.SOCKET,
    "eu": SymbolType.SOCKET,
    "strömställare": SymbolType.SWITCH,
    "belysning": SymbolType.CEILING_LIGHT,
    "armatur": SymbolType.CEILING_LIGHT,
}


@dataclass
class SpecHint:
    text: str
    or_equivalent: bool
    brand: str | None = None
    model_tokens: list[str] = field(default_factory=list)
    attrs: dict = field(default_factory=dict)
    source: str = ""


@dataclass
class Requirement:
    category: str
    qty: float
    symbol_type: SymbolType | None = None
    attrs: dict = field(default_factory=dict)
    hint: SpecHint | None = None
    description: str = ""


# --------------------------------------------------------------------------- attribute parsing


def attrs_from_annotation(stype: SymbolType, annotation: str | None) -> dict:
    """'600x1000' on a radiator -> height/length; '200 L' -> volume; 'IP44' -> ip_class."""
    out: dict = {}
    if not annotation:
        return out
    a = annotation.lower()
    if m := re.search(r"(\d{3,4})\s*x\s*(\d{3,4})", a):
        n1, n2 = int(m.group(1)), int(m.group(2))
        if stype == SymbolType.RADIATOR:
            out["height_mm"], out["length_mm"] = n1, n2
        elif stype == SymbolType.TOWEL_RADIATOR:
            out["width_mm"], out["height_mm"] = n1, n2
        elif stype == SymbolType.KITCHEN_SINK:
            out["width_mm"] = n1
    if m := re.search(r"(\d{2,4})\s*l\b", a):
        out["volume_l"] = int(m.group(1))
    if m := re.search(r"ip\s?(\d{2})", a):
        out["ip_class"] = f"IP{m.group(1)}"
    if "tvättho" in a:
        out["utility"] = True
    if m := re.search(r"h[öo]jd\s*(\d{3,4})", a):
        out["height_mm"] = int(m.group(1))
    if m := re.search(r"(\d{3})\s*mm", a):
        if int(m.group(1)) != out.get("height_mm"):
            out.setdefault("width_mm", int(m.group(1)))
    return out


def parse_spec_hint(text: str, source: str = "") -> tuple[SymbolType | None, SpecHint]:
    """'WC: Gustavsberg Nautic 1500, vit, eller likvärdig' -> (toilet, hint)"""
    head, _, body = text.partition(":")
    key = head.strip().lower()
    stype = _NOTE_ALIASES.get(key)
    if stype is None:
        # schedule lines come without a 'KEY:' head; try the first token
        first = text.strip().split()[0].lower() if text.strip() else ""
        stype = _NOTE_ALIASES.get(first)
        body = text
    hint = SpecHint(text=text.strip(), or_equivalent=bool(_EQUIV.search(text)), source=source)
    body_clean = _EQUIV.sub("", body)
    tokens = [t.strip(",.;") for t in body_clean.split()]
    # brand = first capitalised token that is not a type keyword
    for t in tokens:
        if t[:1].isupper() and t.lower() not in _NOTE_ALIASES and not t.isupper() and len(t) > 2:
            hint.brand = t
            break
    # model tokens: capitalised/numeric tokens after the brand
    if hint.brand and hint.brand in tokens:
        i = tokens.index(hint.brand)
        for t in tokens[i + 1 : i + 4]:
            if re.fullmatch(r"[A-Za-z]*\d+[A-Za-z0-9]*|[A-Z][a-z]+", t) and t.lower() not in ("vit", "mm", "höjd"):
                hint.model_tokens.append(t)
    hint.attrs = attrs_from_annotation(stype or SymbolType.UNKNOWN, body)
    if m := re.search(r"typ\s*(\d{2})", body, re.I):
        hint.attrs["type"] = m.group(1)
    if re.search(r"\belektrisk\b", body, re.I):
        hint.attrs["electric"] = True
    if re.search(r"\bvit\b", body, re.I):
        hint.attrs["colour"] = "white"
    return stype, hint


# --------------------------------------------------------------------------- catalog


class Catalog:
    def __init__(self, path: str | Path = DEFAULT_CATALOG):
        raw = json.loads(Path(path).read_text())
        self.articles: list[Article] = [Article(**a) for a in raw["articles"]]
        self.bundles: dict[str, list[tuple[str, int]]] = {k: [(c, q) for c, q in v] for k, v in raw["bundles"].items()}
        self.run_rules: dict[str, dict] = raw["run_rules"]
        self.by_category: dict[str, list[Article]] = {}
        for a in self.articles:
            self.by_category.setdefault(a.category, []).append(a)

    def main_category(self, stype: SymbolType) -> str | None:
        b = self.bundles.get(stype.value)
        return b[0][0] if b else None

    # ------------------------------------------------------------------ scoring

    @staticmethod
    def _attr_score(article: Article, attrs: dict) -> tuple[float, list[str], list[str]]:
        score, hits, misses = 0.0, [], []
        for k, want in attrs.items():
            have = article.attributes.get(k)
            if have is None:
                continue
            if isinstance(want, (int, float)) and isinstance(have, (int, float)):
                rel = abs(float(have) - float(want)) / max(abs(float(want)), 1)
                if rel <= 0.05:
                    score += 2
                    hits.append(f"{k}={have}")
                else:
                    score -= min(3, 1 + rel * 4)
                    misses.append(f"{k} {have} vs requested {want}")
            elif str(have).lower() == str(want).lower():
                score += 2
                hits.append(f"{k}={have}")
            else:
                score -= 3 if k in ("ip_class", "electric", "mounting") else 1
                misses.append(f"{k} {have} vs requested {want}")
        return score, hits, misses

    def _score(self, article: Article, req: Requirement) -> tuple[float, list[str], list[str]]:
        reasons: list[str] = []
        score, hits, misses = self._attr_score(article, req.attrs)
        if hits:
            reasons.append("drawing attributes match: " + ", ".join(hits))
        if req.hint:
            hs, hh, hm = self._attr_score(article, req.hint.attrs)
            score += hs
            misses += hm
            if hh:
                reasons.append("spec attributes match: " + ", ".join(hh))
            if req.hint.brand and req.hint.brand.lower() in article.brand.lower():
                score += 3
                reasons.append(f"brand '{req.hint.brand}' specified")
            name_l = (article.name + " " + str(article.attributes.get("model", ""))).lower()
            mt = [t for t in req.hint.model_tokens if t.lower() in name_l]
            if mt and len(mt) == len(req.hint.model_tokens):
                score += 3
                reasons.append(f"model '{' '.join(req.hint.model_tokens)}' specified")
        if article.in_stock:
            score += 0.5
        return score, reasons, misses

    @staticmethod
    def _differences(a: Article, b: Article) -> list[str]:
        out = []
        if a.brand != b.brand:
            out.append(f"brand {a.brand} → {b.brand}")
        for k in sorted(set(a.attributes) | set(b.attributes)):
            if k == "model":
                continue
            va, vb = a.attributes.get(k), b.attributes.get(k)
            if va != vb:
                out.append(f"{k}: {va} → {vb}")
        if abs(a.price_sek - b.price_sek) > 0.01:
            out.append(f"price {a.price_sek:.0f} → {b.price_sek:.0f} SEK")
        return out

    HARD_KEYS = ("ip_class", "electric", "mounting", "outlet", "volume_l", "height_mm", "length_mm", "width_mm", "type", "od_mm", "bowls")

    def _hard_ok(self, article: Article, req: Requirement, specified: Article | None = None) -> bool:
        """A substitution must keep the functional attributes of what was
        specified: those the drawing/spec state explicitly, plus the hard
        attributes of the specified article itself (a floor-standing WC may
        not become a wall-hung one just because the note only said 'white')."""
        want = {**(req.hint.attrs if req.hint else {}), **req.attrs}
        if specified is not None:
            for k in self.HARD_KEYS:
                if k in specified.attributes:
                    want.setdefault(k, specified.attributes[k])
        for k in self.HARD_KEYS:
            if k in want and k in article.attributes:
                a, w = article.attributes[k], want[k]
                if isinstance(w, (int, float)) and isinstance(a, (int, float)):
                    if abs(float(a) - float(w)) / max(abs(float(w)), 1) > 0.05:
                        return False
                elif str(a).lower() != str(w).lower():
                    return False
        return True

    def match(self, req: Requirement) -> ArticleMatch:
        candidates = self.by_category.get(req.category, [])
        requested = req.description or req.category
        if not candidates:
            return ArticleMatch(requested=requested, category=req.category, article=None, score=0, reasons=[f"no article in catalog for category '{req.category}'"])
        scored = sorted(((self._score(a, req), a) for a in candidates), key=lambda t: t[0][0], reverse=True)
        (best_score, best_reasons, best_misses), best = scored[0]
        allow_equiv = bool(req.hint and req.hint.or_equivalent) or not (req.hint and (req.hint.brand or req.hint.model_tokens))
        reasons = list(best_reasons) or ["only/default article in category"]
        if best_misses:
            reasons.append("mismatches: " + "; ".join(best_misses))

        alternatives = [
            SubstitutionOption(article=a, score=s, differences=self._differences(best, a), rationale="; ".join(r) or "same functional category")
            for (s, r, _), a in scored[1:4]
        ]
        m = ArticleMatch(requested=requested, category=req.category, article=best, score=best_score, reasons=reasons, alternatives=alternatives, or_equivalent_allowed=allow_equiv, candidates=len(candidates))

        if not best.in_stock:
            if allow_equiv:
                subs = [(s, r, alt) for (s, r, _), alt in scored[1:] if alt.in_stock and self._hard_ok(alt, req, specified=best)]
                subs.sort(key=lambda t: (-t[0], len(self._differences(best, t[2]))))
                for s, r, alt in subs:
                    if True:
                        diffs = self._differences(best, alt)
                        m.is_substitution = True
                        m.substituted_from = best
                        m.article = alt
                        m.score = s
                        m.reasons = [
                            f"'{best.name}' is out of stock (lead time {best.lead_time_days} d); spec permits 'eller likvärdig'",
                            f"substituted with '{alt.name}': same category, hard attributes preserved",
                            *( [ "differences: " + "; ".join(diffs) ] if diffs else [] ),
                            *r,
                        ]
                        m.alternatives = [SubstitutionOption(article=best, score=best_score, differences=[], rationale="originally specified, out of stock")] + [
                            o for o in alternatives if o.article.sku != alt.sku
                        ]
                        break
                else:
                    m.reasons.append(f"OUT OF STOCK (lead time {best.lead_time_days} d) and no in-stock equivalent satisfies the hard attributes")
            else:
                m.reasons.append(f"OUT OF STOCK (lead time {best.lead_time_days} d); spec does not permit substitution - confirm with customer")
        return m


def hints_from_notes(note_texts: list[tuple[str, str]]) -> dict[SymbolType, SpecHint]:
    """Collect product hints keyed by symbol type from sheet notes and schedule lines."""
    hints: dict[SymbolType, SpecHint] = {}
    for text, source in note_texts:
        stype, hint = parse_spec_hint(text, source)
        if stype is None or stype in hints:
            continue
        if hint.brand or hint.model_tokens or hint.attrs or hint.or_equivalent:
            hints[stype] = hint
    return hints


def prefix_type(prefix: str) -> SymbolType | None:
    return LABEL_PREFIX_TO_TYPE.get(prefix.upper())
