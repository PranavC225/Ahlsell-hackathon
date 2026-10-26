"""takeoff command line.

  takeoff gen   [out_dir]                 generate the synthetic sample package
  takeoff run   <package_dir> [-o out]    run the pipeline, write bom.json (+ csv, erp json)
  takeoff eval  <package_dir>             score extraction vs ground truth
  takeoff serve [--port 8000]             start the review UI
  takeoff map   <project_dir> [-o out]    catalog mapping on a real project pack (challenge 4)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def cmd_gen(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools-mvp"))
    import gen_sample  # noqa: WPS433

    sys.argv = ["gen_sample.py"] + ([args.out] if args.out else [])
    gen_sample.main()


def cmd_run(args):
    from .bom import to_csv, to_erp_order
    from .pipeline import bom_summary, run_package, save_bom

    bom = run_package(args.package, offline=args.offline)
    out = Path(args.out or Path(args.package) / "out")
    out.mkdir(parents=True, exist_ok=True)
    save_bom(bom, out / "bom.json")
    (out / "bom.csv").write_text(to_csv(bom))
    (out / "erp_order.json").write_text(json.dumps(to_erp_order(bom), indent=1, ensure_ascii=False))
    print(json.dumps(bom_summary(bom), indent=1, ensure_ascii=False))
    print(f"wrote {out / 'bom.json'}, {out / 'bom.csv'}, {out / 'erp_order.json'}")


def cmd_eval(args):
    from .extract import truth_path
    from .pipeline import run_package

    bom = run_package(args.package, offline=args.offline, log=lambda *_: None)
    from .evaluate import score_page

    pages = {p.page_id: p for p in bom.pages}
    cals = {c.page_id: c for c in bom.calibrations}
    for ex in bom.extractions:
        tp = truth_path(pages[ex.page_id])
        if not tp.exists():
            print(f"{ex.page_id}: no ground truth")
            continue
        s = score_page(ex, cals[ex.page_id], tp)
        print(json.dumps(s.model_dump(), indent=1))


def cmd_map(args):
    from .mapping import Catalog, evaluate, map_requirements
    from .report import write_outputs
    from .requirements import read_pts_sheets, read_room_description_types

    project = Path(args.project)
    reqs = []
    if (project / "drawings").exists():
        reqs += read_pts_sheets(project)
    if (project / "rumsbeskrivning.pdf").exists():
        reqs += read_room_description_types(project)
    if not reqs:
        sys.exit(f"no requirements found in {project}: expected A-46-4-*.pdf under drawings/ or a rumsbeskrivning.pdf")
    if not args.all:
        reqs = [r for r in reqs if r.in_scope]
    catalog = Catalog()
    print(f"[map] {project.name}: {len(reqs)} requirements, catalog of {len(catalog)} articles")
    mappings = map_requirements(reqs, catalog)
    if args.llm:
        from .llm_rerank import rerank

        n = rerank(mappings)
        print(f"[llm] {n} paid calls")
    ev = None
    quote = project / "reference-quote.csv"
    if quote.exists():
        ev = evaluate(mappings, quote)
        found = ev["codes_found_in_documents"]
        print(f"[eval] {found} of the quote's {ev['quoted_codes']} codes were found in the documents; for {ev['hit_at_1']} of those the specialist's article is our first proposal, for {ev['hit_at_3']} it is within the first three")
        if ev["not_in_documents"]:
            print(f"[eval] not in the documents (quote refers to material outside the pack): {', '.join(ev['not_in_documents'])}")
    counts = {}
    for m in mappings:
        counts[m.label] = counts.get(m.label, 0) + 1
    print("[map] verdicts:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))
    paths = write_outputs(mappings, args.out or project / "out", f"Catalog mapping: {project.name}", ev)
    print("wrote", ", ".join(str(p) for p in paths.values()))


def cmd_serve(args):
    import uvicorn

    uvicorn.run("app.server:app", host=args.host, port=args.port, reload=False)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="takeoff", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("out", nargs="?")
    g.set_defaults(fn=cmd_gen)
    r = sub.add_parser("run")
    r.add_argument("package")
    r.add_argument("-o", "--out")
    r.add_argument("--offline", action="store_true", help="force reference mode even if credentials exist")
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("eval")
    e.add_argument("package")
    e.add_argument("--offline", action="store_true")
    e.set_defaults(fn=cmd_eval)
    m = sub.add_parser("map")
    m.add_argument("project")
    m.add_argument("-o", "--out")
    m.add_argument("--all", action="store_true", help="also map codes outside the sakvaror scope")
    m.add_argument("--llm", action="store_true", help="second opinion from a language model on unsure mappings (spends credit; asks first)")
    m.set_defaults(fn=cmd_map)
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(fn=cmd_serve)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
