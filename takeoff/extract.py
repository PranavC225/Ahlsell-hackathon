"""Stage 2 - symbol, label, dimension and run extraction from one sheet.

Two extractors share one output schema:

* ``claude``    - Claude vision with a strict JSON schema. The model returns
                  raw geometry only (bboxes, polylines, text); binding labels to
                  symbols and symbols to rooms is done deterministically in
                  ``associate.py`` so every binding has an auditable reason.
* ``reference`` - reads the <page>.truth.json sidecar written by the sample
                  generator. Used when no API credentials exist and as the
                  oracle for ``evaluate.py``. It deliberately strips the
                  label->symbol and symbol->room bindings so the association
                  logic is still exercised.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from .llm import MODEL, image_block, structured_call
from .models import (
    BBox,
    DimensionAnnotation,
    DocumentPage,
    Extraction,
    FloatingLabel,
    Point,
    Room,
    Run,
    RunSystem,
    SpecNote,
    Symbol,
    SymbolType,
)

# --------------------------------------------------------------------------- Claude output schema


class XY(BaseModel):
    x: float
    y: float


class Box(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float


class CRoom(BaseModel):
    name: str = Field(description="Room name as written on the drawing, e.g. 'BAD', 'KÖK'")
    bbox: Box = Field(description="Inner outline of the room in image pixels")


class CSymbol(BaseModel):
    type: SymbolType
    bbox: Box = Field(description="Tight box around the symbol glyph in image pixels")
    annotation: str | None = Field(default=None, description="Size/spec text written right next to the symbol, e.g. '600x1000', '200 L', 'IP44'")
    confidence: float = Field(ge=0, le=1)


class CLabel(BaseModel):
    text: str = Field(description="Tag text exactly as written, e.g. 'WC-1', 'RAD-3 600x1200'")
    bbox: Box
    leader_end: XY | None = Field(default=None, description="Image point where the leader line from this label ends (the dot/arrow), or null if no leader")


class CDimension(BaseModel):
    text: str = Field(description="Dimension value exactly as written, e.g. '2 400'")
    p0: XY = Field(description="One end of the dimension line (the tick/arrow), image pixels")
    p1: XY


class CRun(BaseModel):
    system: RunSystem
    note: str | None = Field(default=None, description="Pipe/cable spec written on or near the run, e.g. 'PEX 16', 'PP 110', 'Cu 15', 'EKK 3G1.5'")
    points: list[XY] = Field(description="Polyline vertices in drawing order, image pixels")


class CNote(BaseModel):
    text: str
    bbox: Box | None = None


class CExtraction(BaseModel):
    rooms: list[CRoom]
    symbols: list[CSymbol]
    labels: list[CLabel]
    dimensions: list[CDimension]
    runs: list[CRun]
    notes: list[CNote] = Field(description="General notes / specification lines (ANM) on the sheet, one entry per line")
    scale_note: str | None = Field(default=None, description="Sheet scale from title block, e.g. '1:50'")
    scale_bar_px_per_m: float | None = Field(default=None, description="If a graphic scale bar exists: how many image pixels one metre spans")


EXTRACT_SYSTEM = """You are a take-off specialist reading a Nordic construction floor plan the way an estimator does.
Return ONLY geometry and text you can see; do not infer bindings between labels and symbols - that is done downstream.

Coordinate system: image pixels, origin top-left, x to the right, y down. The caller tells you the image size.

What to extract:
1. rooms - each named room with its inner outline bbox.
2. symbols - every fixture/device glyph: toilet (WC), washbasin (TS, also 'tvättho' utility sinks), shower (DU), bathtub (BK), kitchen_sink (DB),
   floor_drain (GB, small circle with cross), washing_machine (TM box), dishwasher (DM box), water_heater (VVB circle), radiator (RAD hatched bar),
   towel_radiator (HTR narrow hatched bar), socket (circle with two strokes), switch (filled dot with stroke), ceiling_light (circle with X),
   distribution_board (EC box). A floor drain drawn inside a shower square is a separate floor_drain symbol in addition to the shower.
   Put size text written beside the symbol (not the tag) into annotation.
3. labels - every floating tag like 'WC-1', 'GB-2', 'RAD-3 600x1200' with its text box and, if a leader line leaves the tag, the point where it ends.
   Labels may sit closer to the wrong fixture; still report them as-is with the leader endpoint.
4. dimensions - every dimension string with the two endpoints of its dimension line (where the ticks are). Report the text exactly as written, even if it looks wrong.
5. runs - every pipe/cable polyline, with its system from colour/legend: cold_water (blue), hot_water (red), drain (green dashed), heating (orange), power (magenta solid), lighting (magenta dashed). Give every vertex.
6. notes - the ANM / notes block lines and legend text that specify products ('eller likvärdig' etc.).
7. scale_note from the title block and scale_bar_px_per_m if a graphic scale bar exists.

Be exhaustive: an estimator who misses a socket under-quotes the job."""


# --------------------------------------------------------------------------- converters


def _bbox(b: Box | dict) -> BBox:
    if isinstance(b, dict):
        return BBox(**b)
    return BBox(x0=b.x0, y0=b.y0, x1=b.x1, y1=b.y1)


def _pt(p) -> Point:
    if isinstance(p, dict):
        return Point(**p)
    return Point(x=p.x, y=p.y)


def _from_claude(page: DocumentPage, c: CExtraction) -> Extraction:
    ex = Extraction(page_id=page.page_id, image_width=page.width or 0, image_height=page.height or 0, extractor="claude", model=MODEL)
    ex.rooms = [Room(id=f"room-{i}", name=r.name.strip().upper(), bbox=_bbox(r.bbox)) for i, r in enumerate(c.rooms, 1)]
    for i, s in enumerate(c.symbols, 1):
        bb = _bbox(s.bbox)
        ex.symbols.append(Symbol(id=f"sym-{i}", type=s.type, center=bb.center, bbox=bb, confidence=s.confidence, annotation=s.annotation))
    ex.labels = [FloatingLabel(id=f"lbl-{i}", text=l.text.strip(), bbox=_bbox(l.bbox), leader_end=_pt(l.leader_end) if l.leader_end else None) for i, l in enumerate(c.labels, 1)]
    ex.dimensions = [DimensionAnnotation(id=f"dim-{i}", text=d.text.strip(), p0=_pt(d.p0), p1=_pt(d.p1)) for i, d in enumerate(c.dimensions, 1)]
    ex.runs = [Run(id=f"run-{i}", system=r.system, points=[_pt(p) for p in r.points], note=r.note) for i, r in enumerate(c.runs, 1) if len(r.points) >= 2]
    ex.notes = [SpecNote(id=f"note-{i}", text=n.text.strip(), bbox=_bbox(n.bbox) if n.bbox else None) for i, n in enumerate(c.notes, 1)]
    ex.scale_note = c.scale_note or page.scale_note
    ex.scale_bar_px_per_m = c.scale_bar_px_per_m
    return ex


def _from_truth(page: DocumentPage, t: dict) -> Extraction:
    ex = Extraction(page_id=page.page_id, image_width=t["image_width"], image_height=t["image_height"], extractor="reference")
    ex.rooms = [Room(id=r["id"], name=r["name"], bbox=_bbox(r["bbox"])) for r in t.get("rooms", [])]
    # NOTE: room_name / label_text bindings are intentionally dropped here
    ex.symbols = [Symbol(id=s["id"], type=SymbolType(s["type"]), center=_pt(s["center"]), bbox=_bbox(s["bbox"]), confidence=1.0, annotation=s.get("annotation")) for s in t.get("symbols", [])]
    ex.labels = [FloatingLabel(id=l["id"], text=l["text"], bbox=_bbox(l["bbox"]), leader_end=_pt(l["leader_end"]) if l.get("leader_end") else None) for l in t.get("labels", [])]
    ex.dimensions = [DimensionAnnotation(id=d["id"], text=d["text"], p0=_pt(d["p0"]), p1=_pt(d["p1"])) for d in t.get("dimensions", [])]
    ex.runs = [Run(id=r["id"], system=RunSystem(r["system"]), points=[_pt(p) for p in r["points"]], note=r.get("note")) for r in t.get("runs", [])]
    ex.notes = [SpecNote(id=n["id"], text=n["text"], bbox=_bbox(n["bbox"]) if n.get("bbox") else None) for n in t.get("notes", [])]
    ex.scale_note = t.get("scale_note") or page.scale_note
    ex.scale_bar_px_per_m = t.get("scale_bar_px_per_m")
    return ex


# --------------------------------------------------------------------------- public API


def truth_path(page: DocumentPage) -> Path:
    return Path(page.path).with_suffix(".truth.json")


def extract_page(page: DocumentPage, client=None, force_reference: bool = False) -> Extraction:
    if client is not None and not force_reference:
        prompt = (
            f"Sheet '{page.page_id}' ({page.discipline.value}), image size {page.width}x{page.height} px, title block scale {page.scale_note or 'unknown'}. "
            "Extract rooms, symbols, labels, dimensions, runs and notes."
        )
        result = structured_call(client, system=EXTRACT_SYSTEM, content=[image_block(page.path), {"type": "text", "text": prompt}], output_model=CExtraction, effort="high", max_tokens=32000)
        return _from_claude(page, result)
    tp = truth_path(page)
    if tp.exists():
        return _from_truth(page, json.loads(tp.read_text()))
    raise FileNotFoundError(f"No API credentials and no reference sidecar for {page.path}; set ANTHROPIC_API_KEY to run the vision extractor")
