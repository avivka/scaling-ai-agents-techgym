#!/bin/bash
set -euo pipefail

# ============================================================
# Demo 2: LiteLLM Gateway — caching, budgets, failover
#
# Prerequisites:
#   - kubectl configured to an AKS cluster (no GPU needed)
#   - helm installed
#   - ANTHROPIC_API_KEY env var set
#   - AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT env vars set
#
# This script:
#   1. Deploys Redis (for prompt caching)
#   2. Deploys PostgreSQL (for budget tracking)
#   3. Deploys LiteLLM proxy
#   4. Creates a tenant key with budget
#
# Total time: ~5 min
# Cost: negligible (no GPU)
# ============================================================

# --- CONFIGURE THESE ---
LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY:-sk-master-key-techgym-demo}"
ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:?Set ANTHROPIC_API_KEY}"
AZURE_OPENAI_API_KEY="${AZURE_OPENAI_API_KEY:?Set AZURE_OPENAI_API_KEY}"
AZURE_OPENAI_ENDPOINT="${AZURE_OPENAI_ENDPOINT:?Set AZURE_OPENAI_ENDPOINT}"
# -----------------------

echo "=== Step 1: Create namespace ==="
kubectl apply -f 01-namespace.yaml

echo ""
echo "=== Step 2: Deploy Redis ==="
helm repo add bitnami https://charts.bitnami.com/bitnami 2>/dev/null || true
helm repo update
helm upgrade --install redis bitnami/redis \
  --namespace litellm \
  --set auth.enabled=false \
  --set architecture=standalone \
  --wait

echo ""
echo "=== Step 3: Deploy PostgreSQL ==="
helm upgrade --install postgresql bitnami/postgresql \
  --namespace litellm \
  --set auth.postgresPassword=litellm123 \
  --set auth.database=litellm \
  --wait

echo ""
echo "=== Step 4: Create secrets ==="
kubectl create secret generic litellm-secrets \
  --namespace litellm \
  --from-literal=ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" \
  --from-literal=AZURE_OPENAI_API_KEY="$AZURE_OPENAI_API_KEY" \
  --from-literal=AZURE_OPENAI_ENDPOINT="$AZURE_OPENAI_ENDPOINT" \
  --from-literal=LITELLM_MASTER_KEY="$LITELLM_MASTER_KEY" \
  --from-literal=DATABASE_URL="postgresql://postgres:litellm123@postgresql.litellm.svc:5432/litellm" \
  --dry-run=client -o yaml | kubectl apply -f -

echo ""
echo "=== Step 5: Deploy LiteLLM ==="
kubectl apply -f 02-litellm-configmap.yaml
kubectl apply -f 03-litellm-deployment.yaml
kubectl apply -f 04-litellm-service.yaml

echo ""
echo "Waiting for LiteLLM to be ready..."
kubectl wait --for=condition=Ready pod -l app=litellm -n litellm --timeout=120s

echo ""
echo "=== Step 6: Create tenant key with budget ==="
kubectl port-forward svc/litellm 4000:4000 -n litellm &
PF_PID=$!
sleep 3

TENANT_KEY=$(curl -s -X POST http://localhost:4000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "platform-eng",
    "tpm_limit": 100000,
    "rpm_limit": 60,
    "max_budget": 5.00,
    "budget_duration": "1d",
    "metadata": {"team": "platform-eng"}
  }' | python3 -c "import sys,json; print(json.load(sys.stdin)['key'])")

kill $PF_PID 2>/dev/null || true

echo ""
echo "=== DONE ==="
echo ""
echo "Tenant key: $TENANT_KEY"
echo ""
echo "Save this key:"
echo "  export LITELLM_TENANT_KEY=$TENANT_KEY"
echo ""
echo "To access LiteLLM:"
echo "  kubectl port-forward svc/litellm 4000:4000 -n litellm"
echo ""
echo "To run the agent demo:"
echo "  export LITELLM_TENANT_KEY=$TENANT_KEY"
echo "  python3 05-agent-loop.py"
echo ""
echo "To test budget limits:"
echo "  bash 06-budget-test.sh"
echo ""
echo "To test failover:"
echo "  bash 07-failover-test.sh"
echo ""
echo "LiteLLM Admin UI:"
echo "  http://localhost:4000/ui  (login with master key)"
