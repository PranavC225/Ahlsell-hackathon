"""Generate a synthetic multi-discipline drawing package with ground truth.

The package mimics what an estimator receives from a contractor:

  A-101  architectural floor plan (walls, room names, dimension chains, scale bar)
  VS-201 plumbing & heating plan (fixture symbols, floating labels with leaders,
         undimensioned pipe runs, spec notes with "eller likvärdig")
  EL-301 electrical plan (sockets, switches, luminaires, cable runs)
  RB-001 room schedule (rendered text page + .txt)
  F-401  facade elevation (distractor: must be triaged as irrelevant)

Deliberate traps, so the pipeline has something to defend against:
  * one dimension label on A-101 is mistyped ("4 800" over a 4 200 mm span)
  * several floating labels sit closer to the wrong fixture; only the leader
    line disambiguates
  * pipe and cable runs are never dimensioned
  * the room schedule lists a fixture that is missing from the drawing and
    the drawing has one the schedule does not mention

Ground truth is written next to each page as <page>.truth.json in the same
schema the extractor produces, plus <page>.meta.json with title-block data.

Usage: uv run python tools/gen_sample.py [out_dir]
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MM_PER_PX = 6.25  # 1 px = 6.25 mm  (9 000 mm plan = 1 440 px)
OFFSET = (140, 110)
IMG_W, IMG_H = 1700, 1330

WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
GREY = (120, 120, 120)
LIGHT = (200, 200, 200)
BLUE = (30, 90, 220)
RED = (210, 40, 40)
GREEN = (30, 150, 60)
ORANGE = (230, 130, 20)
MAGENTA = (190, 40, 170)


def font(size: int, bold: bool = False):
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size, index=1 if (bold and c.endswith(".ttc")) else 0)
            except Exception:  # noqa: BLE001
                continue
    return ImageFont.load_default(size=size)


F_SMALL, F_TEXT, F_ROOM, F_TITLE = font(14), font(17), font(20, True), font(26, True)


def px(xmm: float, ymm: float) -> tuple[float, float]:
    return OFFSET[0] + xmm / MM_PER_PX, OFFSET[1] + ymm / MM_PER_PX


def pxlen(mm: float) -> float:
    return mm / MM_PER_PX


# --------------------------------------------------------------------------- plan definition

ROOMS = {  # name: (x0, y0, x1, y1) in mm
    "HALL": (0, 0, 2400, 2800),
    "BAD": (2400, 0, 5000, 2800),
    "TVÄTT": (5000, 0, 7000, 2800),
    "SOVRUM": (7000, 0, 9000, 2800),
    "KÖK": (0, 2800, 4200, 6400),
    "VARDAGSRUM": (4200, 2800, 9000, 6400),
}

# fixture symbols: (label, type, cx, cy, w, h, room, annotation)
PLUMBING_SYMBOLS = [
    ("WC-1", "toilet", 2750, 400, 400, 700, "BAD", None),
    ("TS-1", "washbasin", 3700, 280, 560, 440, "BAD", None),
    ("DU-1", "shower", 4500, 2300, 900, 900, "BAD", "900x900"),
    ("GB-1", "floor_drain", 4500, 2300, 150, 150, "BAD", None),
    ("HTR-1", "towel_radiator", 2480, 1700, 90, 700, "BAD", "500x1200"),
    ("TM-1", "washing_machine", 5350, 350, 600, 600, "TVÄTT", None),
    ("VVB-1", "water_heater", 6650, 400, 520, 520, "TVÄTT", "200 L"),
    ("GB-2", "floor_drain", 6000, 1500, 150, 150, "TVÄTT", None),
    ("TS-2", "washbasin", 6500, 2500, 500, 400, "TVÄTT", "tvättho"),
    ("DB-1", "kitchen_sink", 700, 6100, 900, 520, "KÖK", None),
    ("DM-1", "dishwasher", 1600, 6100, 600, 600, "KÖK", None),
    ("RAD-1", "radiator", 8000, 110, 1000, 90, "SOVRUM", "600x1000"),
    ("RAD-2", "radiator", 3200, 6300, 800, 90, "KÖK", "600x800"),
    ("RAD-3", "radiator", 5600, 6300, 1200, 90, "VARDAGSRUM", "600x1200"),
    ("RAD-4", "radiator", 8000, 6300, 1200, 90, "VARDAGSRUM", "600x1200"),
]

ELECTRICAL_SYMBOLS = [
    ("EC-1", "distribution_board", 180, 1500, 260, 420, "HALL", None),
    ("LA-4", "ceiling_light", 1200, 1400, 180, 180, "HALL", None),
    ("SW-4", "switch", 2300, 2500, 120, 120, "HALL", None),
    ("EU-1", "socket", 7100, 1200, 120, 120, "SOVRUM", None),
    ("EU-2", "socket", 8900, 1200, 120, 120, "SOVRUM", None),
    ("LA-1", "ceiling_light", 8000, 1400, 180, 180, "SOVRUM", None),
    ("SW-1", "switch", 7300, 2700, 120, 120, "SOVRUM", None),
    ("EU-3", "socket", 300, 3600, 120, 120, "KÖK", None),
    ("EU-4", "socket", 1200, 5600, 120, 120, "KÖK", "IP44"),
    ("EU-5", "socket", 2400, 5600, 120, 120, "KÖK", None),
    ("EU-6", "socket", 4100, 4000, 120, 120, "KÖK", None),
    ("LA-2", "ceiling_light", 2100, 4600, 180, 180, "KÖK", None),
    ("SW-2", "switch", 4100, 3000, 120, 120, "KÖK", None),
    ("EU-7", "socket", 4300, 5000, 120, 120, "VARDAGSRUM", None),
    ("EU-8", "socket", 6600, 6300, 120, 120, "VARDAGSRUM", None),
    ("EU-9", "socket", 8900, 4500, 120, 120, "VARDAGSRUM", None),
    ("EU-10", "socket", 8900, 3200, 120, 120, "VARDAGSRUM", None),
    ("LA-3", "ceiling_light", 6600, 4600, 180, 180, "VARDAGSRUM", None),
    ("SW-3", "switch", 4300, 3000, 120, 120, "VARDAGSRUM", None),
    ("LA-5", "ceiling_light", 3700, 1400, 180, 180, "BAD", "IP44"),
    ("SW-5", "switch", 2500, 2650, 120, 120, "BAD", None),
    ("EU-11", "socket", 5100, 1200, 120, 120, "TVÄTT", "IP44"),
    ("LA-6", "ceiling_light", 6000, 1400, 180, 180, "TVÄTT", None),
    ("SW-6", "switch", 6900, 2650, 120, 120, "TVÄTT", None),
]

# label placement overrides (mm) to create "floating label near the wrong fixture" traps
LABEL_POS = {
    "GB-1": (3900, 2550),  # sits right next to the shower outline, away from the drain
    "TS-1": (4400, 700),  # pulled toward the shower/bath side
    "WC-1": (3250, 1000),  # pulled toward TS-1
    "HTR-1": (2900, 1900),
    "GB-2": (5400, 1900),  # closer to TM-1 than to GB-2
    "VVB-1": (6100, 900),
    "TM-1": (5900, 350),  # between TM and VVB
    "TS-2": (5700, 2500),
    "DB-1": (1300, 5500),
    "DM-1": (2400, 5500),  # closer to nothing in particular
    "DU-1": (3600, 2100),
    "RAD-1": (8000, 500),
    "RAD-2": (3200, 5900),
    "RAD-3": (5600, 5900),
    "RAD-4": (8000, 5900),
}

# runs in mm: (system, note, points)
PLUMBING_RUNS = [
    ("cold_water", "PEX 16", [(7000, 1400), (6650, 1400), (6650, 660)]),
    ("cold_water", "PEX 16", [(6650, 1400), (5350, 1400), (5350, 650)]),
    ("cold_water", "PEX 16", [(5350, 1400), (3700, 1400), (3700, 500)]),
    ("cold_water", "PEX 16", [(3700, 1400), (2750, 1400), (2750, 750)]),
    ("cold_water", "PEX 16", [(3700, 1400), (4500, 1400), (4500, 1850)]),
    ("cold_water", "PEX 16", [(2750, 1400), (2000, 1400), (2000, 5800), (700, 5800), (700, 6100)]),
    ("cold_water", "PEX 16", [(2000, 5800), (1600, 5800), (1600, 6100)]),
    ("hot_water", "PEX 16", [(6650, 660), (6500, 1520), (3700, 1520), (3700, 500)]),
    ("hot_water", "PEX 16", [(3700, 1520), (4500, 1520), (4500, 1850)]),
    ("hot_water", "PEX 16", [(3700, 1520), (2120, 1520), (2120, 5920), (700, 5920), (700, 6100)]),
    ("drain", "PP 110", [(2750, 750), (2750, 2050), (4500, 2050), (4500, 2300), (5000, 2600)]),
    ("drain", "PP 50", [(3700, 500), (3700, 2050)]),
    ("drain", "PP 50", [(5350, 650), (5350, 2200), (6000, 2200), (6000, 1500)]),
    ("drain", "PP 50", [(700, 6100), (700, 5650), (2250, 5650), (2250, 2800)]),
    ("heating", "Cu 15", [(6800, 2600), (6800, 6100), (8000, 6100), (8000, 6300)]),
    ("heating", "Cu 15", [(6800, 6100), (5600, 6100), (5600, 6300)]),
    ("heating", "Cu 15", [(5600, 6100), (3200, 6100), (3200, 6300)]),
    ("heating", "Cu 15", [(6800, 2600), (7200, 2600), (7200, 300), (8000, 300), (8000, 110)]),
    ("heating", "Cu 15", [(6800, 2600), (6800, 2000), (2480, 2000), (2480, 1700)]),
]

ELECTRICAL_RUNS = [
    ("power", "EKK 3G1.5", [(180, 1500), (180, 2700), (300, 2700), (300, 3600)]),
    ("power", "EKK 3G1.5", [(300, 3600), (300, 5600), (1200, 5600), (2400, 5600)]),
    ("power", "EKK 3G1.5", [(2400, 5600), (4100, 5600), (4100, 4000)]),
    ("power", "EKK 3G1.5", [(4100, 4000), (4300, 4000), (4300, 5000), (6600, 5000), (6600, 6300)]),
    ("power", "EKK 3G1.5", [(6600, 5000), (8900, 5000), (8900, 4500), (8900, 3200)]),
    ("power", "EKK 3G1.5", [(180, 1500), (180, 100), (7100, 100), (7100, 1200)]),
    ("power", "EKK 3G1.5", [(7100, 1200), (8900, 1200)]),
    ("power", "EKK 3G1.5", [(7100, 100), (5100, 100), (5100, 1200)]),
    ("lighting", "EKK 3G1.5", [(180, 1500), (1200, 1500), (1200, 1400)]),
    ("lighting", "EKK 3G1.5", [(1200, 1400), (2100, 1400), (2100, 4600)]),
    ("lighting", "EKK 3G1.5", [(2100, 4600), (6600, 4600)]),
    ("lighting", "EKK 3G1.5", [(2100, 1400), (3700, 1400), (6000, 1400), (8000, 1400)]),
]

# spec notes (text, or_equivalent). Rendered in a notes box on the sheet.
PLUMBING_NOTES = [
    "WC: Gustavsberg Nautic 1500, vit, eller likvärdig",
    "TS: Gustavsberg Nautic 5556, 560 mm, eller likvärdig",
    "Tappvatten: PEX 16 rör-i-rör",
    "Avlopp: PP-rör enligt dimension på ritning",
    "Radiatorer: Purmo Compact typ 21, höjd 600 mm, eller likvärdig",
    "HTR: elektrisk handdukstork 500x1200",
]
ELECTRICAL_NOTES = [
    "Uttag: Schneider Exxact dubbeluttag, vit, eller likvärdig",
    "Uttag i kök/tvätt/bad märkta IP44 utförs i kapslat utförande",
    "Kabel: EKK 3G1,5 i rör",
    "Belysning: DCL takuttag, armatur enligt rumsbeskrivning",
]

ROOM_SCHEDULE = {
    "HALL": ["1 EC elcentral", "1 LA takarmatur", "1 SW strömställare"],
    "BAD": [
        "1 WC Gustavsberg Nautic 1500 eller likvärdig",
        "1 TS Gustavsberg Nautic 5556 eller likvärdig",
        "1 DU duschblandare + duschset",
        "1 GB golvbrunn",
        "1 HTR handdukstork 500x1200",
        "1 LA takarmatur IP44",
        "1 SW strömställare",
    ],
    "TVÄTT": [
        "1 TM tvättmaskinsanslutning",
        "1 VVB varmvattenberedare 200 L",
        "1 GB golvbrunn",
        "1 TS tvättho",
        "1 EU dubbeluttag IP44",
        "1 LA takarmatur",
        "1 SW strömställare",
        "1 RAD radiator 600x600",  # NOT on the drawing -> discrepancy
    ],
    "SOVRUM": ["1 RAD radiator 600x1000", "2 EU dubbeluttag", "1 LA takarmatur", "1 SW strömställare"],
    "KÖK": [
        "1 DB diskbänk med blandare",
        "1 DM diskmaskinsanslutning",
        "1 RAD radiator 600x800",
        "3 EU dubbeluttag",  # drawing shows 4 -> discrepancy
        "1 LA takarmatur",
        "1 SW strömställare",
    ],
    "VARDAGSRUM": ["2 RAD radiator 600x1200", "4 EU dubbeluttag", "1 LA takarmatur", "1 SW strömställare"],
}


# --------------------------------------------------------------------------- drawing helpers


def dashed_line(d: ImageDraw.ImageDraw, p0, p1, fill, width=2, dash=10, gap=6):
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    t = 0.0
    while t < length:
        s = t
        e = min(t + dash, length)
        d.line([(x0 + ux * s, y0 + uy * s), (x0 + ux * e, y0 + uy * e)], fill=fill, width=width)
        t += dash + gap


def polyline(d, pts_mm, fill, width=3, dashed=False):
    pts = [px(*p) for p in pts_mm]
    for a, b in zip(pts, pts[1:]):
        if dashed:
            dashed_line(d, a, b, fill, width)
        else:
            d.line([a, b], fill=fill, width=width)


def text_bbox(d, pos, text, fnt):
    x, y = pos
    l, t, r, b = d.textbbox((x, y), text, font=fnt)
    return [l, t, r, b]


def draw_walls(d, thick=True):
    w = 8 if thick else 3
    for x0, y0, x1, y1 in ROOMS.values():
        d.rectangle([px(x0, y0), px(x1, y1)], outline=BLACK, width=w)
    # doors (simple openings) - purely decorative
    for (x, y, dx, dy) in [(1200, 2800, 900, 0), (2400, 1400, 0, 800), (5000, 1400, 0, 800), (7000, 1400, 0, 800), (4200, 4000, 0, 900)]:
        a, b = px(x - dx / 2 if dx else x, y - dy / 2 if dy else y), px(x + dx / 2 if dx else x, y + dy / 2 if dy else y)
        d.line([a, b], fill=WHITE, width=w + 2)
        d.line([a, b], fill=LIGHT, width=2)


def draw_room_names(d):
    for name, (x0, y0, x1, y1) in ROOMS.items():
        cx, cy = px((x0 + x1) / 2, (y0 + y1) / 2 - 300)
        d.text((cx, cy), name, fill=GREY, font=F_ROOM, anchor="mm")


def draw_dimension(d, p0_mm, p1_mm, text, offset_px, truth, horizontal=True):
    """Draw a dimension line with ticks and a centred label; record truth."""
    x0, y0 = px(*p0_mm)
    x1, y1 = px(*p1_mm)
    if horizontal:
        y0 = y1 = y0 + offset_px
        d.line([(x0, y0 - 12), (x0, y0 + 12)], fill=BLACK, width=2)
        d.line([(x1, y1 - 12), (x1, y1 + 12)], fill=BLACK, width=2)
        d.line([(x0, y0), (x1, y1)], fill=BLACK, width=2)
        tx, ty = (x0 + x1) / 2, y0 - 12
        d.text((tx, ty), text, fill=BLACK, font=F_TEXT, anchor="ms")
    else:
        x0 = x1 = x0 + offset_px
        d.line([(x0 - 12, y0), (x0 + 12, y0)], fill=BLACK, width=2)
        d.line([(x1 - 12, y1), (x1 + 12, y1)], fill=BLACK, width=2)
        d.line([(x0, y0), (x1, y1)], fill=BLACK, width=2)
        if offset_px > 0:
            d.text((x0 + 10, (y0 + y1) / 2), text, fill=BLACK, font=F_TEXT, anchor="lm")
        else:
            d.text((x0 - 10, (y0 + y1) / 2), text, fill=BLACK, font=F_TEXT, anchor="rm")
    truth["dimensions"].append(
        {
            "id": f"dim-{len(truth['dimensions']) + 1}",
            "text": text,
            "p0": {"x": round(x0, 1), "y": round(y0, 1)},
            "p1": {"x": round(x1, 1), "y": round(y1, 1)},
        }
    )


def draw_scale_bar(d, truth, origin=(640, 1215)):
    x, y = origin
    seg = pxlen(1000)
    for i in range(3):
        d.rectangle([x + i * seg, y, x + (i + 1) * seg, y + 10], fill=BLACK if i % 2 == 0 else WHITE, outline=BLACK)
        d.text((x + i * seg, y + 14), str(i), fill=BLACK, font=F_SMALL, anchor="ma")
    d.text((x + 3 * seg, y + 14), "3 m", fill=BLACK, font=F_SMALL, anchor="ma")
    truth["scale_bar_px_per_m"] = round(seg, 2)


def draw_title_block(d, sheet, title, scale_note, project="Kv. Blåsippan 4, Lgh 1201"):
    x0, y0, x1, y1 = IMG_W - 520, IMG_H - 130, IMG_W - 20, IMG_H - 20
    d.rectangle([x0, y0, x1, y1], outline=BLACK, width=3)
    d.line([(x0, y0 + 40), (x1, y0 + 40)], fill=BLACK, width=2)
    d.text((x0 + 10, y0 + 8), project, fill=BLACK, font=F_TEXT)
    d.text((x0 + 10, y0 + 52), title, fill=BLACK, font=F_TITLE)
    d.text((x0 + 10, y0 + 90), f"RITNING {sheet}", fill=BLACK, font=F_TEXT)
    d.text((x1 - 10, y0 + 90), f"SKALA {scale_note}", fill=BLACK, font=F_TEXT, anchor="ra")


def draw_notes(d, notes, origin=(30, IMG_H - 120)):
    x, y = origin
    d.text((x, y - 24), "ANM:", fill=BLACK, font=F_TEXT)
    out = []
    for i, n in enumerate(notes):
        bb = text_bbox(d, (x, y + i * 20), n, F_SMALL)
        d.text((x, y + i * 20), n, fill=BLACK, font=F_SMALL)
        out.append({"id": f"note-{i + 1}", "text": n, "bbox": {"x0": bb[0], "y0": bb[1], "x1": bb[2], "y1": bb[3]}})
    return out


# --------------------------------------------------------------------------- symbol glyphs


def draw_symbol(d, stype, cx, cy, w, h, colour=BLACK):
    x, y = px(cx, cy)
    hw, hh = pxlen(w) / 2, pxlen(h) / 2
    if stype == "toilet":
        d.ellipse([x - hw * 0.8, y - hh * 0.2, x + hw * 0.8, y + hh], outline=colour, width=2)
        d.rectangle([x - hw, y - hh, x + hw, y - hh * 0.2], outline=colour, width=2)
    elif stype == "washbasin":
        d.rounded_rectangle([x - hw, y - hh, x + hw, y + hh], radius=10, outline=colour, width=2)
        d.ellipse([x - hw * 0.6, y - hh * 0.5, x + hw * 0.6, y + hh * 0.7], outline=colour, width=2)
    elif stype == "shower":
        d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        d.line([(x - hw, y - hh), (x + hw, y + hh)], fill=colour, width=1)
        d.line([(x - hw, y + hh), (x + hw, y - hh)], fill=colour, width=1)
    elif stype == "bathtub":
        d.rounded_rectangle([x - hw, y - hh, x + hw, y + hh], radius=14, outline=colour, width=2)
    elif stype == "floor_drain":
        d.ellipse([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2, fill=WHITE)
        d.line([(x - hw, y), (x + hw, y)], fill=colour, width=1)
        d.line([(x, y - hh), (x, y + hh)], fill=colour, width=1)
    elif stype in ("washing_machine", "dishwasher"):
        d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        d.ellipse([x - hw * 0.6, y - hh * 0.6, x + hw * 0.6, y + hh * 0.6], outline=colour, width=2)
        d.text((x, y), "TM" if stype == "washing_machine" else "DM", fill=colour, font=F_SMALL, anchor="mm")
    elif stype == "water_heater":
        d.ellipse([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        d.text((x, y), "VVB", fill=colour, font=F_SMALL, anchor="mm")
    elif stype == "kitchen_sink":
        d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        d.rectangle([x - hw * 0.8, y - hh * 0.6, x - hw * 0.05, y + hh * 0.6], outline=colour, width=2)
        d.rectangle([x + hw * 0.05, y - hh * 0.6, x + hw * 0.8, y + hh * 0.6], outline=colour, width=2)
    elif stype in ("radiator", "towel_radiator"):
        d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        if hw > hh:
            step = max(6, int(hw * 2 / 12))
            for i in range(int(x - hw) + step, int(x + hw), step):
                d.line([(i, y - hh), (i, y + hh)], fill=colour, width=1)
        else:
            step = max(6, int(hh * 2 / 12))
            for i in range(int(y - hh) + step, int(y + hh), step):
                d.line([(x - hw, i), (x + hw, i)], fill=colour, width=1)
    elif stype == "socket":
        d.ellipse([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2, fill=WHITE)
        d.line([(x - hw, y), (x - hw * 1.8, y)], fill=colour, width=2)
        d.line([(x - hw * 1.8, y - hh), (x - hw * 1.8, y + hh)], fill=colour, width=2)
    elif stype == "switch":
        d.ellipse([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2, fill=colour)
        d.line([(x, y), (x + hw * 1.6, y - hh * 1.6)], fill=colour, width=2)
    elif stype == "ceiling_light":
        d.ellipse([x - hw, y - hh, x + hw, y + hh], outline=colour, width=2)
        d.line([(x - hw * 0.7, y - hh * 0.7), (x + hw * 0.7, y + hh * 0.7)], fill=colour, width=2)
        d.line([(x - hw * 0.7, y + hh * 0.7), (x + hw * 0.7, y - hh * 0.7)], fill=colour, width=2)
    elif stype == "distribution_board":
        d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=colour, width=3, fill=(235, 235, 235))
        d.text((x, y), "EC", fill=colour, font=F_SMALL, anchor="mm")


def symbol_truth(label, stype, cx, cy, w, h, room, annotation, idx):
    x, y = px(cx, cy)
    hw, hh = pxlen(w) / 2, pxlen(h) / 2
    return {
        "id": f"sym-{idx}",
        "type": stype,
        "center": {"x": round(x, 1), "y": round(y, 1)},
        "bbox": {"x0": round(x - hw, 1), "y0": round(y - hh, 1), "x1": round(x + hw, 1), "y1": round(y + hh, 1)},
        "room_name": room,
        "label_text": label,
        "annotation": annotation,
    }


def draw_label(d, label, stype, cx, cy, w, h, idx, truth, annotation=None, colour=BLACK):
    """Floating label with leader line. Position from LABEL_POS or auto offset."""
    if label in LABEL_POS:
        lx, ly = px(*LABEL_POS[label])
    else:
        # electrical labels: small offset to the upper right
        lx, ly = px(cx + w / 2 + 120, cy - h / 2 - 90)
    text = label if not annotation else f"{label} {annotation}"
    bb = text_bbox(d, (lx, ly), text, F_SMALL)
    d.rectangle([bb[0] - 3, bb[1] - 2, bb[2] + 3, bb[3] + 2], fill=WHITE)
    d.text((lx, ly), text, fill=colour, font=F_SMALL)
    sx, sy = px(cx, cy)
    # leader from nearest bbox edge midpoint to symbol centre
    lcx, lcy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    start = (lcx, bb[3] + 2) if sy > lcy else (lcx, bb[1] - 2)
    if abs(sx - lcx) > abs(sy - lcy):
        start = (bb[2] + 3, lcy) if sx > lcx else (bb[0] - 3, lcy)
    d.line([start, (sx, sy)], fill=colour, width=1)
    d.ellipse([sx - 3, sy - 3, sx + 3, sy + 3], fill=colour)
    truth["labels"].append(
        {
            "id": f"lbl-{idx}",
            "text": text,
            "bbox": {"x0": bb[0] - 3, "y0": bb[1] - 2, "x1": bb[2] + 3, "y1": bb[3] + 2},
            "leader_end": {"x": round(sx, 1), "y": round(sy, 1)},
            "symbol_id": f"sym-{idx}",
        }
    )


def room_truth():
    out = []
    for i, (name, (x0, y0, x1, y1)) in enumerate(ROOMS.items(), 1):
        a, b = px(x0, y0), px(x1, y1)
        out.append({"id": f"room-{i}", "name": name, "bbox": {"x0": a[0], "y0": a[1], "x1": b[0], "y1": b[1]}})
    return out


def runs_truth(runs):
    out = []
    for i, (system, note, pts) in enumerate(runs, 1):
        ppts = [px(*p) for p in pts]
        length_mm = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        out.append(
            {
                "id": f"run-{i}",
                "system": system,
                "note": note,
                "points": [{"x": round(x, 1), "y": round(y, 1)} for x, y in ppts],
                "true_length_mm": round(length_mm, 1),
            }
        )
    return out


def new_truth(page_id, extractor_note=""):
    return {
        "page_id": page_id,
        "image_width": IMG_W,
        "image_height": IMG_H,
        "mm_per_px": MM_PER_PX,
        "rooms": [],
        "symbols": [],
        "labels": [],
        "dimensions": [],
        "runs": [],
        "notes": [],
        "scale_note": "1:50",
    }


# --------------------------------------------------------------------------- pages


def page_architectural(out: Path):
    img = Image.new("RGB", (IMG_W, IMG_H), WHITE)
    d = ImageDraw.Draw(img)
    truth = new_truth("A-101")
    draw_walls(d, thick=True)
    draw_room_names(d)
    # windows
    for (x, y, l) in [(8000, 0, 1200), (3200, 6400, 1000), (5600, 6400, 1400), (8000, 6400, 1400), (1200, 2800, 0)]:
        if l:
            a, b = px(x - l / 2, y), px(x + l / 2, y)
            d.line([a, b], fill=WHITE, width=10)
            d.line([a, b], fill=BLACK, width=2)
    # dimension chains
    draw_dimension(d, (0, 0), (9000, 0), "9 000", -70, truth)
    draw_dimension(d, (0, 0), (2400, 0), "2 400", -35, truth)
    draw_dimension(d, (2400, 0), (5000, 0), "2 600", -35, truth)
    draw_dimension(d, (5000, 0), (7000, 0), "2 000", -35, truth)
    draw_dimension(d, (7000, 0), (9000, 0), "2 000", -35, truth)
    draw_dimension(d, (0, 0), (0, 6400), "6 400", -75, truth, horizontal=False)
    draw_dimension(d, (0, 0), (0, 2800), "2 800", -40, truth, horizontal=False)
    draw_dimension(d, (0, 2800), (0, 6400), "3 600", -40, truth, horizontal=False)
    # TRAP: mistyped dimension - the span is 4 200 mm but the label says 4 800
    draw_dimension(d, (0, 6400), (4200, 6400), "4 800", 40, truth)
    draw_dimension(d, (4200, 6400), (9000, 6400), "4 800", 40, truth)
    draw_dimension(d, (9000, 0), (9000, 2800), "2 800", 45, truth, horizontal=False)
    draw_dimension(d, (9000, 2800), (9000, 6400), "3 600", 45, truth, horizontal=False)
    truth["dimensions"][-4]["mistyped"] = True
    draw_scale_bar(d, truth)
    draw_title_block(d, "A-101", "PLAN 1 TR - ARKITEKT", "1:50")
    truth["rooms"] = room_truth()
    img.save(out / "A-101.png")
    (out / "A-101.truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False))
    (out / "A-101.meta.json").write_text(
        json.dumps({"discipline": "architectural", "sheet_number": "A-101", "title": "PLAN 1 TR - ARKITEKT", "scale_note": "1:50"}, ensure_ascii=False)
    )


def page_plumbing(out: Path):
    img = Image.new("RGB", (IMG_W, IMG_H), WHITE)
    d = ImageDraw.Draw(img)
    truth = new_truth("VS-201")
    draw_walls(d, thick=False)
    draw_room_names(d)
    for system, note, pts in PLUMBING_RUNS:
        colour = {"cold_water": BLUE, "hot_water": RED, "drain": GREEN, "heating": ORANGE}[system]
        polyline(d, pts, colour, width=3, dashed=(system == "drain"))
    # note labels on a couple of runs (as a real drawing would)
    d.text(px(4100, 1330), "PEX 16", fill=BLUE, font=F_SMALL)
    d.text(px(3000, 2080), "PP 110", fill=GREEN, font=F_SMALL)
    d.text(px(6830, 4000), "Cu 15", fill=ORANGE, font=F_SMALL)
    for i, (label, stype, cx, cy, w, h, room, ann) in enumerate(PLUMBING_SYMBOLS, 1):
        draw_symbol(d, stype, cx, cy, w, h)
        truth["symbols"].append(symbol_truth(label, stype, cx, cy, w, h, room, ann, i))
        draw_label(d, label, stype, cx, cy, w, h, i, truth, annotation=ann)
    draw_dimension(d, (0, 0), (9000, 0), "9 000", -60, truth)
    draw_dimension(d, (0, 0), (0, 6400), "6 400", -60, truth, horizontal=False)
    truth["notes"] = draw_notes(d, PLUMBING_NOTES)
    # legend
    lx, ly = 30, 30
    for i, (txt, col, dash) in enumerate([("KV kallvatten", BLUE, False), ("VV varmvatten", RED, False), ("Avlopp", GREEN, True), ("Värme", ORANGE, False)]):
        y = ly + i * 18
        if dash:
            dashed_line(d, (lx, y + 8), (lx + 40, y + 8), col, 3)
        else:
            d.line([(lx, y + 8), (lx + 40, y + 8)], fill=col, width=3)
        d.text((lx + 50, y), txt, fill=BLACK, font=F_SMALL)
    draw_title_block(d, "VS-201", "PLAN 1 TR - VS", "1:50")
    truth["rooms"] = room_truth()
    truth["runs"] = runs_truth(PLUMBING_RUNS)
    img.save(out / "VS-201.png")
    (out / "VS-201.truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False))
    (out / "VS-201.meta.json").write_text(
        json.dumps({"discipline": "plumbing", "sheet_number": "VS-201", "title": "PLAN 1 TR - VS", "scale_note": "1:50"}, ensure_ascii=False)
    )


def page_electrical(out: Path):
    img = Image.new("RGB", (IMG_W, IMG_H), WHITE)
    d = ImageDraw.Draw(img)
    truth = new_truth("EL-301")
    draw_walls(d, thick=False)
    draw_room_names(d)
    for system, note, pts in ELECTRICAL_RUNS:
        polyline(d, pts, MAGENTA, width=2, dashed=(system == "lighting"))
    for i, (label, stype, cx, cy, w, h, room, ann) in enumerate(ELECTRICAL_SYMBOLS, 1):
        draw_symbol(d, stype, cx, cy, w, h)
        truth["symbols"].append(symbol_truth(label, stype, cx, cy, w, h, room, ann, i))
        draw_label(d, label, stype, cx, cy, w, h, i, truth, annotation=ann)
    draw_dimension(d, (0, 0), (9000, 0), "9 000", -60, truth)
    draw_dimension(d, (0, 0), (0, 6400), "6 400", -60, truth, horizontal=False)
    truth["notes"] = draw_notes(d, ELECTRICAL_NOTES)
    lx, ly = 30, 30
    d.line([(lx, ly + 8), (lx + 40, ly + 8)], fill=MAGENTA, width=2)
    d.text((lx + 50, ly), "Kraft (uttag)", fill=BLACK, font=F_SMALL)
    dashed_line(d, (lx, ly + 26), (lx + 40, ly + 26), MAGENTA, 2)
    d.text((lx + 50, ly + 18), "Belysning", fill=BLACK, font=F_SMALL)
    draw_title_block(d, "EL-301", "PLAN 1 TR - EL", "1:50")
    truth["rooms"] = room_truth()
    truth["runs"] = runs_truth(ELECTRICAL_RUNS)
    img.save(out / "EL-301.png")
    (out / "EL-301.truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False))
    (out / "EL-301.meta.json").write_text(
        json.dumps({"discipline": "electrical", "sheet_number": "EL-301", "title": "PLAN 1 TR - EL", "scale_note": "1:50"}, ensure_ascii=False)
    )


def page_room_schedule(out: Path):
    lines = ["RUMSBESKRIVNING - Kv. Blåsippan 4, Lgh 1201", "Handling RB-001, rev B", ""]
    for room, items in ROOM_SCHEDULE.items():
        lines.append(f"{room}:")
        lines.extend(f"  - {it}" for it in items)
        lines.append("")
    lines.append("Allmänt: där 'eller likvärdig' anges får utbyte ske mot produkt med motsvarande funktion, mått och kvalitet.")
    text = "\n".join(lines)
    (out / "RB-001.txt").write_text(text)
    img = Image.new("RGB", (1240, 1754), WHITE)  # A4-ish portrait
    d = ImageDraw.Draw(img)
    y = 80
    for ln in lines:
        d.text((100, y), ln, fill=BLACK, font=F_TITLE if ln.startswith("RUMS") else F_TEXT)
        y += 34 if ln.startswith("RUMS") else 26
    img.save(out / "RB-001.png")
    (out / "RB-001.meta.json").write_text(
        json.dumps({"discipline": "room_schedule", "sheet_number": "RB-001", "title": "RUMSBESKRIVNING", "scale_note": None}, ensure_ascii=False)
    )


def page_facade(out: Path):
    img = Image.new("RGB", (IMG_W, IMG_H), WHITE)
    d = ImageDraw.Draw(img)
    # a simple elevation: ground line, three storeys, windows, roof
    d.line([(100, 1000), (1600, 1000)], fill=BLACK, width=4)
    d.rectangle([(300, 350), (1400, 1000)], outline=BLACK, width=4)
    d.polygon([(280, 350), (850, 150), (1420, 350)], outline=BLACK, fill=WHITE, width=4)
    for row in range(3):
        for col in range(5):
            x, y = 360 + col * 210, 400 + row * 200
            d.rectangle([(x, y), (x + 120, y + 130)], outline=BLACK, width=2)
    d.text((850, 1050), "FASAD MOT SÖDER", fill=BLACK, font=F_ROOM, anchor="ma")
    draw_title_block(d, "F-401", "FASAD MOT SÖDER", "1:100")
    img.save(out / "F-401.png")
    (out / "F-401.meta.json").write_text(
        json.dumps({"discipline": "other", "sheet_number": "F-401", "title": "FASAD MOT SÖDER", "scale_note": "1:100"}, ensure_ascii=False)
    )


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/packages/blasippan-lgh1201")
    out.mkdir(parents=True, exist_ok=True)
    page_architectural(out)
    page_plumbing(out)
    page_electrical(out)
    page_room_schedule(out)
    page_facade(out)
    (out / "package.json").write_text(
        json.dumps(
            {
                "project": "Kv. Blåsippan 4, Lgh 1201",
                "files": ["A-101.png", "VS-201.png", "EL-301.png", "RB-001.png", "RB-001.txt", "F-401.png"],
                "synthetic": True,
                "mm_per_px": MM_PER_PX,
            },
            indent=1,
            ensure_ascii=False,
        )
    )
    print(f"wrote package to {out}")


if __name__ == "__main__":
    main()
