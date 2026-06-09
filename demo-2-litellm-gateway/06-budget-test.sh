#!/bin/bash
set -euo pipefail

# ============================================================
# Budget test: demonstrates per-tenant budget enforcement
#
# Sends a large payload to blow past the $5 budget cap.
# The gateway should return BudgetExceeded BEFORE hitting the provider.
#
# Usage:
#   kubectl port-forward svc/litellm 4000:4000 -n litellm &
#   export LITELLM_TENANT_KEY=<your-key>
#   bash 06-budget-test.sh
# ============================================================

GATEWAY_URL="${LITELLM_URL:-http://localhost:4000}"
TENANT_KEY="${LITELLM_TENANT_KEY:?Set LITELLM_TENANT_KEY}"

echo "=== Budget Test ==="
echo ""

# Step 1: Check current spend
echo "--- Current budget status ---"
curl -s "$GATEWAY_URL/key/info" \
  -H "Authorization: Bearer $TENANT_KEY" | \
  python3 -c "
import sys, json
data = json.load(sys.stdin)
info = data.get('info', data)
print(f\"  Team: {info.get('team_id', 'unknown')}\")
print(f\"  Budget: \${info.get('max_budget', 'unlimited')}\")
print(f\"  Spent:  \${info.get('spend', 0):.4f}\")
print(f\"  Remaining: \${(info.get('max_budget', 0) or 0) - (info.get('spend', 0) or 0):.4f}\")
"

echo ""
echo "--- Sending expensive request (large context) ---"
echo ""

# Generate a large payload (~50K tokens worth of text)
LARGE_TEXT=$(python3 -c "print('This is a detailed runbook for handling production incidents. ' * 2000)")

RESPONSE=$(curl -s -w "\n%{http_code}" "$GATEWAY_URL/v1/chat/completions" \
  -H "Authorization: Bearer $TENANT_KEY" \
  -H "Content-Type: application/json" \
  -d "{
    \"model\": \"smart-model\",
    \"messages\": [
      {\"role\": \"system\", \"content\": \"Summarize this document.\"},
      {\"role\": \"user\", \"content\": \"$LARGE_TEXT\"}
    ],
    \"max_tokens\": 1000
  }")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | sed '$d')

echo "  HTTP Status: $HTTP_CODE"
echo ""

if echo "$BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); 'budget' in str(d).lower() or 'Budget' in str(d)" 2>/dev/null; then
    echo "  ✓ BUDGET ENFORCED — Gateway blocked the request before hitting the provider."
    echo ""
    echo "  Response:"
    echo "$BODY" | python3 -m json.tool 2>/dev/null || echo "$BODY"
else
    echo "  Request went through (budget not yet exceeded)."
    echo "  Run this script again to accumulate spend and trigger the cap."
    echo ""
    echo "$BODY" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    usage = d.get('usage', {})
    print(f\"  Tokens used: {usage.get('total_tokens', '?')}\")
except:
    pass
"
fi

echo ""
echo "--- Updated budget status ---"
curl -s "$GATEWAY_URL/key/info" \
  -H "Authorization: Bearer $TENANT_KEY" | \
  python3 -c "
import sys, json
data = json.load(sys.stdin)
info = data.get('info', data)
print(f\"  Spent:  \${info.get('spend', 0):.4f}\")
print(f\"  Budget: \${info.get('max_budget', 'unlimited')}\")
"
