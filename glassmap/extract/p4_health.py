"""Project 4 (health centre): room description types and room-level fittings.

The numbered WC/RWC items (drawing_ref 1..29) are defined in the client's "Typrum"
standard, which is not in the pack, so they have no requirement text and are skipped.
"""
from __future__ import annotations

from glassmap.extract.anchored import build

DOC = "project-4-health-centre/rumsbeskrivning.pdf"
KL_HEADER = (r"^Byggbeslag BB35 Björk/blankkrom", 1, 0, False)


def _kl(n: int, quoted: str) -> dict:
    return {"id": f"p4-kl{n}", "doc": DOC, "drawing_ref": f"KL{n}",
            "pieces": [KL_HEADER, (rf"Kroklist typ {n}, KL{n}", 3, 0, False)],
            "special": True, "context": "Sakvaror, Kroklister, room description p.10",
            "note": f"quoted as item (non-stock): {quoted}"}


SPECS = [
    _kl(1, "KROKLIST NR 1 BJÖRK/KROM 2 KROK 1021 300MM"),
    _kl(2, "KROKLIST NR 1 BJÖRK/KROM 3 KROK 1021 450MM"),
    _kl(3, "KROKLIST NR 1 BJÖRK/KROM 4 KROK 1021 600MM"),
    _kl(4, "KROKLIST NR 1 BJÖRK/KROM 6 KROK 1021 900MM"),
    _kl(5, "KROKLIST 1 BJÖRK/KROM 12 KROK 1021 4001-180 BJ/K"),
    {"id": "p4-gardinskena", "doc": DOC, "pieces": [(r"^\s*Gardinskena \(Vb\)", 1, 0, False)],
     "extra": "customer count: Gardinskenor L:1800mm med fästen",
     "gold": ["496449"], "acc": ["112869"], "context": "room description Ö (övrigt) + customer-count.csv",
     "note": "angle brackets 112869 quoted alongside"},
    {"id": "p4-vaggfaste-handdesinfektion", "doc": DOC,
     "pieces": [(r"Väggfäste för handdesinfektion", 1, 0, False)],
     "extra": "customer count: Väggfäste handdesinfektion",
     "gold": ["484536"], "context": "room description Ö (övrigt) + customer-count.csv"},
    {"id": "p4-skrivtavla", "doc": DOC, "pieces": [(r"Skrivtavla \(Vb\)", 1, 0, False)],
     "gold": ["68001596"], "context": "room description Ö (övrigt)"},
    {"id": "p4-spegel-omkladning", "doc": DOC, "pieces": [(r"^\s*Spegel\s*$", 1, 0, False)],
     "extra": "rum A0-006 Omklädning, tillsammans med Tvättplatsutrustning typ 2 och Omklädningsskåp",
     "gold": ["116216"], "drawing_ref": "SPEGEL OMKL", "context": "room A0-006 Omklädning",
     "join": "agent_verified", "note": "size not stated in the document; specialist chose 450x900"},
]
SKIPPED = [
    ("1..29, 9A", "numbered WC/RWC items defined in the client's Typrum standard, not in the pack"),
    ("H1..H3", "shelving types described, but the quote has no H lines"),
]


def rows() -> list[dict]:
    return [build("p4", s) for s in SPECS]
