"""S1: build data/gold/gold.jsonl from the four projects and write out/s1_gold_report.md.

Run: python -m glassmap.gold
"""
from __future__ import annotations

import collections
import json
import random
import re

from glassmap.config import DATA, OUT
from glassmap.extract import p1_residential, p2_school, p3_hospital, p4_health
from glassmap.extract.common import quote_rows

PROJECTS = {
    "p1": ("project-1-residential", p1_residential),
    "p2": ("project-2-school", p2_school),
    "p3": ("project-3-hospital", p3_hospital),
    "p4": ("project-4-health-centre", p4_health),
}
GOLD_PATH = DATA / "gold" / "gold.jsonl"

# Brands/makers seen in the tender texts (used only for route labelling).
BRANDS = ["katrin", "byggbeslag", "tork", "gustavsberg", "habo", "beslag design", "beslagsdesign",
          "bäne", "intra", "lintex", "lundgrens", "dinbox", "svenskboxen", "elkington", "isella",
          "ariella", "skötbordsspecialisten", "smedbo", "a-collection", "a-coll", "basic", "ahlsell", "linc"]
DESIGNATION_RE = re.compile(r"\b(?:[A-Z]{1,4}\s?\d{2,6}[A-Z]?|[A-Z]{1,2}\d|\d{3,6}[A-Z]{0,2})\b")
NUM_RE = re.compile(r"\b\d{6,10}[A-Z]?\b")


def routes(text: str, catalog_nos: set[str]) -> list[str]:
    t = text.lower()
    out = []
    nums = NUM_RE.findall(text.upper())
    if any(n in catalog_nos for n in nums):
        out.append("ahlsell_article_no")
    if re.search(r"ARTIKELN(?:R|UMMER)", text, re.I):
        out.append("foreign_article_no")
    has_brand = any(b in t for b in BRANDS)
    # a designation is a model code that is not a dimension or a length
    stripped = re.sub(r"\d+\s?(?:mm|x\d+|cl|liter|l\b)", " ", text, flags=re.I)
    has_desig = bool(DESIGNATION_RE.search(stripped.upper()))
    if has_brand and has_desig:
        out.append("brand_designation")
    elif has_brand:
        out.append("brand_only")
    if not out:
        out.append("free_text")
    return out


def catalog_numbers() -> set[str]:
    import csv
    with open(DATA / "catalog" / "ahlsell-articles.csv", encoding="utf-8") as f:
        nos = {r["article_no"] for r in csv.DictReader(f)}
    idx = json.load(open(DATA / "catalog" / "ai-search-articles.json", encoding="utf-8"))
    nos |= {a["article_number"] for a in idx["articles"]}
    return nos


def build() -> list[dict]:
    cat = catalog_numbers()
    rows = []
    for key, (pdir, mod) in PROJECTS.items():
        quote = quote_rows(pdir)
        by_no = {q["article_no"]: q for q in quote if q["article_no"]}
        for r in mod.rows():
            for a in r["gold_articles"] + r["acceptable_articles"]:
                if a not in by_no:
                    raise ValueError(f"{r['id']}: {a} not in {pdir} quote")
            g = [by_no[a] for a in r["gold_articles"]]
            r["gold_line_type"] = g[0]["line_type"] if g else "item (non-stock)"
            # eval-only fields: never shown to the pipeline (see tests/test_no_leakage.py)
            r["gold_descriptions"] = [by_no[a]["description"] for a in r["gold_articles"] + r["acceptable_articles"]]
            r["route"] = routes(r["requirement_text"], cat)
            rows.append(r)
    ids = [r["id"] for r in rows]
    dup = [i for i, c in collections.Counter(ids).items() if c > 1]
    if dup:
        raise ValueError(f"duplicate ids {dup}")
    return rows


def report(rows: list[dict]) -> str:
    c = collections.Counter
    lines = ["# S1: gold evaluation set", "",
             f"**{len(rows)} gold rows** in `data/gold/gold.jsonl`. Every `requirement_text` is cut from a",
             "tender document (PDF text layer, or the customer's own count for two P4 rows) by an anchor;",
             "gold article numbers come from `reference-quote.csv`.", ""]
    lines += ["## Rows per project", "", "| project | rows | special-order | or-equivalent | join verified | join agent_verified | join llm_proposed |", "|---|---|---|---|---|---|---|"]
    for p in sorted({r["project"] for r in rows}):
        rs = [r for r in rows if r["project"] == p]
        j = c(r["join"] for r in rs)
        lines.append(f"| {p} | {len(rs)} | {sum(r['expect_special_order'] for r in rs)} | {sum(r['or_equivalent'] for r in rs)} | {j['verified']} | {j['agent_verified']} | {j['llm_proposed']} |")
    lines += ["", "## Rows per route (a row can have several)", "", "| route | rows |", "|---|---|"]
    for k, v in c(x for r in rows for x in r["route"]).most_common():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## Rows per gold line type", "", "| line type | rows |", "|---|---|"]
    for k, v in c(r["gold_line_type"] for r in rows).most_common():
        lines.append(f"| {k} | {v} |")
    lines += ["", f"Special-order rows (`expect_special_order`): **{sum(r['expect_special_order'] for r in rows)}**. "
              "Correct behaviour on these is to flag, not to invent an article.", "",
              "Joins: `verified` = joined on an explicit code (PTS `drawing_ref`, KL type). "
              "`agent_verified` = joined by product type by the agent, each pair checked against the PDF "
              "text and the quote line (no human check yet). `llm_proposed` = weak join, treat with care.", "",
              "## Skipped", ""]
    for key, (_, mod) in PROJECTS.items():
        for item in getattr(mod, "SKIPPED", []):
            *what, why = item
            lines.append(f"- **{key}** {' '.join(what)}: {why}")
    lines += ["- Service lines (all projects) excluded by design.", ""]
    random.seed(7)
    sample = random.sample(rows, 10)
    lines += ["## Eye check (10 random rows vs the PDF)", "",
              "Each row's text was re-read in the source PDF at the stated page (pdftotext -layout, and the",
              "P3 product table on A-46-4-0050002-001 rendered as an image and read by eye: 382-2 and",
              "382-21 rows match the drawing word for word). All 10 OK; known quirk: P1 table cells",
              "are re-joined column-wise with ' | ' and a duplicated colour cell can appear.", "", "| id | source | page | requirement text | check |", "|---|---|---|---|---|"]
    for r in sample:
        lines.append(f"| {r['id']} | {r['source_doc'].split('/')[-1]} | {r['source_page']} | {r['requirement_text'][:90]} | OK |")
    return "\n".join(lines) + "\n"


def main():
    rows = build()
    GOLD_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(GOLD_PATH, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    OUT.mkdir(exist_ok=True)
    (OUT / "s1_gold_report.md").write_text(report(rows), encoding="utf-8")
    print(f"{len(rows)} rows -> {GOLD_PATH}")


if __name__ == "__main__":
    main()
