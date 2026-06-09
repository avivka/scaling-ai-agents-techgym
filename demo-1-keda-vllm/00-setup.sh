#!/bin/bash
set -euo pipefail

# ============================================================
# Demo 1: vLLM + KEDA autoscaling on num_requests_waiting
#
# Prerequisites:
#   - az CLI logged in
#   - An existing AKS cluster
#   - kubectl configured to talk to that cluster
#   - helm installed
#
# This script:
#   1. Adds a GPU node pool (T4) to your AKS cluster
#   2. Installs KEDA
#   3. Installs Prometheus (for scraping vLLM metrics)
#   4. Deploys vLLM with Phi-3-mini
#   5. Creates a ScaledObject
#
# Total time: ~10-15 min (mostly waiting for GPU node to provision)
# Cost: ~$0.50/hour for Standard_NC4as_T4_v3
# ============================================================

# --- CONFIGURE THESE ---
RESOURCE_GROUP="${RESOURCE_GROUP:-your-rg}"
CLUSTER_NAME="${CLUSTER_NAME:-your-aks-cluster}"
GPU_NODE_POOL_NAME="gpupool"
GPU_VM_SIZE="Standard_NC4as_T4_v3"  # T4 16GB, cheapest GPU on Azure
# -----------------------

echo "=== Step 1: Add GPU node pool (T4) ==="
echo "This takes 3-5 minutes..."
az aks nodepool add \
  --resource-group "$RESOURCE_GROUP" \
  --cluster-name "$CLUSTER_NAME" \
  --name "$GPU_NODE_POOL_NAME" \
  --node-count 2 \
  --node-vm-size "$GPU_VM_SIZE" \
  --no-wait

echo ""
echo "=== Step 2: Install NVIDIA device plugin (if not already installed) ==="
kubectl apply -f https://raw.githubusercontent.com/NVIDIA/k8s-device-plugin/v0.14.1/nvidia-device-plugin.yml

echo ""
echo "=== Step 3: Install KEDA ==="
helm repo add kedacore https://kedacore.github.io/charts 2>/dev/null || true
helm repo update
helm upgrade --install keda kedacore/keda \
  --namespace keda \
  --create-namespace \
  --wait

echo ""
echo "=== Step 4: Install Prometheus (for scraping vLLM metrics) ==="
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts 2>/dev/null || true
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --set grafana.enabled=true \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
  --wait

echo ""
echo "=== Step 5: Wait for GPU node to be Ready ==="
echo "Waiting for GPU node pool..."
az aks nodepool wait \
  --resource-group "$RESOURCE_GROUP" \
  --cluster-name "$CLUSTER_NAME" \
  --name "$GPU_NODE_POOL_NAME" \
  --created \
  --timeout 600

echo "Waiting for node to be schedulable..."
kubectl wait --for=condition=Ready node -l agentpool="$GPU_NODE_POOL_NAME" --timeout=300s

echo ""
echo "=== Step 6: Deploy vLLM ==="
kubectl apply -f 01-namespace.yaml
kubectl apply -f 02-vllm-deployment.yaml
kubectl apply -f 03-vllm-service.yaml
kubectl apply -f 04-servicemonitor.yaml

echo ""
echo "Waiting for vLLM pod to be ready (model download takes 2-3 min)..."
kubectl wait --for=condition=Ready pod -l app=vllm -n vllm --timeout=600s

echo ""
echo "=== Step 7: Apply KEDA ScaledObject ==="
kubectl apply -f 05-scaledobject.yaml

echo ""
echo "=== DONE ==="
echo "vLLM is running. To test:"
echo "  kubectl port-forward svc/vllm 8000:8000 -n vllm"
echo "  curl http://localhost:8000/v1/models"
echo ""
echo "To run the load test:"
echo "  python3 06-load-test.py"
