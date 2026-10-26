import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "data" / "packages" / "blasippan-lgh1201"


@pytest.fixture(scope="session")
def package() -> Path:
    if not (PKG / "A-101.truth.json").exists():
        subprocess.run([sys.executable, str(ROOT / "tools-mvp" / "gen_sample.py"), str(PKG)], check=True)
    return PKG


@pytest.fixture(scope="session")
def bom(package):
    from takeoff.pipeline import run_package

    return run_package(package, offline=True, log=lambda *_: None)


def test_triage_filters_distractor(bom):
    kinds = {p.page_id: (p.discipline.value, p.relevant_for_takeoff) for p in bom.pages}
    assert kinds["F-401"] == ("other", False)
    assert kinds["VS-201"] == ("plumbing", True)
    assert {e.page_id for e in bom.extractions} == {"A-101", "VS-201", "EL-301"}


def test_calibration_rejects_mistyped_dimension(bom):
    cal = {c.page_id: c for c in bom.calibrations}["A-101"]
    assert cal.method == "dimension_consensus"
    assert abs(cal.mm_per_px - 6.25) < 1e-6
    assert cal.outlier_ids == ["dim-9"]
    ex = {e.page_id: e for e in bom.extractions}["A-101"]
    bad = next(d for d in ex.dimensions if d.id == "dim-9")
    assert bad.is_outlier and "4200" in bad.outlier_reason.replace(" ", "")


def test_all_labels_bound_despite_traps(bom):
    for ex in bom.extractions:
        truth = json.loads((PKG / f"{ex.page_id}.truth.json").read_text())
        expected = {s["id"]: s["label_text"] for s in truth["symbols"]}
        got = {s.id: s.label for s in ex.symbols}
        assert got == expected, ex.page_id


def test_runs_measured_within_tolerance(bom):
    for ex in bom.extractions:
        truth = {r["id"]: r["true_length_mm"] for r in json.loads((PKG / f"{ex.page_id}.truth.json").read_text())["runs"]}
        for r in ex.runs:
            assert r.length_mm is not None
            assert abs(r.length_mm - truth[r.id]) / truth[r.id] < 0.01


def test_reconciliation_finds_planted_discrepancies(bom):
    msgs = {(d.room, d.symbol_type.value, d.severity) for d in bom.discrepancies}
    assert ("TVÄTT", "radiator", "error") in msgs
    assert ("KÖK", "socket", "warning") in msgs
    assert len(bom.discrepancies) == 2


def test_substitutions_are_defensible(bom):
    subs = {l.line_id: l for l in bom.lines if l.match and l.match.is_substitution}
    assert len(subs) == 4
    wc = next(l for l in subs.values() if l.category == "toilet")
    assert wc.sku == "IFO-6260-01"  # floor-standing like the specified Nautic 1500, not the wall-hung 5G84
    rad = next(l for l in subs.values() if l.category == "radiator")
    assert rad.match.article.attributes["length_mm"] == 1000 and rad.match.article.attributes["type"] == "21"
    for l in subs.values():
        assert l.match.substituted_from is not None and not l.match.substituted_from.in_stock
        assert any("eller likvärdig" in r for r in l.match.reasons)


def test_schedule_gap_becomes_low_confidence_line(bom):
    gaps = [l for l in bom.lines if l.origin == "schedule"]
    assert len(gaps) == 1 and gaps[0].room == "TVÄTT" and gaps[0].category == "radiator" and gaps[0].confidence <= 0.5


def test_every_line_has_evidence_and_totals(bom):
    assert bom.lines and bom.total_sek > 0
    for l in bom.lines:
        assert l.evidence, l.line_id
        assert l.qty > 0
        if l.unit_price_sek is not None:
            assert l.total_sek == pytest.approx(l.qty * l.unit_price_sek, abs=0.01)
    assert sum(r.total_sek for r in bom.rooms) == pytest.approx(bom.total_sek, abs=0.05)


def test_erp_export_packs_by_room(bom):
    from takeoff.bom import to_csv, to_erp_order

    order = to_erp_order(bom)
    assert order["order"]["line_count"] == len([l for l in bom.lines if l.sku])
    rooms = {p["room"] for p in order["packing_lists"]}
    assert rooms == {"HALL", "BAD", "TVÄTT", "SOVRUM", "KÖK", "VARDAGSRUM"}
    assert all(l["traceability"] for l in order["lines"])
    csv_text = to_csv(bom)
    assert csv_text.count("\n") == len(bom.lines) + 1


def test_evaluation_is_perfect_in_reference_mode(bom):
    from takeoff.evaluate import score_page

    cals = {c.page_id: c for c in bom.calibrations}
    for ex in bom.extractions:
        s = score_page(ex, cals[ex.page_id], PKG / f"{ex.page_id}.truth.json")
        assert s.symbol_precision == 1.0 and s.symbol_recall == 1.0
        assert s.label_bindings_correct == s.label_bindings_truth
        assert s.scale_error_pct == 0.0


def test_upsell_suggestions_from_blueprint(bom):
    titles = {(s.room, s.title) for s in bom.suggestions}
    assert ("BAD", "Thermostatic shower mixer upgrade") in titles
    assert ("TVÄTT", "Larger water heater") in titles
    assert ("KÖK", "Change order: extra socket") in titles
    assert all(s.rationale for s in bom.suggestions)
