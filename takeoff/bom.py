"""Stage 7 - assemble the order-ready Bill of Materials.

* fixtures  -> expanded through catalog bundles (a toilet needs a fixing kit,
               connector and stop valve), matched to articles, aggregated per
               room and SKU
* runs      -> measured length × waste factor, allocated to rooms by the
               length actually inside each room, rounded to stock units,
               plus fittings per bend
* schedule  -> items the schedule lists but the drawings lack become
               low-confidence placeholder lines for the reviewer
Every line keeps its evidence (page, bbox / polyline) so the viewer can jump
from a BOM line to the exact spot on the sheet.
"""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from datetime import datetime, timezone

from .associate import room_for_point
from .catalog import Catalog, Requirement, SpecHint, attrs_from_annotation, hints_from_notes
from .models import (
    BOM,
    BOMLine,
    Discrepancy,
    DocumentPage,
    Evidence,
    Extraction,
    Point,
    RoomSchedule,
    RoomSummary,
    Run,
    ScaleCalibration,
    SymbolType,
)

ROUND_M = 0.5  # pipe/cable quantities rounded up to the nearest 0.5 m


def _score_conf(m) -> float:
    """Confidence that the chosen article is the right one. A category with a
    single catalog article is a near-certain pick; otherwise it scales with
    how much drawing/spec evidence backed the choice."""
    if m.article is None:
        return 0.3
    if m.candidates <= 1:
        return 0.9
    return max(0.4, min(1.0, 0.6 + max(m.score, 0) / 15))


def _run_length_by_room(run: Run, ex: Extraction, mm_per_px: float, step_px: float = 4.0) -> dict[str, float]:
    """Walk the polyline and attribute length to the room under each step."""
    out: dict[str, float] = defaultdict(float)
    for a, b in zip(run.points, run.points[1:]):
        seg = a.dist(b)
        n = max(1, int(seg / step_px))
        for i in range(n):
            t = (i + 0.5) / n
            p = Point(x=a.x + (b.x - a.x) * t, y=a.y + (b.y - a.y) * t)
            r = room_for_point(ex.rooms, p, margin=12)
            out[r.name if r else "UNASSIGNED"] += seg / n * mm_per_px
    # slivers (< 150 mm, e.g. where a run crosses a wall) go to the dominant room
    if len(out) > 1:
        dominant = max(out, key=out.get)
        for room in [k for k, v in out.items() if v < 150 and k != dominant]:
            out[dominant] += out.pop(room)
    return out


def _drain_size(note: str | None) -> int | None:
    if not note:
        return None
    for n in (110, 75, 50, 32):
        if str(n) in note:
            return n
    return None


class _Builder:
    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self.lines: dict[tuple, BOMLine] = {}
        self.seq = 0

    def _key_line(self, key: tuple, make) -> BOMLine:
        if key not in self.lines:
            self.seq += 1
            self.lines[key] = make(f"L{self.seq:03d}")
        return self.lines[key]

    def add_fixture(self, ex: Extraction, sym, room_name: str, hints: dict[SymbolType, SpecHint]):
        bundle = self.catalog.bundles.get(sym.type.value)
        if not bundle:
            return
        base_attrs = attrs_from_annotation(sym.type, sym.annotation)
        hint = hints.get(sym.type)
        for i, (category, qty) in enumerate(bundle):
            is_main = i == 0
            req = Requirement(
                category=category,
                qty=qty,
                symbol_type=sym.type,
                attrs=base_attrs if is_main else {},
                hint=hint if is_main else None,
                description=f"{sym.label or sym.type.value}{' ' + sym.annotation if sym.annotation else ''}" + ("" if is_main else f" → {category}"),
            )
            # IP class travels to luminaires/sockets in wet rooms
            if not is_main and category in ("luminaire",) and "ip_class" in base_attrs:
                req.attrs = {"ip_class": base_attrs["ip_class"]}
            m = self.catalog.match(req)
            sku = m.article.sku if m.article else None
            key = (room_name, sku or category)
            conf = round(sym.confidence * (1.0 if sym.label_id else 0.85) * _score_conf(m), 3)

            def make(lid, m=m, req=req, sku=sku, conf=conf, is_main=is_main):
                return BOMLine(
                    line_id=lid,
                    room=room_name,
                    room_id=sym.room_id,
                    category=req.category,
                    description=(m.article.name if m.article else req.category),
                    sku=sku,
                    article_name=m.article.name if m.article else None,
                    brand=m.article.brand if m.article else None,
                    qty=0,
                    unit=m.article.unit if m.article else "pcs",
                    unit_price_sek=m.article.price_sek if m.article else None,
                    total_sek=0,
                    confidence=conf,
                    origin="symbol" if is_main else "bundle",
                    match=m,
                )

            line = self._key_line(key, make)
            line.qty += qty
            line.confidence = min(line.confidence, conf)
            line.evidence.append(
                Evidence(page_id=ex.page_id, kind="symbol" if is_main else "bundle", ref_id=sym.id, bbox=sym.bbox, note=f"{sym.label or sym.type.value}: {sym.label_binding_reason or 'unlabelled symbol'}")
            )
            if m.is_substitution and "substitution" not in " ".join(line.notes):
                line.notes.append("substitution applied under 'eller likvärdig'")
            if m.article and not m.article.in_stock and not m.is_substitution:
                line.notes.append("specified article out of stock")

    def add_runs(self, ex: Extraction, cal: ScaleCalibration):
        if not cal.mm_per_px:
            return
        per_room: dict[tuple, dict] = {}
        for run in ex.runs:
            rule = self.catalog.run_rules.get(run.system.value)
            if not rule:
                continue
            size = _drain_size(run.note) if rule["pipe_category"] == "pp_drain_pipe" else None
            for room, mm in _run_length_by_room(run, ex, cal.mm_per_px).items():
                k = (room, rule["pipe_category"], size)
                acc = per_room.setdefault(k, {"mm": 0.0, "runs": [], "bends": 0, "rule": rule, "system": run.system.value, "note": run.note})
                acc["mm"] += mm
                acc["runs"].append(run)
            bends = max(0, len(run.points) - 2)
            rk = (run.room_ids[0] if run.room_ids else "UNASSIGNED", rule["pipe_category"], size)
            acc = per_room.setdefault(rk, {"mm": 0.0, "runs": [], "bends": 0, "rule": rule, "system": run.system.value, "note": run.note})
            acc["bends"] += bends
            acc.setdefault("bend_runs", []).append(run)

        rooms = {r.id: r.name for r in ex.rooms}
        for (room, category, size), acc in per_room.items():
            if acc["mm"] <= 0 and acc["bends"] == 0:
                continue
            rule = acc["rule"]
            attrs = {"od_mm": size} if size else {}
            room_name = rooms.get(room, room)
            if acc["mm"] > 0:
                m = self.catalog.match(Requirement(category=category, qty=1, attrs=attrs, description=f"{acc['system']} run {acc['note'] or ''}".strip()))
                waste = rule["waste_factor"]
                metres = acc["mm"] / 1000 * waste
                qty = math.ceil(metres / ROUND_M) * ROUND_M
                conf = round(min(0.95, cal.confidence) * 0.95, 3)
                key = (room_name, m.article.sku if m.article else category, "run")

                def make(lid, m=m, qty=qty, conf=conf, acc=acc, category=category, waste=waste, room_name=room_name, room=room):
                    seen_ids = sorted({r.id for r in acc["runs"]})
                    return BOMLine(
                        line_id=lid,
                        room=room_name,
                        room_id=room if room in rooms else None,
                        category=category,
                        description=f"{m.article.name if m.article else category} ({acc['system'].replace('_', ' ')})",
                        sku=m.article.sku if m.article else None,
                        article_name=m.article.name if m.article else None,
                        brand=m.article.brand if m.article else None,
                        qty=qty,
                        unit="m",
                        unit_price_sek=m.article.price_sek if m.article else None,
                        total_sek=0,
                        confidence=conf,
                        origin="run",
                        match=m,
                        measured_mm=round(acc["mm"]),
                        waste_factor=waste,
                        notes=[
                            f"measured {acc['mm'] / 1000:.2f} m in {room_name} from {len(seen_ids)} undimensioned run(s) at {cal.mm_per_px:.3f} mm/px; +{(waste - 1) * 100:.0f} % waste; rounded to {ROUND_M} m",
                            *([f"sold in {m.article.pack_length_mm / 1000:.0f} m units → {math.ceil(qty / (m.article.pack_length_mm / 1000))} unit(s) if ordered whole"] if m.article and m.article.pack_length_mm and m.article.pack_length_mm >= 20000 else []),
                        ],
                    )

                line = self._key_line(key, make)
                line.evidence.extend(Evidence(page_id=ex.page_id, kind="run", ref_id=r.id, points=r.points, note=f"{r.system.value} {r.note or ''} - {r.length_mm or 0:.0f} mm total") for r in acc["runs"] if not any(e.ref_id == r.id for e in line.evidence))
            if acc["bends"] > 0 and rule.get("fitting_category"):
                fm = self.catalog.match(Requirement(category=rule["fitting_category"], qty=acc["bends"], attrs=attrs, description=f"bends on {acc['system']} runs"))
                key = (room_name, fm.article.sku if fm.article else rule["fitting_category"], "fit")

                def make_f(lid, fm=fm, acc=acc, rule=rule, room_name=room_name, room=room):
                    return BOMLine(
                        line_id=lid,
                        room=room_name,
                        room_id=room if room in rooms else None,
                        category=rule["fitting_category"],
                        description=fm.article.name if fm.article else rule["fitting_category"],
                        sku=fm.article.sku if fm.article else None,
                        article_name=fm.article.name if fm.article else None,
                        brand=fm.article.brand if fm.article else None,
                        qty=0,
                        unit="pcs",
                        unit_price_sek=fm.article.price_sek if fm.article else None,
                        total_sek=0,
                        confidence=0.7,
                        origin="run",
                        match=fm,
                        notes=["one fitting per change of direction on the drawn run (estimate)"],
                    )

                fl = self._key_line(key, make_f)
                fl.qty += acc["bends"]
                fl.evidence.extend(Evidence(page_id=ex.page_id, kind="run", ref_id=r.id, points=r.points, note=f"{max(0, len(r.points) - 2)} bend(s) from polyline vertices") for r in acc.get("bend_runs", []) if not any(e.ref_id == r.id for e in fl.evidence))

    def add_schedule_gaps(self, schedule: RoomSchedule, discrepancies: list[Discrepancy], hints, searched_pages: list[str]):
        for d in discrepancies:
            if d.severity != "error" or d.expected <= d.found or d.symbol_type == SymbolType.UNKNOWN:
                continue
            missing = d.expected - d.found
            bundle = self.catalog.bundles.get(d.symbol_type.value) or []
            if not bundle:
                continue
            spec = next((l.spec_text for l in schedule.rooms.get(d.room, []) if l.symbol_type == d.symbol_type), "")
            attrs = attrs_from_annotation(d.symbol_type, spec)
            m = self.catalog.match(Requirement(category=bundle[0][0], qty=missing, symbol_type=d.symbol_type, attrs=attrs, hint=hints.get(d.symbol_type), description=spec))
            self.seq += 1
            self.lines[(d.room, m.article.sku if m.article else bundle[0][0], "sched")] = BOMLine(
                line_id=f"L{self.seq:03d}",
                room=d.room,
                room_id=None,
                category=bundle[0][0],
                description=(m.article.name if m.article else bundle[0][0]),
                sku=m.article.sku if m.article else None,
                article_name=m.article.name if m.article else None,
                brand=m.article.brand if m.article else None,
                qty=missing,
                unit="pcs",
                unit_price_sek=m.article.price_sek if m.article else None,
                total_sek=0,
                confidence=0.4,
                origin="schedule",
                match=m,
                evidence=[Evidence(page_id=schedule.source_page_id, kind="schedule", note=f"schedule line: '{spec}'")],
                notes=[f"listed in room schedule but not found on {', '.join(searched_pages) or 'any drawing'} - confirm before ordering; accessories not expanded"],
            )


def build_bom(
    *,
    project: str,
    package_dir: str,
    pages: list[DocumentPage],
    extractions: list[Extraction],
    calibrations: list[ScaleCalibration],
    schedule: RoomSchedule | None,
    discrepancies: list[Discrepancy],
    catalog: Catalog,
) -> BOM:
    note_texts: list[tuple[str, str]] = []
    for ex in extractions:
        note_texts += [(n.text, ex.page_id) for n in ex.notes]
    if schedule:
        for room, lines in schedule.rooms.items():
            note_texts += [(f"{l.symbol_type.value}: {l.spec_text}", schedule.source_page_id) for l in lines if l.spec_text]
    hints = hints_from_notes(note_texts)

    b = _Builder(catalog)
    cal_by_page = {c.page_id: c for c in calibrations}
    warnings: list[str] = []
    for ex in extractions:
        rooms = {r.id: r.name for r in ex.rooms}
        for s in ex.symbols:
            b.add_fixture(ex, s, rooms.get(s.room_id or "", "UNASSIGNED"), hints)
        cal = cal_by_page.get(ex.page_id)
        if cal and cal.mm_per_px:
            b.add_runs(ex, cal)
        elif ex.runs:
            warnings.append(f"{ex.page_id}: {len(ex.runs)} runs could not be measured - no scale")
        for c in calibrations:
            if c.outlier_ids:
                msg = f"{c.page_id}: dimension(s) {', '.join(c.outlier_ids)} rejected during calibration"
                if msg not in warnings:
                    warnings.append(msg)
    if schedule:
        b.add_schedule_gaps(schedule, discrepancies, hints, [e.page_id for e in extractions if e.symbols])

    lines = list(b.lines.values())
    for l in lines:
        l.total_sek = round(l.qty * l.unit_price_sek, 2) if l.unit_price_sek is not None else None
    lines.sort(key=lambda l: (l.room, 0 if l.origin == "symbol" else 1 if l.origin == "bundle" else 2, l.category))
    for i, l in enumerate(lines, 1):
        l.line_id = f"L{i:03d}"

    rooms_summary: dict[str, RoomSummary] = {}
    for l in lines:
        rs = rooms_summary.setdefault(l.room, RoomSummary(room=l.room, line_count=0, total_sek=0, min_confidence=1))
        rs.line_count += 1
        rs.total_sek = round(rs.total_sek + (l.total_sek or 0), 2)
        rs.min_confidence = min(rs.min_confidence, l.confidence)

    return BOM(
        project=project,
        package_dir=package_dir,
        pages=pages,
        extractions=extractions,
        calibrations=calibrations,
        schedule=schedule,
        discrepancies=discrepancies,
        lines=lines,
        rooms=sorted(rooms_summary.values(), key=lambda r: r.room),
        total_sek=round(sum(l.total_sek or 0 for l in lines), 2),
        warnings=warnings,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


# --------------------------------------------------------------------------- exports


def to_csv(bom: BOM, approved_only: bool = False) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["line", "room", "sku", "article", "brand", "qty", "unit", "unit_price_sek", "total_sek", "confidence", "status", "origin", "substitution", "evidence_pages"])
    for l in bom.lines:
        if approved_only and l.status != "approved":
            continue
        w.writerow([l.line_id, l.room, l.sku or "", l.article_name or l.description, l.brand or "", l.qty, l.unit, l.unit_price_sek or "", l.total_sek or "", l.confidence, l.status, l.origin, "yes" if l.match and l.match.is_substitution else "", ",".join(sorted({e.page_id for e in l.evidence}))])
    return buf.getvalue()


def to_erp_order(bom: BOM, approved_only: bool = False) -> dict:
    """Order-entry payload: one header, lines keyed by SKU, with room references
    so the warehouse can pack room-by-room."""
    lines = [l for l in bom.lines if l.sku and (l.status == "approved" or not approved_only)]
    return {
        "order": {
            "project": bom.project,
            "source_package": bom.package_dir,
            "generated_at": bom.generated_at,
            "currency": "SEK",
            "total": round(sum(l.total_sek or 0 for l in lines), 2),
            "line_count": len(lines),
        },
        "lines": [
            {
                "line_no": i,
                "sku": l.sku,
                "description": l.article_name,
                "qty": l.qty,
                "unit": l.unit,
                "unit_price": l.unit_price_sek,
                "delivery_group": l.room,  # room-by-room packing
                "reference": f"{bom.project} / {l.room} / {l.line_id}",
                "traceability": [{"page": e.page_id, "ref": e.ref_id} for e in l.evidence],
                "substitution_of": l.match.substituted_from.sku if l.match and l.match.substituted_from else None,
            }
            for i, l in enumerate(lines, 1)
        ],
        "packing_lists": packing_lists(bom, approved_only),
    }


def packing_lists(bom: BOM, approved_only: bool = False) -> list[dict]:
    out: dict[str, dict] = {}
    for l in bom.lines:
        if not l.sku or (approved_only and l.status != "approved"):
            continue
        p = out.setdefault(l.room, {"room": l.room, "items": [], "total_sek": 0.0})
        p["items"].append({"sku": l.sku, "description": l.article_name, "qty": l.qty, "unit": l.unit})
        p["total_sek"] = round(p["total_sek"] + (l.total_sek or 0), 2)
    return sorted(out.values(), key=lambda p: p["room"])
