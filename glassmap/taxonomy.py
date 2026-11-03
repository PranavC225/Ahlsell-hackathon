"""S8: classify every wrong line of the best run as a search, reasoning or data problem.

Deterministic first:
  - gold article not in the catalog union                      -> data  (not_in_catalog)
  - gold in catalog but not among the 20 candidates            -> search
Then gpt-5.4 (analysis only, it sees the specialist's answer) labels the rest as
  - reasoning: the right article was in the candidates and the catalog text held what was needed
  - data: the catalog text lacks the deciding attribute, the requirement is ambiguous, or the
          specialist's choice rests on information outside the documents and catalog (stock,
          assortment preference, discontinued item)
Labels are proposals: a human confirms each one in the `confirmed` column of the report.

  GLASS_ANALYSIS=1 python -m glassmap.taxonomy out/run_<best>.jsonl
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

from glassmap import llm
from glassmap.catalog import doc_text, local
from glassmap.config import MODEL_JUDGE, OUT
from glassmap.evaluate import SAME_TEXT, committed, gold_by_id, line_correct, load, rescore, same_text_twins

SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {"label": {"type": "string", "enum": ["reasoning", "data"]},
                         "sub_cause": {"type": "string", "enum": [
                             "judge_misread_catalog", "judge_too_conservative", "judge_ignored_attribute",
                             "catalog_text_lacks_attribute", "requirement_ambiguous", "specialist_override_outside_documents",
                             "multi_article_requirement", "other"]},
                         "missing_attribute": {"type": ["string", "null"]},
                         "evidence": {"type": "string"}},
          "required": ["label", "sub_cause", "missing_attribute", "evidence"]}
SYSTEM = """You audit an automatic tender-to-catalog mapping. The right article WAS among the
candidates the system saw. Decide why the system's answer differs from the specialist's:
- "reasoning": the catalog text and the requirement together contained what was needed to pick the
  specialist's article, and the system misjudged (misread, ignored a stated attribute, or refused).
- "data": the deciding information is not in the requirement or the catalog text (an attribute the
  catalog does not state, an ambiguous requirement, a requirement that needs several articles, or the
  specialist relied on knowledge outside both, such as stock status, assortment preference, a
  discontinued model or a house convention).
Quote the words that decide it. Name the missing attribute if label is data. Be strict: if a careful
reader could have picked the specialist's article from the texts shown, it is reasoning."""


def describe(no, cat, gold_row):
    docs = cat.get_by_article_no(no) if no else []
    if docs:
        return f"{no}: {doc_text(docs[0])}"
    descs = dict(zip(gold_row["gold_articles"] + gold_row["acceptable_articles"], gold_row["gold_descriptions"]))
    return f"{no}: {descs.get(no, '(not in catalog)')} [not in catalog]" if no else "(none)"


def main(path):
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    run = rescore(load(path))
    rows = []
    for o in run:
        g = gold[o["id"]]
        if line_correct(o, g):
            continue
        ans = set(g["gold_articles"]) | set(g["acceptable_articles"])
        in_cat = any(cat.get_by_article_no(a) for a in ans)
        in_cands = any(c["article_no"] in ans for c in o["candidates"])
        rec = {"id": o["id"], "or_equivalent": g["or_equivalent"], "requirement": o["requirement_text"],
               "ours": describe(committed(o), cat, g) if committed(o) else o["judge"]["decision"],
               "specialist": "; ".join(describe(a, cat, g) for a in g["gold_articles"]) or "special order (non-stock)",
               "band": o["confidence"]["band"], "judge_reasoning": o["judge"].get("reasoning", "")}
        if g["expect_special_order"]:
            rec.update(label="reasoning", sub_cause="committed_on_special_order", missing_attribute=None,
                       evidence="specialist quoted a non-stock item; system committed to a stock article")
        elif not in_cat:
            rec.update(label="data", sub_cause="not_in_catalog", missing_attribute="article absent from catalog",
                       evidence="no gold/acceptable article in the 7,847-article union")
        elif not in_cands:
            rec.update(label="search", sub_cause="not_in_top20", missing_attribute=None,
                       evidence="gold in catalog but not among the 20 fused candidates")
        else:
            user = (f"Requirement: {o['requirement_text']}\nContext: {o.get('context', '')}\n\n"
                    f"System answer: {rec['ours']}\nSystem reasoning: {rec['judge_reasoning']}\n\n"
                    f"Specialist's answer: {rec['specialist']}\nSpecialist note: {g['specialist_note']}\n\n"
                    "Candidates the system saw:\n" + "\n".join(f"- {c['article_no']}: {c['name']} | {c.get('description') or ''}"
                                                              for c in o["candidates"]))
            out, _ = llm.chat_json(MODEL_JUDGE, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                                   SCHEMA, max_tokens=1500, temperature=None)
            rec.update(out)
        rows.append(rec)
    (OUT / "s8_rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    c = collections.Counter(r["label"] for r in rows)
    ce = collections.Counter(r["label"] for r in rows if r["or_equivalent"])
    sub = collections.Counter((r["label"], r["sub_cause"]) for r in rows)
    print(c, ce)
    for k, v in sub.most_common():
        print(k, v)
    return rows


if __name__ == "__main__":
    main(sys.argv[1])


# Agent review of the proposed labels (a human still confirms each row in the report).
OVERRIDES = {
    "p2-hyllsystem-hp": ("data", "multi_article_requirement",
                         "one requirement = rail + hangers + shelves; a single-article search/decision cannot express it"),
}
VOCAB_GAP = {"p3-382-2", "p3-382-8", "p3-382-13-748100", "p3-382-13-22006202", "p3-362-14", "p3-382-18-22006203",
             "p3-382-18-distansfäs", "p3-384-3", "p3-381-1", "p3-382-1", "p1-draghandtag", "p2-draghandtag"}


def report(run_name: str):
    rows = json.loads((OUT / "s8_rows.json").read_text())
    for r in rows:
        if r["id"] in OVERRIDES:
            r["label"], r["sub_cause"], r["evidence"] = OVERRIDES[r["id"]]
            r["reviewed"] = "agent-corrected"
    n = len(rows)
    c = collections.Counter(r["label"] for r in rows)
    ce = collections.Counter(r["label"] for r in rows if r["or_equivalent"])
    ne = sum(r["or_equivalent"] for r in rows)
    sub = collections.Counter((r["label"], r["sub_cause"]) for r in rows)
    vocab = [r for r in rows if r["label"] == "search" and r["id"] in VOCAB_GAP]
    L = ["# S8: failure taxonomy: search, reasoning or data?", "",
         f"Run: `{run_name}` (best run in out/report_final.md). Every **wrong** line ({n} of 76) gets exactly one cause.",
         "Deterministic rules first (gold not in catalog → data; gold in catalog but not in the 20 candidates → search;"
         " committed on a special-order row → reasoning); the rest labelled by gpt-5.4 with quoted evidence, then reviewed"
         " by the agent. **Human confirmation is still pending** (column `confirmed`).", "",
         "| cause | all wrong lines | or-equivalent lines |", "|---|---|---|"]
    for lab in ("search", "reasoning", "data"):
        L.append(f"| **{lab}** | {c[lab]} ({100*c[lab]/n:.0f} %) | {ce[lab]} ({100*ce[lab]/max(1,ne):.0f} %) |")
    L += [f"| total | {n} | {ne} |", "", "## Sub-causes", "", "| cause | sub-cause | lines |", "|---|---|---|"]
    for (lab, s), v in sub.most_common():
        L.append(f"| {lab} | {s} | {v} |")
    L += ["", "## What it means", "",
          f"- **Data dominates ({c['data']} lines), and most search misses are data in disguise.** "
          f"{len(vocab)} of the {c['search']} search misses are a vocabulary gap: the tender names a *function* "
          "(\"HÅLLARE FÖR FLYTANDE TVÅL\", \"DRAGHANDTAG\", \"HÅLLARE FÖR BORSTE/SKRAPA\") and the catalog a *product noun* "
          "(\"TVÅLAUTOMAT\", \"BADKARSHANDTAG\", \"REDSKAPSHÅLLARE\"), with nothing in either text linking them. A product "
          "classification on both sides (e.g. ETIM class codes, see ETIM_SPEC.md) or a learned function→product mapping "
          "fixes this; a bigger model does not.",
          f"- **{sub[('data', 'not_in_catalog')]} lines: the article is not in the 7.8k-article catalog** we could build. "
          "That is the cost of not having Ahlsell's article master.",
          f"- **{sub[('data', 'specialist_override_outside_documents')]} lines: the system picked a defensible article "
          "(often the literally named one) and the specialist chose another** for reasons in neither document nor "
          "catalog text: house series preference (SATIN), the variant with a hanging hook, the stock (STD) variant, "
          "a discontinued model. This knowledge lives in specialists' heads and past quotes: exactly what a company "
          "model must be trained on.",
          f"- **Reasoning errors are rare ({c['reasoning']} lines)**: the judge mostly fails when the information is "
          "not there, not when it misreads it.", "",
          "## Examples (3 per bucket)", ""]
    for lab in ("search", "reasoning", "data"):
        L += [f"### {lab}", ""]
        ex = sorted([r for r in rows if r["label"] == lab], key=lambda r: (r["id"] not in VOCAB_GAP, r["id"]))
        # prefer diverse sub-causes
        seen, pick = set(), []
        for r in ex if lab != "search" else []:
            if r["sub_cause"] not in seen:
                pick.append(r)
                seen.add(r["sub_cause"])
        pick += [r for r in ex if r not in pick]
        for r in pick[:3]:
            L += [f"- **{r['id']}** ({r['sub_cause']})",
                  f"  - requirement: \"{r['requirement'][:160]}\"",
                  f"  - ours: {r['ours'][:120]}",
                  f"  - specialist: {r['specialist'][:120]}",
                  f"  - missing / evidence: {(r.get('missing_attribute') or '-')[:140]} / {r['evidence'][:200]}", ""]
    L += ["## All rows", "", "| id | band | label | sub-cause | confirmed |", "|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['id']} | {r['band']} | {r['label']} | {r['sub_cause']} | pending |")
    (OUT / "s8_failure_taxonomy.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT / "s8_rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print("\n".join(L[:12]))
