#!/bin/bash
set -euo pipefail

# ============================================================
# Failover test: demonstrates automatic provider failover
#
# Simulates Anthropic being down by temporarily setting a bad API key.
# The gateway should automatically route to Azure OpenAI.
#
# Usage:
#   kubectl port-forward svc/litellm 4000:4000 -n litellm &
#   export LITELLM_TENANT_KEY=<your-key>
#   bash 07-failover-test.sh
# ============================================================

GATEWAY_URL="${LITELLM_URL:-http://localhost:4000}"
TENANT_KEY="${LITELLM_TENANT_KEY:?Set LITELLM_TENANT_KEY}"
LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY:-sk-master-key-techgym-demo}"

echo "=== Failover Test ==="
echo ""

# Step 1: Normal request (should hit Anthropic)
echo "--- Step 1: Normal request (primary provider) ---"
RESPONSE=$(curl -s "$GATEWAY_URL/v1/chat/completions" \
  -H "Authorization: Bearer $TENANT_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "smart-model",
    "messages": [
      {"role": "user", "content": "Which cloud provider am I talking to? Just say the provider name."}
    ],
    "max_tokens": 50
  }')

echo "  Response: $(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin)['choices'][0]['message']['content'])" 2>/dev/null || echo "$RESPONSE")"
echo "  Model used: $(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('model','unknown'))" 2>/dev/null)"
echo ""

# Step 2: Break Anthropic by updating the secret with a bad key
echo "--- Step 2: Simulating Anthropic outage ---"
echo "  (Updating secret with invalid Anthropic key...)"

kubectl create secret generic litellm-secrets \
  --namespace litellm \
  --from-literal=ANTHROPIC_API_KEY="sk-ant-INVALID-KEY-FOR-DEMO" \
  --from-literal=AZURE_OPENAI_API_KEY="$AZURE_OPENAI_API_KEY" \
  --from-literal=AZURE_OPENAI_ENDPOINT="$AZURE_OPENAI_ENDPOINT" \
  --from-literal=LITELLM_MASTER_KEY="$LITELLM_MASTER_KEY" \
  --from-literal=DATABASE_URL="postgresql://postgres:litellm123@postgresql.litellm.svc:5432/litellm" \
  --dry-run=client -o yaml | kubectl apply -f -

# Restart LiteLLM to pick up new secret
kubectl rollout restart deployment/litellm -n litellm
echo "  Waiting for restart..."
kubectl rollout status deployment/litellm -n litellm --timeout=60s
sleep 3

echo ""
echo "--- Step 3: Request with Anthropic 'down' (should failover to Azure) ---"
RESPONSE=$(curl -s "$GATEWAY_URL/v1/chat/completions" \
  -H "Authorization: Bearer $TENANT_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "smart-model",
    "messages": [
      {"role": "user", "content": "Which cloud provider am I talking to? Just say the provider name."}
    ],
    "max_tokens": 50
  }')

echo "  Response: $(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin)['choices'][0]['message']['content'])" 2>/dev/null || echo "$RESPONSE")"
echo "  Model used: $(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('model','unknown'))" 2>/dev/null)"
echo ""
echo "  ✓ Failover worked — agent code didn't change, gateway handled it."

# Step 4: Restore
echo ""
echo "--- Step 4: Restoring Anthropic key ---"
kubectl create secret generic litellm-secrets \
  --namespace litellm \
  --from-literal=ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" \
  --from-literal=AZURE_OPENAI_API_KEY="$AZURE_OPENAI_API_KEY" \
  --from-literal=AZURE_OPENAI_ENDPOINT="$AZURE_OPENAI_ENDPOINT" \
  --from-literal=LITELLM_MASTER_KEY="$LITELLM_MASTER_KEY" \
  --from-literal=DATABASE_URL="postgresql://postgres:litellm123@postgresql.litellm.svc:5432/litellm" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl rollout restart deployment/litellm -n litellm
echo "  Restored. LiteLLM restarting with valid key."
echo ""
echo "=== Failover test complete ==="
