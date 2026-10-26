from takeoff.associate import associate, parse_dimension_text, parse_label
from takeoff.calibrate import calibrate
from takeoff.catalog import Catalog, Requirement, SpecHint, parse_spec_hint
from takeoff.models import BBox, DimensionAnnotation, Extraction, FloatingLabel, Point, Room, Symbol, SymbolType
from takeoff.triage import parse_room_schedule_text


def test_parse_dimension_text():
    assert parse_dimension_text("2 400") == 2400
    assert parse_dimension_text("2400") == 2400
    assert parse_dimension_text("4,8 m") == 4800
    assert parse_dimension_text("1.2m") == 1200
    assert parse_dimension_text("850 mm") == 850
    assert parse_dimension_text("abc") is None


def test_parse_label():
    assert parse_label("RAD-3 600x1200") == ("RAD", SymbolType.RADIATOR, "600X1200")
    assert parse_label("WC-1") == ("WC", SymbolType.TOILET, "")
    assert parse_label("ZZ-9")[1] is None


def _sym(i, t, x, y):
    return Symbol(id=f"s{i}", type=t, center=Point(x=x, y=y), bbox=BBox(x0=x - 10, y0=y - 10, x1=x + 10, y1=y + 10))


def test_leader_beats_proximity_and_prefix_disambiguates():
    ex = Extraction(page_id="p", image_width=500, image_height=500, extractor="reference")
    ex.rooms = [Room(id="r1", name="BAD", bbox=BBox(x0=0, y0=0, x1=500, y1=500))]
    drain, basin = _sym(1, SymbolType.FLOOR_DRAIN, 300, 300), _sym(2, SymbolType.WASHBASIN, 100, 100)
    ex.symbols = [drain, basin]
    # label GB-1 sits right next to the basin but its leader goes to the drain
    ex.labels = [
        FloatingLabel(id="l1", text="GB-1", bbox=BBox(x0=110, y0=80, x1=150, y1=95), leader_end=Point(x=301, y=299)),
        FloatingLabel(id="l2", text="TS-1", bbox=BBox(x0=200, y0=200, x1=240, y1=215)),  # no leader; nearest by prefix
    ]
    associate(ex)
    assert drain.label == "GB-1" and "leader" in drain.label_binding_reason
    assert basin.label == "TS-1" and "no leader" in basin.label_binding_reason
    assert drain.room_id == "r1"


def test_calibration_consensus_and_outlier():
    ex = Extraction(page_id="p", image_width=1000, image_height=1000, extractor="reference")
    ex.dimensions = [
        DimensionAnnotation(id="d1", text="2 000", value_mm=2000, p0=Point(x=0, y=0), p1=Point(x=400, y=0)),
        DimensionAnnotation(id="d2", text="3 000", value_mm=3000, p0=Point(x=0, y=0), p1=Point(x=600, y=0)),
        DimensionAnnotation(id="d3", text="1 000", value_mm=1000, p0=Point(x=0, y=0), p1=Point(x=0, y=200)),
        DimensionAnnotation(id="d4", text="9 000", value_mm=9000, p0=Point(x=0, y=0), p1=Point(x=600, y=0)),  # wrong: 15 mm/px
    ]
    cal = calibrate(ex)
    assert abs(cal.mm_per_px - 5.0) < 1e-9
    assert cal.outlier_ids == ["d4"] and cal.samples_used == 3


def test_calibration_fallbacks():
    ex = Extraction(page_id="p", image_width=10, image_height=10, extractor="reference", scale_bar_px_per_m=200)
    assert calibrate(ex).method == "scale_bar" and abs(calibrate(ex).mm_per_px - 5) < 1e-9
    ex2 = Extraction(page_id="p", image_width=10, image_height=10, extractor="reference", scale_note="1:50")
    assert calibrate(ex2).method == "none"
    assert calibrate(ex2, dpi=100).method == "sheet_scale_dpi"


def test_spec_hint_parsing():
    stype, hint = parse_spec_hint("WC: Gustavsberg Nautic 1500, vit, eller likvärdig")
    assert stype == SymbolType.TOILET and hint.or_equivalent and hint.brand == "Gustavsberg" and "1500" in hint.model_tokens
    stype, hint = parse_spec_hint("Radiatorer: Purmo Compact typ 21, höjd 600 mm, eller likvärdig")
    assert stype == SymbolType.RADIATOR and hint.attrs == {"type": "21", "height_mm": 600}


def test_no_substitution_without_or_equivalent():
    cat = Catalog()
    hint = SpecHint(text="WC: Gustavsberg Nautic 1500", or_equivalent=False, brand="Gustavsberg", model_tokens=["Nautic", "1500"])
    m = cat.match(Requirement(category="toilet", qty=1, symbol_type=SymbolType.TOILET, hint=hint))
    assert m.article.sku == "GB-1500-01" and not m.is_substitution
    assert any("does not permit substitution" in r for r in m.reasons)


def test_ip44_is_a_hard_constraint():
    cat = Catalog()
    m = cat.match(Requirement(category="socket_double", qty=1, symbol_type=SymbolType.SOCKET, attrs={"ip_class": "IP44"}))
    assert m.article.attributes["ip_class"] == "IP44" and m.article.in_stock


def test_radiator_length_match():
    cat = Catalog()
    m = cat.match(Requirement(category="radiator", qty=1, symbol_type=SymbolType.RADIATOR, attrs={"height_mm": 600, "length_mm": 1200}))
    assert m.article.sku == "PUR-C21-600-1200"


def test_schedule_parser():
    text = "BAD:\n  - 1 WC Gustavsberg Nautic 1500 eller likvärdig\n  - 2 EU dubbeluttag\nKÖK:\n  - 1 DB diskbänk\n"
    s = parse_room_schedule_text(text, "RB")
    assert set(s.rooms) == {"BAD", "KÖK"}
    assert s.rooms["BAD"][0].symbol_type == SymbolType.TOILET and s.rooms["BAD"][0].or_equivalent
    assert s.rooms["BAD"][1].qty == 2 and s.rooms["BAD"][1].symbol_type == SymbolType.SOCKET
