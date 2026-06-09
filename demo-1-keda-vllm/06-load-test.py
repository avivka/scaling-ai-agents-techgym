#!/usr/bin/env python3
"""
Load test for vLLM KEDA scaling demo.

Shows the FULL story:
  Phase 1: Steady load → requests are SLOW (high latency, queue builds)
  Phase 2: KEDA scales out → queue drains → requests get FASTER
  Phase 3: Load continues → latency stays low with more pods

The script runs continuously, sending requests at a constant rate,
and prints latency per request so you can SEE the improvement
when new pods come online.

Usage:
  # Terminal 1: port-forward
  kubectl port-forward svc/vllm 8000:8000 -n vllm &

  # Terminal 2: watch scaling
  bash 07-watch.sh

  # Terminal 3: run this
  python3 06-load-test.py

The demo moment: latency starts at 10-30s per request (queued),
then drops to 2-5s once KEDA adds pods and queue drains.
"""

import argparse
import asyncio
import time
import aiohttp
import sys

VLLM_URL = "http://localhost:8000/v1/chat/completions"

PROMPTS = [
    "Explain how Kubernetes HPA works in 3 sentences.",
    "What happens when a pod gets OOMKilled? Describe the process.",
    "Write a bash script that checks if a deployment is healthy.",
    "Explain the difference between a DaemonSet and a Deployment.",
    "What is a PodDisruptionBudget and when would you use one?",
    "Describe how kube-proxy handles service routing.",
    "What are the steps to debug a CrashLoopBackOff?",
    "Explain how resource requests and limits affect scheduling.",
    "What is the difference between a StatefulSet and a Deployment?",
    "Describe how Kubernetes DNS resolution works for services.",
]

# Track latencies for summary
latencies = []
start_time = None


async def send_request(session: aiohttp.ClientSession, prompt: str, request_id: int):
    """Send a single request and report latency."""
    payload = {
        "model": "microsoft/Phi-3-mini-4k-instruct",
        "messages": [
            {"role": "system", "content": "You are a helpful DevOps assistant. Answer concisely in 2-3 sentences."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 128,
        "temperature": 0.7,
    }

    start = time.time()
    elapsed_since_start = start - start_time

    try:
        async with session.post(VLLM_URL, json=payload) as resp:
            status = resp.status
            elapsed = time.time() - start

            if status == 200:
                latencies.append(elapsed)
                # Color code: red if slow (>8s), yellow if medium (4-8s), green if fast (<4s)
                if elapsed > 8:
                    color = "\033[91m"  # red
                    indicator = "SLOW"
                elif elapsed > 4:
                    color = "\033[93m"  # yellow
                    indicator = "MED "
                else:
                    color = "\033[92m"  # green
                    indicator = "FAST"
                reset = "\033[0m"

                print(f"  [{elapsed_since_start:5.0f}s] req {request_id:3d} | "
                      f"{color}{indicator} {elapsed:5.1f}s{reset} | "
                      f"{'█' * min(int(elapsed), 40)}")
            else:
                text = await resp.text()
                print(f"  [{elapsed_since_start:5.0f}s] req {request_id:3d} | "
                      f"\033[91mERR  HTTP {status}\033[0m | {text[:60]}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [{elapsed_since_start:5.0f}s] req {request_id:3d} | "
              f"\033[91mERR  {elapsed:.1f}s\033[0m | {e}")


async def run_continuous_load(rps: int, duration: int):
    """
    Send requests at a steady rate for the given duration.
    This lets KEDA react and scale, and you see latency improve.
    """
    global start_time
    start_time = time.time()

    print(f"\n{'='*70}")
    print(f"  vLLM Autoscaling Demo — Continuous Load Test")
    print(f"  Rate: ~{rps} concurrent requests every 5 seconds")
    print(f"  Duration: {duration}s (enough for KEDA to react)")
    print(f"  Watch for: latency drops when new pods come online")
    print(f"{'='*70}")
    print(f"\n  Legend: \033[91mSLOW (>8s, queued)\033[0m | "
          f"\033[93mMED (4-8s)\033[0m | "
          f"\033[92mFAST (<4s, scaled)\033[0m\n")

    connector = aiohttp.TCPConnector(limit=100)
    timeout = aiohttp.ClientTimeout(total=120)

    request_id = 0
    batch_num = 0

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        end_time = start_time + duration

        while time.time() < end_time:
            batch_num += 1
            elapsed_total = time.time() - start_time

            print(f"\n  ── Batch {batch_num} at t={elapsed_total:.0f}s "
                  f"({rps} requests) ──")

            # Fire a batch of concurrent requests
            tasks = []
            for i in range(rps):
                request_id += 1
                prompt = PROMPTS[request_id % len(PROMPTS)]
                tasks.append(send_request(session, prompt, request_id))

            await asyncio.gather(*tasks)

            # Wait before next batch
            await asyncio.sleep(5)

    # Summary
    print(f"\n\n{'='*70}")
    print(f"  RESULTS")
    print(f"{'='*70}")

    if latencies:
        # Split into first half (before scale) and second half (after scale)
        mid = len(latencies) // 2
        first_half = latencies[:mid] if mid > 0 else latencies
        second_half = latencies[mid:] if mid > 0 else []

        print(f"  Total requests:     {len(latencies)}")
        print(f"  Total duration:     {time.time() - start_time:.0f}s")
        print(f"")
        print(f"  First half (before scaling):")
        print(f"    Avg latency:      {sum(first_half)/len(first_half):.1f}s")
        print(f"    p95 latency:      {sorted(first_half)[int(len(first_half)*0.95)]:.1f}s")
        print(f"")
        if second_half:
            print(f"  Second half (after scaling):")
            print(f"    Avg latency:      {sum(second_half)/len(second_half):.1f}s")
            print(f"    p95 latency:      {sorted(second_half)[int(len(second_half)*0.95)]:.1f}s")
            print(f"")
            improvement = (1 - sum(second_half)/len(second_half) / (sum(first_half)/len(first_half))) * 100
            if improvement > 0:
                print(f"  \033[92m↓ Latency improved {improvement:.0f}% after scale-out\033[0m")
            print(f"")

    print(f"  Check pod count: kubectl get pods -n vllm")
    print(f"  Check HPA:       kubectl get hpa -n vllm")
    print(f"{'='*70}\n")


def main():
    parser = argparse.ArgumentParser(description="Continuous load test for KEDA scaling demo")
    parser.add_argument("--rps", type=int, default=15,
                        help="Requests per batch (sent every 5s). Default: 15")
    parser.add_argument("--duration", type=int, default=180,
                        help="Total test duration in seconds. Default: 180 (3 min)")
    args = parser.parse_args()

    print("\n  NOTE: KEDA checks metrics every 10s, scale-up takes ~60-90s")
    print("  (model needs to load into GPU memory on new pod)")
    print("  Run for at least 3 minutes to see the full arc.\n")

    asyncio.run(run_continuous_load(args.rps, args.duration))


if __name__ == "__main__":
    main()
