"""takeoff command line.

  takeoff gen   [out_dir]                 generate the synthetic sample package
  takeoff run   <package_dir> [-o out]    run the pipeline, write bom.json (+ csv, erp json)
  takeoff eval  <package_dir>             score extraction vs ground truth
  takeoff serve [--port 8000]             start the review UI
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
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(fn=cmd_serve)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
