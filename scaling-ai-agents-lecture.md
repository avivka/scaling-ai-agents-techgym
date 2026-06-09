# Scaling AI Agents in Production: A Senior DevOps Playbook

> **Speaker:** Aviv Kabesa — Cloud Solutions Architect
> **Audience:** Senior DevOps / Platform / SRE engineers (TechGym DevOps program)
> **Duration:** 40 minutes (talk + 2 pre-recorded demos + Q&A buffer)
> **Format:** Talk + 2 pre-recorded demos (re-runnable from a public repo)
> **Status:** Lecture plan — speaker notes, slide hints, demo recipes

---

## The one thing the audience should leave with

> **Scaling AI agents is not a new discipline. It's the same DevOps playbook you already run — same questions about bottleneck, resource consumption, retry safety, rollback, observability, downstream protection — answered with new metrics, new costs, and a new failure surface. After this session you can walk into a meeting where someone says "we're shipping an agent next month" and you'll know which questions to ask, which numbers to demand, and which knobs to turn.**

That single paragraph is the abstract for the calendar invite, and it's the closing slide. Everything in between is in service of it.

## Why this talk now

Past TechGym DevOps sessions on AI — *Agentic DevOps with Copilot* (Idit Bnaya), *AI-Agentic Journey: Scaling Developer Velocity* (Elhai Efrat), *Augmenting Platform Engineering with AI* (Hila Fish), *Kubernetes and AI using KAITO* (Aviv, May 2025), *Monitoring with AI* (Aviv, Nov 2025) — all treat AI as **a tool that helps the developer or the operator**.

This is the missing inverse: **AI agents as the production workload itself**. When the agent becomes a tier-1 service in your platform, the questions shift from "how do I prompt this thing" to "what is the SLO, what do I autoscale on, how do I keep the bill predictable, what blows up at 100× concurrency?"

Senior DevOps engineers know HPA, KEDA, queue-based scaling, blue/green, idempotency keys, circuit breakers. They don't usually know `vllm:num_requests_waiting`, KV-cache pressure, prefix-cache hit rate, or that an agent run uses ~15× the tokens of a chat call. The job of this talk is to bridge those two vocabularies.

## Learning outcomes

After 40 minutes the audience can:

1. Run the **eight-question framework** on any new agent project — same questions a senior DevOps engineer asks about any new service, with the agent-flavored answer for each.
2. Name the **five resources an agent consumes** (tokens, KV cache / GPU memory, concurrent sessions, tool fan-out, context window) and which scaling primitive maps to each.
3. Replace CPU/memory HPA with the right inference-aware signals — queue depth, KV-cache pressure, TTFT — and write the YAML.
4. Build a 20-prompt eval harness, instrument the agent with OpenTelemetry GenAI semantic conventions, and pick an observability stack.
5. Cite at least three real production stories (Klarna walk-back, Anthropic multi-agent research, NVIDIA AI-Q, ProjectDiscovery Neo) — including the failure modes, not just the headline numbers.
6. Clone both demo repos and run them on their own AKS or EKS by end of day.

## What the audience already knows (don't re-teach)

- Kubernetes deployments, HPA, KEDA `ScaledObject`, Prometheus
- Idempotency, circuit breakers, bulkheads, blue/green, canaries
- The shape of an OpenAI-compatible chat completions API call
- What a queue scaler looks like (RabbitMQ / SQS / Kafka triggers)

## Agenda (40 min, with minute marks)

| Time | Section | Goal |
|---|---|---|
| 0–2 | Cold open + the gap | Hook: HPA scales on CPU, KEDA on a queue — neither helps you here |
| 2–5 | What an agent is, operationally | Common vocabulary; the "tools-in-a-loop" mental model |
| 5–13 | **The 8 DevOps questions framework** | The spine. Side-by-side: microservice answer vs agent answer |
| 13–18 | **What an agent actually consumes** | The 5-resource model. Concrete numbers (KV cache, tokens, fan-out) |
| 18–23 | **Demo 1 (recorded):** vLLM + KEDA on `vllm:num_requests_waiting` | Show the new metric replace CPU |
| 23–29 | **Eval, testing, monitoring** | How to know your load before and during prod. OTel GenAI conventions |
| 29–34 | **Demo 2 (recorded):** LiteLLM gateway — budgets, caching, fallback | The "do this on Monday" demo |
| 34–38 | Real production stories | Klarna (with walk-back), Anthropic multi-agent, NVIDIA AI-Q, ProjectDiscovery |
| 38–40 | Monday checklist + Q&A handoff | Leave with the repo and a checklist |

---

## Section 1 — Cold open + the gap (0:00–2:00)

**Slide:** Side-by-side. Left, a 2018 HPA YAML scaling on `cpu: 70%`. Right, a 2026 `ScaledObject` scaling on `vllm:num_requests_waiting`. Title: "What changed, and what didn't."

**Talking points:**

- "Show of hands. Who's running an HPA on CPU in prod? On request rate or queue depth via KEDA? On something else?"
- "Now — anyone here whose team is running anything that talks to an LLM? Calls tools? Multi-agent? For everyone in that last group: your autoscaler is probably lying to you, and your bill is probably surprising you. We're going to fix both."
- "The throughline today: nothing about agent scaling is *unfamiliar*. The questions are the same questions you've been asking for ten years. The metrics, the tools, and the dollar amounts change. The questions don't."

Don't spend any time on "AI is changing the world." This room has heard it. Get to the technical content.

---

## Section 2 — What an agent is, operationally (2:00–5:00)

The cleanest definition is from Anthropic's June 2025 engineering post on their multi-agent research system: *"a multi-agent system consists of multiple agents (LLMs autonomously using tools in a loop) working together."* ([anthropic.com/engineering/multi-agent-research-system](https://www.anthropic.com/engineering/multi-agent-research-system))

Three operationally relevant words: **LLM**, **tools**, **loop**.

**Show this on the slide as code, not as a diagram:**

```python
messages = [system_prompt, user_question]
tools = [list_pods, get_logs, restart_deployment]   # functions you advertise

while True:
    response = llm(messages, tools=tools)           # remote call to GPU box
    if response.is_final_answer:
        return response.text
    tool_result = run_tool(response.tool_name, response.tool_args)
    messages.append(response)
    messages.append(tool_result)
```

**The single line to land:** "The LLM is not the agent. The LLM is a remote function. The agent is your code — the loop, the tools, the prompt, the state, the exit condition. From a DevOps angle, an agent is a stateful long-running session that fans out to a slow remote dependency dozens of times per request."

**Two facts that frame the rest of the talk:**

- **An agent run uses ~4× more tokens than a single chat call. Multi-agent runs use ~15× more.** That's Anthropic's published number from running Claude Research in production. ([anthropic.com/engineering/multi-agent-research-system](https://www.anthropic.com/engineering/multi-agent-research-system))
- **Same prompt, same agent, two different runs can take very different paths.** The control plane is non-deterministic. Retries are not safe by default. Idempotency moves to the tool layer.

How an agent runs in practice — three deployment shapes:

1. **Embedded in an existing service.** Function call inside your app. 90% of "we shipped an agent" stories are this. New dependency: an LLM provider.
2. **Dedicated agent service.** Own deployment, own scaling profile. Right shape when multiple consumers share the agent or when sessions need different scaling math from the rest of the app.
3. **Managed agent runtime.** Anthropic Managed Agents, Bedrock Agents, OpenAI Assistants, Vertex Agent Builder. They run the loop and the sandbox; you give up portability.

In all three, the physical layout is the same: agent process (yours) → LLM API (theirs or your GPU cluster) → tools (your existing services and MCP servers) → state store (Redis/Postgres). The agent process is the conductor. Everything else is downstream.

---

## Section 3 — The 8 DevOps questions framework (5:00–13:00) — *the spine of the talk*

**Slide layout for this section:** one slide per question, three columns: *Question / Microservice answer / Agent answer*. Small action line at the bottom of each. The audience will photograph these slides — make them readable.

**Speaker note:** ~1 minute per question. Eight questions × 1 min = 8 min. Don't dwell. The point is the *shape* of the comparison, not a deep dive on any one row.

### Q1 — "What's a single request actually doing?"

| | |
|---|---|
| **Microservice** | An HTTP request maps to a known code path, returns in ms to a couple of seconds, stateless. RPS is the natural unit. |
| **Agent** | A "request" is a session. It can run for 5 seconds or 5 minutes, spawn 40 tool calls, and hold a connection open the whole time. RPS lies. |
| **Action** | Measure *concurrent active sessions* (saturation), *p95 session duration* (SLO), *tool calls per session* (fan-out). RPS is a footnote. |

### Q2 — "Where's the bottleneck?"

| | |
|---|---|
| **Microservice** | CPU, memory, downstream DB, network. You profile and find it. |
| **Agent** | Almost always the LLM. It's the slowest, most expensive, most rate-limited dependency in the system. NVIDIA's published profile of the AI-Q research agent identified the Llama Nemotron 49B inference call as the bottleneck on day one. |
| **Action** | Profile *one* user run end-to-end before you load test. Don't optimize anything else until you've confirmed the LLM is your wall. |

### Q3 — "What metric do I autoscale on?"

| | |
|---|---|
| **Microservice** | CPU%, RPS, queue depth via KEDA. Solved problem. |
| **Agent** | Different metric per tier. Agent worker pods → concurrent sessions / in-flight HTTP. Inference pods → `vllm:num_requests_waiting`, `vllm:gpu_cache_usage_perc`, TTFT as guardrail. CPU is meaningless either way. |
| **Action** | Two `ScaledObject`s, two different signals. KEDA HTTP scaler for the agent tier; KEDA Prometheus or KAITO scaler for the inference tier. |

### Q4 — "What's the cost model?"

| | |
|---|---|
| **Microservice** | Mostly fixed compute. Linear-ish with traffic. Predictable. |
| **Agent** | Per-request cost varies by 1–2 orders of magnitude. Anthropic's number: multi-agent runs use ~15× the tokens of a single chat call. One runaway prompt can spend more in a minute than your team does in a day. |
| **Action** | Treat token spend like network egress — meter, budget, throttle. LLM gateway with `max_budget` and `tpm_limit` per tenant. The throttle has to live at the gateway, not in app code. |

### Q5 — "Are retries safe?"

| | |
|---|---|
| **Microservice** | You designed for it. Idempotency keys, exactly-once semantics where it matters. |
| **Agent** | *Not safe by default.* The LLM is non-deterministic — same prompt can pick a different tool. If the first attempt sent an email and timed out, the retry sends a second email. |
| **Action** | Idempotency keys at the *tool* layer, not the request layer. Read tools are safe to retry; write tools need keys. Code-review tools the way you'd review a database migration. |

### Q6 — "Where does state live?"

| | |
|---|---|
| **Microservice** | Postgres, Redis, your session store. You picked it. |
| **Agent** | Four places: conversation history (your session store), KV cache (per inference pod), agent scratchpad (orchestrator memory), long-term memory (vector DB). Orchestrator's default in-memory state will lose your session on a pod restart. |
| **Action** | Externalize session state to Redis/Postgres from day one. Configure prefix caching with a long TTL (Anthropic supports 1-hour, default is 5min — the difference is 10% vs. 80%+ cache hits). For sticky-session routing across vLLM replicas, look at endpoint pickers (Kedify EPP, llm-d's IGW). |

### Q7 — "What does a deploy or rollback look like?"

| | |
|---|---|
| **Microservice** | Code change → blue/green or rolling. Behavior changes when you change code. |
| **Agent** | Behavior changes when **any** of three things change: code, system prompt, or model version. Provider quietly upgrading from Sonnet 4.5 to 4.6 is a deploy you didn't make. |
| **Action** | Pin model versions explicitly (`claude-sonnet-4-5-20250929`, never `latest`). Treat the system prompt as code — version, diff-review, ship through the same pipeline. Shadow-traffic new model versions before promoting. |

### Q8 — "How do I protect downstream services?"

| | |
|---|---|
| **Microservice** | Rate limits, circuit breakers, bulkheads. Solved. |
| **Agent** | All of the above, plus: a single agent run can fan out to 40 tool calls. ProjectDiscovery's Neo agent published an average of 26 steps and 40 tool calls per task. One LLM hallucinating "let me check this for every customer" can DDoS your own DB. |
| **Action** | Per-session tool-call rate limits. Total-tool-call cap per session. Tool-level timeouts. Treat your own internal services as if a careless intern is calling them in a loop — because effectively that's what an agent is. |

**Closing line for the section:** "Eight questions, none of them new. The mental moves are the same — saturation signal, cost model, idempotency, state, deploy safety, downstream protection. The vocabulary is new. Senior DevOps engineers are not behind on this; the job is mapping your existing instincts onto a new column."

---

## Section 4 — What an agent actually consumes (13:00–18:00)

**The framing question this section answers:** *"When I scale a regular K8s deployment, I look at what resources my app burns — CPU, memory, disk I/O, network. What's the equivalent for an agent?"*

The answer: there's a 5-resource model, not a 4-resource model. Each one maps to a different scaling primitive.

**Slide:** A 5-row table on screen, talked through one row at a time.

| Resource | What it is | What it maps to in DevOps land | How to measure |
|---|---|---|---|
| **Tokens** | Input + output tokens per request. Your bill, your rate limit. | Network egress (metered, budgeted, throttled) | Tokens per session p95, prompt-cache hit rate |
| **GPU VRAM (KV cache)** | Per-token attention state, scales with batch × context | Memory in a regular service — but with non-linear scaling | `vllm:gpu_cache_usage_perc`, preemption rate |
| **Concurrent sessions** | Long-lived stateful conversations | HTTP keep-alive connections, goroutines | `num_requests_running`, agent-tier in-flight HTTP |
| **Tool fan-out** | Outbound tool calls per session | Downstream RPS — but amplified 10–40× | Tool calls per session p95, downstream service load |
| **Context window** | Per-session working memory budget | Per-process memory with a hard ceiling | Tokens-in-context p95, summarization-trigger rate |

### 4a. Tokens — the dominant resource

The single most useful framing: **tokens are network egress**. They're metered, billed by volume, rate-limited per identity, cacheable, and they're the first thing finance will ask about.

Two flavors with very different prices:
- **Input tokens** — what you send. Cacheable. Anthropic, OpenAI, Bedrock, Azure OpenAI all support prompt caching. Up to 90% cost reduction and 80% latency reduction on cached portions. ([developers.openai.com/api/docs/guides/prompt-caching](https://developers.openai.com/api/docs/guides/prompt-caching))
- **Output tokens** — what the model generates. Typically 5× the price of input tokens. Not cacheable.

For agents specifically, **prompt caching is not optional**. ProjectDiscovery's Neo security agent: average task runs 26 steps with 40 tool calls, 20K-token system prompt, *every step* re-sends the entire conversation. They went from single-digit cache hit rates to 84% with explicit cache breakpoints and 1-hour TTLs, which translated to 70% cost savings. ([projectdiscovery.io/blog/how-we-cut-llm-cost-with-prompt-caching](https://projectdiscovery.io/blog/how-we-cut-llm-cost-with-prompt-caching))

**Provider rate limits are the new "cluster capacity":**
- TPM = tokens per minute (your throughput ceiling)
- RPM = requests per minute (your concurrency ceiling)
- These are per-API-key. Multiple tenants on one key share the limit. Multi-key federation through a gateway is how production teams handle this.

### 4b. GPU VRAM — the resource that breaks intuition

If you self-host (vLLM, KAITO, TGI), VRAM is your real constraint. It splits into:

- **Model weights** — fixed cost. Llama 3.1 70B: ~140GB at FP16, ~35GB at INT4 quantization. ([blog.premai.io/llm-infrastructure-sizing](https://blog.premai.io/llm-infrastructure-sizing-from-hardware-requirements-to-production-capacity/))
- **KV cache** — variable cost. Scales with `batch_size × sequence_length`. Llama 3.1-70B FP16: ~2.5MB *per token*. An 8K-context request: ~20GB of KV cache. A batch of 32 concurrent requests: ~640GB. ([introl.com/blog/kv-cache-optimization-memory-efficiency-production-llms-guide](https://introl.com/blog/kv-cache-optimization-memory-efficiency-production-llms-guide))

The number on the slide: **KV cache often exceeds model weights in production**. The model loads fine for testing; production load OOMs. This is the gap between "VRAM calculator says it fits" and "we have ten users and the GPU is preempting requests."

vLLM's PagedAttention reduced KV-cache memory waste from 60–80% (traditional contiguous allocation) to under 4% by treating KV memory like OS virtual memory. That single optimization 2–4×'d throughput. ([introl.com/blog/kv-cache-optimization-memory-efficiency-production-llms-guide](https://introl.com/blog/kv-cache-optimization-memory-efficiency-production-llms-guide))

The DevOps-relevant control knobs (vLLM):
- `gpu_memory_utilization` (default 0.9) — fraction of VRAM available to KV cache
- `max_num_seqs` — concurrency cap per replica
- `max_num_batched_tokens` — per-batch token budget; smaller is better for ITL, larger is better for TTFT
- Watch for "Sequence group N is preempted by PreemptionMode.RECOMPUTE" — that's the engine telling you it's out of KV cache space ([docs.vllm.ai/en/stable/configuration/optimization](https://docs.vllm.ai/en/stable/configuration/optimization/))

### 4c. Concurrent sessions — the orchestrator's load

Each agent session is a long-lived stateful thing. Agent worker pods are CPU-light, memory-medium, I/O-heavy. The thing to watch isn't CPU% — it's **how many sessions in flight per pod**. Sessions hold connections open for seconds to minutes; ingress idle timeouts and load-balancer config will bite you long before CPU does.

### 4d. Tool fan-out — the downstream amplifier

A single user request becomes 10–40 tool calls. Your DB, APIs, MCP servers see this amplified. ProjectDiscovery published 40 tool calls per task average. NVIDIA's AI-Q research agent's Gantt charts show tool-call traffic dominating wall-clock time. ([developer.nvidia.com/blog/how-to-scale-your-langgraph-agents](https://developer.nvidia.com/blog/how-to-scale-your-langgraph-agents-in-production-from-a-single-user-to-1000-coworkers/))

### 4e. Context window — the per-session quota

Each session has a fixed budget (typically 128K–200K tokens for current frontier models, 1M for the largest). As the conversation grows, more of this is consumed. When it runs out, the session has to summarize/compact or fail. From an SRE angle: this is per-process memory with a hard ceiling. Plan for it.

**The line to land for this section:** "If you remember nothing else: tokens are your network egress, KV cache is your VRAM bottleneck, sessions are your concurrency unit, tool fan-out is your downstream load multiplier, context is your per-session memory ceiling. Five resources. Each one has a metric and a knob."

---

## Section 5 — Demo 1 (18:00–23:00)

**Title slide:** *Scaling vLLM on AKS with KEDA on `vllm:num_requests_waiting`*

This is the "the new metric, in action" demo. ~5 minutes of recorded video, narrated live.

**See the full recipe in [Appendix A](#appendix-a--demo-1-recipe-vllm--keda-on-aks).**

**Live narration outline:**

1. "One vLLM pod, Phi-4-mini on a single A100. CPU 6%. GPU 100%. CPU HPA never fires."
2. "I run a load script — 50 concurrent inference requests. Watch `vllm:num_requests_waiting` climb to 58."
3. "KEDA fires a second pod. Then a third. Queue drains. KV-cache pressure drops."
4. "I cut traffic. KEDA's 300s scale-down stabilization holds the replicas. This is *not* a bug — loading a 7B model from a PV takes 30–90 seconds. Scale-down protection matters."
5. "Same demo with the KAITO scaler — same idea, no Prometheus dependency. AKS-native path." ([blog.aks.azure.com/2026/02/03/autoscale-inference-workloads-with-kaito](https://blog.aks.azure.com/2026/02/03/autoscale-inference-workloads-with-kaito))

**Slide that stays up while video plays:** the `ScaledObject` YAML, big and readable. Audience will photograph it.

---

## Section 6 — Eval, testing, and monitoring (23:00–29:00)

**Framing question this section answers:** *"How do I know how much my agent is consuming, and how do I know it's not regressing?"*

Two halves: pre-production (load test, eval) and production (observability).

### 6a. Pre-production — profile before you scale

NVIDIA's published process for the AI-Q research agent is the cleanest playbook in print, and it's three steps:

1. **Profile a single-user run.** Run a representative task end-to-end. Capture a Gantt chart of where time goes. Identify the bottleneck. (For NVIDIA, this was a Llama Nemotron Super 49B call. Surprise: the LLM was the bottleneck. It almost always is.)
2. **Load test with realistic prompts.** Not "ping" prompts — actual representative tasks. Run them concurrently. Measure four numbers: completion rate, p95 task duration, **tokens per task**, **dollars per task**.
3. **Phased rollout with OTEL during ramp.** Don't go from 0 to 100% of traffic. Ramp 5% → 25% → 50% → 100%, and watch the eval dashboard at each step.

[developer.nvidia.com/blog/how-to-scale-your-langgraph-agents](https://developer.nvidia.com/blog/how-to-scale-your-langgraph-agents-in-production-from-a-single-user-to-1000-coworkers/)

**Build an offline eval harness.** Doesn't have to be fancy. 20–50 prompts that represent the real distribution of tasks. Each one labeled with the expected outcome. Run the agent against them. Score completion. Track the score over time. This is your pre-merge regression gate.

The Klarna lesson lives here: scaling worked, the infra held up. The thing that broke was the assumption that "% of tickets resolved without escalation" was a sufficient quality SLO. The eval harness is what catches that *before* prod.

### 6b. Production — instrument, observe, sample

**The standard:** OpenTelemetry GenAI Semantic Conventions. Started by the OTel GenAI SIG in April 2024. As of Q1 2026, most GenAI conventions are still in experimental status, but major vendors (Datadog from v1.37, Grafana, Honeycomb, New Relic) all natively support the conventions now. ([opentelemetry.io/docs/specs/semconv/gen-ai](https://opentelemetry.io/docs/specs/semconv/gen-ai/), [datadoghq.com/blog/llm-otel-semantic-convention](https://www.datadoghq.com/blog/llm-otel-semantic-convention/))

The shape of an instrumented agent run:

```
agent_execution                          [span]
├─ gen_ai.agent.name = "research-bot"
├─ gen_ai.operation.name = "agent_plan_and_execute"
├─ plan_step                             [span]
│  ├─ gen_ai.operation.name = "chat"
│  ├─ gen_ai.request.model = "claude-sonnet-4-5"
│  ├─ gen_ai.usage.input_tokens = 12450
│  ├─ gen_ai.usage.output_tokens = 387
│  └─ gen_ai.usage.cached_tokens = 11200   ← prompt cache hit
├─ tool_call (web_search)                [span]
│  ├─ gen_ai.tool.name = "web_search"
│  └─ http.status_code = 200
└─ ... (N more steps)
```

The win: **a span per LLM call and a span per tool call**, all under one parent agent-execution span. Token counts as attributes. Tool latency as span duration. End-to-end session as the root span.

**Observability stack — pick one:**

| Tool | When to pick it |
|---|---|
| **Langfuse** (MIT, self-host or cloud) | Open source, OTel-compatible, prompt management baked in. Default pick for teams that want control. |
| **LangSmith** | If you're all-in on LangChain/LangGraph. Native integration, one env var. |
| **Arize Phoenix** (Elastic 2.0) | OTel-native via OpenInference. Strong eval harness. Good for notebook-heavy workflows. |
| **Braintrust** | Eval-driven development with CI/CD merge gates. Closed source. |
| **Datadog LLM Observability** | If you already pay Datadog and want one pane of glass. Native OTel GenAI support since v1.37. |
| **Helicone** | Cheapest path. Proxy-based. Fine if eval isn't yet a need. |

The pragmatic answer: instrument with OpenTelemetry GenAI conventions or OpenLLMetry from Traceloop, and you can change backend later without rewriting.

### 6c. The metrics that matter — by tier

**Engine tier (vLLM / TGI / KAITO / Bedrock):**
- `vllm:num_requests_running`, `vllm:num_requests_waiting`
- `vllm:gpu_cache_usage_perc`
- `vllm:time_to_first_token_seconds`, `vllm:time_per_output_token_seconds`
- Preemption rate (the silent SLO killer)

**Application tier (your agent service):**
- Concurrent active sessions
- p95 session duration
- Tool calls per session p95
- Completion rate (sessions that hit a final answer vs got cut off)

**Cost tier (your gateway):**
- Tokens per session p95 (cached / uncached split)
- Dollars per session p95
- Prompt cache hit rate (want >70% for steady-state agent traffic)
- Per-tenant spend, in real time

**Quality tier (eval signal in production):**
- Sample 1–5% of production sessions through your eval harness
- Track completion-rate over time
- Alert on score regression vs the rolling baseline

**Real-life case — Klarna's blind spot.** Klarna had observability on the application metrics: 2.3M conversations a month, 80% reduction in resolution time, 25% drop in repeat inquiries. They didn't have it on quality. The walk-back happened because customers complained about lack of empathy on hard cases — a quality regression that the application metrics couldn't see. ([blog.langchain.com/customers-klarna](https://blog.langchain.com/customers-klarna/), [filtaglobal.com/blogs/case-study-ai-vs-human-customer-service](https://filtaglobal.com/blogs/case-study-ai-vs-human-customer-service/))

**The rule for senior DevOps:** if you're only instrumenting the first three tiers, you're going to ship a Klarna. The fourth tier — quality, sampled — is the one most teams skip and the one most likely to bite.

---

## Section 7 — Demo 2 (29:00–34:00)

**Title slide:** *LiteLLM gateway — prompt caching, per-tenant budget caps, automatic failover*

The "do this on Monday" demo. Closest thing to "best practice on a budget" that fits in 30 lines of YAML.

**See full recipe in [Appendix B](#appendix-b--demo-2-recipe-litellm-gateway-with-caching-budgets-and-fallback).**

**Live narration outline:**

1. "Small Python script — basic agent loop calling Claude Sonnet via LiteLLM. One endpoint. No Anthropic SDK, no Bedrock SDK. Same OpenAI-compatible API."
2. "LiteLLM dashboard — per-tenant spend in real time. Each tenant gets a virtual key with TPM cap and dollar budget."
3. "Run the agent 5 times. First call: full cost. Calls 2–5: 80% cheaper, courtesy of prompt caching, because the system prompt and tool definitions haven't changed."
4. "Cut Anthropic's API. Watch the fallback — LiteLLM routes to Azure OpenAI on the next request. The agent doesn't notice."
5. "Tenant blows past their budget. The proxy returns `BudgetExceeded` *before* it ever hits Anthropic. Cost control without writing application code."

**Slide that stays up while video plays:** *"Things this gets you for ~30 lines of YAML."*

- Prompt caching — up to 90% cost reduction on repeated prefixes
- Per-tenant budgets — no surprise bills
- Provider fallback — multi-cloud failover
- Spend tracking — per-key cost in your dashboard
- Single OpenAI-compatible endpoint — no SDK rewrites when you change models

---

## Section 8 — Real production stories (34:00–38:00)

Four minutes, four stories. The point isn't to retell the news. It's to extract the operational lesson and tie it back to the framework.

### 8a. Klarna — the case study with the walk-back (1 min)

**Headline (early 2024):** OpenAI-powered AI assistant handled 2/3 of customer service chats in its first month. 2.3M conversations, equivalent of 700 FTEs, average resolution dropped from 11 minutes to under 2, projected $40M profit improvement. Built on LangGraph + LangSmith. ([klarna.com/international/press](https://www.klarna.com/international/press/klarna-ai-assistant-handles-two-thirds-of-customer-service-chats-in-its-first-month/), [blog.langchain.com/customers-klarna](https://blog.langchain.com/customers-klarna/))

**Walk-back (mid-2025):** CEO publicly acknowledged over-rotating on cost. Customers complained about lack of empathy on complex issues. Pivoted to a hybrid model — AI for tier-1, humans for the rest. ([filtaglobal.com/blogs/case-study-ai-vs-human-customer-service](https://filtaglobal.com/blogs/case-study-ai-vs-human-customer-service/))

**The lesson:** scaling worked. Infra held under 2.3M conversations a month. The thing that broke wasn't infra — it was the SLO definition. They optimized for "% resolved without escalation" and missed quality. **Build the eval harness before you build the second agent.** Map this back to Q3 (autoscaling), Q8 (downstream protection), and Section 6 (eval harness).

### 8b. Anthropic's multi-agent research system — the token economics (1 min)

Direct quote from the published post: *"Agents typically use about 4× more tokens than chat interactions, and multi-agent systems use about 15× more tokens than chats."* ([anthropic.com/engineering/multi-agent-research-system](https://www.anthropic.com/engineering/multi-agent-research-system))

Architecture: Claude Opus lead agent plans, spawns parallel Claude Sonnet sub-agents, each with its own context window. Multi-agent system outperformed single-agent by 90.2% on Anthropic's internal research eval.

**Two takeaways:**
- Token spend is a first-class scaling axis. Capacity planning isn't "how many pods" — it's "how many tokens per second am I willing to buy." Maps back to Q4 (cost model).
- Sub-agents are isolation primitives, not just performance primitives. Each gets a fresh context window — same reasoning as microservices. Maps back to Q6 (state) and Section 4e (context window).

### 8c. NVIDIA AI-Q research agent — the profiling playbook (1 min)

Scaled a LangGraph agent from 1 user to 1,000 using their NeMo Agent Toolkit. Three steps: profile single-user, load test with sized workload, phased rollout with OpenTelemetry + Datadog.

The bottleneck — entirely predictable — was the LLM, specifically the Llama Nemotron Super 49B reasoning calls. They scaled by replicating the NIM (NVIDIA Inference Microservice) for that model. ([developer.nvidia.com/blog/how-to-scale-your-langgraph-agents](https://developer.nvidia.com/blog/how-to-scale-your-langgraph-agents-in-production-from-a-single-user-to-1000-coworkers/))

**Lesson:** the model is almost always the bottleneck. If your rollout plan doesn't include a profiling step, you don't have a rollout plan. Steal NVIDIA's three-step process wholesale. Maps back to Q2 (bottleneck) and Section 6a (pre-production profiling).

### 8d. ProjectDiscovery's Neo — the prompt-caching ROI (1 min)

Production security agent. Average task: 26 steps, 40 tool calls, 20K-token system prompt.

Without caching, every step re-sent the entire conversation. The "agentic tax" — cost compounds quadratically with task complexity.

With explicit cache breakpoints and 1-hour TTL:
- Cache hit rate: single-digit → 84%
- Cost reduction: 70% on a real production budget

Direct quote worth showing: *"Prompt caching is not optional for agentic systems. If your agents run more than 3–5 steps, you're leaving significant money on the table."* ([projectdiscovery.io/blog/how-we-cut-llm-cost-with-prompt-caching](https://projectdiscovery.io/blog/how-we-cut-llm-cost-with-prompt-caching))

**Lesson:** for any non-trivial agent, prompt caching is the highest-ROI optimization in the stack. It's also free — it ships with the API. The work is structuring your prompts so the prefix is stable. Maps back to Section 4a (tokens) and Q6 (state).

---

## Section 9 — Wrap, "Monday checklist" + Q&A (38:00–40:00)

**Slide:** A single-page Monday checklist. Read it slowly. People will photograph it.

> ### Monday morning
> 1. Find every CPU/memory HPA on a workload that talks to a GPU. Add a `# wrong scaler` comment. Acknowledging is the first step.
> 2. Check whether your inference engine emits Prometheus metrics. If yes, scrape `*_num_requests_waiting`, `*_gpu_cache_usage_perc`, `*_time_to_first_token_seconds`. If no, switch engines.
>
> ### Monday afternoon
> 3. Stand up an LLM gateway (LiteLLM, Bifrost, Portkey — pick one). Even a single instance gives you spend tracking, caching, and a single endpoint.
> 4. Set a per-tenant budget cap and a TPM limit. If you have one tenant today, you have a budget per app. If you'll have ten tenants tomorrow, you've already built the throttle.
>
> ### This week
> 5. Build a 20-prompt offline eval harness. The Klarna lesson: you can't detect quality regressions without it.
> 6. Instrument with OpenTelemetry GenAI semantic conventions. Pick a backend (Langfuse, Phoenix, LangSmith, Datadog). Don't go to prod blind.
> 7. Profile one realistic user run end-to-end. Identify the bottleneck. (Spoiler: it's the LLM.) Steal NVIDIA's three-step playbook.
>
> ### Before the next agent
> 8. Build the eval harness *before* the second agent. The cost of retrofitting it grows linearly with the number of agents you're already running.

**Closing line:** "Repo for both demos is on GitHub. Clone it, run it on your AKS or EKS, and you have a working production-shaped agent platform by EOD. The framework is yours to use Monday morning. Questions?"

---

## Appendix A — Demo 1 recipe (vLLM + KEDA on AKS)

**Goal:** show queue-depth-based autoscaling for an LLM, and what changes vs. CPU HPA.

**Recording length:** 5–6 min. **Pre-record. Always pre-record.** Live `kubectl` demos die in front of senior engineers.

### Prereqs (audience can replicate)

- AKS cluster with at least 2× GPU nodes (`Standard_NC24ads_A100_v4` or equivalent)
- KEDA installed: `helm install keda kedacore/keda -n keda --create-namespace`
- One of:
  - **Path A (vendor-neutral):** Prometheus + a vLLM deployment (`vllm/vllm-openai` image), with Prometheus scraping `/metrics`
  - **Path B (Azure-native):** KAITO v0.8.0+ with InferenceSet controller and KAITO KEDA scaler enabled

I recommend recording **Path B** (shorter, extends Aviv's prior KAITO talk), with **Path A** as a written walkthrough for non-Azure users.

### Path B walkthrough

**Step 1.** Show a `KAITO InferenceSet` for `phi-4-mini`:

```yaml
apiVersion: kaito.sh/v1alpha1
kind: InferenceSet
metadata:
  name: phi-4-mini
spec:
  labelSelector:
    matchLabels:
      apps: phi-4-mini
  replicas: 1
  template:
    inference:
      preset:
        accessMode: public
        name: phi-4-mini-instruct
      resource:
        instanceType: Standard_NC24ads_A100_v4
```

**Step 2.** Show the `ScaledObject`:

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: phi-4-mini
  annotations:
    scaledobject.kaito.sh/managed-by: keda-kaito-scaler
spec:
  scaleTargetRef:
    apiVersion: kaito.sh/v1alpha1
    kind: InferenceSet
    name: phi-4-mini
  minReplicaCount: 1
  maxReplicaCount: 5
  advanced:
    horizontalPodAutoscalerConfig:
      behavior:
        scaleUp:
          stabilizationWindowSeconds: 60
          policies: [{ type: Pods, value: 1, periodSeconds: 300 }]
        scaleDown:
          stabilizationWindowSeconds: 300
          policies: [{ type: Pods, value: 1, periodSeconds: 600 }]
  triggers:
    - type: external
      metadata:
        scalerAddress: keda-kaito-scaler.kaito-workspace.svc:9090
        metricName: vllm:num_requests_waiting
        targetValue: "10"
```

Reference: [kaito-project.github.io/kaito/docs/keda-autoscaler-inference](https://kaito-project.github.io/kaito/docs/keda-autoscaler-inference/)

**Step 3.** Split terminal:
- Top: `watch kubectl describe hpa keda-hpa-phi-4-mini`
- Bottom: load script firing 50 concurrent requests with `--max-tokens 512` so they actually queue

**Step 4.** Show the HPA description: `s0-vllm:num_requests_waiting (target average value): 58 / 10`. This is the moment the audience sees the new metric in action.

**Step 5.** Show pods scale 1 → 2 → 3. Queue drains. KV-cache pressure drops on the Grafana dashboard.

**Step 6.** Cut traffic. Walk through the 300s scale-down stabilization — protection against thrashing when model load takes 30–90s.

### Repo structure

```
techgym-agent-scaling/
├── demo-1-keda-vllm/
│   ├── README.md
│   ├── 00-prereqs.sh
│   ├── 01-inferenceset.yaml
│   ├── 02-scaledobject.yaml
│   ├── 03-load-test.py
│   └── grafana/
│       └── dashboard.json
```

### What attendees learn

- Why CPU HPA never fires for GPU workloads
- How to read `num_requests_waiting` and reason about it
- How `stabilizationWindowSeconds` interacts with model load time
- What a KEDA external scaler looks like under the hood

---

## Appendix B — Demo 2 recipe (LiteLLM gateway with caching, budgets, fallback)

**Goal:** show how a 30-line gateway config gives you production-grade cost control, multi-provider failover, and a single endpoint.

**Recording length:** 4–5 min.

### Prereqs

- Any K8s cluster (no GPU needed)
- Redis (`bitnami/redis` chart)
- PostgreSQL (`bitnami/postgresql` chart)
- API keys for at least two providers (Anthropic + Azure OpenAI, or OpenAI + Bedrock)

### Walkthrough

**Step 1.** LiteLLM `config.yaml`:

```yaml
model_list:
  - model_name: claude-sonnet-primary
    litellm_params:
      model: anthropic/claude-sonnet-4-5
      api_key: os.environ/ANTHROPIC_API_KEY
    model_info:
      id: anthropic-claude-primary

  - model_name: claude-sonnet-primary   # Same alias, different backend = failover
    litellm_params:
      model: azure/gpt-4o
      api_base: https://eastus.openai.azure.com/
      api_key: os.environ/AZURE_API_KEY
      api_version: "2024-08-01-preview"
    model_info:
      id: azure-gpt4o-fallback

litellm_settings:
  cache: true
  cache_params:
    type: redis
    host: redis.litellm.svc.cluster.local
    port: 6379
  num_retries: 2
  retry_after: 5
  fallbacks:
    - claude-sonnet-primary: ["azure-gpt4o-fallback"]
  service_callbacks: ["prometheus"]   # OTel-compatible metrics

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
  database_url: os.environ/DATABASE_URL
```

References: [docs.litellm.ai/docs/proxy/config_settings](https://docs.litellm.ai/docs/proxy/config_settings), [docs.litellm.ai/docs/proxy/caching](https://docs.litellm.ai/docs/proxy/caching)

**Step 2.** Create a tenant key with budget:

```bash
curl -X POST http://litellm:4000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -d '{
    "team_id": "techgym-demo",
    "tpm_limit": 100000,
    "rpm_limit": 60,
    "max_budget": 5.00,
    "budget_duration": "30d"
  }'
```

**Step 3.** Run the agent loop pointed at the gateway:

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://litellm:4000/v1",
    api_key="sk-tenant-key-from-step-2",
)

SYSTEM = """You are a DevOps assistant. ..."""  # ~2K tokens of stable prefix

for i in range(5):
    r = client.chat.completions.create(
        model="claude-sonnet-primary",
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Iteration {i}: list any failed pods"},
        ],
    )
    print(r.usage)  # show cached_tokens climbing
```

**Step 4.** Show the LiteLLM admin UI: per-tenant spend in real time, cache hit rate climbing, provider distribution.

**Step 5.** Simulate provider outage by exporting a bad `ANTHROPIC_API_KEY`. Run the loop. Request lands on Azure OpenAI without the client noticing.

**Step 6.** Push past the $5 budget by pasting a huge document. Proxy returns `BudgetExceeded` *before* hitting Anthropic.

### Repo structure

```
techgym-agent-scaling/
├── demo-2-litellm-gateway/
│   ├── README.md
│   ├── 00-prereqs.sh
│   ├── values.yaml
│   ├── config.yaml
│   ├── agent_loop.py
│   └── 99-budget-test.sh
```

### What attendees learn

- Why an LLM gateway is the API gateway for the agent era
- How to wire prompt caching with one config option
- How to bound spend per tenant *outside* of application code
- What a fallback chain looks like in YAML

---

## Q&A backstop — likely questions and crisp answers

> **"We're using GitHub Copilot / Cursor. Does any of this apply?"**

If you're a *consumer* of an agent product, no — you're a user. If your team is building anything where your code calls an LLM in a loop, yes. The line between "we use AI" and "we run AI in production" is whether you're paying the inference bill.

> **"What about scaling on cost directly?"**

You can. KEDA can scale on a Prometheus metric you compute yourself — e.g., $/minute from your gateway's spend tracker. There's a published "cost circuit breaker" pattern that uses KEDA to *prevent* scale-up when projected cost exceeds a threshold. ([markaicode.com/auto-scaling-gpu-inference-kubernetes](https://markaicode.com/auto-scaling-gpu-inference-kubernetes/)) Useful as backstop, but per-tenant budget caps in the gateway are more responsive — they kick in at request time, not at scale time.

> **"Self-host or hosted API?"**

Most teams should start hosted + gateway, and only self-host when there's a clear reason — regulated workload, fine-tuned model, or sustained inference cost where GPU TCO beats per-token API pricing. Buy lets you focus on the orchestration layer, where most of the engineering value is.

> **"How do I know my agent is getting worse?"**

SLOs and offline evals. Klarna is the cautionary tale. Cleanlab's 2025 enterprise survey: "observability and evaluations are the lowest-rated parts of the stack, with fewer than one in three teams satisfied." ([cleanlab.ai/ai-agents-in-production-2025](https://cleanlab.ai/ai-agents-in-production-2025/)) This gap is where engineering effort pays off.

> **"What about MCP — does it change anything?"**

MCP is the wire protocol between an agent and its tools. From a scaling angle it's another tool layer — you scale MCP servers like any backend service. The new operational concern is per-session lifecycle: pool MCP servers, don't spin per-session. Cold starts eat your TTFT.

> **"LangGraph vs Anthropic Agent SDK vs Managed Agents — which?"**

LangGraph: graph-based orchestration, full control, you build persistence and observability. Anthropic Agent SDK: tool-loop primitive, you build orchestration around it. Managed Agents (April 2026): hosted layer that takes orchestration, sandboxing, and persistence off your plate. ([code.claude.com/docs/en/agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview)) Pick by how much infra you want to own. No single right answer.

---

## Things to NOT say

- **Don't pretend agents are mature.** Cleanlab: 78% of enterprises have pilots, ~14% reach production. KPMG and McKinsey numbers are similar. Acknowledge the gap. The room respects honesty.
- **Don't oversell Klarna.** 2024 numbers are real, the 2025 walk-back is also real. Tell both halves.
- **Don't say "AI-native."** Marketing word. The room is tired of it.
- **Don't predict 2027.** They want to know what to do this quarter.
- **Don't apologize for unsolved problems.** Multi-agent observability is genuinely an open problem. Saying so lands better than pretending.

---

## Reference reading list

**Tier 1 — read these before the next agent project**
- [Anthropic — *How we built our multi-agent research system*](https://www.anthropic.com/engineering/multi-agent-research-system)
- [Anthropic — *Effective context engineering for AI agents*](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [llm-d — *Workload Autoscaling*](https://llm-d.ai/docs/guide/Installation/workload-autoscaling)
- [NVIDIA — *Scale Your LangGraph Agents from 1 to 1,000*](https://developer.nvidia.com/blog/how-to-scale-your-langgraph-agents-in-production-from-a-single-user-to-1000-coworkers/)
- [Anyscale — *Continuous batching enables 23× throughput*](https://www.anyscale.com/blog/continuous-batching-llm-inference)

**Tier 2 — when you actually deploy**
- [vLLM docs](https://docs.vllm.ai/en/latest/)
- [KAITO + KEDA on AKS](https://blog.aks.azure.com/2026/02/03/autoscale-inference-workloads-with-kaito)
- [KServe autoscaling](https://kserve.github.io/website/docs/model-serving/generative-inference/autoscaling)
- [LiteLLM proxy](https://docs.litellm.ai/docs/simple_proxy)
- [OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [Anthropic prompt caching](https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching) and [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

**Tier 3 — production case studies**
- [Klarna + LangChain customer story](https://blog.langchain.com/customers-klarna/) and [Klarna walk-back coverage](https://www.delaware.pro/en-lu/blogs/klarna-experiment-real-world-reflections-on-agentic-ai-deployment)
- [ProjectDiscovery — *How We Cut LLM Costs by 59% With Prompt Caching*](https://projectdiscovery.io/blog/how-we-cut-llm-cost-with-prompt-caching)
- [Cleanlab — *AI Agents in Production 2025*](https://cleanlab.ai/ai-agents-in-production-2025/)
- [NVIDIA — *Disaggregated LLM Inference on Kubernetes*](https://developer.nvidia.com/blog/deploying-disaggregated-llm-inference-workloads-on-kubernetes/)

---

## TODO before the talk

- [ ] Confirm date with TechGym ops; align with calendar series.
- [ ] Pick AKS subscription + budget cap for demo cluster. The vLLM demo needs A100s; one demo run is ~$5–8 of compute on `Standard_NC24ads_A100_v4`.
- [ ] **Pre-record both demos.** Do not run them live.
- [ ] Stand up the GitHub repo (`techgym-agent-scaling`).
- [ ] Decide language balance (Hebrew/English).
- [ ] One slide reviewed by someone who's run an agent at scale (Idit Bnaya, Carmit Danon — both on the past-lecturer list).

---

*End of lecture plan.*
