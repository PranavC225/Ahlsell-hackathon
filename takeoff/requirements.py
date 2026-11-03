"""Read catalog-mapping requirements out of the real tender documents.

A requirement is one thing the documents ask for, as written: a designation
code (PTS object code such as `382-21`, or a type mark such as `KL2`) and its
specification text ("HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988366, ROSTFRI
BORSTAD ARTIKELNR: 22007993"). The same code can carry different specs on
different sheets (a stainless and a white towel cabinet both under 382-21), so
each distinct spec becomes its own requirement, with every place it was read
from kept as a source for traceability.

Two readers, one per document style in the pack:
* `read_pts_sheets`: Project 3, codes in product tables on setting-out sheets
  and the legend sheet, read from the PDF text layer.
* `read_room_description_types`: Project 4, hook-rail types KL1-KL5 in the
  room description's "Sakvaror" section.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf
from pydantic import BaseModel, Field

CODE_RE = re.compile(r"^(\d{3}-\d{1,2}(?::[AB])?)(?=\s|$)")
# Setup groups (301-x washbasin setups, 302-x WC setups) list other codes; they are not articles.
GROUP_PREFIXES = ("301-", "302-")
# PTS object-code families. Hardware and fittings (sakvaror) is what Ahlsell quotes;
# the rest is still read, but flagged so a specialist sees why it is not priced.
OUT_OF_SCOPE_PREFIXES = {
    "30": "fixed joinery units (30x): carpenter's scope, not sakvaror",
    "32": "fixed joinery (32x cabinets): carpenter's scope, not sakvaror",
    "33": "tall cabinets (33x): carpenter's scope, not sakvaror",
    "35": "worktops (35x): carpenter's scope, not sakvaror",
    "37": "white goods (37x: dishwashers, fridges, microwaves): not sakvaror",
    "40": "reception / loose furniture (40x): not sakvaror",
    "41": "loose storage furniture (41x): not sakvaror",
    "42": "seating and couches (42x): loose furniture, not sakvaror",
    "43": "furniture and equipment (43x): not sakvaror",
    "44": "medical refrigeration / equipment (44x): not sakvaror",
    "47": "trolleys (47x): loose equipment, not sakvaror",
    "48": "medical measuring equipment (48x): not sakvaror",
    "52": "sanitary ware (52x: washbasins, WC, mixers): plumbing contractor's scope (F-VVS)",
    "53": "disinfection equipment (53x): medical technology, not sakvaror",
    "61": "patient panels / electrical (61x): electrical contractor's scope",
    "62": "patient panels / electrical (62x): electrical contractor's scope",
    "64": "displays and IT (64x): not sakvaror",
    "65": "clocks, displays, IT (65x): not sakvaror",
}
OR_EQUIVALENT_RE = re.compile(r"ELLER\s+LIKV", re.I)


class Source(BaseModel):
    file: str
    page: int = 1
    bbox: tuple[float, float, float, float] | None = None


class Requirement(BaseModel):
    project: str
    code: str
    spec: str
    sources: list[Source] = Field(default_factory=list)
    in_scope: bool = True
    scope_note: str = ""
    or_equivalent: bool = False
    or_equivalent_note: str = ""

    @property
    def key(self) -> str:
        return f"{self.code} | {self.spec}"


def _norm_spec(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" .,:")
    # A group narrative lists other codes inline ("... 382-18 HÅLLARE ... 385-0 SPEGEL");
    # a single article's spec never does, so cut at the first embedded code.
    text = re.split(r"[\s,]\d{3}-\d{1,2}(?::[AB])?(?=[\s,.]|$)", text)[0]
    return text.strip(" .,:").upper()


def _lines(page) -> list[tuple[float, float, float, float, str]]:
    out = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"]).strip()
            if text:
                x0, y0, x1, y1 = line["bbox"]
                out.append((x0, y0, x1, y1, text))
    return out


def _starts_with_code(text: str) -> bool:
    return bool(CODE_RE.match(text))


def _pts_items_on_page(page) -> list[tuple[str, str, tuple]]:
    """(code, spec, bbox) for every coded spec line on a sheet, continuations joined.

    Two layouts occur: "382-2 HÅLLARE FÖR ..." on one line, and a table where the
    code sits alone in one column and its description starts on the same row in
    the next column. A description continues on following lines in the same
    column until the next code."""
    lines = sorted(_lines(page), key=lambda l: (round(l[1]), l[0]))
    # Ignore the title block / notes column on the right edge of the sheet.
    width = page.rect.width
    lines = [l for l in lines if l[0] < width * 0.85]
    items: list[tuple[str, str, tuple]] = []
    used: set[int] = set()
    # Cells holding only a code: the code column of a product table. A line level
    # with one of them is that row's description, never a continuation of the row above.
    code_cells = [(l[0], l[1]) for l in lines if CODE_RE.fullmatch(l[4])]

    def starts_row(ly0: float, desc_x: float) -> bool:
        """A code cell level with this line and to its left means a new table row,
        whichever table it belongs to (tables stack without a gap on some sheets)."""
        return any(abs(cy - ly0) <= 3 and -400 < cx - desc_x < 0 for cx, cy in code_cells)

    def continuation(start: int, x0: float, y1: float) -> tuple[str, float]:
        """Join lines directly below in the same column until the next table row."""
        parts, last_y1 = [], y1
        for j in range(start + 1, len(lines)):
            lx0, ly0, lx1, ly1, lt = lines[j]
            if ly0 - last_y1 > 6:
                if abs(lx0 - x0) <= 3:
                    break
                continue
            if abs(lx0 - x0) <= 3 and ly0 > last_y1 - 2:
                if _starts_with_code(lt) or j in used or starts_row(ly0, x0):
                    break
                parts.append(lt)
                used.add(j)
                last_y1 = ly1
        return " ".join(parts), last_y1

    for i, (x0, y0, x1, y1, text) in enumerate(lines):
        if i in used:
            continue
        m = CODE_RE.match(text)
        if not m:
            continue
        code, rest = m.group(1), text[m.end():].strip()
        if rest:
            more, _ = continuation(i, x0, y1)
            items.append((code, f"{rest} {more}".strip(), (x0, y0, x1, y1)))
            continue
        # Code alone in its cell: description is the next line to the right on the same row.
        row = [(j, l) for j, l in enumerate(lines) if j != i and j not in used and abs(l[1] - y0) <= 3 and 0 < l[0] - x1 < 160]
        if not row:
            continue
        j, (dx0, dy0, dx1, dy1, dtext) = min(row, key=lambda r: r[1][0])
        if _starts_with_code(dtext):
            # "301-3 | 301-3 TVÄTTPLATSUTRUSTNING ..." - the description repeats the code.
            dm = CODE_RE.match(dtext)
            if dm.group(1) != code:
                continue
            dtext = dtext[dm.end():].strip()
        used.add(j)
        more, _ = continuation(j, dx0, dy1)
        items.append((code, f"{dtext} {more}".strip(), (x0, y0, dx1, dy1)))
    return items


def _is_spec(text: str) -> bool:
    """A specification names something: at least one word of three or more letters.
    Bare dimensions ("1000") and repeated codes are table cells, not specs."""
    return bool(re.search(r"[A-ZÅÄÖ]{3,}", text))


def read_pts_sheets(project_dir: str | Path) -> list[Requirement]:
    """Project 3 style: PTS object codes with specifications on A-46-4 sheets."""
    project_dir = Path(project_dir)
    reqs: dict[str, Requirement] = {}
    note_or_equiv = ""
    for pdf in sorted((project_dir / "drawings").glob("A-46-4-*.pdf")):
        doc = pymupdf.open(pdf)
        for pno, page in enumerate(doc, start=1):
            full = page.get_text()
            if not note_or_equiv and OR_EQUIVALENT_RE.search(full):
                m = re.search(r"PRODUKTER ENLIGT[^\n]*(?:\n[^\n]*){0,2}", full)
                note_or_equiv = f"{pdf.name}: " + _norm_spec(m.group(0) if m else "ELLER LIKVÄRDIGT")
            for code, spec, bbox in _pts_items_on_page(page):
                spec = _norm_spec(spec)
                if code.startswith(GROUP_PREFIXES) or not _is_spec(spec):
                    continue
                # Short table labels ("Hållare för toalettpapper") are restated in full elsewhere.
                req = reqs.get(f"{code} | {spec}")
                if req is None:
                    req = reqs[f"{code} | {spec}"] = Requirement(project=project_dir.name, code=code, spec=spec)
                req.sources.append(Source(file=str(pdf.relative_to(project_dir.parent)), page=pno, bbox=bbox))
    out = _merge_variants(list(reqs.values()))
    for r in out:
        prefix = r.code[:2]
        if prefix in OUT_OF_SCOPE_PREFIXES:
            r.in_scope, r.scope_note = False, OUT_OF_SCOPE_PREFIXES[prefix]
        if note_or_equiv:
            r.or_equivalent, r.or_equivalent_note = True, note_or_equiv
    return sorted(out, key=lambda r: (_code_sort(r.code), r.spec))


def _code_sort(code: str):
    nums = re.findall(r"\d+", code)
    return [int(n) for n in nums] + [code]


def _merge_variants(reqs: list[Requirement]) -> list[Requirement]:
    """Fold a spec into a longer one with the same code when it is a prefix of it
    (a line truncated by the table cell) or a short generic label."""
    by_code: dict[str, list[Requirement]] = {}
    for r in reqs:
        by_code.setdefault(r.code, []).append(r)
    out = []
    for code, group in by_code.items():
        group.sort(key=lambda r: -len(r.spec))
        kept: list[Requirement] = []
        for r in group:
            host = next((k for k in kept if _is_truncation(r.spec, k.spec)), None)
            if host:
                host.sources.extend(r.sources)
            else:
                kept.append(r)
        out.extend(kept)
    return out


def _words(s: str) -> list[str]:
    return re.findall(r"[0-9A-ZÅÄÖ]+", s)


def _is_truncation(short: str, long: str) -> bool:
    sw, lw = _words(short), _words(long)
    if not sw:
        return True
    if lw[: len(sw)] == sw:
        return True
    # generic label: every word of the short one appears in the long one
    return len(sw) <= 4 and set(sw) <= set(lw)


# --------------------------------------------------------------------------- Project 4

KL_RE = re.compile(r"Kroklist typ (\d), (KL\d)\s+Längd (\d+) mm, (\d+) krokar", re.I)


def read_room_description_types(project_dir: str | Path) -> list[Requirement]:
    """Project 4 style: hook-rail types defined once in the room description."""
    project_dir = Path(project_dir)
    pdf = project_dir / "rumsbeskrivning.pdf"
    doc = pymupdf.open(pdf)
    reqs = []
    for pno, page in enumerate(doc, start=1):
        text = page.get_text()
        if "Kroklist typ" not in text:
            continue
        header = re.search(r"Kroklister\s*\n([^\n]+)", text)
        make = header.group(1).strip() if header else ""
        flat = re.sub(r"\s+", " ", text)
        for m in KL_RE.finditer(flat):
            _, code, length, hooks = m.groups()
            spec = _norm_spec(f"KROKLIST {make} LÄNGD {length} MM {hooks} KROKAR")
            hit = page.search_for(code)
            reqs.append(Requirement(project=project_dir.name, code=code.upper(), spec=spec,
                                    sources=[Source(file=str(pdf.relative_to(project_dir.parent)), page=pno, bbox=tuple(hit[0]) if hit else None)]))
    return reqs
