"""Shared data model for the blueprint-to-BOM pipeline.

Every stage (triage -> extraction -> calibration -> catalog mapping -> BOM)
reads and writes these Pydantic models, so a result can be serialised to JSON
and rendered by the review UI with full traceability back to the source page.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- geometry


class Point(BaseModel):
    x: float
    y: float

    def dist(self, other: "Point") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def center(self) -> Point:
        return Point(x=(self.x0 + self.x1) / 2, y=(self.y0 + self.y1) / 2)

    @property
    def width(self) -> float:
        return abs(self.x1 - self.x0)

    @property
    def height(self) -> float:
        return abs(self.y1 - self.y0)

    def contains(self, p: Point, margin: float = 0.0) -> bool:
        return (self.x0 - margin) <= p.x <= (self.x1 + margin) and (self.y0 - margin) <= p.y <= (self.y1 + margin)

    def distance_to_point(self, p: Point) -> float:
        dx = max(self.x0 - p.x, 0, p.x - self.x1)
        dy = max(self.y0 - p.y, 0, p.y - self.y1)
        return math.hypot(dx, dy)


# --------------------------------------------------------------------------- documents


class Discipline(str, Enum):
    ARCHITECTURAL = "architectural"
    PLUMBING = "plumbing"
    ELECTRICAL = "electrical"
    HVAC = "hvac"
    ROOM_SCHEDULE = "room_schedule"
    SPECIFICATION = "specification"
    OTHER = "other"


class DocumentPage(BaseModel):
    """One page of a multi-discipline document package, after triage."""

    page_id: str
    path: str
    kind: Literal["image", "text"] = "image"
    discipline: Discipline = Discipline.OTHER
    sheet_number: str | None = None
    title: str | None = None
    scale_note: str | None = None  # e.g. "1:50"
    relevant_for_takeoff: bool = True
    confidence: float = 0.0
    triage_reason: str = ""
    width: int | None = None
    height: int | None = None


# --------------------------------------------------------------------------- extraction


class SymbolType(str, Enum):
    """Fixture / device symbols the detector is asked to recognise.

    Swedish drawing abbreviations in comments (Ahlsell's home market):
    WC, TS=tvättställ, DU=dusch, BK=badkar, DB=diskbänk, GB=golvbrunn,
    TM=tvättmaskin, DM=diskmaskin, VVB=varmvattenberedare, RAD=radiator,
    HTR=handdukstork.
    """

    TOILET = "toilet"  # WC
    WASHBASIN = "washbasin"  # TS
    SHOWER = "shower"  # DU
    BATHTUB = "bathtub"  # BK
    KITCHEN_SINK = "kitchen_sink"  # DB
    FLOOR_DRAIN = "floor_drain"  # GB
    WASHING_MACHINE = "washing_machine"  # TM (connection point)
    DISHWASHER = "dishwasher"  # DM (connection point)
    WATER_HEATER = "water_heater"  # VVB
    RADIATOR = "radiator"  # RAD
    TOWEL_RADIATOR = "towel_radiator"  # HTR
    SOCKET = "socket"  # electrical wall outlet
    SWITCH = "switch"
    CEILING_LIGHT = "ceiling_light"
    DISTRIBUTION_BOARD = "distribution_board"  # elcentral
    UNKNOWN = "unknown"


# Label prefixes used on Nordic drawings -> symbol type. Used to validate the
# binding between a floating label and the symbol it belongs to.
LABEL_PREFIX_TO_TYPE: dict[str, SymbolType] = {
    "WC": SymbolType.TOILET,
    "TS": SymbolType.WASHBASIN,
    "DU": SymbolType.SHOWER,
    "BK": SymbolType.BATHTUB,
    "DB": SymbolType.KITCHEN_SINK,
    "GB": SymbolType.FLOOR_DRAIN,
    "TM": SymbolType.WASHING_MACHINE,
    "DM": SymbolType.DISHWASHER,
    "VVB": SymbolType.WATER_HEATER,
    "RAD": SymbolType.RADIATOR,
    "HTR": SymbolType.TOWEL_RADIATOR,
    "EU": SymbolType.SOCKET,  # eluttag
    "SW": SymbolType.SWITCH,
    "LA": SymbolType.CEILING_LIGHT,  # lamp/armatur
    "EC": SymbolType.DISTRIBUTION_BOARD,  # elcentral
}


class RunSystem(str, Enum):
    COLD_WATER = "cold_water"
    HOT_WATER = "hot_water"
    DRAIN = "drain"
    HEATING = "heating"
    POWER = "power"
    LIGHTING = "lighting"


class Room(BaseModel):
    id: str
    name: str
    bbox: BBox
    area_m2: float | None = None


class Symbol(BaseModel):
    id: str
    type: SymbolType
    center: Point
    bbox: BBox
    confidence: float = 1.0
    # filled in by association step
    room_id: str | None = None
    label: str | None = None
    label_id: str | None = None
    label_binding_reason: str | None = None
    # free-text hints read next to the symbol (e.g. "600x1000", "IP44")
    annotation: str | None = None


class FloatingLabel(BaseModel):
    """A text tag (e.g. 'WC-1') that floats away from its symbol, usually
    with a leader line. Binding it to the right symbol is one of the
    capability challenges."""

    id: str
    text: str
    bbox: BBox
    leader_end: Point | None = None  # where the leader line points, if any
    bound_symbol_id: str | None = None


class DimensionAnnotation(BaseModel):
    id: str
    text: str  # as written, e.g. "2 400"
    value_mm: float | None = None
    p0: Point  # dimension line endpoints in image pixels
    p1: Point
    is_outlier: bool = False
    outlier_reason: str | None = None

    @property
    def pixel_length(self) -> float:
        return self.p0.dist(self.p1)


class Run(BaseModel):
    """A continuous pipe/cable run drawn as a polyline but never dimensioned."""

    id: str
    system: RunSystem
    points: list[Point]
    note: str | None = None  # e.g. "PEX 16", "Cu 15"
    length_mm: float | None = None
    room_ids: list[str] = Field(default_factory=list)

    @property
    def pixel_length(self) -> float:
        return sum(self.points[i].dist(self.points[i + 1]) for i in range(len(self.points) - 1))


class SpecNote(BaseModel):
    """A free-text note on the drawing, e.g. 'WC: Gustavsberg Nautic 1500 eller likvärdig'."""

    id: str
    text: str
    bbox: BBox | None = None


class Extraction(BaseModel):
    page_id: str
    image_width: int
    image_height: int
    extractor: Literal["claude", "reference"]
    model: str | None = None
    rooms: list[Room] = Field(default_factory=list)
    symbols: list[Symbol] = Field(default_factory=list)
    labels: list[FloatingLabel] = Field(default_factory=list)
    dimensions: list[DimensionAnnotation] = Field(default_factory=list)
    runs: list[Run] = Field(default_factory=list)
    notes: list[SpecNote] = Field(default_factory=list)
    scale_note: str | None = None
    scale_bar_px_per_m: float | None = None  # if a graphic scale bar is found


# --------------------------------------------------------------------------- calibration


class ScaleCalibration(BaseModel):
    page_id: str
    mm_per_px: float | None
    method: str
    samples_used: int = 0
    outlier_ids: list[str] = Field(default_factory=list)
    residual_pct: float | None = None  # median abs deviation of samples, in %
    confidence: float = 0.0
    explanation: str = ""


# --------------------------------------------------------------------------- room schedule / spec


class RequirementLine(BaseModel):
    """One line from a room schedule: '1 WC, Gustavsberg Nautic 1500 or equivalent'."""

    symbol_type: SymbolType
    qty: int
    spec_text: str = ""
    or_equivalent: bool = False


class RoomSchedule(BaseModel):
    source_page_id: str
    rooms: dict[str, list[RequirementLine]] = Field(default_factory=dict)


class Discrepancy(BaseModel):
    room: str
    symbol_type: SymbolType
    expected: int
    found: int
    severity: Literal["info", "warning", "error"]
    message: str
    page_ids: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- catalog


class Article(BaseModel):
    sku: str
    name: str
    brand: str
    category: str  # functional category, e.g. "toilet", "pex_pipe_16"
    unit: str = "pcs"
    price_sek: float
    in_stock: bool = True
    lead_time_days: int = 0
    attributes: dict[str, str | float | int | bool] = Field(default_factory=dict)
    pack_length_mm: float | None = None  # for pipes/cables sold in fixed lengths


class SubstitutionOption(BaseModel):
    article: Article
    score: float
    differences: list[str]
    rationale: str


class ArticleMatch(BaseModel):
    requested: str  # what the drawing/spec asked for
    category: str
    article: Article | None
    score: float
    reasons: list[str]
    is_substitution: bool = False
    substituted_from: Article | None = None
    alternatives: list[SubstitutionOption] = Field(default_factory=list)
    or_equivalent_allowed: bool = False
    candidates: int = 0


# --------------------------------------------------------------------------- BOM


class Evidence(BaseModel):
    page_id: str
    kind: Literal["symbol", "run", "label", "schedule", "dimension", "bundle"]
    ref_id: str | None = None
    bbox: BBox | None = None
    points: list[Point] | None = None
    note: str = ""


class BOMLine(BaseModel):
    line_id: str
    room: str
    room_id: str | None
    category: str
    description: str
    sku: str | None
    article_name: str | None
    brand: str | None
    qty: float
    unit: str
    unit_price_sek: float | None
    total_sek: float | None
    confidence: float
    origin: Literal["symbol", "bundle", "run", "schedule"]
    match: ArticleMatch | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    status: Literal["pending", "approved", "rejected"] = "pending"
    notes: list[str] = Field(default_factory=list)
    measured_mm: float | None = None
    waste_factor: float | None = None


class RoomSummary(BaseModel):
    room: str
    line_count: int
    total_sek: float
    min_confidence: float


class Suggestion(BaseModel):
    """Something the customer did not ask for but the blueprint suggests."""

    room: str
    title: str
    rationale: str
    sku: str | None = None
    article_name: str | None = None
    qty: float = 1
    price_sek: float | None = None
    related_line_id: str | None = None


class BOM(BaseModel):
    project: str
    package_dir: str
    pages: list[DocumentPage]
    extractions: list[Extraction]
    calibrations: list[ScaleCalibration]
    schedule: RoomSchedule | None = None
    discrepancies: list[Discrepancy] = Field(default_factory=list)
    lines: list[BOMLine] = Field(default_factory=list)
    rooms: list[RoomSummary] = Field(default_factory=list)
    total_sek: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[Suggestion] = Field(default_factory=list)
    generated_at: str = ""
