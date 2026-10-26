"""Review & sign-off API for the blueprint-to-BOM pipeline.

GET  /                                  review UI
GET  /api/packages                      packages under data/packages
POST /api/analyze/{pkg}                 run the pipeline, persist out/bom.json
GET  /api/bom/{pkg}                     full BOM (extractions, lines, evidence)
POST /api/bom/{pkg}/lines/{line}        {"status": "approved"|"rejected"|"pending"}
GET  /api/page/{pkg}/{page_id}          sheet image
GET  /api/export/{pkg}.csv|.json        order export (?approved_only=1)
POST /api/upload                        multipart files -> new package
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from takeoff.bom import to_csv, to_erp_order
from takeoff.llm import has_credentials
from takeoff.models import BOM
from takeoff.pipeline import bom_summary, load_bom, run_package, save_bom

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ROOT / "data" / "packages"
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="TakeOff - blueprint to BOM")
_cache: dict[str, BOM] = {}


def _pkg_dir(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise HTTPException(400, "bad package name")
    d = PACKAGES / name
    if not d.is_dir():
        raise HTTPException(404, f"package {name} not found")
    return d


def _bom(name: str) -> BOM:
    if name not in _cache:
        f = _pkg_dir(name) / "out" / "bom.json"
        if not f.exists():
            raise HTTPException(404, "not analysed yet")
        _cache[name] = load_bom(f)
    return _cache[name]


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text()


@app.get("/api/packages")
def packages():
    out = []
    for d in sorted(p for p in PACKAGES.iterdir() if p.is_dir()):
        meta = {}
        if (d / "package.json").exists():
            meta = json.loads((d / "package.json").read_text())
        out.append({"name": d.name, "project": meta.get("project", d.name), "analysed": (d / "out" / "bom.json").exists(), "synthetic": meta.get("synthetic", False)})
    return {"packages": out, "mode": "claude" if has_credentials() else "reference"}


@app.post("/api/analyze/{name}")
def analyze(name: str, offline: bool = False):
    d = _pkg_dir(name)
    log: list[str] = []
    try:
        bom = run_package(d, offline=offline, log=lambda *a: log.append(" ".join(str(x) for x in a)))
    except FileNotFoundError as e:
        raise HTTPException(422, str(e)) from e
    save_bom(bom, d / "out" / "bom.json")
    _cache[name] = bom
    return {"summary": bom_summary(bom), "log": log}


@app.get("/api/bom/{name}")
def get_bom(name: str):
    return JSONResponse(content=json.loads(_bom(name).model_dump_json()))


class StatusUpdate(BaseModel):
    status: str


@app.post("/api/bom/{name}/lines/{line_id}")
def set_status(name: str, line_id: str, body: StatusUpdate):
    if body.status not in ("pending", "approved", "rejected"):
        raise HTTPException(400, "bad status")
    bom = _bom(name)
    line = next((l for l in bom.lines if l.line_id == line_id), None)
    if line is None:
        raise HTTPException(404, "line not found")
    line.status = body.status
    save_bom(bom, _pkg_dir(name) / "out" / "bom.json")
    return {"line_id": line_id, "status": line.status, "approved_total": round(sum(l.total_sek or 0 for l in bom.lines if l.status == "approved"), 2)}


@app.get("/api/page/{name}/{page_id}")
def page_image(name: str, page_id: str):
    bom = _bom(name)
    page = next((p for p in bom.pages if p.page_id == page_id and p.kind == "image"), None)
    if page is None:
        raise HTTPException(404, "page not found")
    return FileResponse(page.path)


@app.get("/api/export/{name}.csv")
def export_csv(name: str, approved_only: bool = False):
    return PlainTextResponse(to_csv(_bom(name), approved_only), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}-bom.csv"'})


@app.get("/api/export/{name}.json")
def export_json(name: str, approved_only: bool = False):
    return to_erp_order(_bom(name), approved_only)


@app.post("/api/upload")
async def upload(files: list[UploadFile], project: str = "uploaded"):
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", project.strip()).strip("-") or "uploaded"
    d = PACKAGES / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    names = []
    for f in files:
        fn = Path(f.filename or "file").name
        if not re.fullmatch(r"[A-Za-z0-9._ -]+\.(png|jpg|jpeg|webp|txt)", fn, re.I):
            continue
        (d / fn).write_bytes(await f.read())
        names.append(fn)
    (d / "package.json").write_text(json.dumps({"project": project, "files": names, "synthetic": False}, ensure_ascii=False))
    return {"name": name, "files": names, "note": None if has_credentials() else "no API credentials: uploaded packages without ground-truth sidecars cannot be analysed in reference mode"}


app.mount("/static", StaticFiles(directory=STATIC), name="static")
