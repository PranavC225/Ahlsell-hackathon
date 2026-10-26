"""Stage 4 - scale calibration and measurement of undimensioned runs.

Every annotated dimension gives one sample of mm-per-pixel. A robust
consensus (median + MAD-style rejection) finds the sheet scale and flags
dimension strings that disagree with the rest - typically a mistyped label,
a dimension drawn to a different detail scale, or a misread digit. Falls
back to a graphic scale bar, then to the title-block scale if the raster
DPI is known.

Once calibrated, pipe/cable runs that were never dimensioned are measured
from their polyline length, and room areas are computed.
"""

from __future__ import annotations

import statistics

from .models import Extraction, ScaleCalibration

OUTLIER_REL = 0.06  # 6 % disagreement with consensus -> flagged
MIN_PX = 20.0


def calibrate(ex: Extraction, dpi: float | None = None) -> ScaleCalibration:
    samples = [(d, d.value_mm / d.pixel_length) for d in ex.dimensions if d.value_mm and d.pixel_length >= MIN_PX]
    notes: list[str] = []

    if len(samples) >= 2:
        ratios = [r for _, r in samples]
        med = statistics.median(ratios)
        inliers, outliers = [], []
        for d, r in samples:
            rel = abs(r / med - 1)
            if rel > OUTLIER_REL:
                d.is_outlier = True
                implied_mm = d.pixel_length * med
                d.outlier_reason = (
                    f"'{d.text}' implies {r:.2f} mm/px, consensus is {med:.2f} mm/px ({rel * 100:+.0f} %). "
                    f"The drawn span is ≈ {round(implied_mm / 10) * 10:.0f} mm at sheet scale - probably a mistyped label."
                )
                outliers.append(d)
            else:
                inliers.append((d, r))
        if len(inliers) >= 2:
            med = statistics.median([r for _, r in inliers])
        spread = statistics.median([abs(r / med - 1) for _, r in inliers]) if inliers else 1.0
        n = len(inliers)
        confidence = min(1.0, 0.45 + 0.08 * n) * (1 - min(spread * 8, 0.5))
        notes.append(f"{n} dimension strings agree within ±{spread * 100:.1f} % (median {med:.3f} mm/px)")
        if outliers:
            notes.append(f"{len(outliers)} dimension(s) rejected as outliers: {', '.join(d.text for d in outliers)}")
        if ex.scale_bar_px_per_m:
            bar = 1000 / ex.scale_bar_px_per_m
            diff = abs(bar / med - 1) * 100
            notes.append(f"scale bar cross-check: {bar:.3f} mm/px ({diff:.1f} % off)")
            if diff > 3:
                confidence *= 0.8
        return ScaleCalibration(
            page_id=ex.page_id,
            mm_per_px=med,
            method="dimension_consensus",
            samples_used=n,
            outlier_ids=[d.id for d in outliers],
            residual_pct=spread * 100,
            confidence=round(confidence, 3),
            explanation="; ".join(notes),
        )

    if len(samples) == 1:
        d, r = samples[0]
        return ScaleCalibration(page_id=ex.page_id, mm_per_px=r, method="single_dimension", samples_used=1, confidence=0.5, explanation=f"only one dimension string ('{d.text}') available - no cross-check possible")

    if ex.scale_bar_px_per_m:
        return ScaleCalibration(page_id=ex.page_id, mm_per_px=1000 / ex.scale_bar_px_per_m, method="scale_bar", confidence=0.7, explanation="graphic scale bar only")

    if ex.scale_note and dpi:
        try:
            denom = float(ex.scale_note.split(":")[1])
            return ScaleCalibration(page_id=ex.page_id, mm_per_px=25.4 / dpi * denom, method="sheet_scale_dpi", confidence=0.4, explanation=f"title-block scale {ex.scale_note} at {dpi} dpi - fragile if the sheet was resized")
        except (IndexError, ValueError):
            pass

    return ScaleCalibration(page_id=ex.page_id, mm_per_px=None, method="none", confidence=0.0, explanation="no dimensions, scale bar or usable sheet scale found")


def apply_measurements(ex: Extraction, cal: ScaleCalibration) -> None:
    if not cal.mm_per_px:
        return
    for run in ex.runs:
        run.length_mm = round(run.pixel_length * cal.mm_per_px, 0)
    for room in ex.rooms:
        room.area_m2 = round(room.bbox.width * room.bbox.height * cal.mm_per_px**2 / 1e6, 2)


def borrow_calibration(target: ScaleCalibration, donors: list[ScaleCalibration], target_ex: Extraction, donor_ex: dict[str, Extraction]) -> ScaleCalibration:
    """If a sheet calibrates poorly, borrow from a sibling sheet at the same
    title-block scale and raster size (common: VS/EL sheets are plotted from
    the same model as the A sheet)."""
    best = max((d for d in donors if d.mm_per_px and d.confidence > target.confidence), key=lambda d: d.confidence, default=None)
    if best is None or not target.mm_per_px and best is None:
        return target
    dex = donor_ex.get(best.page_id)
    same_sheet = dex is not None and (dex.image_width, dex.image_height) == (target_ex.image_width, target_ex.image_height) and dex.scale_note == target_ex.scale_note
    if not same_sheet:
        return target
    if target.mm_per_px and abs(target.mm_per_px / best.mm_per_px - 1) > 0.03:
        target.explanation += f"; WARNING disagrees with {best.page_id} ({best.mm_per_px:.3f} mm/px) by >3 %"
        return target
    target.explanation += f"; cross-checked against {best.page_id} ({best.mm_per_px:.3f} mm/px, same sheet scale & size)"
    target.confidence = round(max(target.confidence, min(best.confidence, 0.95)), 3)
    if not target.mm_per_px:
        target.mm_per_px = best.mm_per_px
        target.method = f"borrowed_from_{best.page_id}"
    return target
