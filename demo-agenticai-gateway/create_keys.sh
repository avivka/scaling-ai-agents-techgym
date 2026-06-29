#!/usr/bin/env bash
#
# Create virtual keys with budget limits for the AI Gateway demo.
#
# Usage: ./create_keys.sh
#
# Prerequisites: LiteLLM must be running (make up).

set -euo pipefail

LITELLM_URL="${LITELLM_URL:-http://localhost:4000}"
MASTER_KEY="${LITELLM_MASTER_KEY:-sk-master-key}"

echo "═══════════════════════════════════════════════════════"
echo " Creating virtual keys on ${LITELLM_URL}"
echo "═══════════════════════════════════════════════════════"
echo ""

# ─── Team Alpha: generous budget ─────────────────────────
echo "Creating key: team-alpha (\$50/day, 10K TPM, 100 RPM)..."
ALPHA_RESPONSE=$(curl -s -X POST "${LITELLM_URL}/key/generate" \
  -H "Authorization: Bearer ${MASTER_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "team-alpha",
    "max_budget": 50,
    "budget_duration": "1d",
    "tpm_limit": 10000,
    "rpm_limit": 100,
    "models": ["smart-model"],
    "metadata": {"team": "alpha", "environment": "demo"}
  }')

ALPHA_KEY=$(echo "$ALPHA_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null || echo "ERROR")
echo "  Key: ${ALPHA_KEY}"
echo ""

# ─── Team Beta: tight budget (for budget-bust demo) ─────
echo "Creating key: team-beta (\$5/day, 5K TPM, 50 RPM)..."
BETA_RESPONSE=$(curl -s -X POST "${LITELLM_URL}/key/generate" \
  -H "Authorization: Bearer ${MASTER_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "team-beta",
    "max_budget": 5,
    "budget_duration": "1d",
    "tpm_limit": 5000,
    "rpm_limit": 50,
    "models": ["smart-model"],
    "metadata": {"team": "beta", "environment": "demo"}
  }')

BETA_KEY=$(echo "$BETA_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null || echo "ERROR")
echo "  Key: ${BETA_KEY}"
echo ""

# ─── Summary ─────────────────────────────────────────────
echo "═══════════════════════════════════════════════════════"
echo " Keys created!"
echo ""
echo " team-alpha: ${ALPHA_KEY}"
echo "   Budget: \$50/day | TPM: 10,000 | RPM: 100"
echo ""
echo " team-beta:  ${BETA_KEY}"
echo "   Budget: \$5/day  | TPM: 5,000  | RPM: 50"
echo ""
echo " Usage:"
echo "   export LITELLM_TENANT_KEY=${BETA_KEY}"
echo "   python3 agent_loop.py"
echo "═══════════════════════════════════════════════════════"
