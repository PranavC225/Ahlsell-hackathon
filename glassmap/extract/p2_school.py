"""Project 2 (school): framework specification chapter 46 (sakvaror, hållare, krokar).

Quote lines are quantity 1 and in spec order; the join is by product type, made by hand
and marked join=agent_verified.
"""
from __future__ import annotations

from glassmap.extract.anchored import build

DOC = "project-2-school/rambeskrivning.pdf"
SAK = "46 Sakvaror och inredning i WC, RWC och RWC/D"
J = "agent_verified"


def line(anchor, n=1):
    return [(anchor, n, 0, False)]


SPECS = [
    {"id": "p2-papperskorg", "pieces": line(r"^\s+Papperskorg\s+Trådpapperskorg"), "gold": ["561904"], "context": SAK},
    {"id": "p2-sanitetspashallare", "pieces": line(r"^\s+Sanitetspåshållare\s+Rostfri"), "gold": ["297652"], "context": SAK},
    {"id": "p2-tvaldispenser", "pieces": line(r"^\s+Tvåldispenser\s+Tork"), "gold": ["78257506"], "context": SAK,
     "note": "suggestion: specified S1 is discontinued"},
    {"id": "p2-pappershanddukshallare", "pieces": line(r"^\s+Pappershanddukshållare\s+Tork"), "gold": ["297436"], "context": SAK},
    {"id": "p2-pappersdispenser", "pieces": line(r"^\s+Pappersdispenser\s+Tork"), "gold": ["297433"], "context": SAK},
    {"id": "p2-toalettpappershallare-1", "pieces": line(r"^\s+Toalettpappershållare 1\s+Tork"), "gold": ["370642"], "context": SAK},
    {"id": "p2-toalettpappershallare-2", "pieces": line(r"^\s+Toalettpappershållare 2\s+Tork"), "gold": ["297444"], "context": SAK},
    {"id": "p2-armstod", "pieces": line(r"Armstöd ska vara uppfällbara", 3), "gold": ["305595"], "acc": ["305589", "297632"],
     "context": "46 Inredning och utrustning i hygienutrymmen", "note": "BÄNE 1033; holder bracket and paper holder quoted alongside"},
    {"id": "p2-draghandtag", "pieces": line(r"Draghandtag ska vara lev Byggbeslag", 2), "gold": ["725026"],
     "context": "46 Inredning och utrustning i hygienutrymmen"},
    {"id": "p2-duschdraperiskena", "pieces": line(r"Duschdraperiskena ska vara glidskena", 2), "gold": ["394676", "394673"],
     "context": "46 Inredning och utrustning i hygienutrymmen", "note": "two suggestions, can be cut to length"},
    {"id": "p2-hylla", "pieces": line(r"Hylla ska vara lev Byggbeslag, typ BB01", 2), "gold": ["309452"],
     "context": "46 Inredning och utrustning i hygienutrymmen"},
    {"id": "p2-kladkrok", "pieces": line(r"Klädkrok ska vara Beslagsdesign", 1), "gold": ["560738"], "acc": ["475331"],
     "context": "46 Inredning och utrustning i hygienutrymmen", "note": "own-brand BASIC alternative quoted (alternative to pos 100)"},
    {"id": "p2-skotbord", "pieces": line(r"Skötbord ska vara väggmonterat", 1), "gold": ["459066"], "acc": ["306180"],
     "context": "46 Inredning och utrustning i hygienutrymmen"},
    {"id": "p2-vaggskap", "pieces": line(r"Väggskåp ska vara skåp för väggmontage", 2), "gold": ["8824717V"],
     "context": "46 Inredning och utrustning i hygienutrymmen", "note": "suggestion: specified cabinet discontinued; A-COLLECTION"},
    {"id": "p2-whiteboard", "pieces": line(r"Whiteboard ska vara glasskrivtavla", 2), "special": True,
     "context": "46.B Whiteboard", "note": "quoted WHITEBOARD MOOD WALL ... LINTEX as item (non-stock)"},
    {"id": "p2-slanghylla", "pieces": line(r"Slanghylla i städcentral", 2), "gold": ["2181056"], "acc": ["2181113T"],
     "context": "46.B Hyllenheter"},
    {"id": "p2-hyllsystem-hp", "pieces": line(r"Hyllsystem ska vara med konsoler, hängskenor", 1) + line(r"Hyllplan ska vara av 19mm spånskiva", 2),
     "gold": ["70973600", "765064", "233935", "233938", "74744070", "233941", "233943"],
     "context": "46.B Väggmonterade hyllor, typ HP", "note": "multi-article requirement (bärlist, hängskena, hyllplan)"},
    {"id": "p2-gitarrhangare", "pieces": line(r"Gitarrhängare ska vara väggmonterad", 2), "special": True,
     "context": "46.B Hållare, hängare, krokar", "note": "quoted KÖNIG & MEYER 38-6278 as item (non-stock)"},
    {"id": "p2-redskapshallare", "pieces": line(r"Hållare ska vara av skena, längd 500 mm", 2), "special": True,
     "context": "46.B Redskapshållare", "note": "quoted 14275 SKENA MED REDSKAPSHÅLLAR as item (non-stock)"},
    {"id": "p2-vaggkrok", "pieces": line(r"Krokar ska monteras på vägg, typ Väggkrok enkel", 1), "gold": ["484591"],
     "context": "46.B Övriga krokar och öglor"},
    {"id": "p2-torkstall", "pieces": line(r"Torkställ ska vara vägghängd torkställning", 1), "gold": ["286585"],
     "context": "46.B Torkställ", "note": "specialist chose A-COLLECTION NR1 over Byggbeslag BB1"},
    {"id": "p2-dorrstopp", "pieces": line(r"Dörrstoppare ska vara typ BB7470", 1), "gold": ["70834470"],
     "context": "Dörrstoppare, invändiga", "join": "llm_proposed", "note": "spec says white plug; quote FLEXSTOP SVART. weak join"},
]
for s in SPECS:
    s.setdefault("doc", DOC)
    s.setdefault("join", J)
SKIPPED = [
    ("torkmatta, ram, avvisarlist, skyltar, första hjälpen, gardinbeslag, skolkrok, skärmvägg",
     "specification is in other chapters / room description / drawings with no single text block"),
    ("speglar 600x900, 500x900", "sizes are in the room description per room, not in chapter 46"),
]


def rows() -> list[dict]:
    return [build("p2", s) for s in SPECS]
