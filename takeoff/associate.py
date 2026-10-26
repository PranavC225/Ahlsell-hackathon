"""Stage 3 - deterministic association.

Binds floating labels to symbols, symbols and runs to rooms, and parses
dimension strings. Every binding carries a human-readable reason so a
reviewer can audit it in the sign-off UI.

Label binding rules, in order of precedence:
  1. The label's leader line ends inside (or very near) a symbol whose type
     matches the label prefix  -> strongest evidence.
  2. Leader ends near any symbol regardless of prefix (prefix table may be
     incomplete on a real drawing).
  3. No leader: nearest symbol whose type matches the prefix.
  4. Nearest symbol of any type (low confidence).
Assignments are resolved globally (greedy by ascending cost) so two labels
cannot claim the same symbol.
"""

from __future__ import annotations

import re

from .models import LABEL_PREFIX_TO_TYPE, Extraction, FloatingLabel, Point, Room, Symbol, SymbolType

_PREFIX = re.compile(r"^([A-ZÅÄÖ]{2,3})[-\s]?(\d+)?\b(.*)$")
LEADER_HIT_PX = 30.0  # leader end within this of a symbol centre (or inside bbox) counts as a hit
NEAR_PX = 220.0  # beyond this a leaderless label is not bound


def parse_label(text: str) -> tuple[str | None, SymbolType | None, str]:
    """'RAD-3 600x1200' -> ('RAD', radiator, '600x1200')"""
    m = _PREFIX.match(text.strip().upper())
    if not m:
        return None, None, ""
    prefix, _, rest = m.group(1), m.group(2), m.group(3).strip()
    return prefix, LABEL_PREFIX_TO_TYPE.get(prefix), rest


def parse_dimension_text(text: str) -> float | None:
    """'2 400' -> 2400 mm; '4,8 m' -> 4800; '1.2m' -> 1200; '850mm' -> 850"""
    t = text.strip().lower().replace(" ", " ")
    unit = "mm"
    if re.search(r"\bm\b|m$", t) and "mm" not in t:
        unit = "m"
    num = re.sub(r"[^\d,\.]", "", t)
    if not num:
        return None
    if unit == "m":
        num = num.replace(",", ".")
        try:
            return float(num) * 1000
        except ValueError:
            return None
    num = num.replace(" ", "").replace(",", "").replace(".", "")
    try:
        return float(num)
    except ValueError:
        return None


def room_for_point(rooms: list[Room], p: Point, margin: float = 6.0) -> Room | None:
    inside = [r for r in rooms if r.bbox.contains(p, margin)]
    if inside:
        # smallest containing room wins (nested outlines)
        return min(inside, key=lambda r: r.bbox.width * r.bbox.height)
    if not rooms:
        return None
    nearest = min(rooms, key=lambda r: r.bbox.distance_to_point(p))
    return nearest if nearest.bbox.distance_to_point(p) <= 40 else None


def _candidate_cost(label: FloatingLabel, sym: Symbol, expected: SymbolType | None) -> tuple[float, str] | None:
    """Lower cost = better. None = not a candidate."""
    type_ok = expected is None or sym.type == expected
    if label.leader_end is not None:
        d = label.leader_end.dist(sym.center)
        inside = sym.bbox.contains(label.leader_end, margin=4)
        if inside or d <= LEADER_HIT_PX:
            if type_ok:
                return (d, f"leader line ends {'inside' if inside else f'{d:.0f} px from'} {sym.type.value} symbol; prefix matches")
            return (d + 100, f"leader line ends at a {sym.type.value} symbol but label prefix suggests {expected.value}; check")
        return None  # a leader that points elsewhere is decisive
    if not type_ok:
        d = label.bbox.distance_to_point(sym.center)
        return (d + 400, f"no leader; nearest symbol is {sym.type.value} but prefix suggests {expected.value}") if d <= NEAR_PX else None
    d = label.bbox.distance_to_point(sym.center)
    return (d + 50, f"no leader; nearest {sym.type.value} symbol at {d:.0f} px") if d <= NEAR_PX else None


def bind_labels(ex: Extraction) -> None:
    pairs: list[tuple[float, str, FloatingLabel, Symbol]] = []
    for lbl in ex.labels:
        _, expected, _ = parse_label(lbl.text)
        for sym in ex.symbols:
            c = _candidate_cost(lbl, sym, expected)
            if c is not None:
                pairs.append((c[0], c[1], lbl, sym))
    pairs.sort(key=lambda t: t[0])
    used_labels: set[str] = set()
    used_syms: set[str] = set()
    for cost, reason, lbl, sym in pairs:
        if lbl.id in used_labels or sym.id in used_syms:
            continue
        used_labels.add(lbl.id)
        used_syms.add(sym.id)
        lbl.bound_symbol_id = sym.id
        prefix, _, rest = parse_label(lbl.text)
        sym.label = lbl.text.split()[0] if lbl.text else lbl.text
        sym.label_id = lbl.id
        sym.label_binding_reason = reason
        if rest and not sym.annotation:
            sym.annotation = rest
        if cost >= 400:
            sym.confidence = min(sym.confidence, 0.6)
        elif cost >= 100:
            sym.confidence = min(sym.confidence, 0.75)


def assign_rooms(ex: Extraction) -> None:
    for sym in ex.symbols:
        r = room_for_point(ex.rooms, sym.center)
        sym.room_id = r.id if r else None
    for run in ex.runs:
        ids: list[str] = []
        for a, b in zip(run.points, run.points[1:]):
            mid = Point(x=(a.x + b.x) / 2, y=(a.y + b.y) / 2)
            for p in (a, mid, b):
                r = room_for_point(ex.rooms, p)
                if r and r.id not in ids:
                    ids.append(r.id)
        run.room_ids = ids


def parse_dimensions(ex: Extraction) -> None:
    for d in ex.dimensions:
        d.value_mm = parse_dimension_text(d.text)


def associate(ex: Extraction) -> Extraction:
    parse_dimensions(ex)
    assign_rooms(ex)
    bind_labels(ex)
    return ex
