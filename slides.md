---
## Slide 1: Title

### Slide Content
- Scaling AI Agents in Production
- A Senior DevOps Playbook
- Aviv Kabesa | TechGym DevOps Program

### Notes


---
## Slide 2: Meet the agent

### Slide Content
- Your team shipped a ticket management agent.
- It reads Jira tickets, summarizes the issue, and suggests action items for on-call.
- 10 users. Works great.

### Notes
Start here. This is real — many teams have built exactly this. A simple agent: reads ticket, calls internal APIs, summarizes, suggests actions. Nothing fancy. Ten users, it works great. Everyone's happy.

---
## Slide 3: Then this happens

### Slide Content
- VP wants it for the whole R&D org. 500 engineers.
- "I'll just scale it like any other service."

```yaml
metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        averageUtilization: 70
```

### Notes
This is the instinct. And it's wrong. But WHY is it wrong? That's what this entire talk is about. You see a workload that needs to handle more users, so you reach for the tool you know — HPA on CPU. Perfectly reasonable reflex. Let's see what happens.

---
## Slide 4: What actually happens at 500 users

### Slide Content
- CPU sits at 12%. HPA never fires.
- Tickets pile up. Agent takes 2 min to respond.
- One 50-page runbook paste → $4-5 in one request.
- Agent hallucinates: "restart prod DB."
- Your autoscaler saw nothing wrong.

### Notes
Four failure modes. None of them visible to CPU or memory metrics. The agent is I/O bound — it's waiting on the LLM, not crunching numbers. The cost is per-token, not per-pod. And the quality problem? There's no metric for that at all. This is the gap we're going to close today.

---
## Slide 5: About me

### Slide Content
- Aviv Kabesa — Cloud Solutions Architect
- Leading DevOps teams for 3 rounds in TechGym
- Previous: Kubernetes + AI (KAITO), Monitoring with AI
- Today: the infrastructure side of AI agents at scale

### Notes
I've been running production Kubernetes for several years, recently started dealing with AI workloads at scale, and I want to share what's different about them. Quick disclaimer I want to say upfront: this session is about scaling and infrastructure — how to handle load, cost, and autoscaling for agents. We're NOT covering how to make agents reliable — how to choose the right sources, validate outputs, test for hallucinations, or build trust in agent decisions. That's a separate session in this TechGym round. Today is purely the DevOps and infra side.

---
## Slide 6: The question for today

### Slide Content
- You know how to scale microservices. How do you scale *this*?
- What's the bottleneck?
- What metric do I autoscale on?
- How do I keep the bill from exploding?
- How do I know the agent isn't getting dumber?

### Notes
These are the same questions you ask about any workload. The answers are different. That's the whole talk. And let me say it upfront: Alon will go deeper in his session on what agents are, how to skill them, how to build them properly. For today, we're assuming you already HAVE an agent running. Our question is: how do you scale it?

---
## Slide 7: What is an AI agent?

### Slide Content
- Regular service: you write the control flow.
- AI agent: the LLM decides the control flow.
- Three pieces: LLM + Tools + Loop

```python
while True:
    response = llm(messages, tools=tools)
    if response.is_final_answer:
        return response.text
    result = run_tool(response.tool_name, response.tool_args)
    messages.append(result)

Tools: get_ticket, search_runbooks, list_recent_incidents
```

### Notes
Just enough context to frame the scaling discussion. The key difference for DevOps: a microservice has a fixed, deterministic code path. An agent has a non-deterministic control plane — the model decides at runtime how many steps, which tools, and when to stop. That's why it behaves differently under load. The agent is a loop. It calls the LLM, the LLM picks a tool, you execute the tool, feed the result back, repeat. The LLM is a REMOTE function — a slow, expensive API call. The agent is YOUR code wrapping it. For our ticket agent: it reads the ticket, maybe searches the runbook, checks recent incidents for context, then generates a summary plus action items. That's three to six LLM calls per ticket.

---
## Slide 8: One ticket, under the hood

### Slide Content
```
0.0s  --- LLM call 1 (read ticket)     --- 1.2s
1.2s  --- Tool: get_ticket()             --- 1.3s
1.3s  --- LLM call 2 (search runbooks)   --- 2.4s
2.4s  --- Tool: search_runbooks()        --- 2.6s
2.6s  --- LLM call 3 (check incidents)   --- 3.5s
3.5s  --- Tool: list_recent_incidents()  --- 3.7s
3.7s  --- LLM call 4 (generate summary) --- 4.8s
```

CPU during all this: 3%

### Notes
Look at this timeline. THIS is why CPU autoscaling doesn't work. The pod is mostly waiting. Eighty percent of wall-clock time is spent waiting for the LLM to respond. The bottleneck is external — it's the inference endpoint. CPU during all this? Three percent. Your HPA will never fire.

---
## Slide 9: Now multiply by 500 users

### Slide Content
- Monday morning. 200 tickets arrive in 30 minutes.
- Each ticket = 4 LLM calls = 800 LLM calls total.
- Your LLM provider rate limit: 100 requests/minute.
- The bottleneck isn't your pods. It's the LLM.

### Notes
This is the fundamental difference from microservices. In a microservice, the bottleneck is usually YOUR code — CPU, memory, DB connections. For an agent, the bottleneck is the slow, expensive, rate-limited external dependency: the model. Monday morning, two hundred tickets hit, and you've blown through your rate limit in under three minutes.

---
## Slide 10: Why adding pods doesn't help (once you hit the rate limit)

### Slide Content
(Architecture diagram: Microservice scaling vs Agent scaling)

Left panel — Microservice: Users → 3 Pods (CPU 70% each) → Database. Adding pods = linear throughput gain.
Right panel — Agent: Users → 3 Agent pods (CPU 3% each, waiting) → LLM API (100K TPM limit, rate-limited). Adding pods = same throughput, more waiting. Still capped at provider limit.

### Notes
This is the key insight. On the left, a normal microservice: you add pods, each pod adds CPU, throughput scales linearly. Three pods give you three times the capacity. HPA works exactly as designed. On the right, an agent: you add pods, but each pod sits at three percent CPU, waiting on the LLM. The LLM API has a fixed rate limit — a hundred thousand tokens per minute per API key. Three pods hitting the same rate limit gives you three times the waiting, not three times the throughput. Now, to be precise: below the rate limit, more agent pods DO help — they handle more concurrent sessions. The problem is that you hit the rate limit much sooner than you'd hit a CPU ceiling. Monday morning, two hundred tickets come in, you burn through your TPM in under three minutes. At that point, ten pods or one pod — same throughput. That's why the answer isn't 'scale agent pods' — it's 'scale the inference layer': more API keys, more providers behind a gateway, or more GPU pods if you self-host.

---
## Slide 11: The 8 questions you already know

### Slide Content
(Section divider)
Same questions. Applied to our ticket agent.

### Notes
This is the spine of the talk. I'm going to go through eight questions — the same questions you'd ask about any new workload landing on your cluster. About one minute per question. The comparison is the thing — you already know the left column, the microservice answer. I'm teaching you the right column, the agent answer.

---
## Slide 12: Q1 — What's a request doing?

### Slide Content
- **Microservice:** HTTP in → code path → response in 200ms
- **Our agent:** One ticket = a 4-sec session with 4 LLM calls. Connection held open.
- **Your metric:** not RPS. Concurrent active sessions.

### Notes
If fifty tickets come in at once, you have fifty sessions, each holding resources for about four seconds. That's your saturation signal. Not requests per second — concurrent active sessions. A session is not a request. It's a long-lived stateful thing that fans out to multiple downstream calls.

---
## Slide 12: Q2 — Where's the bottleneck?

### Slide Content
- **Microservice:** Profile → it's your DB, your CPU, your memory.
- **Our agent:** It's the LLM. Always. 80% of wall-clock is waiting for model response.
- **Action:** Profile ONE ticket end-to-end. LLM is the wall.

### Notes
NVIDIA published this exact finding with their AI-Q research agent. First thing they profiled, first thing they found: the model inference call dominates everything. Don't optimize anything else first. Profile one ticket end-to-end. You'll see: LLM call latency is eighty percent or more of total wall-clock time.

---
## Slide 13: Q3 — What do I autoscale on?

### Slide Content
- **Microservice:** CPU → HPA. Queue depth → KEDA.
- **Agent has two tiers:**
  - Agent pods → concurrent sessions (KEDA HTTP scaler)
  - Inference pods → `vllm:num_requests_waiting` (KEDA Prometheus)
- CPU is meaningless for both.

### Notes
Two ScaledObjects. Two different signals. The agent tier scales when too many sessions are in-flight — use KEDA's HTTP scaler or a custom metric. The inference tier scales when the model's request queue is backing up — that's the vllm:num_requests_waiting metric via KEDA's Prometheus scaler. CPU is meaningless for both tiers. This is Demo 1.

---
## Slide 14: Q4 — What's the cost model?

### Slide Content
- **Microservice:** Predictable. Linear with traffic.
- **Our agent:** Simple ticket = ~$0.02. With 50-page runbook = ~$0.33.
- Same endpoint. ~15x cost difference.
- **Action:** LLM gateway with per-team budget caps.

### Notes
Token spend is like network egress. You meter it, you budget it, you throttle it. At Sonnet pricing, a simple ticket costs about two cents. A ticket with a pasted runbook costs about thirty-three cents. Same endpoint, fifteen to twenty X cost difference depending on input size. Without a gateway, one careless user pasting large documents can burn through your daily budget in an afternoon. Anthropic published that multi-agent runs use fifteen times the tokens of a single chat call. Our ticket agent is simple — imagine a multi-agent research system.

---
## Slide 15: Q5 — Are retries safe?

### Slide Content
- **Microservice:** Idempotency keys. You designed for this.
- **Our agent:** First run suggests "restart payments." Retry: LLM picks DIFFERENT action.
- **Action:** Idempotency at the tool layer. Not the request layer.

### Notes
The LLM is non-deterministic. Same input, different output. If a tool does something mutating — creates a ticket, sends a message, assigns someone — that tool needs an idempotency key. Read-only tools are safe to retry. Code-review your tools the same way you'd review a database migration.

---
## Slide 16: Q6 — Where does state live?

### Slide Content
- **Microservice:** Postgres. Redis. You chose it.
- **Our agent:** Conversation history, KV cache, agent scratchpad, vector DB.
- Pod restarts mid-ticket → session is gone.
- **Action:** Externalize state to Redis from day one.

### Notes
The orchestrator's default in-memory state will lose your session on restart. Externalize from day one. Also: configure prompt caching with a long TTL. Anthropic supports one hour versus the default five minutes. ProjectDiscovery went from ten percent to eighty-four percent cache hits. Up to fifty-nine percent cost reduction overall. That's not a nice-to-have, that's a must.

---
## Slide 17: Q7 — Deploy and rollback?

### Slide Content
- **Microservice:** Your code changes → behavior changes.
- **Our agent:** Behavior changes when ANY of these change:
  1. Your code
  2. The system prompt
  3. The model version (provider silently updates)
- **Action:** Pin model versions. Treat prompts as code.

### Notes
Never use 'claude-sonnet-latest'. Pin it: 'claude-sonnet-4-5-20250929'. Version the system prompt in git. If the provider pushes a new model version and your agent starts giving worse summaries, you need to be able to roll back to the previous model version. Treat the prompt like code — diff it, review it, ship it through CI.

---
## Slide 18: Q8 — Protecting downstream?

### Slide Content
- **Microservice:** Rate limits, circuit breakers. Solved.
- **Our agent:** LLM decides "check all incidents." Fires `list_recent_incidents` 200× in a loop.
- **Action:** Per-session tool-call cap. Tool-level timeout.
- The agent is a careless intern with API access.

### Notes
ProjectDiscovery's production agent averages twenty-six steps and forty tool calls per task. That's your downstream load multiplier from a SINGLE user request. Now multiply by five hundred users. A per-session tool-call cap and tool-level timeouts are not optional. Think of it this way: the agent is a careless intern with API access. Protect your services accordingly.

---
## Slide 19: The 5 resources an agent consumes

### Slide Content

| Resource | Example | Scale with |
|---|---|---|
| Tokens | ~4K tokens/ticket | Budget caps, caching |
| GPU VRAM | KV cache: ~0.3MB/token (GQA) | More replicas, PagedAttention |
| Sessions | 50 concurrent tickets | More agent pods |
| Tool fan-out | 3 calls × 200 tickets = 600 | Downstream rate limits |
| Context window | System prompt + ticket + hits | Summarization, chunking |

### Notes
Each of these maps to a familiar DevOps concept. Tokens are network egress — metered, budgeted, throttled. VRAM is memory — but it scales non-linearly with batch size. Sessions are connections. Tool fan-out is downstream RPS. Context window is per-process memory with a hard ceiling. Five resources, each with a metric and a knob. If you remember nothing else from the resource model, remember this mapping.

**KV cache explained:** During autoregressive generation, the model produces tokens one at a time. At each step, the attention mechanism needs the Key and Value tensors from all previous tokens. Without caching, you'd recompute these for every prior token on every new generation step — O(n²) redundant work. The KV cache stores the K and V projections from each layer for all previously generated tokens, so each forward pass only computes K/V for the new token and appends it to the cache. For infra, this matters because: (1) KV cache dominates GPU memory for long sequences — tens of GB per request on a 70B model; (2) more concurrent requests = more KV caches in VRAM = less room for batch size, which is the core tension KEDA/vLLM autoscaling manages; (3) PagedAttention (vLLM) treats KV cache like virtual memory pages to reduce fragmentation; (4) prefix caching lets shared system prompts share KV cache entries across requests. The vLLM metric `gpu_cache_usage_perc` is often a better autoscaling signal than raw QPS because it reflects actual memory pressure.

---
## Slide 20: The token math

### Slide Content
- Simple ticket: 4K tokens × $3/MTok = ~$0.02
- With pasted runbook: 100K tokens = ~$0.33
- 500 users × 10 tickets/day = ~$100/day
- One bad day with long tickets: $800+
- Prompt caching drops this up to 90%.
- The system prompt (2K tokens) is the same every call.

### Notes
Let's do the math at current Claude Sonnet pricing — three dollars per million input tokens, fifteen dollars per million output tokens. A simple ticket with four thousand input tokens and five hundred output tokens costs about two cents. A ticket where someone pasted a fifty-page runbook — a hundred thousand input tokens — costs about thirty-three cents. That's roughly a fifteen to twenty X cost difference from the same endpoint. Five hundred users at ten tickets a day, mostly simple, that's about a hundred dollars a day. One bad day where people paste long documents, you're looking at eight hundred plus. Prompt caching can cut input token costs by up to ninety percent. The system prompt doesn't change between calls — that's the easiest cache win in the stack.

---
## Slide 21: Two worlds — Self-hosted vs PaaS

### Slide Content

| | Self-hosted (vLLM, KAITO) | PaaS (Anthropic, Azure) |
|---|---|---|
| Who runs model? | You. On your GPUs. | The provider. |
| Bottleneck | GPU queue depth | Provider rate limits |
| Scale inference | Add GPU pods | More quotas / providers |
| You control | Everything | Nothing below the API |

Most teams start with PaaS.

### Notes
This is the split. If you self-host, you control the inference layer — Demo 1 shows that. If you use PaaS, and most of you will, the inference layer is the provider's problem. YOUR problem is rate limits, cost, and failover. Demo 2 shows that. Most teams should start with PaaS plus a gateway, and only self-host when there's a clear reason — regulated data, fine-tuned model, or sustained inference volume where GPU TCO beats per-token pricing.

---
## Slide 22: PaaS terminology

### Slide Content

| Term | What it means | Our ticket agent |
|---|---|---|
| TPM | Tokens Per Minute — throughput ceiling | 800K TPM needed |
| RPM | Requests Per Minute — concurrency ceiling | 800 RPM needed |
| 429 | Too Many Requests — you hit the limit | Tickets fail. Timeouts. |
| TTFT | Time To First Token | Agent's perceived latency |

### Notes
These are the numbers you need to understand. Two hundred tickets times four thousand tokens each gives you eight hundred thousand tokens per minute needed. Two hundred tickets times four LLM calls each is eight hundred requests per minute. If your API key's limit is lower than that, you're going to hit 429s. And when you do, tickets start failing, users see timeouts, and your agent looks broken even though your pods are perfectly healthy.

---
## Slide 23: What a 429 looks like

### Slide Content
- Monday morning. 200 tickets. 800 LLM calls/min.
- Your API key: 100K TPM limit.

```
08:01  200 tickets arrive. Agent starts processing.
08:02  TPM: 98K/100K. Requests queuing.
08:03  429 - "Rate limit exceeded. Retry after 12s."
08:04  Backlog: 140 tickets. Users see timeouts.
08:06  Requests trickle through. 6-min delay.
```

The agent equivalent of "pods can't schedule — no CPU available."

### Notes
This is what it actually looks like. Eight oh one, tickets arrive. Eight oh two, you're at ninety-eight percent of your TPM limit. Eight oh three, you hit the wall — 429, rate limit exceeded, retry after twelve seconds. By eight oh four, you have a hundred and forty tickets in the backlog. Users are seeing six-minute delays. This is the agent equivalent of 'pods can't schedule, no CPU available.' Except your monitoring shows everything is green.

---
## Slide 24: The LLM gateway

### Slide Content
- Sits between your agent and the providers.
- Same concept as API gateway — but for LLM traffic.
- Routes across multiple API keys (load balance)
- Fails over between providers (Anthropic → Azure)
- Caches repeated prompts (reduce token cost)
- Enforces budgets per team (prevent bill explosion)
- Retries with backoff on 429s (transparent)
- Total capacity: 500K TPM instead of 100K.

### Notes
Think of it as nginx or envoy for LLM calls. Your agent code points at one endpoint. The gateway handles the rest — routing, failover, caching, budgets, retries. The agent doesn't know or care which provider actually served the request. With five API keys across three providers, you go from a hundred thousand TPM to five hundred thousand. That's your scaling lever in the PaaS world.

---
## Slide 25: Making it cloud-agnostic

### Slide Content
- One endpoint. Any backend. No SDK rewrites.

```python
# Your agent code - never changes
client = OpenAI(
    base_url="http://llm-gateway:4000/v1",
    api_key="team-platform-eng-key",
)
response = client.chat.completions.create(
    model="smart-model",  # alias - gateway resolves
    messages=[...]
)
```

Behind the gateway: Anthropic, Azure, Bedrock, vLLM — doesn't matter.

### Notes
This is the same pattern as abstracting your database behind an ORM, or your cloud behind Terraform. One interface, multiple backends. Your agent code calls one endpoint. Behind the gateway: Anthropic, Azure, Bedrock, your own vLLM — doesn't matter. When you want to switch models or add a new provider, it's a config change in the gateway, not a code change in your agent.

---
## Slide 26: PaaS scaling — the full picture

### Slide Content

| Problem | Solution |
|---|---|
| Rate limits (429) | Multi-key + multi-provider behind gateway |
| Bill explosion | Per-team TPM caps + budget limits |
| Single provider failure | Automatic failover chain |
| Repeated prefix costs | Prompt caching (system prompt is static) |
| Vendor lock-in | OpenAI-compatible interface — swap in config |

All of this is config, not code.

### Notes
This is the 'do this Monday' slide for PaaS users. You don't need GPUs, you don't need KEDA, you don't need Prometheus. You need a gateway with these five capabilities configured. Rate limits, budget caps, failover, caching, and a standard interface. All of this is config, not code. Thirty lines of YAML.

---
## Slide 27: Demo 1 — Scaling inference

### Slide Content
- **Path A — Self-hosted (vLLM + KEDA):**
  Scale on `num_requests_waiting`. KEDA adds GPU pods.
- **Path B — PaaS (Gateway + multi-provider):**
  Distribute across keys/providers. Gateway handles 429s.
- Same concept: detect saturation → add capacity.

```yaml
triggers:
  - type: external
    metadata:
      metricName: vllm:num_requests_waiting
      targetValue: "10"
```

### Notes
Let me show you what this looks like in practice. In the demo you'll see: one vLLM pod running Phi-4-mini on a single A100. CPU is at six percent. GPU is at a hundred. I run a load script — fifty concurrent requests. Watch num_requests_waiting climb to fifty-eight. KEDA fires a second pod, then a third. Queue drains. Latency drops. When I cut traffic, KEDA's three-hundred-second scale-down stabilization holds the replicas. This is NOT a bug — loading a model from storage takes thirty to ninety seconds. The cooldown protects against thrashing.

---
## Slide 28: Quality & monitoring

### Slide Content
- **Klarna 2024:** 2.3M conversations/month. Metrics looked great.
- **Klarna 2025:** Walk-back. "Resolved" ≠ "resolved well."

| Tier | What it tells you |
|---|---|
| Engine | Is the LLM keeping up? (queue, TTFT, cache) |
| Application | Is the agent completing tasks? (sessions, duration) |
| Cost | Am I overspending? (tokens/session, $/session) |
| Quality | Is the agent giving GOOD answers? (eval score) |

Most teams instrument tiers 1-3. Klarna skipped 4.

### Notes
Klarna's story is the cautionary tale. In 2024, their agent handled two point three million conversations a month. Looked great on metrics. In 2025, they walked it back. Customers complained about quality. 'Resolved' didn't mean 'resolved well.' They had metrics on throughput. They had no metrics on quality. The lesson: the infra held. The scaling worked. The SLO was wrong. They optimized for 'percent resolved without escalation' and missed the thing that mattered. Build the eval harness before you build the second agent. Most teams instrument tiers one through three — engine, application, cost. Klarna skipped tier four — quality. That's what bit them.

---
## Slide 29: Demo 2 — LiteLLM Gateway

### Slide Content
- The "do this Monday" move. One config file:
- Prompt caching (up to 90% cost reduction)
- Per-team budget caps ($5/team/month)
- Auto-failover (Anthropic → Azure OpenAI)
- Spend dashboard (who's burning tokens?)

```yaml
litellm_settings:
  cache: true
  fallbacks:
    - claude-sonnet: ["azure-gpt4o-fallback"]
```

### Notes
This is the demo I want you to replicate on Monday. In the demo you'll see: a small Python agent calling Claude Sonnet via LiteLLM. One endpoint. No Anthropic SDK, no Bedrock SDK. Same OpenAI-compatible API. Run the agent five times. First call: full cost. Calls two through five: eighty percent cheaper, because the system prompt and tool definitions haven't changed — prompt caching kicks in. Then I cut Anthropic's API. The next request routes to Azure OpenAI automatically. The agent doesn't notice. Finally, a tenant blows past their five-dollar budget. The proxy returns BudgetExceeded BEFORE it ever hits Anthropic. Cost control without writing application code. No GPU needed. Works with any provider. Thirty lines of YAML.

---
## Slide 30: The Monday checklist

### Slide Content
- **Today:**
  1. Find your CPU HPA on anything calling an LLM. It's lying to you.
  2. Stand up an LLM gateway. Set a budget cap.
- **This week:**
  3. Profile one agent run end-to-end. Find the real bottleneck.
  4. Build a 20-prompt eval harness. Track quality over time.
  5. Instrument with OpenTelemetry GenAI conventions.

### Notes
I'm going to read this slowly because people are going to photograph it. Today: find every CPU or memory HPA on a workload that talks to an LLM. It's lying to you. Today: stand up an LLM gateway, even a single instance. Set a budget cap. This week: profile one realistic agent run end-to-end. You'll find the bottleneck — spoiler, it's the LLM. This week: build a twenty-prompt offline eval harness. The Klarna lesson — you can't detect quality regressions without it. This week: instrument with OpenTelemetry GenAI semantic conventions. Pick a backend. Don't go to prod blind.

---
## Slide 31: The takeaway

### Slide Content
- You already know how to scale workloads.
- An agent is a workload with:
  - A slow, expensive, rate-limited dependency (the LLM)
  - Non-deterministic behavior (same input, different output)
  - Variable cost per request (10-20x range)
  - A quality dimension with no automatic metric
- Same playbook. New column.
- You're not behind — you just need the mapping.

### Notes
The repo for both demos is on GitHub. Clone it, run it on your AKS or EKS, and you have a working production-shaped agent platform by end of day. The framework is yours to use Monday morning. You already know how to scale workloads. An agent is a workload with a slow, expensive, rate-limited dependency, non-deterministic behavior, variable cost per request, and a quality dimension with no automatic metric. Same playbook. New column. You're not behind — you just need the mapping. Questions?
