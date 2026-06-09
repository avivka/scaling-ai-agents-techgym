#!/bin/bash
# ============================================================
#  Demo 2: LiteLLM Gateway Scaling — RECORDING SCRIPT
# ============================================================
#
#  Run this in one terminal. Open a SECOND terminal for the
#  watch panel (step shown below).
#
#  Terminal 1 (this script):  ./09-demo-run.sh
#  Terminal 2 (watch panel):  watch -n2 'echo "=== PODS ===" && kubectl get pods -n litellm && echo && echo "=== HPA ===" && kubectl get hpa -n litellm'
#
# ============================================================

set -e
GATEWAY="http://localhost:4000"
KEY="sk-master-key-techgym-demo"

# Colors
GREEN='\033[92m'
YELLOW='\033[93m'
RED='\033[91m'
CYAN='\033[96m'
BOLD='\033[1m'
RESET='\033[0m'

echo ""
echo -e "${BOLD}════════════════════════════════════════════════════════════${RESET}"
echo -e "${BOLD}  Demo 2: LiteLLM Gateway — Agent Autoscaling${RESET}"
echo -e "${BOLD}════════════════════════════════════════════════════════════${RESET}"

# ── Scene 1: Show current state ──────────────────────────────
echo ""
echo -e "${CYAN}▶ Scene 1: Current cluster state${RESET}"
echo -e "  One LiteLLM pod, idle, no load."
echo ""
kubectl get pods -n litellm
echo ""
kubectl get hpa -n litellm
echo ""
read -p "  [Press ENTER to start the agent demo] "

# ── Scene 2: Run agent on 5 tickets ─────────────────────────
echo ""
echo -e "${CYAN}▶ Scene 2: Ticket Management Agent — 5 tickets${RESET}"
echo -e "  The agent calls the LLM gateway for each ticket."
echo -e "  Watch: structured triage, token usage, latency."
echo ""

LITELLM_TENANT_KEY="$KEY" python3 "$(dirname "$0")/05-agent-loop.py"

echo ""
read -p "  [Press ENTER to start burst load] "

# ── Scene 3: Burst load — trigger scale-out ──────────────────
echo ""
echo -e "${CYAN}▶ Scene 3: Burst load — 50 concurrent requests${RESET}"
echo -e "  Sending heavy traffic to trigger HPA scale-out."
echo -e "  ${YELLOW}Watch the second terminal — pods will increase!${RESET}"
echo ""

# Send 50 concurrent requests in background batches
for batch in 1 2 3 4 5; do
  echo -e "  ${YELLOW}Batch $batch/5 — sending 10 concurrent requests...${RESET}"
  for i in $(seq 1 10); do
    curl -s --max-time 60 -X POST "$GATEWAY/v1/chat/completions" \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer $KEY" \
      -d "{\"model\":\"smart-model\",\"messages\":[{\"role\":\"system\",\"content\":\"You are a DevOps ticket agent. Triage the following ticket with severity, summary, and 3 action items. Be thorough and detailed in your analysis. Consider all possible root causes and provide comprehensive recommendations.\"},{\"role\":\"user\",\"content\":\"URGENT: Ticket #$((batch*10+i)) — Production outage in payments service cluster prod-east. Multiple pods in CrashLoopBackOff. Customer-facing impact confirmed. Error logs show connection pool exhaustion to PostgreSQL. Last deployment was 2 hours ago. CPU usage at 95%. Memory pressure detected. Need immediate investigation and resolution plan with rollback strategy.\"}],\"max_tokens\":800,\"temperature\":0.3}" \
      -o /dev/null -w "    Request $((batch*10+i)): HTTP %{http_code} in %{time_total}s\n" &
  done
  wait
  echo -e "  ${GREEN}Batch $batch complete${RESET}"
  echo ""
  sleep 2
done

echo ""
echo -e "${CYAN}  Load complete. Checking HPA status...${RESET}"
echo ""
kubectl get hpa -n litellm
echo ""
kubectl get pods -n litellm
echo ""

read -p "  [Press ENTER to see final state] "

# ── Scene 4: Show scale-out result ───────────────────────────
echo ""
echo -e "${CYAN}▶ Scene 4: Scale-out result${RESET}"
echo ""
echo -e "  ${BOLD}Before load:${RESET} 1 pod"
echo -e "  ${BOLD}After load:${RESET}"
kubectl get pods -n litellm -l app=litellm
echo ""
kubectl get hpa -n litellm
echo ""
echo -e "${BOLD}════════════════════════════════════════════════════════════${RESET}"
echo -e "${BOLD}  KEY TAKEAWAY${RESET}"
echo -e "${BOLD}════════════════════════════════════════════════════════════${RESET}"
echo -e "  The gateway pods scaled automatically based on CPU load."
echo -e "  In production, you'd also scale on:"
echo -e "    • requests-per-second (custom metric)"
echo -e "    • queue depth (KEDA)"
echo -e "    • token throughput"
echo -e ""
echo -e "  For self-hosted LLMs (vLLM), KEDA scales on"
echo -e "  ${BOLD}num_requests_waiting${RESET} — the GPU queue depth."
echo -e "${BOLD}════════════════════════════════════════════════════════════${RESET}"
echo ""
