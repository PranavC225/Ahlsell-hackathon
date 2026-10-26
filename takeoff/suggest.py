"""Stage 8 - things the customer did not ask for but the blueprint suggests.

Rules are deliberately simple and explainable; each suggestion names the
evidence on the drawing and the catalog article that would fulfil it.
"""

from __future__ import annotations

from .catalog import Catalog
from .models import BOM, Extraction, Suggestion, SymbolType


def _rooms_with(ex: Extraction) -> dict[str, set[SymbolType]]:
    names = {r.id: r.name for r in ex.rooms}
    out: dict[str, set[SymbolType]] = {}
    for s in ex.symbols:
        out.setdefault(names.get(s.room_id or "", "UNASSIGNED"), set()).add(s.type)
    return out


def suggest(bom: BOM, catalog: Catalog) -> list[Suggestion]:
    rooms: dict[str, set[SymbolType]] = {}
    for ex in bom.extractions:
        for room, types in _rooms_with(ex).items():
            rooms.setdefault(room, set()).update(types)
    out: list[Suggestion] = []

    def article(sku: str):
        return next((a for a in catalog.articles if a.sku == sku), None)

    # 1. wet room with shower/bath but no towel radiator
    for room, types in rooms.items():
        if types & {SymbolType.SHOWER, SymbolType.BATHTUB} and SymbolType.TOWEL_RADIATOR not in types:
            a = article("HTR-500-1200-EL")
            if a:
                out.append(Suggestion(room=room, title="Towel radiator", rationale=f"{room} has a shower/bath but no towel radiator on the drawing", sku=a.sku, article_name=a.name, qty=1, price_sek=a.price_sek))

    # 2. non-thermostatic shower mixer chosen -> thermostatic upgrade
    for l in bom.lines:
        if l.category == "shower_mixer" and l.match and l.match.article and not l.match.article.attributes.get("thermostatic"):
            a = article("MIX-DU-MO-T")
            if a:
                out.append(Suggestion(room=l.room, title="Thermostatic shower mixer upgrade", rationale=f"spec has no thermostat requirement; upgrade from {l.match.article.name} (+{a.price_sek - l.match.article.price_sek:.0f} SEK) for scald protection", sku=a.sku, article_name=a.name, qty=l.qty, price_sek=a.price_sek, related_line_id=l.line_id))

    # 3. 200 L heater serving a bathroom + laundry + kitchen -> 300 L
    heater_lines = [l for l in bom.lines if l.category == "water_heater" and l.match and l.match.article]
    wet_rooms = [r for r, t in rooms.items() if t & {SymbolType.SHOWER, SymbolType.BATHTUB, SymbolType.WASHING_MACHINE, SymbolType.KITCHEN_SINK}]
    for l in heater_lines:
        if l.match.article.attributes.get("volume_l", 0) <= 200 and len(wet_rooms) >= 3:
            a = article("VVB-300-NI")
            if a:
                out.append(Suggestion(room=l.room, title="Larger water heater", rationale=f"one 200 L heater serves {len(wet_rooms)} rooms with hot-water draw ({', '.join(wet_rooms)}); offer 300 L", sku=a.sku, article_name=a.name, qty=1, price_sek=a.price_sek, related_line_id=l.line_id))

    # 4. drawing shows more than the schedule -> ready-made change order
    for d in bom.discrepancies:
        if d.severity == "warning" and d.found > d.expected and d.symbol_type != SymbolType.UNKNOWN:
            cat = catalog.main_category(d.symbol_type)
            a = next((x for x in catalog.by_category.get(cat or "", []) if x.in_stock), None)
            out.append(Suggestion(room=d.room, title=f"Change order: extra {d.symbol_type.value}", rationale=d.message, sku=a.sku if a else None, article_name=a.name if a else None, qty=d.found - d.expected, price_sek=a.price_sek if a else None))

    # 5. radiators without thermostatic valve sets are covered by bundles; sockets in wet rooms without IP44
    for ex in bom.extractions:
        names = {r.id: r.name for r in ex.rooms}
        wet = {room for room, t in rooms.items() if t & {SymbolType.SHOWER, SymbolType.BATHTUB, SymbolType.WASHING_MACHINE, SymbolType.FLOOR_DRAIN}}
        for s in ex.symbols:
            room = names.get(s.room_id or "", "")
            if s.type == SymbolType.SOCKET and room in wet and "IP44" not in (s.annotation or "").upper():
                a = article("ELKO-PLUS-DU-IP44")
                out.append(Suggestion(room=room, title="IP44 socket in wet room", rationale=f"{s.label or 'socket'} sits in a wet room ({room}) but is not marked IP44", sku=a.sku if a else None, article_name=a.name if a else None, qty=1, price_sek=a.price_sek if a else None))
    return out
