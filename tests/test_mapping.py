"""Challenge 4, catalog mapping, on the real project packs.

Reads the hospital (PTS codes on setting-out sheets) and health-centre (hook-rail
types in the room description) documents, maps them to Ahlsell articles and
checks the result against what the specialist actually quoted."""

from pathlib import Path

import pytest

from takeoff.mapping import Catalog, evaluate, extract_features, map_requirements, product_classes
from takeoff.requirements import read_pts_sheets, read_room_description_types

ROOT = Path(__file__).resolve().parent.parent
P3 = ROOT / "project-3-hospital"
P4 = ROOT / "project-4-health-centre"


@pytest.fixture(scope="module")
def catalog():
    return Catalog()


@pytest.fixture(scope="module")
def p3_reqs():
    return read_pts_sheets(P3)


@pytest.fixture(scope="module")
def p3_mappings(p3_reqs, catalog):
    return map_requirements([r for r in p3_reqs if r.in_scope], catalog)


# --------------------------------------------------------------------------- reading the documents


def test_hospital_codes_are_read_with_their_specs_and_sources(p3_reqs):
    by_code = {}
    for r in p3_reqs:
        by_code.setdefault(r.code, []).append(r)
    bins = by_code["382-2"]
    assert len(bins) == 1, "one spec for the waste-bag holder across all sheets"
    assert "BB68366" in bins[0].spec and "22005797" in bins[0].spec
    assert len({s.file for s in bins[0].sources}) >= 10, "it appears on most setting-out sheets"
    # Two different towel cabinets share code 382-21: stainless and white. Both are kept.
    towels = {r.spec[:45] for r in by_code["382-21"]}
    assert any("988366" in s for s in towels) and any("988113" in s for s in towels)


def test_table_rows_do_not_bleed_into_each_other(p3_reqs):
    for r in p3_reqs:
        if r.code == "382-21":
            assert "BÄNKSKÅP" not in r.spec, r.spec
        if r.code == "385-0":
            assert "KROKLIST" not in r.spec and "IVA-SKENA" not in r.spec, r.spec


def test_scope_is_flagged_not_dropped(p3_reqs):
    wc = next(r for r in p3_reqs if r.code == "522-3")
    assert not wc.in_scope and "F-VVS" in wc.scope_note
    assert any(r.code == "382-2" and r.in_scope for r in p3_reqs)
    assert all(r.or_equivalent for r in p3_reqs), "the legend sheet says 'eller likvärdigt'"


def test_health_centre_hook_rail_types():
    reqs = read_room_description_types(P4)
    assert [r.code for r in reqs] == ["KL1", "KL2", "KL3", "KL4", "KL5"]
    assert "BJÖRK" in reqs[0].spec and "300 MM" in reqs[0].spec and "2 KROKAR" in reqs[0].spec
    assert reqs[0].sources[0].page == 11


# --------------------------------------------------------------------------- reading a spec


@pytest.mark.parametrize(
    "text, expect",
    [
        ("SPEGEL H600 B450 : ARTIKELNUMMER, 22005022", {"dims": {(450, 600)}, "numbers": {"22005022"}}),
        ("RESERVPAPPERSHÅLLARE D7062 RFR BORST", {"numbers": {"D7062"}, "finishes": {"stainless"}, "textures": {"brushed"}}),
        ("KROKLIST, B300 MM VIT, 2 KROK 1021 KROM BLANK", {"lengths": {300}, "hooks": 2, "numbers": {"1021"}, "finishes": {"white", "chrome"}}),
        ("KROKLIST 1 VIT/KROM 1021 1500M 10 KROK", {"lengths": {1500}, "hooks": 10}),
        ("HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988366, ROSTFRI BORSTAD", {"numbers": {"988366"}, "brands": {"KATRIN"}}),
    ],
)
def test_feature_extraction(text, expect):
    tokens, numbers, dims, lengths, hooks, finishes, textures, brands = extract_features(text)
    got = {"numbers": numbers, "dims": dims, "lengths": lengths, "hooks": hooks, "finishes": finishes, "textures": textures, "brands": brands}
    for k, v in expect.items():
        assert got[k] == v, (k, got[k])


def test_functional_phrase_maps_to_catalog_noun():
    assert product_classes("HÅLLARE FÖR PAPPERSHANDDUKAR, KATRIN 988366")[0][1][0] == "HANDDUKSSKÅP"
    assert product_classes("KROKLIST, B300 MM VIT, 2 KROK 1021")[0][0] == "KROKLIST"  # not the shorter KROK
    assert product_classes("UNDERSÖKNINGSBRITS ELANSLUTEN") == []


# --------------------------------------------------------------------------- mapping


def _chosen(mappings, code, contains=""):
    return next(m for m in mappings if m.code == code and contains in m.spec)


def test_model_number_in_spec_pins_the_article(p3_mappings):
    m = _chosen(p3_mappings, "382-21", "988366")
    assert m.chosen.article_no == "496434" and m.label == "number" and m.confidence >= 0.9
    m = _chosen(p3_mappings, "382-21", "988113")
    assert m.chosen.article_no == "4029743401"


def test_size_picks_the_right_mirror_and_adds_clips(p3_mappings):
    m = _chosen(p3_mappings, "385-0", "H600 B450")
    assert m.chosen.article_no == "110257"
    assert m.companions and m.companions[0].article_no == "307998"
    m = _chosen(p3_mappings, "385-0", "H900")
    assert m.chosen.article_no == "459070"


def test_finish_conflict_is_reported_not_hidden(p3_mappings):
    m = _chosen(p3_mappings, "382-8")
    assert m.label in {"weak", "plausible", "equivalent"}
    assert m.chosen.conflicts or m.note


def test_unknown_product_types_get_no_guess(p3_mappings):
    m = _chosen(p3_mappings, "382-54")  # eye-wash holder
    assert m.label == "none" and m.chosen is None


def test_hospital_against_the_specialists_quote(p3_mappings):
    ev = evaluate(p3_mappings, P3 / "reference-quote.csv")
    assert ev["codes_found_in_documents"] == ev["quoted_codes"] == 17
    assert ev["hit_at_1"] >= 11, ev
    assert ev["hit_at_3"] >= 15, ev


def test_health_centre_hook_rails_match_the_quote(catalog):
    mappings = map_requirements(read_room_description_types(P4), catalog)
    ev = evaluate(mappings, P4 / "reference-quote.csv")
    found = [l for l in ev["lines"] if l["label"] != "not found"]
    assert [l["code"] for l in found] == ["KL1", "KL2", "KL3", "KL4", "KL5"]
    assert all(l["hit1"] for l in found if l["code"] != "KL2"), [l for l in found if not l["hit1"]]
    # KL2: the room description says 400 mm, the specialist quoted the 450 mm rail of the
    # specified series. We propose a 400 mm rail first, keep the 450 one within the top
    # three, and the reviewer must see the length difference on it.
    kl2 = next(l for l in found if l["code"] == "KL2")
    assert kl2["hit3"]
    m = next(m for m in mappings if m.code == "KL2")
    quoted_450 = next(c for c in [m.chosen, *m.alternatives] if "450" in c.name)
    assert any("length differs" in c for c in quoted_450.conflicts)
