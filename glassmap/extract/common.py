"""Shared helpers: read requirement text straight from the tender PDFs.

Every gold row's `requirement_text` is cut out of `pdftotext -layout` output by an anchor
regex, so it is document text, never quote text. Table cells laid out in columns are
re-joined column by column ("Duschvägg. Fast, 900 mm ... | Gustavsberg Square eller
likvärdigt. | Krom"), which is how a reader would read the row.
"""
from __future__ import annotations

import functools
import re
import subprocess
from pathlib import Path

from glassmap.config import ROOT


@functools.lru_cache(maxsize=None)
def layout_text(rel_path: str) -> str:
    return subprocess.run(["pdftotext", "-layout", str(ROOT / rel_path), "-"],
                          check=True, capture_output=True, text=True).stdout


def _cells(line: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(0).strip()) for m in re.finditer(r"\S(?:.*?\S)?(?=\s{2,}|$)", line)]


def block(rel_path: str, anchor: str, n_lines: int = 1, occurrence: int = 0,
          columns: bool = True) -> tuple[str, int]:
    """Text of `n_lines` lines starting at the line matching `anchor` and its 1-based page.

    With `columns`, cells are grouped by the column start positions of the anchor line
    and joined column-wise with " | "."""
    text = layout_text(rel_path)
    lines = text.split("\n")
    hits = [i for i, l in enumerate(lines) if re.search(anchor, l)]
    if len(hits) <= occurrence:
        raise ValueError(f"anchor {anchor!r} (#{occurrence}) not found in {rel_path}")
    i = hits[occurrence]
    page = text[: sum(len(l) + 1 for l in lines[:i])].count("\f") + 1
    chunk = [l.replace("\f", "") for l in lines[i:i + n_lines]]
    if not columns:
        return re.sub(r"\s+", " ", " ".join(chunk)).strip(), page
    starts = [s for s, _ in _cells(chunk[0])]
    cols: list[list[str]] = [[] for _ in starts]
    for l in chunk:
        for s, c in _cells(l):
            k = min(range(len(starts)), key=lambda j: abs(starts[j] - s))
            cols[k].append(c)
    joined = " | ".join(" ".join(c) for c in cols if c)
    return re.sub(r"\s+", " ", joined).strip(), page


def quote_rows(project_dir: str) -> list[dict]:
    import csv
    with open(ROOT / project_dir / "reference-quote.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
