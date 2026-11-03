"""Project 3 (hospital): PTS product-table rows joined to the quote on drawing_ref.

Requirement text comes from the A-46-4 sheets' text layer via the team's existing reader
(`takeoff.requirements.read_pts_sheets`, branch catalog-mapping). Where one PTS code has
several spec variants (382-21 white vs stainless), each variant is its own gold row and
the variant-specific quote line is gold while the sibling line is acceptable.
"""
from __future__ import annotations

from takeoff.requirements import read_pts_sheets

from glassmap.config import ROOT

PROJECT_DIR = "project-3-hospital"

# (code, spec substring or None, gold, acceptable, expect_special_order, note)
JOIN = [
    ("382-2", None, ["561904"], [], False, ""),
    ("382-8", None, ["110004"], [], False, ""),
    ("382-13", "748100", ["108191"], ["484536"], False, "quote also has wall bracket 484536 for 382-13"),
    ("382-13", "22006202", ["484536"], ["108191"], False, "variant on one sheet; mapped to the bracket line (qty 4)"),
    ("382-21", "988366", ["496434"], ["4029743401"], False, ""),
    ("382-21", "988113", ["4029743401"], ["496434"], False, ""),
    ("385-0", "22005022", ["110257"], ["307998"], False, "mirror clamps quoted as accessory"),
    ("385-0", "H600 B450, INFÄLLD", ["110257"], ["307998"], False, "mirror clamps quoted as accessory"),
    ("362-14", None, ["309452"], [], False, ""),
    ("382-18", "22006203", ["5011313101", "110006"], [], False, "two colours quoted, white and blue"),
    ("382-18", "DISTANSFÄSTE", ["5011313101", "110006"], [], False, "two colours quoted, white and blue"),
    ("382-16", None, ["294348"], [], False, ""),
    ("382-31", None, ["484523"], [], False, ""),
    ("382-17", None, [], [], True, "quoted as item (non-stock): RESERVPAPPERSHÅLLARE D7062"),
    ("384-3", None, ["244638"], [], False, ""),
    ("381-3", None, [], [], True, "quoted as item (non-stock): KROKLIST 1 VIT/KROM 1021 300MM 2 KROK"),
    ("381-2", None, [], [], True, "quoted as item (non-stock): KROKLIST 1 VIT/KROM 1021 300MM 2 KROK"),
    ("381-1", None, ["102906"], [], False, "spec names krok 1216, specialist quoted A1021"),
    ("362-20", None, ["746489"], [], False, ""),
    ("382-1", None, ["147640"], [], False, ""),
    ("381-0", None, [], [], True, "quoted as item (non-stock): KROKLIST 1 VIT/KROM 1021 1500M 10 KROK"),
]
SKIPPED = [
    ("385-0", "H900 B300", "specialist quoted only 450x600 mirrors for 385-0; no line for H900 B300"),
]


def rows() -> list[dict]:
    reqs = read_pts_sheets(ROOT / PROJECT_DIR)
    out = []
    for code, sub, gold, acc, special, note in JOIN:
        cands = [r for r in reqs if r.code == code and (sub is None or sub in r.spec)]
        if not cands:
            raise ValueError(f"P3 {code} {sub}: requirement not found")
        r = max(cands, key=lambda r: len(r.spec))
        src = r.sources[0]
        slug = code if sub is None else f"{code}-{''.join(ch for ch in sub if ch.isalnum())[:10].lower()}"
        out.append({
            "id": f"p3-{slug}",
            "project": "p3",
            "source_doc": src.file,
            "source_page": src.page,
            "requirement_text": r.spec,
            "context": f"PTS {code}, product table on setting-out drawing; read on {len(r.sources)} sheet(s)."
                       + (f" Sheet note: {r.or_equivalent_note}" if r.or_equivalent else ""),
            "or_equivalent": bool(r.or_equivalent),
            "gold_articles": gold,
            "acceptable_articles": acc,
            "expect_special_order": special,
            "drawing_ref": code,
            "specialist_note": note,
            "join": "verified",
        })
    return out
