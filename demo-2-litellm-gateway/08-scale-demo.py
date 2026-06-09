#!/usr/bin/env python3
"""
PaaS scaling demo: shows what happens when load hits rate limits,
and how the gateway distributes across providers to handle it.

Story arc:
  1. Low load: all requests hit primary (Anthropic). Fast.
  2. Burst: simulate hitting TPM limit → 429s → retries → slow/failing
  3. Gateway distributes: some go to Anthropic, some to Azure → all succeed

This is the PaaS equivalent of "pods scale out":
  Instead of adding pods, you add provider capacity behind the gateway.

Usage:
  kubectl port-forward svc/litellm 4000:4000 -n litellm &
  export LITELLM_TENANT_KEY=<key>
  python3 08-scale-demo.py
"""

import os
import time
import asyncio
import aiohttp
import json

GATEWAY_URL = os.environ.get("LITELLM_URL", "http://localhost:4000")
TENANT_KEY = os.environ.get("LITELLM_TENANT_KEY", "sk-tenant-key")

SYSTEM_PROMPT = """You are a DevOps ticket management agent. Your job is to:
1. Read the incoming ticket and identify severity (P1-P4)
2. Summarize the issue in 2-3 sentences
3. Suggest 3 action items for the on-call engineer

Context: We run AKS with clusters prod-east, prod-west, staging.
Services: payments (Java), auth (Go), frontend (Next.js), data-pipeline (Python).
"""

TICKETS = [
    "Pod crashloopbackoff in payments service, 5 pods affected.",
    "High latency on auth service, p99 at 450ms after deploy.",
    "Airflow DAG failing for 3 days, PostgreSQL connection refused.",
    "Frontend LCP at 4.2s after CDN cert renewal, prod-west only.",
    "Intermittent 502 on checkout, can't reproduce, started 2h ago.",
    "Memory leak in data-pipeline worker, OOMKilled every 4 hours.",
    "DNS resolution failures in staging cluster since network policy change.",
    "Certificate expiry warning: payments TLS cert expires in 48 hours.",
    "Kafka consumer lag growing on order-events topic, 2M messages behind.",
    "Node NotReady in prod-east, kubelet stopped reporting 20min ago.",
]


async def send_ticket(session, ticket_idx, batch_label):
    """Send one ticket to the agent via the gateway."""
    ticket = TICKETS[ticket_idx % len(TICKETS)]
    payload = {
        "model": "smart-model",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"New ticket: {ticket}"},
        ],
        "max_tokens": 200,
        "temperature": 0.3,
    }
    headers = {
        "Authorization": f"Bearer {TENANT_KEY}",
        "Content-Type": "application/json",
    }

    start = time.time()
    try:
        async with session.post(
            f"{GATEWAY_URL}/v1/chat/completions",
            json=payload,
            headers=headers
        ) as resp:
            elapsed = time.time() - start
            status = resp.status

            if status == 200:
                data = await resp.json()
                model = data.get("model", "unknown")
                tokens = data.get("usage", {}).get("total_tokens", 0)
                cached = 0
                if "usage" in data and "prompt_tokens_details" in data["usage"]:
                    cached = data["usage"]["prompt_tokens_details"].get("cached_tokens", 0)

                # Determine which provider handled it
                provider = "anthropic" if "claude" in model.lower() else "azure"
                color = "\033[94m" if provider == "anthropic" else "\033[95m"
                reset = "\033[0m"

                return {
                    "status": "ok",
                    "elapsed": elapsed,
                    "provider": provider,
                    "model": model,
                    "tokens": tokens,
                    "cached": cached,
                    "display": f"  {color}✓ {elapsed:4.1f}s | {provider:10s} | {tokens:4d} tok | cached: {cached}{reset}"
                }
            elif status == 429:
                return {
                    "status": "rate_limited",
                    "elapsed": elapsed,
                    "display": f"  \033[91m✗ {elapsed:4.1f}s | 429 RATE LIMITED\033[0m"
                }
            else:
                text = await resp.text()
                return {
                    "status": "error",
                    "elapsed": elapsed,
                    "display": f"  \033[91m✗ {elapsed:4.1f}s | HTTP {status} | {text[:50]}\033[0m"
                }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "status": "error",
            "elapsed": elapsed,
            "display": f"  \033[91m✗ {elapsed:4.1f}s | ERROR: {e}\033[0m"
        }


async def run_demo():
    print(f"\n{'='*65}")
    print(f"  LLM Gateway Scaling Demo")
    print(f"  Showing: load distribution across providers")
    print(f"{'='*65}")
    print(f"\n  Gateway: {GATEWAY_URL}")
    print(f"  Legend: \033[94m■ Anthropic\033[0m | \033[95m■ Azure OpenAI\033[0m | \033[91m■ Failed/429\033[0m")

    connector = aiohttp.TCPConnector(limit=50)
    timeout = aiohttp.ClientTimeout(total=60)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:

        # Phase 1: Low load (2 requests) — shows primary provider
        print(f"\n\n  ── Phase 1: Low load (2 tickets) ──")
        print(f"  Expect: all requests go to primary (Anthropic)")
        print()

        tasks = [send_ticket(session, i, "low") for i in range(2)]
        results = await asyncio.gather(*tasks)
        for r in results:
            print(r["display"])

        ok_results = [r for r in results if r["status"] == "ok"]
        if ok_results:
            avg = sum(r["elapsed"] for r in ok_results) / len(ok_results)
            print(f"\n  Avg latency: {avg:.1f}s | All on primary provider")

        await asyncio.sleep(2)

        # Phase 2: Burst load (10 concurrent) — may trigger rate limits
        # or show distribution across providers
        print(f"\n\n  ── Phase 2: Burst load (10 tickets simultaneously) ──")
        print(f"  Expect: gateway distributes across Anthropic + Azure")
        print()

        tasks = [send_ticket(session, i, "burst") for i in range(10)]
        results = await asyncio.gather(*tasks)
        for r in results:
            print(r["display"])

        ok_results = [r for r in results if r["status"] == "ok"]
        rate_limited = [r for r in results if r["status"] == "rate_limited"]
        anthropic_count = sum(1 for r in ok_results if r.get("provider") == "anthropic")
        azure_count = sum(1 for r in ok_results if r.get("provider") == "azure")

        print(f"\n  Results:")
        print(f"    Succeeded:    {len(ok_results)}/10")
        print(f"    Rate limited: {len(rate_limited)}/10")
        print(f"    → Anthropic:  {anthropic_count}")
        print(f"    → Azure:      {azure_count}")
        if ok_results:
            avg = sum(r["elapsed"] for r in ok_results) / len(ok_results)
            print(f"    Avg latency:  {avg:.1f}s")

        await asyncio.sleep(2)

        # Phase 3: Show caching effect
        print(f"\n\n  ── Phase 3: Same tickets again (caching) ──")
        print(f"  Expect: prompt cache hits → lower cost, similar latency")
        print()

        tasks = [send_ticket(session, i, "cached") for i in range(5)]
        results = await asyncio.gather(*tasks)
        for r in results:
            print(r["display"])

        ok_results = [r for r in results if r["status"] == "ok"]
        if ok_results:
            total_cached = sum(r.get("cached", 0) for r in ok_results)
            total_tokens = sum(r.get("tokens", 0) for r in ok_results)
            cache_rate = (total_cached / total_tokens * 100) if total_tokens > 0 else 0
            print(f"\n  Cache hit rate: {cache_rate:.0f}% of input tokens were cached")
            print(f"  → This means ~{cache_rate * 0.9:.0f}% cost reduction on cached portion")

    # Summary
    print(f"\n\n{'='*65}")
    print(f"  KEY TAKEAWAYS")
    print(f"{'='*65}")
    print(f"  1. Low load  → all traffic on cheapest/fastest primary")
    print(f"  2. High load → gateway distributes across providers")
    print(f"  3. Repeated  → cache hits reduce cost 70-90%")
    print(f"")
    print(f"  This is 'scale-out' in PaaS world:")
    print(f"    Instead of adding pods, you add provider endpoints.")
    print(f"    The gateway is your load balancer.")
    print(f"{'='*65}\n")


def main():
    asyncio.run(run_demo())


if __name__ == "__main__":
    main()
