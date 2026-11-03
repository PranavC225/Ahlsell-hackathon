"""Stage 1 - document package triage.

A contractor's package mixes architectural, plumbing, electrical and HVAC
sheets with schedules, specifications and irrelevant pages (facades,
sections, details). Triage classifies every file so later stages only spend
vision calls on sheets that carry take-off information, and so the room
schedule can be found and reconciled against the drawings.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image
from pydantic import BaseModel, Field

from .llm import image_block, structured_call
from .models import LABEL_PREFIX_TO_TYPE, Discipline, DocumentPage, RequirementLine, RoomSchedule, SymbolType

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

TRIAGE_SYSTEM = """You are a senior estimator at a Nordic HVAC/plumbing/electrical wholesaler triaging a construction document package.
Classify the page. Read the title block (usually bottom-right): sheet number (e.g. A-101, VS-201, EL-301, V-401, RB-001), title, scale (e.g. 1:50).
Disciplines: architectural (A- plans with walls/dimensions), plumbing (VS/VVS/RÖR - water, drain, heating), electrical (EL - sockets, switches, luminaires, cables),
hvac (VENT/LUFT), room_schedule (rumsbeskrivning / fixture schedule tables), specification (text specs), other (facades, sections, details, site plans).
relevant_for_takeoff is true only for floor plans that carry fixtures/devices/runs or dimensions, and for schedules/specifications. Facades, sections and 3D views are not."""


class TriageResult(BaseModel):
    discipline: Discipline
    sheet_number: str | None = None
    title: str | None = None
    scale_note: str | None = Field(default=None, description="Sheet scale as written, e.g. '1:50'")
    relevant_for_takeoff: bool
    confidence: float = Field(ge=0, le=1)
    reason: str


_FILENAME_HINTS = [
    (r"^(A|ARK)[-_ ]", Discipline.ARCHITECTURAL),
    (r"^(VS|VVS|R|RÖR|ROR)[-_ ]", Discipline.PLUMBING),
    (r"^(EL|E)[-_ ]", Discipline.ELECTRICAL),
    (r"^(V|VENT|LUFT)[-_ ]", Discipline.HVAC),
    (r"^(RB|RUMS)[-_ ]", Discipline.ROOM_SCHEDULE),
    (r"^(F|FAS|FASAD|SEK|S)[-_ ]", Discipline.OTHER),
]


def _heuristic(path: Path) -> TriageResult:
    stem = path.stem.upper()
    for pattern, disc in _FILENAME_HINTS:
        if re.match(pattern, stem):
            return TriageResult(
                discipline=disc,
                sheet_number=path.stem,
                title=None,
                scale_note=None,
                relevant_for_takeoff=disc not in (Discipline.OTHER,),
                confidence=0.4,
                reason=f"filename prefix heuristic ({path.name}); no vision model available",
            )
    return TriageResult(discipline=Discipline.OTHER, relevant_for_takeoff=False, confidence=0.2, reason="no filename hint, no vision model")


def _reference(path: Path) -> TriageResult | None:
    meta = path.with_suffix(".meta.json")
    if not meta.exists():
        return None
    m = json.loads(meta.read_text())
    disc = Discipline(m.get("discipline", "other"))
    return TriageResult(
        discipline=disc,
        sheet_number=m.get("sheet_number"),
        title=m.get("title"),
        scale_note=m.get("scale_note"),
        relevant_for_takeoff=disc != Discipline.OTHER,
        confidence=1.0,
        reason="reference mode: title-block metadata read from sidecar (no API credentials)",
    )


def triage_image(path: Path, client) -> TriageResult:
    if client is not None:
        return structured_call(
            client,
            system=TRIAGE_SYSTEM,
            content=[image_block(path), {"type": "text", "text": f"Classify this page from file '{path.name}'."}],
            output_model=TriageResult,
            effort="medium",
            max_tokens=2000,
        )
    return _reference(path) or _heuristic(path)


def triage_package(package_dir: str | Path, client=None) -> tuple[str, list[DocumentPage]]:
    package_dir = Path(package_dir)
    manifest = package_dir / "package.json"
    project = package_dir.name
    files: list[Path]
    if manifest.exists():
        m = json.loads(manifest.read_text())
        project = m.get("project", project)
        files = [package_dir / f for f in m.get("files", [])]
    else:
        files = sorted(p for p in package_dir.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES | {".txt"} and ".truth" not in p.name)

    pages: list[DocumentPage] = []
    for f in files:
        if not f.exists():
            continue
        if f.suffix.lower() == ".txt":
            pages.append(
                DocumentPage(
                    page_id=f.stem,
                    path=str(f),
                    kind="text",
                    discipline=Discipline.ROOM_SCHEDULE,
                    sheet_number=f.stem,
                    title="text document",
                    relevant_for_takeoff=True,
                    confidence=0.9,
                    triage_reason="plain-text document; treated as schedule/specification",
                )
            )
            continue
        if f.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        with Image.open(f) as im:
            w, h = im.size
        r = triage_image(f, client)
        pages.append(
            DocumentPage(
                page_id=r.sheet_number or f.stem,
                path=str(f),
                kind="image",
                discipline=r.discipline,
                sheet_number=r.sheet_number,
                title=r.title,
                scale_note=r.scale_note,
                relevant_for_takeoff=r.relevant_for_takeoff,
                confidence=r.confidence,
                triage_reason=r.reason,
                width=w,
                height=h,
            )
        )
    # de-duplicate page ids (e.g. RB-001.png and RB-001.txt)
    seen: dict[str, int] = {}
    for p in pages:
        if p.page_id in seen:
            seen[p.page_id] += 1
            p.page_id = f"{p.page_id}#{seen[p.page_id]}"
        else:
            seen[p.page_id] = 0
    return project, pages


# --------------------------------------------------------------------------- room schedule parsing

_LINE = re.compile(r"^\s*[-•*]?\s*(\d+)\s*(?:st\.?|x)?\s+([A-ZÅÄÖ]{2,3})\b[ ,:]*(.*)$")
_ROOM = re.compile(r"^\s*([A-ZÅÄÖ][A-ZÅÄÖ /\-]{1,30}):\s*$")
_EQUIV = re.compile(r"(eller\s+likv[äa]rdig|or\s+equivalent|or\s+equal|motsvarande)", re.I)


class ScheduleLine(BaseModel):
    room: str
    symbol_type: SymbolType
    qty: int
    spec_text: str = ""
    or_equivalent: bool = False


class ScheduleResult(BaseModel):
    lines: list[ScheduleLine]


SCHEDULE_SYSTEM = """You read a Nordic room schedule (rumsbeskrivning). For every room, list each fixture/device line with quantity,
the symbol type (toilet, washbasin, shower, bathtub, kitchen_sink, floor_drain, washing_machine, dishwasher, water_heater, radiator,
towel_radiator, socket, switch, ceiling_light, distribution_board), the spec text as written, and whether 'eller likvärdig' / 'or equivalent' applies.
Abbreviations: WC=toilet, TS=washbasin (tvättho is also washbasin), DU=shower, BK=bathtub, DB=kitchen_sink, GB=floor_drain, TM=washing_machine,
DM=dishwasher, VVB=water_heater, RAD=radiator, HTR=towel_radiator, EU=socket, SW=switch, LA=ceiling_light, EC=distribution_board."""


def parse_room_schedule_text(text: str, page_id: str) -> RoomSchedule:
    schedule = RoomSchedule(source_page_id=page_id)
    room: str | None = None
    for raw in text.splitlines():
        if m := _ROOM.match(raw):
            room = m.group(1).strip()
            schedule.rooms.setdefault(room, [])
            continue
        if room is None:
            continue
        if m := _LINE.match(raw):
            qty, prefix, rest = int(m.group(1)), m.group(2), m.group(3).strip()
            stype = LABEL_PREFIX_TO_TYPE.get(prefix)
            if stype is None:
                continue
            schedule.rooms[room].append(RequirementLine(symbol_type=stype, qty=qty, spec_text=rest, or_equivalent=bool(_EQUIV.search(rest))))
    return schedule


def parse_room_schedule(page: DocumentPage, client=None) -> RoomSchedule | None:
    """Parse a schedule page. Text pages go through the regex parser; if that
    finds nothing (free-form layout) and a client exists, ask Claude. Image
    schedules always need the vision model."""
    if page.kind == "text":
        text = Path(page.path).read_text()
        sched = parse_room_schedule_text(text, page.page_id)
        if any(sched.rooms.values()) or client is None:
            return sched
        content = [{"type": "text", "text": text}]
    else:
        if client is None:
            return None
        content = [image_block(page.path)]
    result = structured_call(client, system=SCHEDULE_SYSTEM, content=content + [{"type": "text", "text": "Extract the schedule."}], output_model=ScheduleResult, effort="medium")
    sched = RoomSchedule(source_page_id=page.page_id)
    for ln in result.lines:
        sched.rooms.setdefault(ln.room.upper(), []).append(RequirementLine(symbol_type=ln.symbol_type, qty=ln.qty, spec_text=ln.spec_text, or_equivalent=ln.or_equivalent))
    return sched
