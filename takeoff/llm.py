"""Thin wrapper around the Anthropic SDK used by triage and extraction.

Credentials resolve from ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / an
`ant auth login` profile. Building a client spends shared credit, so it goes
through the approval gate in `spend.py`. Without credentials or approval
`get_client()` returns None and the pipeline runs in *reference mode* (ground-truth sidecars), so the demo
never hard-fails on missing credentials.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from .spend import SpendNotApproved, approve

MODEL = os.environ.get("TAKEOFF_MODEL", "claude-opus-5-5")
T = TypeVar("T", bound=BaseModel)

_MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


def has_credentials() -> bool:
    """Whether a paid client could be built. Spends nothing and asks nothing."""
    if os.environ.get("TAKEOFF_OFFLINE") == "1":
        return False
    has_env = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    return has_env or (Path.home() / ".config" / "anthropic").exists()


def get_client(purpose: str = "model calls", log=print):
    """Return an Anthropic client, or None if there are no credentials or the
    spend was not approved (see takeoff.spend)."""
    if not has_credentials():
        return None
    try:
        approve("anthropic", purpose, detail=f"model {MODEL}")
    except SpendNotApproved as e:
        log(f"[spend] {e}; falling back to reference mode")
        return None
    try:
        import anthropic

        return anthropic.Anthropic()
    except Exception:  # noqa: BLE001 - any construction failure means "no credentials"
        return None


def image_block(path: str | Path) -> dict:
    p = Path(path)
    data = base64.standard_b64encode(p.read_bytes()).decode("utf-8")
    return {"type": "image", "source": {"type": "base64", "media_type": _MEDIA.get(p.suffix.lower(), "image/png"), "data": data}}


def structured_call(client, *, system: str, content: list[dict], output_model: type[T], effort: str = "high", max_tokens: int = 16000) -> T:
    """One structured-output vision call. Raises RuntimeError on a refusal."""
    response = client.messages.parse(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": content}],
        output_format=output_model,
        output_config={"effort": effort},
    )
    if response.stop_reason == "refusal":
        detail = getattr(response, "stop_details", None)
        raise RuntimeError(f"model refused request: {getattr(detail, 'category', None)}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("model output truncated (max_tokens); raise max_tokens")
    parsed = response.parsed_output
    if parsed is None:
        raise RuntimeError("no structured output returned")
    return parsed
