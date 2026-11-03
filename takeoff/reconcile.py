"""Stage 6 - reconcile the room schedule against what the drawings show.

The schedule is the contractual list; the drawings are what gets built.
Differences are exactly what an estimator must raise before quoting.
"""

from __future__ import annotations

from collections import Counter

from .models import Discrepancy, Extraction, RoomSchedule, SymbolType


def detections_by_room(extractions: list[Extraction]) -> dict[tuple[str, SymbolType], tuple[int, list[str]]]:
    counts: Counter = Counter()
    pages: dict[tuple[str, SymbolType], set[str]] = {}
    for ex in extractions:
        rooms = {r.id: r.name for r in ex.rooms}
        for s in ex.symbols:
            room = rooms.get(s.room_id or "", "UNASSIGNED")
            counts[(room, s.type)] += 1
            pages.setdefault((room, s.type), set()).add(ex.page_id)
    return {k: (v, sorted(pages[k])) for k, v in counts.items()}


def reconcile(schedule: RoomSchedule | None, extractions: list[Extraction]) -> list[Discrepancy]:
    if schedule is None:
        return []
    found = detections_by_room(extractions)
    drawing_rooms = {r.name for ex in extractions for r in ex.rooms}
    out: list[Discrepancy] = []
    covered: set[tuple[str, SymbolType]] = set()
    for room, lines in schedule.rooms.items():
        if room not in drawing_rooms:
            out.append(Discrepancy(room=room, symbol_type=SymbolType.UNKNOWN, expected=sum(l.qty for l in lines), found=0, severity="error", message=f"room '{room}' is in the schedule but not on any drawing"))
            continue
        expected: Counter = Counter()
        for l in lines:
            expected[l.symbol_type] += l.qty
        for stype, exp in expected.items():
            n, pg = found.get((room, stype), (0, []))
            covered.add((room, stype))
            if n < exp:
                out.append(Discrepancy(room=room, symbol_type=stype, expected=exp, found=n, severity="error", message=f"{room}: schedule lists {exp} × {stype.value}, drawings show {n} - missing on drawing or not detected", page_ids=pg))
            elif n > exp:
                out.append(Discrepancy(room=room, symbol_type=stype, expected=exp, found=n, severity="warning", message=f"{room}: drawings show {n} × {stype.value}, schedule lists {exp} - drawing has more than specified (change order / upsell?)", page_ids=pg))
    for (room, stype), (n, pg) in found.items():
        if (room, stype) in covered:
            continue
        if room in schedule.rooms:
            out.append(Discrepancy(room=room, symbol_type=stype, expected=0, found=n, severity="warning", message=f"{room}: {n} × {stype.value} on drawing but not in the schedule", page_ids=pg))
        elif room == "UNASSIGNED":
            out.append(Discrepancy(room=room, symbol_type=stype, expected=0, found=n, severity="warning", message=f"{n} × {stype.value} could not be assigned to a room", page_ids=pg))
        else:
            out.append(Discrepancy(room=room, symbol_type=stype, expected=0, found=n, severity="info", message=f"room '{room}' appears on drawings but has no schedule entry", page_ids=pg))
    sev = {"error": 0, "warning": 1, "info": 2}
    out.sort(key=lambda d: (sev[d.severity], d.room))
    return out
