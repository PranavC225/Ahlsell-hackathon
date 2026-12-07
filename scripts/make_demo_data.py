"""Write an invented demo bundle for the Glass UI: ui/demo/data.js and ui/demo/catalog.js.

The organisers' tender documents and Ahlsell's catalogue are not in this public repo, so the UI
has nothing to show. This builds a small stand-in with the same shape as `glassmap.build_ui`
output. Every tender line, article, brand and number here is made up; article numbers use a
`DEMO-` prefix so they cannot be mistaken for real ones. It is for looking at the UI only and says
nothing about how well Glass works (see the README for the evaluation results).

    python3 scripts/make_demo_data.py && cp ui/demo/data.js ui/demo/catalog.js ui/
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "ui" / "demo"

# Invented articles: (article_no, name, description, unit, own_brand, brand)
ARTICLES = [
    (
        "DEMO-101",
        "SPEGEL NORDFIX 450X600",
        "Säkerhetsfilm, slipad kant",
        "ST",
        0,
        "Nordfix",
    ),
    (
        "DEMO-102",
        "SPEGEL NORDFIX 600X800",
        "Säkerhetsfilm, slipad kant",
        "ST",
        0,
        "Nordfix",
    ),
    ("DEMO-103", "SPEGEL HUSMÄRKE 450X600", "Utan säkerhetsfilm", "ST", 1, "Husmärke"),
    (
        "DEMO-111",
        "KAPPHYLLA LINVIK 1000 VIT",
        "Hatthylla med krokar, aluminium/vit",
        "ST",
        0,
        "Linvik",
    ),
    (
        "DEMO-112",
        "KAPPHYLLA LINVIK 800 VIT",
        "Hatthylla med krokar, aluminium/vit",
        "ST",
        0,
        "Linvik",
    ),
    (
        "DEMO-113",
        "KROKLIST HUSMÄRKE 5 KROKAR",
        "Björk/krom, 600 mm",
        "ST",
        1,
        "Husmärke",
    ),
    (
        "DEMO-121",
        "STÖDHANDTAG BRUKAB 600 VIT",
        "Fällbart, för WC, vänster/höger",
        "ST",
        0,
        "Brukab",
    ),
    (
        "DEMO-122",
        "STÖDHANDTAG BRUKAB 800 VIT",
        "Fällbart, för WC, med pappershållare",
        "ST",
        0,
        "Brukab",
    ),
    (
        "DEMO-131",
        "TOALETTPAPPERSHÅLLARE HUSMÄRKE KROM",
        "Med reservrulle",
        "ST",
        1,
        "Husmärke",
    ),
    (
        "DEMO-132",
        "TOALETTPAPPERSHÅLLARE NORDFIX VIT",
        "Lockfri, plast",
        "ST",
        0,
        "Nordfix",
    ),
    ("DEMO-141", "TVÅLAUTOMAT LINVIK 1 L", "Manuell, vit plast", "ST", 0, "Linvik"),
    (
        "DEMO-142",
        "TVÅLAUTOMAT LINVIK SENSOR 1 L",
        "Beröringsfri, batteri",
        "ST",
        0,
        "Linvik",
    ),
    (
        "DEMO-151",
        "PAPPERSHANDDUKSSKÅP NORDFIX VIT",
        "För Z-vikta handdukar",
        "ST",
        0,
        "Nordfix",
    ),
    (
        "DEMO-161",
        "HYLLPLAN HUSMÄRKE 800X250 VIT",
        "Melamin, med konsoler",
        "ST",
        1,
        "Husmärke",
    ),
    ("DEMO-162", "VÄGGHYLLA BRUKAB 600 ROSTFRI", "För våtrum", "ST", 0, "Brukab"),
    (
        "DEMO-171",
        "GARDINSKENA LINVIK 2000 VIT",
        "Enkelskena, takmontage",
        "ST",
        0,
        "Linvik",
    ),
    (
        "DEMO-181",
        "PAPPERSKORG NORDFIX 25 L",
        "Vägghängd, perforerad",
        "ST",
        0,
        "Nordfix",
    ),
    (
        "DEMO-191",
        "SKRIVTAVLA BRUKAB 1200X900",
        "Emaljerad, magnetisk",
        "ST",
        0,
        "Brukab",
    ),
    ("DEMO-201", "POSTBOX LINVIK 6 FACK", "Fastighetsbox, grå", "ST", 0, "Linvik"),
]
A = {a[0]: a for a in ARTICLES}

# Invented tender lines: (id, project, page, text, product_type, product_type_en, brand, decision,
#   article, own_brand_alt, band, score, candidates, reasoning, missing_info)
LINES = [
    (
        "demo-p1-01",
        "p1",
        3,
        "Spegel 450x600 mm med säkerhetsfilm, typ Nordfix eller likvärdig.",
        "spegel",
        "mirror",
        "Nordfix",
        "exact",
        "DEMO-101",
        "DEMO-103",
        "green",
        0.86,
        ["DEMO-101", "DEMO-103", "DEMO-102"],
        "The size and the safety film match the requirement, and the named brand matches.",
        [],
    ),
    (
        "demo-p1-02",
        "p1",
        4,
        "Kapphylla med krokar, vit, längd 1000 mm.",
        "kapphylla",
        "coat rack",
        "",
        "equivalent",
        "DEMO-111",
        "",
        "green",
        0.81,
        ["DEMO-111", "DEMO-112", "DEMO-113"],
        "Length 1000 mm and white finish match; no brand was named, so any equivalent is acceptable.",
        [],
    ),
    (
        "demo-p1-03",
        "p1",
        4,
        "Toalettpappershållare med reservrulle, krom.",
        "toalettpappershållare",
        "toilet roll holder",
        "",
        "own_brand_equivalent",
        "DEMO-131",
        "",
        "green",
        0.78,
        ["DEMO-131", "DEMO-132"],
        "Chrome holder with a spare roll; the own-brand article covers both attributes.",
        [],
    ),
    (
        "demo-p1-04",
        "p1",
        5,
        "Gardinskena enkel, 2000 mm, takmontage.",
        "gardinskena",
        "curtain rail",
        "",
        "equivalent",
        "DEMO-171",
        "",
        "amber",
        0.58,
        ["DEMO-171"],
        "Length and mounting match. The colour is not given in the document, so it could not be checked.",
        ["colour"],
    ),
    (
        "demo-p2-01",
        "p2",
        7,
        "Skrivtavla 1200x900, emaljerad, magnetisk.",
        "skrivtavla",
        "whiteboard",
        "",
        "exact",
        "DEMO-191",
        "",
        "green",
        0.88,
        ["DEMO-191"],
        "All three attributes (size, enamel, magnetic) match the catalogue text.",
        [],
    ),
    (
        "demo-p2-02",
        "p2",
        7,
        "Kroklist 5 krokar, björk/krom, i kapprum.",
        "kroklist",
        "hook rail",
        "",
        "own_brand_equivalent",
        "DEMO-113",
        "",
        "green",
        0.74,
        ["DEMO-113", "DEMO-111"],
        "Five hooks in birch and chrome; the own-brand rail matches the description.",
        [],
    ),
    (
        "demo-p2-03",
        "p2",
        9,
        "Hyllplan 800x250 med konsoler, vit.",
        "hyllplan",
        "shelf",
        "",
        "own_brand_equivalent",
        "DEMO-161",
        "",
        "amber",
        0.55,
        ["DEMO-161", "DEMO-162"],
        "Size and colour match. The load rating asked for in the room description is not in the catalogue text.",
        ["load rating"],
    ),
    (
        "demo-p2-04",
        "p2",
        11,
        "Papperskorg vägghängd 25 l.",
        "papperskorg",
        "waste bin",
        "",
        "equivalent",
        "DEMO-181",
        "",
        "green",
        0.8,
        ["DEMO-181"],
        "Volume and wall mounting match.",
        [],
    ),
    (
        "demo-p3-01",
        "p3",
        2,
        "Stödhandtag fällbart 800 mm med pappershållare, vit.",
        "stödhandtag",
        "grab rail",
        "Brukab",
        "exact",
        "DEMO-122",
        "",
        "amber",
        0.62,
        ["DEMO-122", "DEMO-121"],
        "Length, fold-up and paper holder match. The required load class for patient WCs is not stated in the catalogue.",
        ["load class"],
    ),
    (
        "demo-p3-02",
        "p3",
        2,
        "Tvålautomat beröringsfri, 1 liter, sjukhusutförande.",
        "tvålautomat",
        "soap dispenser",
        "",
        "equivalent",
        "DEMO-142",
        "",
        "amber",
        0.51,
        ["DEMO-142", "DEMO-141"],
        "Touch-free 1 l matches, but 'hospital grade' cannot be verified from the catalogue.",
        ["hospital grade"],
    ),
    (
        "demo-p3-03",
        "p3",
        6,
        "Specialanpassad spegel 1800x900 med belysning och avfasning, enligt ritning.",
        "spegel",
        "mirror",
        "",
        "special_order",
        "",
        "",
        "red",
        0.22,
        ["DEMO-102", "DEMO-101"],
        "No catalogue mirror is this large or has lighting. This looks like a special order for a specialist to price.",
        [],
    ),
    (
        "demo-p3-04",
        "p3",
        8,
        "Pappershandduksskåp för Z-vikt, rostfritt.",
        "pappershandduksskåp",
        "towel dispenser",
        "",
        "no_match",
        "",
        "",
        "red",
        0.31,
        ["DEMO-151"],
        "The only dispenser found is white plastic; the requirement asks for stainless steel. A specialist should decide.",
        ["material"],
    ),
    (
        "demo-p4-01",
        "p4",
        3,
        "Postbox 6 fack, fastighetsbox.",
        "postbox",
        "mailbox",
        "",
        "equivalent",
        "DEMO-201",
        "",
        "green",
        0.77,
        ["DEMO-201"],
        "Six compartments, building mailbox type: matches.",
        [],
    ),
    (
        "demo-p4-02",
        "p4",
        5,
        "Vägghylla rostfri för våtrum, 600 mm.",
        "vägghylla",
        "shelf",
        "",
        "exact",
        "DEMO-162",
        "",
        "green",
        0.84,
        ["DEMO-162", "DEMO-161"],
        "Stainless steel, 600 mm, wet-room use: all match.",
        [],
    ),
    (
        "demo-p4-03",
        "p4",
        5,
        "Stödhandtag 600 mm, fällbart, placering enligt RWC-standard.",
        "stödhandtag",
        "grab rail",
        "",
        "equivalent",
        "DEMO-121",
        "",
        "red",
        0.38,
        ["DEMO-121", "DEMO-122"],
        "Length and fold-up match, but the placement standard asks for a model the catalogue text does not confirm.",
        ["placement standard"],
    ),
    (
        "demo-p4-04",
        "p4",
        6,
        "Spegel 600x800, säkerhetsfilm.",
        "spegel",
        "mirror",
        "",
        "exact",
        "DEMO-102",
        "DEMO-103",
        "green",
        0.83,
        ["DEMO-102", "DEMO-103", "DEMO-101"],
        "Size and safety film match.",
        [],
    ),
]


def candidate(no: str, rank: int) -> dict:
    a = A[no]
    return {
        "article_no": no,
        "name": a[1],
        "description": a[2],
        "unit": a[3],
        "own_brand": bool(a[4]),
        "routes_hit": ["keyword", "vector"] if rank == 0 else ["vector"],
        "rrf": round(0.05 - 0.01 * rank, 3),
    }


def row(spec: tuple) -> dict:
    (
        lid,
        project,
        page,
        text,
        ptype,
        ptype_en,
        brand,
        decision,
        art,
        own,
        band,
        score,
        cands,
        why,
        missing,
    ) = spec
    attrs = [
        {
            "attribute": "product type",
            "kind": "hard",
            "required": ptype,
            "catalog_evidence": A[art][1] if art else "",
            "status": "match" if art else "unknown",
        }
    ]
    attrs += [
        {
            "attribute": m,
            "kind": "soft",
            "required": "stated in document",
            "catalog_evidence": "",
            "status": "unknown",
        }
        for m in missing
    ]
    parts = {
        "identifier": 0.3 if brand else 0.0,
        "attributes": round(score * 0.6, 2),
        "hard_mismatch": 0.0 if art else -0.2,
        "multi_route": 0.1,
        "margin": round(score * 0.2, 2),
    }
    return {
        "id": lid,
        "project": project,
        "requirement_text": text,
        "context": "invented demo line",
        "source_doc": "demo/rumsbeskrivning-demo.pdf",
        "source_page": page,
        "parsed": {
            "product_type": ptype,
            "product_type_en": ptype_en,
            "brand": brand,
            "designation": "",
            "dimensions_mm": {
                "width": None,
                "height": None,
                "depth": None,
                "length": None,
            },
            "material": "",
            "colour": "",
            "or_equivalent": "likvärdig" in text,
        },
        "judge": {
            "decision": decision,
            "article_no": art,
            "own_brand_alternative": own,
            "runner_up": cands[1] if len(cands) > 1 else "",
            "reasoning": why,
            "evaluated": [{"article_no": art, "role": "chosen", "attributes": attrs}]
            if art
            else [],
            "missing_info": missing,
        },
        "confidence": {"score": score, "band": band, "parts": parts},
        "candidates": [candidate(no, i) for i, no in enumerate(cands)],
        "etim": [],
        "page_img": "",
        "eval": {
            "gold": [],
            "acceptable": [],
            "special_order": decision == "special_order",
            "correct": None,
            "line_type": "",
            "note": "demo data: no specialist answer",
            "failure": None,
        },
    }


def main() -> None:
    rows = [row(s) for s in LINES]
    titles = {
        "p1": "Apartments (demo)",
        "p2": "School (demo)",
        "p3": "Hospital (demo)",
        "p4": "Health centre (demo)",
    }
    blueprints = []
    for k, title in titles.items():
        ids = [r["id"] for r in rows if r["project"] == k]
        blueprints.append(
            {
                "key": k,
                "dir": "demo",
                "title": title,
                "quote_lines": len(ids),
                "thumb": "",
                "gold_lines": len(ids),
                "docs": [
                    {
                        "path": f"demo/{k}-rumsbeskrivning-demo.pdf",
                        "name": f"{k}-room-description-demo.pdf",
                        "kind": "room description",
                        "pages": 12,
                        "lines": ids,
                        "thumb": "",
                    }
                ],
            }
        )
    data = {
        "run": "demo-invented-data",
        "rows": rows,
        "blueprints": blueprints,
        "room": {},
        "rooms": {},
        "sources": {
            "catalog_total": len(ARTICLES),
            "artikellista": len(ARTICLES),
            "index_docs": len(ARTICLES),
            "index_extra": 0,
            "own_brand": sum(a[4] for a in ARTICLES),
            "quoted_coverage": "n/a (demo)",
            "gold_coverage": "n/a (demo)",
            "etim_classes": 0,
            "products": None,
        },
    }
    catalog = [
        [a[0], a[1], a[2], a[3], a[4], "a", a[5], "", "", "", "", "", 0]
        for a in ARTICLES
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    note = "/* Invented demo data, generated by scripts/make_demo_data.py. Not organiser or Ahlsell data. */\n"
    (OUT / "data.js").write_text(
        note + "window.GLASS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n",
        "utf-8",
    )
    (OUT / "catalog.js").write_text(
        note
        + 'window.GLASS_CATALOG_PREFIX = {"url": "", "img": ""};\nwindow.GLASS_CATALOG = '
        + json.dumps(catalog, ensure_ascii=False)
        + ";\n",
        "utf-8",
    )
    print(f"wrote {len(rows)} lines and {len(catalog)} articles to {OUT}")


if __name__ == "__main__":
    main()
