"""Local server for the review app: static files + the Ask chatbot endpoint.

  python -m glassmap.app_server [--port 8770] [--host 127.0.0.1]
  open http://127.0.0.1:8770/

Static: ui/* is served at the root (as on the hosted site), plus the project PDFs (project-*/**.pdf). POST /api/ask answers a
question grounded in (a) the selected tender line and its proposal, (b) a catalog search over the
7,847-article union for the question, and (c) the run's evaluation summary. The OpenRouter key stays
on the server (read from the environment); calls go through glassmap.llm (disk cache, cost log,
budget stop). Unauthenticated local prototype: use private port forwarding only.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from glassmap.config import MODEL_JUDGE, MODEL_MINI, ROOT

ALLOWED_MODELS = {"gpt-5.4-mini": MODEL_MINI, "gpt-5.4": MODEL_JUDGE}
MAX_BODY = 64 * 1024
_cat_lock = threading.Lock()
_cat = None
_rows = None

SYSTEM = """You are Ask, the assistant inside Ahlsell's catalog-mapping review desk. You help a sales
specialist check how tender requirements (from blueprints, room descriptions and specifications) map
to orderable Ahlsell articles.

Ground every answer in the CONTEXT below: the selected tender line and the system's proposal, the
catalog search results, and the evaluation summary. Rules:
- Cite article numbers exactly as they appear in the context, e.g. **295434**. Never invent an article
  number, E-nummer, RSK-nummer, price, stock status or attribute. If the context does not say, say so and
  suggest what to check.
- The catalog is Ahlsell's hardware-and-fittings range (beslag och inredning) plus an older article list,
  not the whole catalogue: an article you cannot find may still exist at Ahlsell. Say so when relevant.
- When the requirement names another brand and an own-brand (A-Collection / Basic) article fits, mention it.
- Keep it short: 2-6 sentences or a short list. Answer in the user's language (Swedish or English)."""


def catalog():
    global _cat
    with _cat_lock:
        if _cat is None:
            from glassmap.catalog import local
            _cat = local()
    return _cat


def rows_by_id():
    global _rows
    if _rows is None:
        txt = (ROOT / "ui" / "data.js").read_text(encoding="utf-8")
        data = json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))
        _rows = {r["id"]: r for r in data["rows"]}
        _rows["_summary"] = {"run": data["run"], "metrics": data["metrics"], "taxonomy": data.get("taxonomy", {})}
    return _rows


def catalog_hits(q: str, k: int = 8) -> list[dict]:
    cat = catalog()
    hits = {d["idx"]: d for d, _ in cat.keyword(q, top=k)}
    for tok in re.findall(r"\b[0-9A-Z]{0,3}\d{3,14}[A-Z]?\b", q.upper()):
        # article number, E-nummer ("E 1234567" / "E1234567"), RSK-nummer, GTIN or another industry number
        for t in {tok, tok[1:] if tok[:1] == "E" and tok[1:].isdigit() else tok}:
            for d in cat.get_by_number(t) + cat.token_hits(t)[:3]:
                hits[d["idx"]] = d
    try:
        from glassmap.config import EMBED_MODEL
        from glassmap.llm import embed
        for d, _ in cat.semantic(embed(EMBED_MODEL, [q])[0], top=k):
            hits.setdefault(d["idx"], d)
    except Exception:  # noqa: BLE001 - offline: keyword only
        pass
    return list(hits.values())[: 2 * k]


def doc_line(d: dict) -> str:
    """One catalog hit for the prompt: text, unit, then the export's identifiers when we have them."""
    ids = [f"brand {d['brand']}" if d.get("brand") else "", f"E-nr {d['e_number']}" if d.get("e_number") else "",
           f"RSK {d['rsk_number']}" if d.get("rsk_number") else "", d.get("category") or "",
           d.get("dimensions") or "", "own brand" if d.get("own_brand") else "",
           "in Ahlsell export" if d.get("in_products") else "article list only"]
    return f"  - {d['article_no']}: {d['name']} | {d['description']} | {d['unit']} [" + "; ".join(i for i in ids if i) + "]"


def line_context(r: dict) -> str:
    j = r["judge"]
    cands = "\n".join(f"  - {c['article_no']}: {c['name']} | {c.get('description') or ''} | {c.get('unit') or ''}"
                      + (" [own brand]" if c.get("own_brand") else "") for c in r["candidates"])
    attrs = []
    for e in j.get("evaluated") or []:
        attrs.append(f"  {e['role']} {e['article_no']}: " + "; ".join(
            f"{a['attribute']}={a['status']} ({a['catalog_evidence']})" for a in e["attributes"]))
    etim = ", ".join(f"{c['code']} {c['name']}" for c in r.get("etim", []))
    return (f"SELECTED LINE {r['id']} (project {r['project']}, {r['source_doc']} p.{r['source_page']}; {r['context']})\n"
            f"Requirement text: {r['requirement_text']}\n"
            f"Parsed: {json.dumps(r['parsed'], ensure_ascii=False)}\n"
            f"System decision: {j['decision']}, article {j.get('article_no')}, own-brand alternative "
            f"{j.get('own_brand_alternative')}, confidence {r['confidence'].get('score')} ({r['confidence'].get('band')})\n"
            f"System reasoning: {j.get('reasoning')}\nMissing info: {'; '.join(j.get('missing_info') or [])}\n"
            f"Attribute tables:\n" + "\n".join(attrs) + f"\nCandidates the system saw:\n{cands}\n"
            + (f"ETIM classes (bSDD): {etim}\n" if etim else ""))


def answer(payload: dict) -> dict:
    from glassmap import llm
    q = str(payload.get("question", "")).strip()[:2000]
    if not q:
        raise ValueError("empty question")
    model = ALLOWED_MODELS.get(payload.get("model") or "gpt-5.4-mini", MODEL_MINI)
    rows = rows_by_id()
    parts = []
    r = rows.get(payload.get("line_id") or "")
    if r and not str(payload.get("line_id", "")).startswith("_"):
        parts.append(line_context(r))
    hits = catalog_hits(q + (" " + r["requirement_text"] if r else ""))
    parts.append(f"CATALOG SEARCH (Ahlsell product export for hardware and fittings + AI Search index + ARTIKELLISTA, "
                 f"{len(catalog()):,} articles):\n" + "\n".join(doc_line(d) for d in hits))
    s = rows["_summary"]
    m = s["metrics"]
    parts.append(f"EVALUATION SUMMARY (run {s['run']}): line accuracy {m.get('line_acc')}, auto-accept coverage "
                 f"{m.get('auto_cov')} at precision {m.get('auto_prec')}, special orders flagged {m.get('special_flagged')}; "
                 f"failure causes {json.dumps(s.get('taxonomy', {}).get('labels', {}))}.")
    msgs = [{"role": "system", "content": SYSTEM + "\n\nCONTEXT\n" + "\n\n".join(parts)}]
    for h in (payload.get("history") or [])[-6:]:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:4000]})
    msgs.append({"role": "user", "content": q})
    os.environ.setdefault("GLASS_STEP", "ASK")
    d = llm.chat(model, msgs, max_tokens=1200, temperature=None)
    text = d["content"].strip()
    known = {c["article_no"] for c in (r["candidates"] if r else [])} | {h["article_no"] for h in hits}
    cited = [a for a in dict.fromkeys(re.findall(r"\b[0-9A-ZÄ]{5,11}\b", text)) if a in known]
    return {"answer": text, "model": model.split("/")[-1], "usd": round(d.get("usd", 0), 5), "cached": d.get("cached", False),
            "cited": [{"article_no": h["article_no"], "name": h["name"], "description": h["description"],
                       "brand": h.get("brand", ""), "product_url": h.get("product_url", "")}
                      for h in hits if h["article_no"] in cited]}


class Handler(BaseHTTPRequestHandler):
    server_version = "glassmap/0.1"

    def log_message(self, fmt, *args):  # keep the console quiet, no document content in logs
        pass

    def _authorized(self) -> bool:
        """Optional HTTP Basic auth: set GLASS_BASIC_AUTH="user:password" (used for the Azure deployment).
        /api/health stays open for the platform's health probe."""
        want = os.environ.get("GLASS_BASIC_AUTH")
        if not want or urlparse(self.path).path == "/api/health":
            return True
        got = self.headers.get("Authorization", "")
        if got.startswith("Basic "):
            try:
                if hmac.compare_digest(base64.b64decode(got[6:]).decode("utf-8"), want):
                    return True
            except Exception:  # noqa: BLE001 - malformed header
                pass
        body = b"Login required"
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Glass catalog desk", charset="UTF-8"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return False

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._authorized():
            return
        path = unquote(urlparse(self.path).path)
        if path == "/ui" or path.startswith("/ui/"):          # the app lives at the root, like the hosted site
            self.send_response(301)
            self.send_header("Location", "/" + path[4:])
            self.end_headers()
            return
        if path == "/api/health":
            return self._json(200, {"status": "ok"})
        if path.endswith("/"):
            path += "index.html"
        rel = path.lstrip("/")
        ui_root = (ROOT / "ui").resolve()
        if rel.startswith("project-") and rel.lower().endswith(".pdf"):
            target, base = (ROOT / rel).resolve(), ROOT.resolve()
        else:
            target, base = (ui_root / rel).resolve(), ui_root
        ok = target.is_file() and str(target).startswith(str(base) + os.sep)
        if not ok:
            return self._json(404, {"error": "not found"})
        data = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self._authorized():
            return
        if urlparse(self.path).path != "/api/ask":
            return self._json(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._json(400, {"error": "body missing or too large"})
        try:
            payload = json.loads(self.rfile.read(n))
            return self._json(200, answer(payload))
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            return self._json(502, {"error": f"{type(e).__name__}: {str(e)[:200]}"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8770)))
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    threading.Thread(target=catalog, daemon=True).start()  # warm the catalog in the background
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Serving on http://{a.host}:{a.port}/  (Ctrl-C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
