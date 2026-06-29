#!/usr/bin/env bash
#
# Repeatedly run the agent loop with team-beta's key until BudgetExceeded.
#
# Usage: ./budget_bust.sh <team-beta-virtual-key>
#
# This script runs the agent loop in a loop until the gateway returns
# a BudgetExceeded error (HTTP 429), demonstrating budget enforcement.

set -euo pipefail

if [ -z "${1:-}" ]; then
  echo "Usage: ./budget_bust.sh <team-beta-virtual-key>"
  echo ""
  echo "Get the key from: ./create_keys.sh"
  exit 1
fi

LITELLM_URL="${LITELLM_URL:-http://localhost:4000/v1}"
TENANT_KEY="$1"
ROUND=1

echo "═══════════════════════════════════════════════════════"
echo " Budget Bust Demo"
echo " Key: ${TENANT_KEY:0:16}..."
echo " Running agent loop repeatedly until BudgetExceeded..."
echo "═══════════════════════════════════════════════════════"
echo ""

while true; do
  echo ""
  echo "━━━ Round ${ROUND} ━━━"
  echo ""

  # Run a single request to check if budget is exhausted
  RESPONSE=$(curl -s -w "\n%{http_code}" -X POST "${LITELLM_URL%/v1}/chat/completions" \
    -H "Authorization: Bearer ${TENANT_KEY}" \
    -H "Content-Type: application/json" \
    -d '{
      "model": "smart-model",
      "messages": [
        {"role": "system", "content": "You are a DevOps ticket management agent. Analyze the ticket and provide severity, summary, and action items."},
        {"role": "user", "content": "Pod crashloopbackoff in payments service, prod-east cluster. 5 pods affected. Started 10 minutes ago. No recent deployments. Connection pool exhaustion suspected based on similar incident JIRA-4521 from last week. Payments team on-call is Yossi. Current p99 latency is 3200ms against SLO of 200ms."}
      ],
      "max_tokens": 500,
      "temperature": 0.3,
      "metadata": {"session_id": "budget-bust-demo", "round": '"${ROUND}"'}
    }')

  HTTP_CODE=$(echo "$RESPONSE" | tail -1)
  BODY=$(echo "$RESPONSE" | sed '$d')

  if [ "$HTTP_CODE" = "429" ] || echo "$BODY" | grep -qi "budget"; then
    echo ""
    echo "═══════════════════════════════════════════════════════"
    echo " BUDGET EXCEEDED! (Round ${ROUND})"
    echo "═══════════════════════════════════════════════════════"
    echo ""
    echo " Response code: ${HTTP_CODE}"
    echo " Body: ${BODY:0:200}"
    echo ""
    echo " The gateway blocked this request BEFORE it reached"
    echo " the provider. Total damage: the key's daily budget,"
    echo " not your entire account."
    echo "═══════════════════════════════════════════════════════"
    break
  fi

  # Show brief status
  TOKENS=$(echo "$BODY" | python3 -c "import sys,json; u=json.load(sys.stdin).get('usage',{}); print(f'input={u.get(\"prompt_tokens\",\"?\")}, output={u.get(\"completion_tokens\",\"?\")}')" 2>/dev/null || echo "unknown")
  echo "  Status: ${HTTP_CODE} | Tokens: ${TOKENS}"

  ROUND=$((ROUND + 1))
  sleep 2
done
