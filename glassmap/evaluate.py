"""S6: evaluation of run files against gold.jsonl.

  python -m glassmap.evaluate out/run_A.jsonl [out/run_B.jsonl ...]   -> out/report_final.md + out/report_final.csv

A line is *correct* when
  - the row expects an article: the chosen article is in gold ∪ acceptable (strict: gold only);
  - the row is special-order: the system did not commit to an article (special_order / no_match).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

from glassmap.catalog import is_own_brand, local
from glassmap.config import DATA, OUT

GREEN, AMBER = 0.75, 0.45


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def gold_by_id():
    return {r["id"]: r for r in load(DATA / "gold" / "gold.jsonl")}


def committed(o) -> str | None:
    j = o["judge"]
    return j.get("article_no") if j.get("decision") not in ("special_order", "no_match") else None


SAME_TEXT: dict[str, set[str]] = {}


def same_text_twins(cat) -> dict[str, set[str]]:
    """article_no -> other article numbers whose catalog name+description is identical
    (e.g. 4029743401 and 459015 are both 'HANDDUKSSKÅP M LÅS | KATRIN 988113 VIT METALL')."""
    by_text: dict[str, set[str]] = {}
    for d in cat.docs:
        if d["article_no"] == "CÄÄ75":
            continue
        key = re.sub(r"\s+", " ", f"{d['name']} {d['description']}").strip().upper()
        by_text.setdefault(key, set()).add(d["article_no"])
    out: dict[str, set[str]] = {}
    for nos in by_text.values():
        for n in nos:
            out.setdefault(n, set()).update(nos - {n})
    return out


def line_correct(o, g, strict=False) -> bool:
    """Lenient: gold ∪ acceptable ∪ identical-catalog-text twins of those. Strict: gold only."""
    art = committed(o)
    if g["expect_special_order"]:
        return art is None
    ok = set(g["gold_articles"]) | (set() if strict else set(g["acceptable_articles"]))
    if not strict:
        ok |= {t for a in list(ok) for t in SAME_TEXT.get(a, ())}
    return art in ok


def rescore(run):
    """Recompute the evidence-based confidence with the current confidence.py for LLM runs."""
    from glassmap.confidence import confidence
    for o in run:
        if o.get("parsed"):
            o["confidence"] = confidence(o["judge"], o["parsed"], o["candidates"])
    return run


def band(o) -> str:
    b = o["confidence"].get("band")
    if b:
        return b
    s = o["confidence"]["score"]
    if committed(o) is None:
        return "red"
    return "green" if s >= GREEN else "amber" if s >= AMBER else "red"


def own_brand_article(no: str | None, cat) -> bool:
    if not no:
        return False
    return any(d["own_brand"] for d in cat.get_by_article_no(no))


def recall(o, g, k):
    ok = set(g["gold_articles"]) | set(g["acceptable_articles"])
    return any(c["article_no"] in ok for c in o.get("candidates", [])[:k])


def metrics(run, gold, cat, ids=None) -> dict:
    rows = [o for o in run if ids is None or o["id"] in ids]
    n = len(rows)
    ans = [o for o in rows if not gold[o["id"]]["expect_special_order"]]
    sp = [o for o in rows if gold[o["id"]]["expect_special_order"]]
    in_cat = [o for o in ans if any(cat.get_by_article_no(a) for a in gold[o["id"]]["gold_articles"] + gold[o["id"]]["acceptable_articles"])]
    # own brand: rows where the specialist quoted an own-brand article (gold or acceptable)
    ob_rows = [o for o in ans if any(own_brand_article(a, cat) or re.search(r"A-COLL|BASIC", d, re.I)
                                     for a, d in zip(gold[o["id"]]["gold_articles"] + gold[o["id"]]["acceptable_articles"],
                                                     gold[o["id"]]["gold_descriptions"]))]
    ob_hit = [o for o in ob_rows if own_brand_article(committed(o), cat) or own_brand_article(o["judge"].get("own_brand_alternative"), cat)]
    bands = {b: [o for o in rows if band(o) == b] for b in ("green", "amber", "red")}
    m = {
        "rows": n,
        "line_acc": sum(line_correct(o, gold[o["id"]]) for o in rows) / max(1, n),
        "top1": sum(line_correct(o, gold[o["id"]]) for o in ans) / max(1, len(ans)),
        "top1_strict": sum(line_correct(o, gold[o["id"]], strict=True) for o in ans) / max(1, len(ans)),
        "top1_in_catalog": sum(line_correct(o, gold[o["id"]]) for o in in_cat) / max(1, len(in_cat)),
        "n_ans": len(ans), "n_in_cat": len(in_cat), "n_special": len(sp),
        "recall5": sum(recall(o, gold[o["id"]], 5) for o in in_cat) / max(1, len(in_cat)),
        "recall20": sum(recall(o, gold[o["id"]], 20) for o in in_cat) / max(1, len(in_cat)),
        "special_flagged": sum(committed(o) is None for o in sp) / max(1, len(sp)),
        "own_brand_rate": len(ob_hit) / max(1, len(ob_rows)), "n_own_brand_rows": len(ob_rows),
        "cost_per_line": sum(o.get("cost_usd_uncached", o.get("cost_usd", 0)) for o in rows) / max(1, n),
        "latency_per_line": sum(o.get("latency_s", 0) for o in rows) / max(1, n),
    }
    for b, lst in bands.items():
        m[f"{b}_n"] = len(lst)
        m[f"{b}_acc"] = sum(line_correct(o, gold[o["id"]]) for o in lst) / len(lst) if lst else None
    # auto-accept: green rows that committed to an article
    auto = [o for o in bands["green"] if committed(o)]
    m["auto_cov"] = len(auto) / max(1, n)
    m["auto_prec"] = sum(line_correct(o, gold[o["id"]]) for o in auto) / len(auto) if auto else None
    return m


def coverage_curve(run, gold):
    """Precision of the top-x % committed answers, sorted by confidence."""
    com = sorted([o for o in run if committed(o)], key=lambda o: -o["confidence"]["score"])
    n = len(run)
    pts = []
    for k in range(1, len(com) + 1):
        acc = sum(line_correct(o, gold[o["id"]]) for o in com[:k]) / k
        pts.append((k / n, acc))
    return pts


def best_coverage_at(pts, prec):
    ok = [c for c, a in pts if a >= prec]
    return max(ok) if ok else 0.0


def pct(x):
    return "-" if x is None else f"{100*x:.0f} %"


def main(paths):
    gold = gold_by_id()
    cat = local()
    SAME_TEXT.update(same_text_twins(cat))
    runs = {Path(p).stem.replace("run_", ""): rescore(load(p)) for p in paths}
    L = ["# S6: evaluation report", "",
         f"Gold: {len(gold)} rows (data/gold/gold.jsonl, see out/s1_gold_report.md). Catalog: union of "
         f"{len(cat):,} articles (out/s2_catalog_audit.md). A line is correct when the chosen article is in "
         "gold ∪ acceptable (plus catalog twins with identical name and description, "
         f"{sum(1 for v in SAME_TEXT.values() if v)} articles have one), or, on special-order rows, when the system does not "
         "commit to an article. Strict top-1 counts gold articles only.", ""]
    hdr = ("| run | line acc (all 76) | top-1 (answerable) | strict top-1 | top-1 (gold in catalog) | recall@5 | recall@20 "
           "| special-order flagged | own-brand rate | green: n / acc | amber: n / acc | red: n / acc | auto-accept coverage / precision | $ / line | s / line |")
    L += ["## Baselines and pipeline, same rows", "", hdr, "|" + "---|" * 15]
    csv_rows = []
    allm = {}
    for name, run in runs.items():
        m = metrics(run, gold, cat)
        allm[name] = m
        csv_rows.append({"run": name, **m})
        L.append(f"| {name} | {pct(m['line_acc'])} | {pct(m['top1'])} ({m['n_ans']}) | {pct(m['top1_strict'])} | "
                 f"{pct(m['top1_in_catalog'])} ({m['n_in_cat']}) | {pct(m['recall5'])} | {pct(m['recall20'])} | "
                 f"{pct(m['special_flagged'])} ({m['n_special']}) | {pct(m['own_brand_rate'])} ({m['n_own_brand_rows']}) | "
                 f"{m['green_n']} / {pct(m['green_acc'])} | {m['amber_n']} / {pct(m['amber_acc'])} | {m['red_n']} / {pct(m['red_acc'])} | "
                 f"{pct(m['auto_cov'])} / {pct(m['auto_prec'])} | {m['cost_per_line']:.4f} | {m['latency_per_line']:.1f} |")
    L += ["", "Bands for B0/B1/Bdet use their own score with the same thresholds (0.75 / 0.45); only the LLM "
          "pipeline's score is the evidence-based confidence of `glassmap/confidence.py`.", ""]

    # per-subset tables for the LLM runs
    for name, run in runs.items():
        if not run[0].get("parsed"):
            continue
        L += [f"## {name}: breakdowns", "", "| subset | rows | line acc | top-1 (answerable) | special flagged |", "|---|---|---|---|---|"]
        subsets = {}
        for p in sorted({g["project"] for g in gold.values()}):
            subsets[f"project {p}"] = {i for i, g in gold.items() if g["project"] == p}
        for rt in ["foreign_article_no", "brand_designation", "brand_only", "free_text"]:
            subsets[f"route {rt}"] = {i for i, g in gold.items() if rt in g["route"]}
        subsets["or_equivalent"] = {i for i, g in gold.items() if g["or_equivalent"]}
        subsets["not or_equivalent"] = {i for i, g in gold.items() if not g["or_equivalent"]}
        subsets["join verified (code-joined)"] = {i for i, g in gold.items() if g["join"] == "verified"}
        for sname, ids in subsets.items():
            m = metrics(run, gold, cat, ids)
            L.append(f"| {sname} | {m['rows']} | {pct(m['line_acc'])} | {pct(m['top1'])} ({m['n_ans']}) | {pct(m['special_flagged'])} ({m['n_special']}) |")
        pts = coverage_curve(run, gold)
        L += ["", "Precision vs coverage (committed answers sorted by confidence):", "",
              "| coverage of all lines | precision |", "|---|---|"]
        for target in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
            near = [p for p in pts if p[0] >= target]
            if near:
                L.append(f"| {pct(near[0][0])} | {pct(near[0][1])} |")
        L += ["", f"Max coverage at ≥95 % precision: **{pct(best_coverage_at(pts, 0.95))}**; at ≥90 %: "
              f"{pct(best_coverage_at(pts, 0.90))}; at 100 %: {pct(best_coverage_at(pts, 1.0))}.", ""]

    llm_runs = {k: v for k, v in allm.items() if runs[k][0].get("parsed")}
    if llm_runs:
        best = max(llm_runs, key=lambda k: llm_runs[k]["line_acc"])
        m = llm_runs[best]
        L += ["## Headline", "",
              f"Best run by line accuracy: **{best}**. **{pct(m['auto_cov'])} of lines can be auto-accepted (green) "
              f"at {pct(m['auto_prec'])} precision**; overall line accuracy {pct(m['line_acc'])}; top-1 on rows whose "
              f"answer is in the catalog {pct(m['top1_in_catalog'])}; special-order rows flagged {pct(m['special_flagged'])}.", ""]
    (OUT / "report_final.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    with open(OUT / "report_final.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main(sys.argv[1:])
