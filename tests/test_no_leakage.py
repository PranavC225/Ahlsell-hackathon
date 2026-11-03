"""Leakage test (plan S6, rule 4): no prompt or search query built by the pipeline may contain a
gold article number that is not already in the requirement text itself.

Candidate lines in the judge prompt ("- <article_no>: <catalog text>") are catalog content
returned by search, not something the pipeline injected, so they are removed before checking.
Run a pipeline first (it logs every prompt/query to out/cache/prompts.jsonl).
"""
import json
import re

import pytest

from glassmap.config import CACHE, DATA
from glassmap.pipeline import PIPELINE_FIELDS

GOLD = [json.loads(l) for l in open(DATA / "gold" / "gold.jsonl", encoding="utf-8")]
PROMPTS = CACHE / "prompts.jsonl"
CAND_LINE = re.compile(r"^- [^\s:]+: .*$", re.M)


def test_pipeline_input_has_no_gold_fields():
    forbidden = {"gold_articles", "acceptable_articles", "gold_descriptions", "gold_line_type", "specialist_note",
                 "expect_special_order"}
    assert not forbidden & set(PIPELINE_FIELDS)


@pytest.mark.skipif(not PROMPTS.exists(), reason="no pipeline run logged yet")
def test_no_gold_article_numbers_in_prompts_or_queries():
    allowed_in_text = " ".join(r["requirement_text"] + " " + r["context"] for r in GOLD).upper()
    gold_nos = {a for r in GOLD for a in r["gold_articles"] + r["acceptable_articles"]}
    gold_nos = {a for a in gold_nos if a.upper() not in allowed_in_text}
    pat = re.compile(r"(?<![0-9A-Z])(" + "|".join(sorted(map(re.escape, gold_nos), key=len, reverse=True)) + r")(?![0-9A-Z])")
    bad = []
    for line in open(PROMPTS, encoding="utf-8"):
        rec = json.loads(line)
        text = CAND_LINE.sub("", rec["text"])
        if rec["kind"] == "chat" and text.lstrip().startswith("You "):
            continue  # system prompts are static text
        m = pat.search(text.upper())
        if m:
            bad.append((rec["step"], rec["kind"], m.group(1), text[:120]))
    assert not bad, f"{len(bad)} prompts/queries contain gold article numbers, e.g. {bad[:3]}"


def test_no_quote_descriptions_in_requirement_texts():
    """Requirement texts come from the tender documents, not the quote."""
    for r in GOLD:
        for d in r["gold_descriptions"]:
            assert d.upper() not in r["requirement_text"].upper(), r["id"]
