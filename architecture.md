# Architecture — What Talks to What

## Demo 2: LiteLLM Gateway (PaaS Scaling)

```
┌─────────────────────────────────────────────────────────────────────┐
│                        YOUR LAPTOP                                  │
│                                                                     │
│  ┌──────────────────┐    ┌──────────────────┐                       │
│  │ 05-agent-loop.py │    │ 08-scale-demo.py │                       │
│  │ (Ticket Agent)   │    │ (Burst Load)     │                       │
│  └────────┬─────────┘    └────────┬─────────┘                       │
│           │  OpenAI SDK           │  aiohttp                        │
│           │  POST /v1/chat/...    │  POST /v1/chat/...              │
│           └───────────┬───────────┘                                 │
│                       │                                             │
│              kubectl port-forward                                   │
│                  localhost:4000                                      │
└───────────────────────┬─────────────────────────────────────────────┘
                        │
          ──────────────┼────────────── AKS Cluster (swedencentral) ──
                        │
┌───────────────────────┼─────────────────────────────────────────────┐
│  Namespace: litellm   │                                             │
│                       ▼                                             │
│  ┌─────────────────────────────────┐                                │
│  │     LiteLLM Gateway (Pod)       │                                │
│  │     svc/litellm :4000           │                                │
│  │                                 │                                │
│  │  • Auth: Master Key             │                                │
│  │  • Routing: model→provider      │                                │
│  │  • Retry: 2 retries             │                                │
│  │  • Cache: Redis-backed          │                                │
│  │  • Metrics: Prometheus          │                                │
│  └──────┬──────────────┬───────────┘                                │
│         │              │                                            │
│         ▼              ▼                                            │
│  ┌────────────┐  ┌────────────┐                                     │
│  │   Redis    │  │ PostgreSQL │                                     │
│  │  (Cache)   │  │  (unused)  │                                     │
│  │  :6379     │  │  :5432     │                                     │
│  └────────────┘  └────────────┘                                     │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
                        │
                        │ HTTPS (Bearer token via Service Principal)
                        ▼
          ┌──────────────────────────────────┐
          │     Azure OpenAI (PaaS)          │
          │     techgym-openai               │
          │     swedencentral                │
          │                                  │
          │     Deployment: gpt-4o           │
          │     Auth: Azure AD (SP)          │
          │     API: 2024-12-01-preview      │
          └──────────────────────────────────┘


## Demo 1: vLLM + KEDA (Self-Hosted Scaling) — NOT DEPLOYED (no GPU quota)

┌─────────────────────────────────────────────────────────────────────┐
│  YOUR LAPTOP                                                        │
│                                                                     │
│  ┌──────────────────┐    ┌──────────────────┐                       │
│  │ 06-load-test.py  │    │ 07-watch.sh      │                       │
│  │ (Burst traffic)  │    │ (Split screen)   │                       │
│  └────────┬─────────┘    └──────────────────┘                       │
│           │ aiohttp                                                 │
│           │ POST /v1/chat/...                                       │
│           └───────────┬─────────────────────────────────────────────│
└───────────────────────┼─────────────────────────────────────────────┘
                        │
          ──────────────┼────────────── AKS Cluster ──────────────────
                        │
┌───────────────────────┼─────────────────────────────────────────────┐
│  Namespace: vllm      ▼                                             │
│                                                                     │
│  ┌─────────────────────────────────────────────┐                    │
│  │  vLLM Pods (GPU nodes — T4)                 │                    │
│  │  model: microsoft/Phi-3-mini-4k-instruct    │                    │
│  │  :8000 (OpenAI-compatible API)              │                    │
│  │                                             │                    │
│  │  Exposes: vllm:num_requests_waiting metric  │──────┐             │
│  └─────────────────────────────────────────────┘      │             │
│                    ▲                                   │             │
│                    │ scales                            │ scrapes     │
│  ┌─────────────────┴──────────┐   ┌───────────────────▼──────┐      │
│  │  KEDA ScaledObject         │   │    Prometheus            │      │
│  │  trigger: prometheus       │◄──│    (metrics store)       │      │
│  │  metric: num_requests_wait │   │                          │      │
│  │  threshold: 10             │   └──────────────────────────┘      │
│  │  min: 1, max: 4            │                                     │
│  └────────────────────────────┘                                     │
│                                                                     │
│  SCALING STORY:                                                     │
│  1. Load test sends burst → num_requests_waiting rises              │
│  2. Prometheus scrapes metric from vLLM                             │
│  3. KEDA sees metric > 10 → tells HPA to scale                     │
│  4. New vLLM pod starts on GPU node                                 │
│  5. Requests distribute → queue drops → latency improves            │
└─────────────────────────────────────────────────────────────────────┘


## Data Flow Summary

```
User Script ──POST──▶ LiteLLM Gateway ──POST──▶ Azure OpenAI (gpt-4o)
                           │
                           ├── checks Redis cache (hit? return cached)
                           ├── authenticates via SP token
                           ├── routes "smart-model" → azure/gpt-4o
                           ├── retries on failure (2x)
                           └── logs to Prometheus
```

## Key Credentials (in .env / K8s Secret)

| Secret                | Used By     | Purpose                        |
|-----------------------|-------------|--------------------------------|
| LITELLM_MASTER_KEY    | LiteLLM     | Gateway admin auth             |
| AZURE_AD_TOKEN        | LiteLLM     | SP token for Azure OpenAI      |
| SP Client ID/Secret   | K8s Secret  | Service Principal credentials  |
```
