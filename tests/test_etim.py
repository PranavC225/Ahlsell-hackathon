"""ETIM module tests. Unit tests run offline; integration tests are marked and skip without network."""
import numpy as np
import pytest

from etim import config
from etim.client import EtimClass, EtimFeature
from etim.matcher import align_attributes, check_value, norm_key, text_norm

BALL = EtimClass(code="EC011343", name="Ball valve", uri="u", dictionary="d", features=[
    EtimFeature(code="EF001596", name="Housing material", data_type="String", allowed_values=["Brass", "Stainless steel", "Cast iron"]),
    EtimFeature(code="EF023193", name="Nominal diameter connection 1", data_type="String", allowed_values=["DN 15", "DN 20", "DN 25"]),
    EtimFeature(code="EF020122", name="Outer pipe diameter connection 1", data_type="Real", units=["mm"]),
    EtimFeature(code="EF020150", name="Max. pressure difference at 20 °C", data_type="Real", units=["bar"]),
    EtimFeature(code="EF021872", name="With coupling connection 1", data_type="Boolean"),
])


def fake_embedder(texts):
    """Deterministic toy embedding: bag of character trigrams hashed into 64 dims."""
    out = []
    for t in texts:
        v = np.zeros(64)
        s = f"  {t.lower()}  "
        for i in range(len(s) - 2):
            v[hash(s[i:i + 3]) % 64] += 1
        out.append(v / (np.linalg.norm(v) or 1))
    return np.vstack(out)


# --- scoring maths ---------------------------------------------------------------------------
def test_fixed_value_case_and_fuzzy():
    f = BALL.features[0]
    assert check_value(f, "brass") == "match"
    assert check_value(f, "Brass") == "match"
    assert check_value(f, "stainless") == "match"          # near-synonym of "Stainless steel"
    assert check_value(f, "PVC") == "mismatch"


def test_dn_exact_and_numeric_tolerance():
    dn = BALL.features[1]
    assert check_value(dn, 20) == "match"
    assert check_value(dn, "DN 20") == "match"
    assert check_value(dn, 21) == "mismatch"                 # DN sizes are exact
    od = BALL.features[2]
    assert check_value(od, "22 mm") == "match"
    pressure = BALL.features[3]
    assert check_value(pressure, "22 mm") == "mismatch"      # incompatible unit


def test_logical_and_free_text():
    assert check_value(BALL.features[4], True) == "match"
    assert check_value(BALL.features[4], "maybe") == "mismatch"
    assert check_value(EtimFeature(code="x", name="Colour", data_type="String"), "white") == "unknown"


def test_unknown_excluded_and_weight_redistribution(monkeypatch):
    from etim import matcher

    class Idx:
        classes = [BALL]
        by_code = {"EC011343": 0}
        E = fake_embedder(["Ball valve"])

        def nearest(self, q, k):
            return [(0, float(self.E[0] @ q))]

        def full(self, i):
            return self.classes[i]

    monkeypatch.setattr(matcher, "_index", Idx())
    item = matcher.BlueprintItem(raw_text="KV DN20 mässing", query_en="ball valve")
    c0 = matcher.match(item, use_bsdd_search=False, embedder=fake_embedder)[0]
    assert c0.attr_score is None and c0.confidence == pytest.approx(c0.text_score, abs=1e-4)   # all weight to text
    item.attributes = {"housing material": "brass", "nominal width (DN)": 20, "unrelated key xyz": 1}
    c1 = matcher.match(item, use_bsdd_search=False, embedder=fake_embedder)[0]
    assert any(ch.status == "unknown" and ch.feature == "unrelated key xyz" for ch in c1.checks)
    assert c1.attr_score == 1.0                                                            # unknown not in denominator
    assert c1.confidence == pytest.approx(config.W_TEXT * c1.text_score + config.W_ATTR * 1.0, abs=1e-4)
    item.attributes = {"housing material": "PVC"}
    c2 = matcher.match(item, use_bsdd_search=False, embedder=fake_embedder)[0]
    assert c2.attr_score == 0.0 and c2.code == "EC011343"                                  # penalised, not dropped


def test_text_norm_bounds():
    assert text_norm(-1) == 0.0 and text_norm(2) == 1.0 and 0 < text_norm(0.5) < 1


# --- alignment -------------------------------------------------------------------------------
def test_align_exact_case_and_near_synonym():
    aligned, unaligned = align_attributes({"Housing material": "brass"}, BALL, use_embeddings=False)
    assert "EF001596" in aligned
    aligned, _ = align_attributes({"housing MATERIAL": "brass"}, BALL, use_embeddings=False)
    assert "EF001596" in aligned
    aligned, _ = align_attributes({"nominal diameter connection 1 (DN)": 20}, BALL, use_embeddings=False)
    assert "EF023193" in aligned
    aligned, unaligned = align_attributes({"material": "brass", "foo": 1}, BALL, use_embeddings=False)
    assert "EF001596" in aligned and unaligned == ["foo"]          # unaligned reported, not dropped


def test_norm_key():
    assert norm_key("Nominal width (DN)") == "nominal width"


# --- integration (network) ---------------------------------------------------------------------
@pytest.mark.integration
def test_bsdd_live():
    from etim.client import BsddClient
    try:
        cl = BsddClient()
        codes = [c.code for c in cl.search_classes("ball valve", 20)]
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"bSDD unreachable: {e}")
    assert "EC011343" in codes
    c = cl.get_class("EC011343")
    hm = [f for f in c.features if f.name == "Housing material"]
    assert hm and "Brass" in hm[0].allowed_values
