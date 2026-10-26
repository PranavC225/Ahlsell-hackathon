"""Credit guardrail: every action that spends shared team credit needs a human yes.

The team shares one budget (OpenRouter models, the BoM API), so nothing in this
package may build a paid client or send a paid request without passing
`approve()` first. Approval is given either

* interactively: the terminal shows what will be spent and you type `yes`, or
* for one non-interactive run: `TAKEOFF_APPROVE_SPEND=yes takeoff ...`
  (set it per command, never `export` it - an exported approval silently
  approves everything that follows in that shell).

Without either, `approve()` raises SpendNotApproved. Every decision, approved
or refused, is appended to the ledger (`.takeoff/spend-ledger.jsonl`, override
with TAKEOFF_LEDGER) so the team can see who spent what and why.
"""

from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

APPROVE_ENV = "TAKEOFF_APPROVE_SPEND"
DEFAULT_LEDGER = Path(__file__).resolve().parent.parent / ".takeoff" / "spend-ledger.jsonl"


class SpendNotApproved(RuntimeError):
    pass


def ledger_path() -> Path:
    return Path(os.environ.get("TAKEOFF_LEDGER") or DEFAULT_LEDGER)


def _who() -> str:
    try:
        name = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001 - attribution is best effort
        name = ""
    return name or getpass.getuser()


def record(event: dict) -> None:
    """Append one event to the spend ledger."""
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "who": _who(), **event}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def approve(service: str, purpose: str, estimate_usd: float | None = None, detail: str = "") -> None:
    """Block until a human approves spending credit on `service`, or raise SpendNotApproved."""
    estimate = "unknown" if estimate_usd is None else f"~${estimate_usd:.2f}"
    base = {"service": service, "purpose": purpose, "estimate_usd": estimate_usd, "detail": detail}

    if os.environ.get(APPROVE_ENV, "").strip().lower() == "yes":
        record({**base, "decision": "approved", "via": f"{APPROVE_ENV}=yes"})
        return

    if sys.stdin.isatty() and sys.stdout.isatty():
        print("\n=== This action spends shared team credit ===", file=sys.stderr)
        print(f"  service : {service}\n  purpose : {purpose}\n  estimate: {estimate}", file=sys.stderr)
        if detail:
            print(f"  detail  : {detail}", file=sys.stderr)
        answer = input("Type 'yes' to approve: ").strip().lower()
        if answer == "yes":
            record({**base, "decision": "approved", "via": "interactive"})
            return
        record({**base, "decision": "refused", "via": "interactive"})
        raise SpendNotApproved(f"spend on {service} refused at the prompt")

    record({**base, "decision": "refused", "via": "non-interactive"})
    raise SpendNotApproved(
        f"spending credit on {service} ({purpose}) needs approval: run it in a terminal and answer the prompt, "
        f"or prefix this one command with {APPROVE_ENV}=yes"
    )
