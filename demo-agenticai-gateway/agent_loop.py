#!/usr/bin/env python3
"""
Demo agent loop: A ticket management agent calling through the AI gateway.

Demonstrates:
  1. Prompt caching — system prompt stays the same, only user message changes.
     Watch cached_tokens climb on iterations 2-5.
  2. Cost tracking — each call reports token usage and estimated cost.
  3. Cloud-agnostic — code doesn't know if it's hitting Anthropic or Azure.
  4. Session tracking — all calls share a session ID for Langfuse tracing.
  5. Virtual key auth — uses a gateway-issued key, never the real provider key.

Usage:
  export LITELLM_TENANT_KEY=<your-virtual-key-from-create_keys.sh>
  python3 agent_loop.py
"""

import os
import time
import uuid
from openai import OpenAI

GATEWAY_URL = os.environ.get("LITELLM_URL", "http://localhost:4000/v1")
TENANT_KEY = os.environ.get("LITELLM_TENANT_KEY", "sk-tenant-key")
SESSION_ID = f"demo-session-{uuid.uuid4().hex[:8]}"

client = OpenAI(
    base_url=GATEWAY_URL,
    api_key=TENANT_KEY,
)

# This system prompt is ~800 tokens and stays IDENTICAL every call.
# This is what gets cached — the stable prefix.
SYSTEM_PROMPT = """You are a DevOps ticket management agent. Your job is to:
1. Read the incoming ticket
2. Identify the severity (P1-P4)
3. Summarize the issue in 2-3 sentences
4. Suggest 3 concrete action items for the on-call engineer
5. Suggest who should be assigned based on the service area

You have access to the following context about our infrastructure:
- We run on AKS (Azure Kubernetes Service) with 3 clusters: prod-east, prod-west, staging
- Key services: payments (Java/Spring), auth (Go), frontend (Next.js), data-pipeline (Python/Airflow)
- On-call rotation: payments=Yossi, auth=Dana, frontend=Lior, data=Amit
- SLOs: payments p99 < 200ms, auth p99 < 100ms, frontend LCP < 2.5s
- Recent incidents: payments had a connection pool exhaustion last week (JIRA-4521)

Always respond in a structured format:
**Severity:** P1/P2/P3/P4
**Summary:** ...
**Action Items:**
1. ...
2. ...
3. ...
**Assign to:** ...
"""

# Simulate 5 incoming tickets
TICKETS = [
    "Pod crashloopbackoff in payments service, prod-east cluster. 5 pods affected. Started 10 minutes ago. No recent deployments.",
    "High latency alert on auth service. p99 jumped from 80ms to 450ms. Coincides with a new deployment 30min ago (commit abc123).",
    "Airflow DAG 'etl_daily_users' has been failing for 3 days. Error: connection refused to PostgreSQL. Nobody noticed until now.",
    "Frontend LCP degraded to 4.2s after CDN certificate renewal. Only affecting prod-west.",
    "Customer reports: intermittent 502 errors on checkout. Can't reproduce internally. Started 2 hours ago.",
]

# Rough pricing (per 1K tokens) — adjust for your model
INPUT_COST_PER_1K = 0.003    # $3/MTok
OUTPUT_COST_PER_1K = 0.015   # $15/MTok
CACHED_DISCOUNT = 0.90       # 90% discount on cached input tokens


def main():
    print("=" * 60)
    print(" Ticket Management Agent — AI Gateway Demo")
    print(f" Gateway:    {GATEWAY_URL}")
    print(f" Tenant key: {TENANT_KEY[:16]}...")
    print(f" Session:    {SESSION_ID}")
    print("=" * 60)
    print()

    total_input_tokens = 0
    total_output_tokens = 0
    total_cached_tokens = 0
    total_cost = 0.0

    for i, ticket in enumerate(TICKETS, 1):
        print(f"\n{'─' * 60}")
        print(f"  TICKET {i}/{len(TICKETS)}")
        print(f"  {ticket[:80]}...")
        print(f"{'─' * 60}")

        start = time.time()
        try:
            response = client.chat.completions.create(
                model="smart-model",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"New ticket:\n{ticket}"},
                ],
                max_tokens=500,
                temperature=0.3,
                extra_body={
                    "metadata": {
                        "session_id": SESSION_ID,
                        "ticket_number": i,
                    }
                },
            )
        except Exception as e:
            print(f"\n  ERROR: {e}")
            print(f"  (This may be a BudgetExceeded error — check the message above)")
            break

        elapsed = time.time() - start

        # Extract usage
        usage = response.usage
        input_tokens = usage.prompt_tokens
        output_tokens = usage.completion_tokens
        cached_tokens = getattr(usage, "prompt_tokens_details", None)
        cached = 0
        if cached_tokens and hasattr(cached_tokens, "cached_tokens"):
            cached = cached_tokens.cached_tokens or 0

        total_input_tokens += input_tokens
        total_output_tokens += output_tokens
        total_cached_tokens += cached

        # Cost estimation
        uncached_input = input_tokens - cached
        call_cost = (
            uncached_input * INPUT_COST_PER_1K / 1000
            + cached * INPUT_COST_PER_1K * (1 - CACHED_DISCOUNT) / 1000
            + output_tokens * OUTPUT_COST_PER_1K / 1000
        )
        total_cost += call_cost

        # Print response
        print(f"\n  Agent response ({elapsed:.1f}s):")
        print(f"  {'-' * 40}")
        for line in response.choices[0].message.content.split("\n"):
            print(f"  {line}")
        print(f"  {'-' * 40}")
        print(f"  Tokens — input: {input_tokens}, output: {output_tokens}, cached: {cached}")
        cache_pct = (cached / input_tokens * 100) if input_tokens > 0 else 0
        print(f"  Cache hit: {cache_pct:.0f}% | Cost: ${call_cost:.4f} | Latency: {elapsed:.1f}s")

        if i < len(TICKETS):
            time.sleep(1)

    # Summary
    print(f"\n\n{'=' * 60}")
    print(f" SUMMARY")
    print(f"{'=' * 60}")
    print(f"  Session ID:          {SESSION_ID}")
    print(f"  Tickets processed:   {len(TICKETS)}")
    print(f"  Total input tokens:  {total_input_tokens:,}")
    print(f"  Total output tokens: {total_output_tokens:,}")
    print(f"  Total cached tokens: {total_cached_tokens:,}")
    overall_cache = (
        (total_cached_tokens / total_input_tokens * 100) if total_input_tokens > 0 else 0
    )
    print(f"  Cache hit rate:      {overall_cache:.0f}%")
    print(f"  Total cost:          ${total_cost:.4f}")
    no_cache_cost = (
        total_input_tokens * INPUT_COST_PER_1K / 1000
        + total_output_tokens * OUTPUT_COST_PER_1K / 1000
    )
    print(f"  Without caching:     ${no_cache_cost:.4f}")
    print(f"  Savings:             ${no_cache_cost - total_cost:.4f}")
    print(f"")
    print(f"  View traces: http://localhost:3000")
    print(f"  Search for session: {SESSION_ID}")
    print(f"{'=' * 60}\n")


if __name__ == "__main__":
    main()
