"""Project 1 (residential, houses 2 and 10): room description rows joined to the quote.

The quote has no drawing_ref, so the join is by product type and house, made by hand
(the agent as careful second pass, each pair checked against both the PDF and the quote
line) and marked join=agent_verified.
"""
from __future__ import annotations

from glassmap.extract.anchored import build

H10 = "project-1-residential/H10-02-rumsbeskrivning-hus-10.pdf"
H2 = "project-1-residential/H02-02-rumsbeskrivning-hus-2.pdf"
J = "agent_verified"
BATH = "house 10, typbadrum, Övrigt"
RWC = "house 10, RWC lokal, Övrigt"

SPECS = [
    {"id": "p1-kapphylla", "doc": H10, "pieces": [(r"^Kapphylla typ Habo Elegant", 1, 0, False)],
     "gold": ["560790", "560791", "76715517"], "acc": ["570086"], "context": "general section, hall",
     "note": "lengths 600/800/1000 mm per apartment from drawings"},
    {"id": "p1-duschvagg-square", "doc": H10, "pieces": [(r"Duschvägg\. Fast, 900 mm", 2, 0, True)],
     "gold": ["7377076"], "acc": ["7271793"], "context": BATH,
     "note": "own-brand A-COLL alternative quoted (alternative to pos 90)"},
    {"id": "p1-duschvagg-linc", "doc": H10, "pieces": [(r"Duschvägg i typbadrum D", 3, 0, True)],
     "gold": ["7377754"], "context": BATH},
    {"id": "p1-handdukskrok-4", "doc": H10, "pieces": [(r"Handukskrok\. Fästs med", 2, 0, True)],
     "gold": ["475333"], "context": BATH},
    {"id": "p1-badlakanskrok", "doc": H10, "pieces": [(r"Handukskrok för badlakan", 2, 0, True)],
     "gold": ["566082"], "context": BATH},
    {"id": "p1-toapappershallare", "doc": H10, "pieces": [(r"Toapappershållare\. Fäst med", 2, 0, True)],
     "gold": ["475334"], "context": BATH},
    {"id": "p1-reservpappershallare", "doc": H10, "pieces": [(r"Reservpappershållare\. Fäst med", 2, 0, True)],
     "gold": ["710000"], "context": BATH},
    {"id": "p1-spegel-600x750", "doc": H10, "pieces": [(r"Spegel, härdat eller laminerat glas", 3, 0, False)],
     "gold": ["295434"], "acc": ["307998"], "context": BATH, "note": "clamps 307998 quoted alongside"},
    {"id": "p1-spegel-500x750", "doc": H10, "pieces": [(r"Spegel, härdat eller laminerat glas", 4, 0, False)],
     "extra": "avser typbadrum D (B:500xH:750mm)", "special": True, "acc": ["126139"], "context": BATH,
     "note": "quoted SPEGEL 500X750X4MM as item (non-stock), alternative 126139 510x720"},
    {"id": "p1-kommod", "doc": H10, "pieces": [(r"^Kommod\.\s+Isella", 1, 0, True)],
     "gold": ["8847786"], "context": "house 10, Tillval (options)", "note": "equivalent (likvärdig), A-COLLECTION"},
    {"id": "p1-spegelskap", "doc": H10, "pieces": [(r"^Spegelskåp med belysning", 1, 0, True)],
     "gold": ["8946475"], "context": "house 10, Tillval (options)", "note": "equivalent (likvärdig)"},
    {"id": "p1-postbox-20", "doc": H10, "pieces": [(r"Postboxar, 2x2 kolumner", 3, 0, True)],
     "gold": ["360925"], "acc": ["360941", "413019", "413020", "566784"], "context": "house 10, trapphus",
     "note": "2 x 10-fack units per stairwell plus slanted roof, locks, name plates, DCU"},
    {"id": "p1-postbox-6", "doc": H2, "pieces": [(r"Postboxar, 6st postfack", 2, 0, True)],
     "gold": ["360919"], "acc": ["413019", "413020", "566784"], "context": "house 2, trapphus"},
    {"id": "p1-armstod", "doc": H10, "pieces": [(r"^Toalettarmstöd, inklusive", 3, 0, True)],
     "gold": ["253345"], "acc": ["702050"], "context": RWC, "note": "paper holder 702050 quoted alongside"},
    {"id": "p1-vinklad-spegel", "doc": H10, "pieces": [(r"^Vinklad väggspegel, inklusive", 2, 0, True)],
     "gold": ["280391"], "context": RWC},
    {"id": "p1-tvaldispenser", "doc": H10, "pieces": [(r"^Tvåldispenser\.\s+Ahlsell", 2, 0, True)],
     "gold": ["500595"], "context": RWC},
    {"id": "p1-handpappershallare", "doc": H10, "pieces": [(r"^Handpappershållare\.\s+Intra", 1, 0, True)],
     "gold": ["295091"], "context": RWC, "note": "Intra named; specialist quoted SATIN towel cabinet"},
    {"id": "p1-papperskorg", "doc": H10, "pieces": [(r"^Papperskorg\.\s+Intra", 1, 0, True)],
     "gold": ["295093"], "context": RWC, "note": "Intra named; specialist quoted SATIN 25 L"},
    {"id": "p1-sanitetspashallare", "doc": H10, "pieces": [(r"^Sanitetspåshållare\s+Ahlsell", 2, 0, True)],
     "gold": ["110022"], "context": RWC},
    {"id": "p1-toalettborste", "doc": H10, "pieces": [(r"^Toalettborste, vägghängd\.", 2, 0, True)],
     "gold": ["566077"], "context": RWC},
    {"id": "p1-handdukskrok-1-rwc", "doc": H10, "pieces": [(r"^Handukskrok\. Fästs med", 2, 1, True)],
     "gold": ["475331"], "context": RWC, "note": "second hook row in RWC is 1-krok"},
    {"id": "p1-draghandtag", "doc": H10, "pieces": [(r"^Draghandtag på insida dörr", 2, 0, True)],
     "gold": ["725026"], "context": RWC},
    {"id": "p1-gardinbeslag", "doc": H10, "pieces": [(r"Gardinstång: gardinbeslag", 1, 0, True)],
     "gold": ["110917"], "context": "house 10, bedroom/living", "note": "unit price only in quote"},
    {"id": "p1-inspektionslucka", "doc": H10, "pieces": [(r"^Inspektionslucka\s+Elkington", 1, 0, True)],
     "special": True, "context": "house 10, product list",
     "note": "quoted INSPEKTIONSLUCKA ... as item (non-stock)"},
]
for s in SPECS:
    s.setdefault("join", J)
SKIPPED = [
    ("barnvagnslås 725161/725162", "room description describes a round steel bar, not the Blidsbergs product; join too weak"),
    ("hatthylla 800/1000/600 per house", "folded into one kapphylla row (lengths come from drawings)"),
]


def rows() -> list[dict]:
    return [build("p1", s) for s in SPECS]
