"""End-to-end orchestration: package directory -> BOM."""

from __future__ import annotations

import json
from pathlib import Path

from .associate import associate
from .bom import build_bom
from .calibrate import apply_measurements, borrow_calibration, calibrate
from .catalog import Catalog
from .extract import extract_page
from .llm import get_client
from .models import BOM, Discipline, Extraction, ScaleCalibration
from .reconcile import reconcile
from .suggest import suggest
from .triage import parse_room_schedule, triage_package

TAKEOFF_DISCIPLINES = {Discipline.ARCHITECTURAL, Discipline.PLUMBING, Discipline.ELECTRICAL, Discipline.HVAC}


def run_package(package_dir: str | Path, catalog_path: str | Path | None = None, offline: bool = False, log=print) -> BOM:
    package_dir = Path(package_dir)
    client = None if offline else get_client(purpose=f"triage + extraction of {package_dir.name}", log=log)
    mode = "claude vision" if client else "reference mode (no API credentials; using ground-truth sidecars for triage + extraction)"
    log(f"[takeoff] {package_dir.name}: {mode}")

    project, pages = triage_package(package_dir, client)
    for p in pages:
        log(f"[triage] {p.page_id:10s} {p.discipline.value:14s} relevant={str(p.relevant_for_takeoff):5s} conf={p.confidence:.2f}  {p.triage_reason}")

    schedule = None
    for p in pages:
        if p.discipline == Discipline.ROOM_SCHEDULE and (p.kind == "text" or client):
            schedule = parse_room_schedule(p, client)
            if schedule and any(schedule.rooms.values()):
                log(f"[schedule] {p.page_id}: {sum(len(v) for v in schedule.rooms.values())} lines in {len(schedule.rooms)} rooms")
                break

    extractions: list[Extraction] = []
    calibrations: list[ScaleCalibration] = []
    for p in pages:
        if p.kind != "image" or not p.relevant_for_takeoff or p.discipline not in TAKEOFF_DISCIPLINES:
            continue
        ex = associate(extract_page(p, client))
        cal = calibrate(ex)
        extractions.append(ex)
        calibrations.append(cal)
        log(f"[extract] {p.page_id}: {len(ex.rooms)} rooms, {len(ex.symbols)} symbols, {len(ex.labels)} labels, {len(ex.dimensions)} dims, {len(ex.runs)} runs ({ex.extractor})")
        log(f"[scale]   {p.page_id}: {cal.mm_per_px and round(cal.mm_per_px, 4)} mm/px via {cal.method} conf={cal.confidence}  {cal.explanation}")

    ex_by_id = {e.page_id: e for e in extractions}
    for i, cal in enumerate(calibrations):
        calibrations[i] = borrow_calibration(cal, [c for c in calibrations if c is not cal], ex_by_id[cal.page_id], ex_by_id)
        apply_measurements(ex_by_id[cal.page_id], calibrations[i])

    discrepancies = reconcile(schedule, extractions)
    for d in discrepancies:
        log(f"[reconcile] {d.severity:7s} {d.message}")

    catalog = Catalog(catalog_path or Catalog.__init__.__defaults__[0])
    bom = build_bom(project=project, package_dir=str(package_dir), pages=pages, extractions=extractions, calibrations=calibrations, schedule=schedule, discrepancies=discrepancies, catalog=catalog)
    bom.suggestions = suggest(bom, catalog)
    log(f"[bom] {len(bom.lines)} lines, {len(bom.rooms)} rooms, total {bom.total_sek:,.0f} SEK; {len(bom.suggestions)} upsell suggestions")
    return bom


def save_bom(bom: BOM, out_path: str | Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(bom.model_dump_json(indent=1))
    return out_path


def load_bom(path: str | Path) -> BOM:
    return BOM.model_validate_json(Path(path).read_text())


def bom_summary(bom: BOM) -> dict:
    return {
        "project": bom.project,
        "lines": len(bom.lines),
        "total_sek": bom.total_sek,
        "rooms": [r.model_dump() for r in bom.rooms],
        "substitutions": [l.line_id for l in bom.lines if l.match and l.match.is_substitution],
        "discrepancies": len(bom.discrepancies),
        "warnings": bom.warnings,
        "suggestions": len(bom.suggestions),
    }


__all__ = ["run_package", "save_bom", "load_bom", "bom_summary", "json"]
