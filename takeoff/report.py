"""Write the catalog-mapping result as JSON, CSV and a self-contained HTML page a
specialist can read: one row per requirement, the proposed article, why, the
alternatives with their differences, where it was read from, and the reference
quote's answer where one exists."""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path

from .mapping import Mapping

LABEL_TEXT = {
    "number": "model number match",
    "attributes": "attributes match",
    "equivalent": "equivalent (other brand)",
    "plausible": "plausible",
    "weak": "weak, check",
    "none": "no proposal, specialist",
    "out-of-scope": "not sakvaror",
}


def to_csv(mappings: list[Mapping]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["code", "specification", "label", "confidence", "article_no", "article", "unit", "reasons", "conflicts", "alternatives", "sources", "note"])
    for m in mappings:
        c = m.chosen
        w.writerow([m.code, m.spec, m.label, m.confidence, c.article_no if c else "", c.name if c else "", c.unit if c else "",
                    "; ".join(c.reasons) if c else "", "; ".join(c.conflicts) if c else "",
                    " | ".join(f"{a.article_no} {a.name}" for a in m.alternatives[:3]),
                    "; ".join(f"{Path(s['file']).name} p{s['page']}" for s in m.sources), m.note])
    return buf.getvalue()


def to_html(mappings: list[Mapping], title: str, evaluation: dict | None = None) -> str:
    e = html.escape
    quote_by_code: dict[str, list[dict]] = {}
    if evaluation:
        for l in evaluation["lines"]:
            quote_by_code[l["code"]] = l
    counts: dict[str, int] = {}
    for m in mappings:
        counts[m.label] = counts.get(m.label, 0) + 1

    rows = []
    for m in mappings:
        c = m.chosen
        q = quote_by_code.get(m.code)
        srcs = {}
        for s in m.sources:
            srcs.setdefault(Path(s["file"]).name, set()).add(s["page"])
        src_txt = ", ".join(f"{f}" + (f" p{'/'.join(map(str, sorted(p)))}" if p != {1} else "") for f, p in sorted(srcs.items()))
        alts = "".join(f"<li><b>{e(a.article_no)}</b> {e(a.name)} <span class=score>{a.score}</span>"
                       + (f"<br><span class=conf>{e('; '.join(a.conflicts))}</span>" if a.conflicts else "") + "</li>" for a in m.alternatives[:3])
        comps = "".join(f"<li>+ <b>{e(x.article_no)}</b> {e(x.name)}: {e(x.reasons[0])}</li>" for x in m.companions)
        quote_txt = ""
        if q:
            marks = "✓" if q["hit1"] else ("~ (in top 3)" if q["hit3"] else "✗")
            quote_txt = "<br>".join(f"{e(a or 'special order')}: {e(d)}" for a, d in zip(q["quoted_articles"] or [""] * len(q["quoted_descriptions"]), q["quoted_descriptions"]))
            quote_txt = f"<div class=mark>{marks}</div>{quote_txt}"
        llm = ""
        if m.llm and "error" not in m.llm:
            llm = f"<div class=llm>LLM ({e(str(m.llm.get('model', '')))}): <b>{e(str(m.llm.get('article_no')))}</b> {e(str(m.llm.get('verdict')))} {m.llm.get('confidence', '')}<br>{e(str(m.llm.get('reason', '')))}</div>"
        rows.append(f"""<tr class="{e(m.label)}">
<td class=code>{e(m.code)}<div class=src>{e(src_txt)}</div></td>
<td class=spec>{e(m.spec)}{'<div class=note>' + e(m.scope_note) + '</div>' if m.scope_note else ''}</td>
<td class=label><span class="pill {e(m.label)}">{e(LABEL_TEXT.get(m.label, m.label))}</span><div class=confv>{m.confidence:.2f}</div></td>
<td class=art>{('<b>' + e(c.article_no) + '</b> ' + e(c.name) + ' <span class=unit>' + e(c.unit) + '</span>') if c else '<i>' + e(m.note) + '</i>'}
{('<ul class=why>' + ''.join('<li>' + e(r) + '</li>' for r in c.reasons) + ''.join('<li class=conf>' + e(x) + '</li>' for x in c.conflicts) + '</ul>') if c else ''}
{('<div class=note>' + e(m.note) + '</div>') if c and m.note else ''}{llm}
{('<ul class=comp>' + comps + '</ul>') if comps else ''}</td>
<td class=alts><ul>{alts}</ul></td>
<td class=quote>{quote_txt}</td></tr>""")

    summary = " · ".join(f"{LABEL_TEXT.get(k, k)}: <b>{v}</b>" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    ev = ""
    if evaluation:
        found = evaluation["codes_found_in_documents"]
        ev = (f"<p class=eval>Against the specialist's quote: {found} of its {evaluation['quoted_codes']} codes were found in the documents. For <b>{evaluation['hit_at_1']}</b> of those the specialist's article is our first proposal, "
              f"for <b>{evaluation['hit_at_3']}</b> it is within the first three."
              + (f" Not in the documents: {e(', '.join(evaluation['not_in_documents']))}." if evaluation.get("not_in_documents") else "") + "</p>")
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><title>{e(title)}</title>
<style>
body{{font:14px/1.4 system-ui,sans-serif;margin:24px;color:#222}} h1{{font-size:20px;margin:0 0 4px}} .sum{{color:#555;margin:0 0 12px}}
table{{border-collapse:collapse;width:100%}} th,td{{border-top:1px solid #ddd;padding:8px 6px;vertical-align:top;text-align:left}} th{{background:#f4f4f4;position:sticky;top:0}}
td.code{{white-space:nowrap;font-weight:600}} .src{{font-weight:400;color:#777;font-size:11px;white-space:normal;max-width:180px}}
td.spec{{max-width:360px}} .note{{color:#8a5a00;font-size:12px;margin-top:4px}} .unit{{color:#777;font-size:11px}}
ul{{margin:4px 0 0 16px;padding:0}} .why li{{font-size:12px;color:#444}} .conf{{color:#b00020}} .score{{color:#999;font-size:11px}} .alts li{{font-size:12px}}
.pill{{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;color:#fff;background:#999}}
.pill.number{{background:#1b7f3b}} .pill.attributes{{background:#2e8b57}} .pill.equivalent{{background:#2b6cb0}} .pill.plausible{{background:#b8860b}} .pill.weak{{background:#c0392b}} .pill.none{{background:#666}} .pill.out-of-scope{{background:#aaa}}
.confv{{font-size:11px;color:#777;margin-top:2px}} tr.out-of-scope td{{color:#999}} td.quote{{font-size:12px;max-width:260px}} .mark{{font-weight:700}} .eval{{background:#eef6ee;padding:8px 10px;border-radius:6px}}
.llm{{background:#f0f4ff;padding:4px 6px;margin-top:4px;font-size:12px;border-radius:4px}} .comp li{{font-size:12px;color:#1b7f3b}}
</style></head><body>
<h1>{e(title)}</h1><p class=sum>{len(mappings)} requirements · {summary}</p>{ev}
<table><thead><tr><th>Code / read from</th><th>Specification as written</th><th>Verdict</th><th>Proposed Ahlsell article and why</th><th>Alternatives</th><th>Specialist's quote</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p class=sum>Verdicts: <b>model number</b>: the supplier's model number from the spec appears in the catalog text · <b>attributes</b>: type plus size/length/hooks agree, nothing conflicts · <b>equivalent</b>: right product, other brand (the "eller likvärdigt" case) · <b>plausible</b>: type and finish agree, nothing to confirm size · <b>weak</b>: look at it · <b>no proposal</b>: the matcher does not know this product type and says so.</p>
</body></html>"""


def write_outputs(mappings: list[Mapping], out_dir: str | Path, title: str, evaluation: dict | None = None) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": out / "mapping.json",
        "csv": out / "mapping.csv",
        "html": out / "mapping.html",
    }
    paths["json"].write_text(json.dumps({"mappings": [m.model_dump() for m in mappings], "evaluation": evaluation}, ensure_ascii=False, indent=1), encoding="utf-8")
    paths["csv"].write_text(to_csv(mappings), encoding="utf-8")
    paths["html"].write_text(to_html(mappings, title, evaluation), encoding="utf-8")
    return paths
