"""Score an extraction (after association and calibration) against the
ground-truth sidecar. Used to benchmark the Claude extractor and to prove
the association/calibration logic on the reference extraction."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from .models import Extraction, ScaleCalibration

MATCH_PX = 30.0


class PageScore(BaseModel):
    page_id: str
    symbols_truth: int
    symbols_pred: int
    symbols_tp: int
    symbol_precision: float
    symbol_recall: float
    label_bindings_truth: int
    label_bindings_correct: int
    room_assignments_correct: int
    scale_error_pct: float | None
    run_length_error_pct: float | None
    outliers_flagged_correctly: bool | None


def score_page(ex: Extraction, cal: ScaleCalibration, truth_path: Path) -> PageScore:
    t = json.loads(truth_path.read_text())
    tsyms = t.get("symbols", [])
    used: set[int] = set()
    tp = 0
    pred_to_truth: dict[str, dict] = {}
    for s in ex.symbols:
        best, bi = None, -1
        for i, ts in enumerate(tsyms):
            if i in used or ts["type"] != s.type.value:
                continue
            d = ((ts["center"]["x"] - s.center.x) ** 2 + (ts["center"]["y"] - s.center.y) ** 2) ** 0.5
            if d <= MATCH_PX and (best is None or d < best):
                best, bi = d, i
        if bi >= 0:
            used.add(bi)
            tp += 1
            pred_to_truth[s.id] = tsyms[bi]

    rooms = {r.id: r.name for r in ex.rooms}
    label_ok = sum(1 for s in ex.symbols if s.id in pred_to_truth and s.label and pred_to_truth[s.id]["label_text"] == s.label)
    room_ok = sum(1 for s in ex.symbols if s.id in pred_to_truth and rooms.get(s.room_id or "") == pred_to_truth[s.id]["room_name"])

    scale_err = abs(cal.mm_per_px / t["mm_per_px"] - 1) * 100 if cal.mm_per_px else None

    run_errs = []
    truns = t.get("runs", [])
    for r in ex.runs:
        if r.length_mm is None:
            continue
        # match by first+last point proximity and system
        for tr in truns:
            if tr["system"] != r.system.value:
                continue
            p0, p1 = tr["points"][0], tr["points"][-1]
            if abs(p0["x"] - r.points[0].x) < MATCH_PX and abs(p0["y"] - r.points[0].y) < MATCH_PX and abs(p1["x"] - r.points[-1].x) < MATCH_PX and abs(p1["y"] - r.points[-1].y) < MATCH_PX:
                run_errs.append(abs(r.length_mm / tr["true_length_mm"] - 1) * 100)
                break

    mistyped = [d["id"] for d in t.get("dimensions", []) if d.get("mistyped")]
    flagged = set(cal.outlier_ids)
    outlier_ok = (set(mistyped) == flagged) if (mistyped or flagged) else None

    n_pred = len(ex.symbols)
    return PageScore(
        page_id=ex.page_id,
        symbols_truth=len(tsyms),
        symbols_pred=n_pred,
        symbols_tp=tp,
        symbol_precision=round(tp / n_pred, 3) if n_pred else 1.0,
        symbol_recall=round(tp / len(tsyms), 3) if tsyms else 1.0,
        label_bindings_truth=sum(1 for ts in tsyms if ts.get("label_text")),
        label_bindings_correct=label_ok,
        room_assignments_correct=room_ok,
        scale_error_pct=round(scale_err, 3) if scale_err is not None else None,
        run_length_error_pct=round(sum(run_errs) / len(run_errs), 3) if run_errs else None,
        outliers_flagged_correctly=outlier_ok,
    )
