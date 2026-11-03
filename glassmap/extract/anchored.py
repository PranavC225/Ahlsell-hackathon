"""Build gold rows from anchor specs: requirement text is cut from the PDF, gold from the quote."""
from __future__ import annotations

import re

from glassmap.extract.common import block

LIKV_RE = re.compile(r"eller\s+likv|el\.?\s+likv|\blikv\.?\b|likvärdig", re.I)


def build(project: str, spec: dict) -> dict:
    """spec: id, doc, extra (document text from a non-PDF source, e.g. the customer count), pieces=[(anchor, n_lines, occurrence, columns)], gold, acc, special, note, context."""
    texts, page = [], None
    for anchor, n, occ, cols in spec["pieces"]:
        t, p = block(spec["doc"], anchor, n, occ, cols)
        texts.append(t)
        page = page or p
    if spec.get("extra"):
        texts.append(spec["extra"])
    text = " | ".join(texts)
    return {
        "id": spec["id"],
        "project": project,
        "source_doc": spec["doc"],
        "source_page": page,
        "requirement_text": text,
        "context": spec.get("context", ""),
        "or_equivalent": bool(LIKV_RE.search(text)),
        "gold_articles": spec.get("gold", []),
        "acceptable_articles": spec.get("acc", []),
        "expect_special_order": spec.get("special", False),
        "drawing_ref": spec.get("drawing_ref", ""),
        "specialist_note": spec.get("note", ""),
        "join": spec.get("join", "verified"),
    }
