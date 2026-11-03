"""OpenRouter client with an on-disk cache and per-call cost logging.

Cache key = sha256(model + payload). Spend is appended to out/costs.jsonl with the step
name; `spent()` sums it and every call refuses to run past BUDGET_STOP_USD.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

from glassmap.config import BUDGET_STOP_USD, CACHE, COSTS_LOG, OPENROUTER_BASE_URL, PRICES

_lock = threading.RLock()
_client = None
STEP = os.environ.get("GLASS_STEP", "adhoc")
# Every prompt sent is also logged (for the leakage test); only text we wrote, never keys.
PROMPT_LOG = CACHE / "prompts.jsonl"


class BudgetExceeded(RuntimeError):
    pass


def client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(base_url=OPENROUTER_BASE_URL, api_key=os.environ["OPENROUTER_API_KEY"], timeout=120)
    return _client


def spent() -> float:
    if not COSTS_LOG.exists():
        return 0.0
    return sum(json.loads(l)["usd"] for l in COSTS_LOG.read_text().splitlines() if l.strip())


def _log_cost(model: str, kind: str, usage: dict, usd: float):
    COSTS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(COSTS_LOG, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "step": STEP, "model": model,
                            "kind": kind, **usage, "usd": round(usd, 6)}) + "\n")


def _cache_path(key: str) -> Path:
    return CACHE / "llm" / key[:2] / f"{key}.json"


def _key(model: str, payload) -> str:
    return hashlib.sha256((model + json.dumps(payload, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def log_prompt(kind: str, text: str):
    if os.environ.get("GLASS_ANALYSIS"):  # S8 analysis prompts see gold by design; not pipeline prompts
        return
    PROMPT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(PROMPT_LOG, "a") as f:
        f.write(json.dumps({"step": STEP, "kind": kind, "text": text}, ensure_ascii=False) + "\n")


def chat(model: str, messages: list[dict], *, json_schema: dict | None = None, max_tokens: int = 2000,
         temperature: float | None = 0, reasoning: str | None = None) -> dict:
    """Returns {"content": str, "usage": {...}, "usd": float, "cached": bool, "latency_s": float}."""
    payload = {"messages": messages, "json_schema": json_schema, "max_tokens": max_tokens,
               "temperature": temperature, "reasoning": reasoning}
    key = _key(model, payload)
    p = _cache_path(key)
    for m in messages:
        log_prompt("chat", m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]))
    if p.exists():
        d = json.loads(p.read_text())
        d["cached"] = True
        return d
    if spent() > BUDGET_STOP_USD:
        raise BudgetExceeded(f"logged spend {spent():.2f} > {BUDGET_STOP_USD}")
    kw = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        kw["temperature"] = temperature
    if json_schema:
        kw["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": json_schema}}
    extra = {"usage": {"include": True}}
    if reasoning:
        extra["reasoning"] = {"effort": reasoning}
    t0 = time.time()
    for attempt in range(4):
        try:
            r = client().chat.completions.create(**kw, extra_body=extra)
            break
        except Exception as e:  # noqa: BLE001 - retry transient provider errors
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    dt = time.time() - t0
    u = r.usage
    usage = {"prompt_tokens": u.prompt_tokens, "completion_tokens": u.completion_tokens}
    pin, pout = PRICES.get(model, (0, 0))
    usd = getattr(u, "cost", None) or (u.prompt_tokens * pin + u.completion_tokens * pout)
    _log_cost(model, "chat", usage, usd)
    d = {"content": r.choices[0].message.content or "", "usage": usage, "usd": usd, "latency_s": dt}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False))
    d["cached"] = False
    return d


def chat_json(model: str, messages: list[dict], schema: dict, **kw) -> tuple[dict, dict]:
    d = chat(model, messages, json_schema=schema, **kw)
    txt = d["content"].strip()
    if txt.startswith("```"):
        txt = txt.strip("`").split("\n", 1)[1]
    return json.loads(txt), d


_emb_db = None


def _edb():
    global _emb_db
    if _emb_db is None:
        import sqlite3
        CACHE.mkdir(parents=True, exist_ok=True)
        _emb_db = sqlite3.connect(CACHE / "embed.sqlite", check_same_thread=False)
        _emb_db.execute("create table if not exists e (k text primary key, v blob)")
    return _emb_db


def embed(model: str, texts: list[str], batch: int = 256):
    """Embeddings (float32 numpy array, L2-normalised) with a per-text sqlite cache (float16)."""
    import numpy as np
    keys = [_key(model, {"embed": t}) for t in texts]
    out: list = [None] * len(texts)
    with _lock:
        db = _edb()
        for i, k in enumerate(keys):
            row = db.execute("select v from e where k=?", (k,)).fetchone()
            if row:
                out[i] = np.frombuffer(row[0], dtype=np.float16).astype(np.float32)
    todo = [i for i, v in enumerate(out) if v is None]
    for s in range(0, len(todo), batch):
        idx = todo[s:s + batch]
        if spent() > BUDGET_STOP_USD:
            raise BudgetExceeded(f"logged spend {spent():.2f}")
        r = client().embeddings.create(model=model, input=[texts[i] for i in idx])
        toks = r.usage.prompt_tokens if r.usage else 0
        _log_cost(model, "embed", {"prompt_tokens": toks, "completion_tokens": 0}, toks * PRICES[model][0])
        with _lock:
            for i, e in zip(idx, r.data):
                v = np.asarray(e.embedding, dtype=np.float32)
                v /= np.linalg.norm(v) or 1.0
                out[i] = v
                db.execute("insert or replace into e values (?,?)", (keys[i], v.astype(np.float16).tobytes()))
            db.commit()
    return np.vstack(out) if out else np.zeros((0, 0), dtype=np.float32)
