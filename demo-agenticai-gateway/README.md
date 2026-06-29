# AI Gateway Demo — LiteLLM + Langfuse

A Docker Compose demo that demonstrates the three core problems an AI gateway solves:
1. **Cost runaway** — budget caps that stop spend before it hits the provider
2. **Leaked credentials** — virtual keys that isolate blast radius
3. **Silent agent failure** — full traces with prompts, tool calls, and cost

## Prerequisites

- Docker & Docker Compose
- Python 3.9+ (for the agent loop)
- `openai` Python package: `pip install openai`
- At least one LLM provider API key (Anthropic recommended)

## Quickstart

```bash
# 1. Configure
cp env.example .env
# Edit .env — add your ANTHROPIC_API_KEY

# 2. Start the stack
make up

# 3. Create virtual keys
make keys
# Save the team-alpha and team-beta keys from the output

# 4. Run the agent
export LITELLM_TENANT_KEY=<team-alpha-key-from-step-3>
make demo

# 5. View traces
# Open http://localhost:3000 (admin@local.dev / password)

# 6. Bust the budget
make bust-budget KEY=<team-beta-key-from-step-3>
```

## Services

| Service | Port | Purpose |
|---|---|---|
| LiteLLM | 4000 | AI Gateway — routing, auth, budgets |
| Langfuse | 3000 | Trace UI — prompts, cost, sessions |
| Postgres | 5432 | Persistent state for LiteLLM + Langfuse |
| Redis | 6379 | Prompt caching + rate limit state |

## Demo Walkthrough

### Act 1: Cost Control

1. Run `make keys` — creates team-alpha ($50/day) and team-beta ($5/day)
2. Run agent with team-beta key: `export LITELLM_TENANT_KEY=<beta-key> && make demo`
3. Watch token usage and cost per call
4. Run `make bust-budget KEY=<beta-key>` — repeatedly calls until BudgetExceeded
5. The gateway returns 429 **before** the request reaches the provider

### Act 2: Credential Isolation

1. Note: the agent only has the virtual key — never the real Anthropic key
2. The real key lives in `litellm-config.yaml` (in production: a secret manager)
3. If the virtual key leaks: limited to $5/day, one model, full audit trail
4. Revoke with one API call:
   ```bash
   curl -X POST http://localhost:4000/key/delete \
     -H "Authorization: Bearer sk-master-key" \
     -d '{"keys": ["<leaked-key>"]}'
   ```

### Act 3: Observability

1. Open Langfuse at http://localhost:3000 (admin@local.dev / password)
2. Go to Traces — find the session by session ID (printed in agent output)
3. Click into a trace to see:
   - Full prompt and completion text
   - Token counts (input, output, cached)
   - Cost per call
   - Model version
   - Latency
4. This is the "4 hours → 10 minutes" delta from the talk

## Cleanup

```bash
make clean   # stops containers and removes volumes
```

## Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | Service definitions |
| `litellm-config.yaml` | Gateway config (models, caching, callbacks) |
| `agent_loop.py` | Demo agent — ticket management |
| `create_keys.sh` | Creates virtual keys with budgets |
| `budget_bust.sh` | Runs until BudgetExceeded |
| `env.example` | Template for required env vars |
| `Makefile` | Convenience targets |
