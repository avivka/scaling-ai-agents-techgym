#!/bin/bash
# Run this in a split terminal during the demo to show scaling in action

echo "=== Watching vLLM pods and HPA ==="
echo "Press Ctrl+C to stop"
echo ""

while true; do
    clear
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║  vLLM Autoscaling Demo - Live View                      ║"
    echo "╚══════════════════════════════════════════════════════════╝"
    echo ""
    echo "--- PODS ---"
    kubectl get pods -n vllm -o wide 2>/dev/null
    echo ""
    echo "--- HPA (KEDA) ---"
    kubectl get hpa -n vllm 2>/dev/null
    echo ""
    echo "--- SCALEDOBJECT ---"
    kubectl get scaledobject -n vllm 2>/dev/null
    echo ""
    echo "--- vLLM METRICS (queue) ---"
    # Query Prometheus for current queue depth
    PROM_POD=$(kubectl get pods -n monitoring -l app.kubernetes.io/name=prometheus -o jsonpath='{.items[0].metadata.name}' 2>/dev/null)
    if [ -n "$PROM_POD" ]; then
        kubectl exec -n monitoring "$PROM_POD" -c prometheus -- \
            wget -qO- 'http://localhost:9090/api/v1/query?query=sum(vllm:num_requests_waiting{namespace="vllm"})' 2>/dev/null | \
            python3 -c "import sys,json; d=json.load(sys.stdin); print(f\"  num_requests_waiting: {d['data']['result'][0]['value'][1] if d['data']['result'] else '0'}\")" 2>/dev/null || \
            echo "  (prometheus query failed)"
    fi
    echo ""
    echo "--- Last updated: $(date +%H:%M:%S) ---"
    sleep 5
done
