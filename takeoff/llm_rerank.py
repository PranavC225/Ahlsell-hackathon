"""Optional second opinion from a language model on the hard mappings.

For each requirement the deterministic matcher is unsure about (label weak,
plausible or equivalent), the model gets the spec and the top candidates and
answers: which one, is it an equivalent or an exact match, and why. It never
sees the whole catalog, so it can only pick among articles that exist.

Calls go to the hackathon's OpenRouter key (OPENROUTER_API_KEY) and spend the
team's shared credit, so every run passes `spend.approve()` first, and every
response is cached on disk by request hash so a re-run is free.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path

from .mapping import Mapping
from .spend import approve

MODEL = os.environ.get("TAKEOFF_LLM_MODEL", "openai/gpt-5.4-mini")
BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
CACHE = Path(__file__).resolve().parent.parent / ".takeoff" / "llm-cache"
UNSURE = {"weak", "plausible", "equivalent"}

SYSTEM = (
    "You are a senior estimator at Ahlsell, a Nordic wholesaler of architectural hardware (sakvaror). "
    "An architect's specification is given, with candidate Ahlsell articles. Pick the article a specialist would quote, "
    "or say none fits. Judge function, dimensions, material/colour and compatibility, not category alone. "
    "If the specified brand differs from the candidate's, it is an 'equivalent' and must preserve those hard attributes. "
    "Answer in JSON: {\"article_no\": str|null, \"verdict\": \"exact\"|\"equivalent\"|\"none\", \"confidence\": 0-1, \"reason\": str (Swedish or English, one or two sentences)}"
)


def _prompt(m: Mapping) -> str:
    cands = [m.chosen, *m.alternatives] if m.chosen else m.alternatives
    lines = [f"Specification ({m.code}): {m.spec}", f"Or-equivalent allowed: {m.or_equivalent}", "Candidates:"]
    for c in cands:
        lines.append(f"- {c.article_no}: {c.name} [unit {c.unit}]" + (" (special order)" if c.non_stock else ""))
    return "\n".join(lines)


def _call(prompt: str, max_tokens: int = 300) -> dict:
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens, "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{BASE_URL}/chat/completions", data=body, headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    out = json.loads(data["choices"][0]["message"]["content"])
    out["usage"] = data.get("usage")
    out["model"] = data.get("model", MODEL)
    return out


def rerank(mappings: list[Mapping], only_unsure: bool = True, log=print) -> int:
    """Attach an `llm` verdict to each (unsure) mapping. Returns the number of paid calls made."""
    todo = [m for m in mappings if m.chosen and (not only_unsure or m.label in UNSURE)]
    CACHE.mkdir(parents=True, exist_ok=True)
    pending = []
    for m in todo:
        p = _prompt(m)
        key = hashlib.sha256((MODEL + p).encode()).hexdigest()[:24]
        f = CACHE / f"{key}.json"
        if f.exists():
            m.llm = json.loads(f.read_text())
        else:
            pending.append((m, p, f))
    if not pending:
        return 0
    if not os.environ.get("OPENROUTER_API_KEY"):
        log(f"[llm] {len(pending)} mappings would be sent to {MODEL}, but OPENROUTER_API_KEY is not set; skipping")
        return 0
    approve("openrouter", f"LLM second opinion on {len(pending)} catalog mappings", estimate_usd=0.002 * len(pending), detail=f"model {MODEL}, ~600 tokens each")
    for m, p, f in pending:
        try:
            m.llm = _call(p)
        except Exception as e:  # noqa: BLE001 - one bad call must not lose the run
            m.llm = {"error": str(e)}
            log(f"[llm] {m.code}: {e}")
            continue
        f.write_text(json.dumps(m.llm, ensure_ascii=False))
    return len(pending)
