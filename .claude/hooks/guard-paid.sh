#!/usr/bin/env bash
# PreToolUse hook (Bash): force a human permission prompt for any shell command that
# could spend the team's shared credit, even in auto/accept modes. See takeoff/spend.py.
#
# Matches: the paid endpoints (OpenRouter, the BoM API, Document Intelligence analyze),
# the credit keys, the approval switch, and hello-world.sh (it calls a model).
input=$(cat)
if command -v jq >/dev/null; then
  cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
elif command -v python3 >/dev/null; then
  cmd=$(printf '%s' "$input" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("command",""))')
else
  # Can't read the command, so fail closed rather than let a paid call through.
  echo "guard-paid.sh needs jq or python3 to check commands for credit spend" >&2
  exit 2
fi
pattern='openrouter\.ai|takeoff\.2hero\.dev|ahl-docintel|documentintelligence|OPENROUTER_API_KEY|AHL_BOM_KEY|TAKEOFF_APPROVE_SPEND|hello-world\.sh'
if printf '%s' "$cmd" | grep -Eq "$pattern"; then
  hit=$(printf '%s' "$cmd" | grep -Eo "$pattern" | sort -u | paste -sd, -)
  reason="May spend shared team credit (matched: $hit). Approve only if the team agreed to this spend."
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"%s"}}\n' "$reason"
fi
exit 0
