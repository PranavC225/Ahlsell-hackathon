"""S9: build ui/data.js (+ ui/catalog.js) from the best run.

  python -m glassmap.build_ui out/run_<best>.jsonl
  python -m glassmap.build_ui --refresh-catalog   # keep the run, rebuild ui/catalog.js and the Sources counters
  python -m glassmap.app_server            # serves ui/ and the Ask endpoint on http://127.0.0.1:8770/ui/
"""
from __future__ import annotations

import collections
import csv
import json
import subprocess
import sys
from pathlib import Path

from glassmap.catalog import PRODUCT_FILE_LABELS, local, product_file_code, product_file_date, product_files
from glassmap.config import OUT, ROOT

INDEX_DOCS_FALLBACK = 43167  # announced 2026-11-03 (second export): 43,144 articles + 23 index-only articles
URL_PREFIX = "https://www.ahlsell.se/"
IMG_PREFIX = "https://www.ahlsell.se/external-assets/"
from glassmap.evaluate import SAME_TEXT, gold_by_id, line_correct, load, rescore, same_text_twins

P4_DIR = ROOT / "project-4-health-centre"

PROJECTS = {
    "p1": ("project-1-residential", "Residential, houses 2 and 10"),
    "p2": ("project-2-school", "Primary school F-6"),
    "p3": ("project-3-hospital", "Hospital outpatient refit"),
    "p4": ("project-4-health-centre", "New health centre"),
}


def pdf_pages(path: Path) -> int | None:
    try:
        out = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if line.startswith("Pages:"):
                return int(line.split()[1])
    except Exception:  # noqa: BLE001
        return None
    return None


IMG = ROOT / "ui" / "img"


def slug(rel: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", rel.lower().replace(".pdf", "")).strip("-")


def render_page(rel: str, page: int, width: int, sub: str) -> str | None:
    """Render one PDF page to ui/img/<sub>/<slug>-p<page>.jpg (cached on disk); returns the ui-relative path."""
    out_dir = IMG / sub
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{slug(rel)}-p{page}"
    target = out_dir / f"{stem}.jpg"
    if not target.exists():
        try:
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-jpeg", "-jpegopt", "quality=72",
                            "-scale-to", str(width), str(ROOT / rel), str(out_dir / stem)], check=True, capture_output=True, timeout=60)
        except Exception:  # noqa: BLE001
            return None
    return f"img/{sub}/{stem}.jpg"


def blueprints(rows):
    by_doc = collections.defaultdict(list)
    first_page = {}
    for r in rows:
        by_doc[r["source_doc"]].append(r["id"])
        first_page.setdefault(r["source_doc"], r["source_page"])
    out = []
    for key, (pdir, title) in PROJECTS.items():
        docs = []
        for p in sorted((ROOT / pdir).rglob("*.pdf")):
            rel = str(p.relative_to(ROOT))
            kind = ("room description" if "rumsbeskrivning" in p.name else "framework specification" if "rambeskrivning" in p.name
                    else "annotated by specialist" if "annotated" in rel else "setting-out drawing" if "A-46-4" in p.name
                    else "floor plan" if "A-40-1" in p.name else "drawing")
            docs.append({"path": rel, "name": p.name, "kind": kind, "pages": pdf_pages(p), "lines": by_doc.get(rel, []),
                         # thumbnail: the page lines were read from (cover pages are mostly blank)
                         "thumb": render_page(rel, first_page.get(rel, 1), 360, "doc")})
        docs.sort(key=lambda d: (-len(d["lines"]), d["name"]))
        # project picture: a setting-out drawing if there is one, else a floor plan, else the first document
        pic = next((d for d in docs if d["kind"] == "setting-out drawing"), None) or next((d for d in docs if d["kind"] == "floor plan"), None) \
            or next((d for d in docs if d["kind"] == "drawing"), None) or docs[0]
        quote = ROOT / pdir / "reference-quote.csv"
        nq = sum(1 for _ in csv.DictReader(open(quote, encoding="utf-8"))) if quote.exists() else 0
        pic_thumb = pic["thumb"]
        if pic["kind"] == "drawing" and (pic["pages"] or 1) > 2:   # a binder: page 1 is a cover, use a plan page
            pic_thumb = render_page(pic["path"], 3, 360, "doc")
        out.append({"key": key, "dir": pdir, "title": title, "docs": docs, "quote_lines": nq, "thumb": pic_thumb,
                    "gold_lines": sum(1 for r in rows if r["project"] == key)})
    return out


def etim_for(run):
    """Top-3 ETIM classes per line (class names only; cached embeddings)."""
    try:
        from etim.matcher import from_glassmap, match
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for o in run:
        item = from_glassmap(o["parsed"], o["requirement_text"])
        item.attributes = {}
        if not item.query_en:
            continue
        try:
            out[o["id"]] = [{"code": c.code, "name": c.name, "parent": c.parent, "confidence": c.confidence}
                            for c in match(item, top_k=3, use_bsdd_search=False)]
        except Exception:  # noqa: BLE001
            pass
    return out


def main(path):
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    run = rescore(load(path))
    name = Path(path).stem.replace("run_", "")
    runs_metrics, metrics = [], {}
    with open(OUT / "report_final.csv") as f:
        for r in csv.DictReader(f):
            runs_metrics.append(r)
            if r["run"] == name:
                metrics = dict(r)
    tax, tax_counts = {}, {}
    if (OUT / "s8_rows.json").exists():
        s8 = json.loads((OUT / "s8_rows.json").read_text())
        tax = {r["id"]: {"label": r["label"], "sub_cause": r["sub_cause"]} for r in s8}
        tax_counts = {"labels": collections.Counter(r["label"] for r in s8),
                      "sub": collections.Counter(f"{r['label']}/{r['sub_cause']}" for r in s8), "n": len(s8)}
    etim = etim_for(run)
    rows = []
    for o in run:
        g = gold[o["id"]]
        descs = dict(zip(g["gold_articles"] + g["acceptable_articles"], g["gold_descriptions"]))
        rows.append({
            "id": o["id"], "project": o["project"], "requirement_text": o["requirement_text"], "context": o["context"],
            "source_doc": o["source_doc"], "source_page": o["source_page"],
            "parsed": {k: o["parsed"].get(k) for k in ("product_type", "product_type_en", "brand", "designation",
                                                         "dimensions_mm", "material", "colour", "or_equivalent")},
            "judge": {k: o["judge"].get(k) for k in ("decision", "article_no", "own_brand_alternative", "runner_up",
                                                       "reasoning", "evaluated", "missing_info")},
            "confidence": o["confidence"],
            "candidates": o["candidates"][:10],
            "etim": etim.get(o["id"], []),
            "page_img": render_page(o["source_doc"], o["source_page"], 900, "page"),
            "eval": {"gold": [{"article_no": a, "description": descs.get(a, "")} for a in g["gold_articles"]],
                     "acceptable": [{"article_no": a, "description": descs.get(a, "")} for a in g["acceptable_articles"]],
                     "special_order": g["expect_special_order"], "correct": line_correct(o, g),
                     "line_type": g["gold_line_type"], "note": g["specialist_note"], "failure": tax.get(o["id"])},
        })
    data = {"run": name, "metrics": metrics, "runs": runs_metrics, "taxonomy": tax_counts, "rows": rows,
            "blueprints": blueprints(rows), "sources": sources_summary(cat, gold), "room": room_products(),
            "rooms": rooms_data({r["id"]: {"gold": gold[r["id"]]["gold_articles"], "text": r["requirement_text"]} for r in rows})}
    (ROOT / "ui").mkdir(exist_ok=True)
    (ROOT / "ui" / "data.js").write_text("window.GLASS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    n = write_catalog_js(cat)
    print("ui/data.js", len(rows), "rows from", name, "| ui/catalog.js", n, "articles")


# Room items in the Building tab -> Ahlsell articles (first = suggested, rest = similar products). The 3D room
# is modelled after these products. Furniture Ahlsell does not sell links to a clearly labelled external shop.
ROOM_ITEMS = {
    "curtain_rail": ("Curtain rail", "", ["191924", "191926", "110917"]),
    "window_handle": ("Window handle", "", ["107866", "173369", "110295"]),
    "shelf": ("Wall shelf", "", ["233934", "233937", "233935"]),
    "shelf_bracket": ("Shelf bracket", "", ["102649", "102648", "102650"]),
    "mirror": ("Mirror", "Hung with four mirror clamps.", ["226184", "307998", "110257"]),
    "picture_hook": ("Picture hook", "What holds the framed picture on the wall.", ["173560", "147649", "173527"]),
    "drawer_handle": ("Drawer handle", "", ["125502", "125503", "173391"]),
    "door_handle": ("Door handle", "", ["102584", "122301", "102589"]),
    "door_stop": ("Door stop", "", ["102911", "102912", "102913"]),
    "hook_rail": ("Hook rail", "", ["214250", "214251", "232182"]),
}
EXTERNAL_ITEMS = {   # not in Ahlsell's range: search at another shop, labelled as external
    "chair": ("Wooden chair", "trästol"),
    "sofa": ("Sofa", "soffa vit"),
    "rug": ("Rug", "matta beige"),
    # items of the sample furniture plan in Ask's blueprint library
    "armchair": ("Armchair", "fåtölj"),
    "side_table": ("Side table", "sidobord"),
    "coffee_table": ("Coffee table", "soffbord"),
    "pouf": ("Pouf", "puff"),
    "bench": ("Bench", "bänk"),
    "floor_lamp": ("Floor lamp", "golvlampa"),
    "table_lamp": ("Table lamp", "bordslampa"),
    "media_console": ("Media console", "tv-bänk"),
}


def room_products() -> dict:
    from urllib.parse import quote
    by_no = {}
    with open(PRODUCTS_FILE, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            by_no[p["article_number"]] = p
    out = {}
    for key, (label, note, nos) in ROOM_ITEMS.items():
        prods = []
        for n in nos:
            p = by_no.get(n)
            if p:
                prods.append({"article_number": n, "name": p["name"], "short_description": p.get("short_description") or "",
                              "brand": p.get("brand") or "", "url": p.get("product_url"), "image": (p.get("images") or [None])[0],
                              "own_brand": (p.get("brand") or "").lower() in ("a-collection", "basic")})
        out[key] = {"label": label, "note": note, "products": prods}
    for key, (label, query) in EXTERNAL_ITEMS.items():
        out[key] = {"label": label, "note": "Ahlsell doesn't sell this. Similar items at another shop:", "products": [],
                    "external": [{"shop": "IKEA", "query": query, "url": "https://www.ikea.com/se/sv/search/?q=" + quote(query)}]}
    return out


def rooms_data(rows_by_id: dict) -> dict:
    """Per-room items and quantities (health centre), the room's position on the floor plans, and totals
    across rooms next to the customer's own count and the specialist's quote."""
    from glassmap.rooms import build as build_rooms
    rooms = build_rooms()["p4"]
    plans = {}
    for r in rooms:
        for pl in r["plans"]:
            key = f"{pl['drawing']}#{pl['page']}"
            if key not in plans:
                plans[key] = {"drawing": pl["drawing"], "page": pl["page"], "name": Path(pl["drawing"]).stem,
                              "img": render_page(pl["drawing"], pl["page"], 2200, "plan")}
            pl["plan"] = key
    # rooms whose number is not printed on any plan: show the plan most of their neighbours (same wing+floor) are on
    by_prefix = collections.defaultdict(collections.Counter)
    for r in rooms:
        for pl in r["plans"]:
            by_prefix[r["code"][:2]][pl["plan"]] += 1
    for r in rooms:
        if not r["plans"] and by_prefix.get(r["code"][:2]):
            r["fallback_plan"] = by_prefix[r["code"][:2]].most_common(1)[0][0]
    totals = collections.defaultdict(lambda: {"rooms": 0, "qty": 0, "assumed": 0})
    for r in rooms:
        for it in r["items"]:
            if it["line_id"]:
                t = totals[it["line_id"]]
                t["rooms"] += 1; t["qty"] += it["qty"]; t["assumed"] += it["qty"] if it["assumed"] else 0
    customer = {}
    with open(P4_DIR / "customer-count.csv", encoding="utf-8") as f:
        for c in csv.DictReader(f):
            item = c["item"].lower()
            key = next((f"p4-kl{n}" for n in range(1, 6) if f"kl{n}" in item), None) or \
                ("p4-gardinskena" if "gardinsken" in item else "p4-vaggfaste-handdesinfektion" if "handdesinfektion" in item else None)
            if key:
                customer[key] = customer.get(key, 0) + int(float(c["count"]))
    quoted = {}
    quote = list(csv.DictReader(open(P4_DIR / "reference-quote.csv", encoding="utf-8")))
    for lid in totals:
        row = rows_by_id.get(lid)
        golds = set((row or {}).get("gold", []))
        n = 0
        for q in quote:
            ref = (q["drawing_ref"] or "").strip()
            if ref.isdigit() or ref.rstrip("A").isdigit():       # typrum item numbers count other fittings too
                continue
            if (lid.startswith("p4-kl") and ref.upper() == lid[3:].upper()) or (q["article_no"] and q["article_no"] in golds):
                n += float(q["quantity"] or 0)
        quoted[lid] = n or None
    short = {"p4-gardinskena": "Gardinskena (curtain rail)", "p4-vaggfaste-handdesinfektion": "Väggfäste för handdesinfektion",
             "p4-skrivtavla": "Skrivtavla (whiteboard)", "p4-spegel-omkladning": "Spegel (mirror)",
             **{f"p4-kl{n}": f"Kroklist KL{n} ({h} krokar)" for h, n in [(2, 1), (3, 2), (4, 3), (6, 4), (12, 5)]}}
    total_rows = [{"line_id": k, "label": short.get(k, k), **v,
                   "customer": customer.get(k), "quoted": quoted.get(k)} for k, v in sorted(totals.items())]
    return {"p4": {"rooms": rooms, "plans": plans, "totals": total_rows,
                   "source": "project-4-health-centre/rumsbeskrivning.pdf"}}


def index_count() -> int:
    """Document count of the shared AI Search index; the announced figure when we are offline."""
    try:
        from glassmap.catalog import AzureSearch
        return int(AzureSearch().search({"search": "*", "top": 0, "count": True})["@odata.count"])
    except Exception:  # noqa: BLE001 - no az login / no azure-identity
        return INDEX_DOCS_FALLBACK


def sources_summary(cat, gold) -> dict:
    """The counters the Sources tab shows."""
    gold_nos = {a for g in gold.values() for a in g["gold_articles"] + g["acceptable_articles"]}
    # "articles specialists actually quoted": distinct article numbers in the four reference quotes (as in S2 audit)
    from glassmap.extract.common import quote_rows
    quoted = {q["article_no"] for pdir in PROJECTS.values() for q in quote_rows(pdir[0]) if q["article_no"]}
    quoted_in_union = sum(1 for a in quoted if cat.get_by_article_no(a))
    classes = ROOT / "data" / "etim" / "classes.jsonl"
    out = {
        "catalog_total": len(cat), "artikellista": sum(1 for d in cat.docs if d["source"] == "artikellista"),
        "index_docs": index_count(), "index_extra": sum(1 for d in cat.docs if d["source"] == "ai_search_index"),
        "own_brand": sum(d["own_brand"] for d in cat.docs),
        "quoted_coverage": f"{quoted_in_union}/{len(quoted)}",
        "gold_coverage": f"{sum(1 for a in gold_nos if cat.get_by_article_no(a))}/{len(gold_nos)}",
        "etim_classes": sum(1 for _ in open(classes)) if classes.exists() else None,
    }
    prods = cat.products
    if prods:
        brands = collections.Counter((p.get("brand") or "").strip() for p in prods.values())
        brands.pop("", None)
        files = product_files()
        per_file = collections.Counter(p.get("_file", "") for p in prods.values())
        out["products"] = {
            "articles": len(prods), "date": max((product_file_date(f) for f in files), default=""),
            "files": [{"file": f.name, "code": product_file_code(f), "label": PRODUCT_FILE_LABELS.get(product_file_code(f), f.name),
                       "articles": per_file.get(product_file_code(f), 0)} for f in files],
            "readme": "data/catalog/products/README.md",
            "category": "; ".join(PRODUCT_FILE_LABELS.get(product_file_code(f), f.name) for f in files),
            "brands": len(brands), "top_brands": brands.most_common(12),
            "e_number": sum(1 for p in prods.values() if p.get("e_number")),
            "rsk_number": sum(1 for p in prods.values() if p.get("rsk_number")),
            "gtin": sum(1 for p in prods.values() if p.get("gtin")),
            "etim_features": sum(1 for p in prods.values() if (p.get("etim") or {}).get("features")),
            "images": sum(1 for p in prods.values() if p.get("images")),
            "documents": sum(1 for p in prods.values() if p.get("documents")),
            "overlap_artikellista": sum(1 for d in cat.docs if d["source"] == "artikellista" and d.get("in_products")),
            "new_articles": sum(1 for d in cat.docs if d["source"] == "products"),
            "quoted_in_export": sum(1 for a in quoted if a in prods),
        }
    return out


def write_catalog_js(cat) -> int:
    """ui/catalog.js: one compact row per article for the client-side search.
    [article_no, name, description, unit, own_brand, source(a|i|p), brand, e_number, rsk_number, category,
     product_url, image, in_products]; URL and image are stored without their common prefix."""
    def short(u: str, prefix: str) -> str:
        return u[len(prefix):] if u and u.startswith(prefix) else (u or "")
    src = {"ai_search_index": "i", "products": "p"}
    rows = [[d["article_no"], d["name"], d["description"], d["unit"], 1 if d["own_brand"] else 0, src.get(d["source"], "a"),
             d.get("brand", ""), d.get("e_number", ""), d.get("rsk_number", ""), d.get("category", ""),
             short(d.get("product_url", ""), URL_PREFIX), short(d.get("image", ""), IMG_PREFIX), 1 if d.get("in_products") else 0]
            for d in cat.docs]
    (ROOT / "ui" / "catalog.js").write_text(
        "window.GLASS_CATALOG_PREFIX = " + json.dumps({"url": URL_PREFIX, "img": IMG_PREFIX}) + ";\n"
        "window.GLASS_CATALOG = " + json.dumps(rows, ensure_ascii=False) + ";\n", encoding="utf-8")
    return len(rows)


def refresh_catalog():
    """Rebuild ui/catalog.js and the `sources` block of the existing ui/data.js without re-running the pipeline
    (the run file is not in git; this is how new product data reaches the GUI)."""
    path = ROOT / "ui" / "data.js"
    txt = path.read_text(encoding="utf-8")
    data = json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))
    cat = local()
    data["sources"] = sources_summary(cat, gold_by_id())
    path.write_text("window.GLASS_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    n = write_catalog_js(cat)
    print("ui/data.js sources refreshed:", json.dumps({k: v for k, v in data["sources"].items() if k != "products"}),
          "| products:", data["sources"].get("products", {}).get("articles"), "| ui/catalog.js", n, "articles")


if __name__ == "__main__":
    if sys.argv[1:] == ["--refresh-catalog"]:
        refresh_catalog()
    else:
        main(sys.argv[1])
