---
## Slide 1: Title

### Slide Content
- Your Service Mesh Doesn't Speak Agent
- Why LLM + MCP Traffic Needs Its Own Gateway
- Aviv Kabesa | AgenticAI TechGym

### Notes


---
## Slide 2: Hook — Two requests

### Slide Content
- Two POST requests. Both return 200.

```
LEFT:  POST /api/orders       → 200 OK, 43ms,  $0.00002
RIGHT: POST /v1/chat/completions → 200 OK, 14s,  47K tokens, $0.38
                                   12 tool calls, connection held 14s
```

- Your nginx access log looks identical. Your bill does not.
- Uber burned their entire 2026 AI budget by April on Claude Code.

### Notes
Open with shock value. Two requests, side by side. Left: a normal REST call. Right: a single agent turn. Both returned 200. Both logged as one line in your access log. But one cost twenty thousand times more than the other, held the connection for fourteen seconds, and made twelve downstream tool calls. The Uber reference is real — Forbes reported in May 2026 that Uber spent their entire annual AI budget in four months on Claude Code. This isn't hypothetical. If your observability stack can't tell these apart, you have a blind spot.

---
## Slide 3: Why this isn't HTTP (1/2)

### Slide Content

| What HTTP proxies assume | What agent traffic does |
|---|---|
| **Requests are transactions** — short, stateless, independent | **Requests are sessions** — 5s to 5min, 10-40 tool calls, stateful |
| **Cost is per-request** — all 200s cost roughly the same | **Cost is per-token** — two 200s can differ by 100x |

- RPS is meaningless. Concurrent sessions is the unit.
- HTTP-level metrics see bytes, not tokens.

### Notes
Property one: sessions, not transactions. An agent session runs five seconds to five minutes, spawns ten to forty tool calls inside a single logical conversation. Your rate limiter counting requests-per-second is counting the wrong thing. Concurrent sessions is the unit that matters. Property two: cost is per-token, not per-request. A simple question costs two cents. A question with a pasted fifty-page runbook costs thirty-three cents. Both return 200. Both look the same to nginx. Your cost attribution is broken at the proxy layer.

---
## Slide 4: Why this isn't HTTP (2/2)

### Slide Content

| What HTTP proxies assume | What agent traffic does |
|---|---|
| **Payload is opaque** — proxy doesn't need to read the body | **Payload is the product** — prompt and completion ARE the thing to observe |
| **Retries are safe** — idempotent by design | **Non-determinism is structural** — same prompt, different run, different cost |

- You need to see prompts, completions, tool I/O, token cost.
- Retries can produce different actions. Not safe by default.

### Notes
Property three: the payload is the product. In normal HTTP, the proxy treats the body as opaque bytes. In LLM traffic, the prompt and completion are what you need to observe, audit, govern, and debug. You can't troubleshoot a bad agent response without seeing what went in and what came out. Property four: non-determinism is structural. Same prompt, same model, different run — the LLM may pick different tools, generate different outputs, incur different costs. Retries are not inherently safe. If the agent's first attempt said "restart the database" and the retry says "scale to zero," you have a problem. These four properties together mean that L4/L7 proxies are operating at the wrong layer of abstraction for agent traffic.

---
## Slide 5: Why not service mesh

### Slide Content
- "I already have Istio / Linkerd / an API gateway. Can't I just add a filter?"
- **Wrong runtime layer.** Service mesh operates at L4/L7 network. AI gateway operates at application semantics — tokens, models, virtual keys, tool calls.
- **Wrong abstractions.** You need per-model routing, per-key budget enforcement, prompt/response inspection, session-aware tracing. None of these exist in Envoy's filter chain.

### Notes
This is what everyone thinks first, and it's a reasonable instinct. But the service mesh operates at the network layer — it sees TCP connections, HTTP headers, status codes. An AI gateway operates at the application semantics layer — it sees tokens, model names, virtual keys, tool calls, session boundaries. You can't add a budget cap to Envoy's filter chain because Envoy doesn't know what a token is. You can't do session-aware tracing in Istio because Istio doesn't know that twelve HTTP requests belong to one agent conversation. The abstractions are wrong, not the technology.

---
## Slide 6: agentgateway aside

### Slide Content
- **What if I want Envoy for agents?** That's agentgateway.
- Solo.io lineage (kgateway / Envoy / Ambient Mesh). Rust data plane. xDS control plane (speaks K8s Gateway API).
- Native protocols: HTTP, gRPC, **MCP**, **A2A**, LLM — not just LLM-as-HTTP.
- Linux Foundation (Aug 2025). Backers: Microsoft, T-Mobile, Dell, CoreWeave, Akamai.
- Sub-ms overhead at 10k+ QPS, ~300x memory efficiency vs interpreted alternatives.
- Composable with LiteLLM — different layers, not competitors.

### Notes
Ninety-second aside. If your mental model is "I want Envoy or Istio but for agents, with MCP and A2A as first-class L7 protocols," agentgateway is exactly that. Built by Solo.io — the same team behind kgateway and Envoy contributions and the Ambient Mesh work in Istio. The data plane is Rust for performance — sub-ms overhead at 10k+ QPS, roughly 300x memory efficiency and 35x throughput versus interpreted alternatives like Python-based gateways. The control plane uses xDS — the same dynamic-config pattern as Istio — and speaks the K8s Gateway API natively. It speaks MCP (Model Context Protocol) and A2A (Agent-to-Agent, Google's protocol) natively at the L7 layer, not just tunneling them over HTTP. Donated to the Linux Foundation in August 2025 with backing from Microsoft, T-Mobile, Dell, CoreWeave, and Akamai. Features your intuition would predict: mTLS everywhere, OAuth 2.1 for MCP, tool-level RBAC, OpenTelemetry+OpenInference traces, and MCP multiplexing (one virtual MCP endpoint aggregating many tool servers). It composes into an "Agent Mesh" with kgateway + Ambient Mesh — a service mesh built around the assumption that the workloads are agents. Important: agentgateway and LiteLLM are complementary, not competing. agentgateway sits at the edge/network layer handling protocol-level routing and mTLS. LiteLLM sits at the application layer handling model routing, virtual keys, and budget enforcement. A mature stack may have both. MCP is the protocol that lets agents discover and call external tools — think of it as a standard API for tool use. A2A is Google's protocol for agent-to-agent communication — one agent delegating subtasks to another. These are emerging standards that traditional proxies don't understand.

---
## Slide 7: Story 1 — Cost Runaway

### Slide Content
(Section divider)
**Tuesday, 2 a.m.**
"Why is our bill 4x this month?"

### Notes
First story. This is the "Tuesday at 2am" pattern. Each story follows the same arc: status quo, where it breaks, the domain-specific gap, the tailored solution, and the concrete delta. Three stories, three minutes each. By the end, the audience should viscerally feel why a gateway is needed.

---
## Slide 8: Cost Runaway — Status Quo to Break

### Slide Content
- **Status quo:** App calls OpenAI directly. Finance reconciles monthly from the provider dashboard.
- **Then:** A developer in team-beta ships a RAG pipeline that retries on every partial failure. No per-team attribution exists.
- **Result:** "Why is our bill 4x this month?" Nobody knows which team, which app, which model.

### Notes
This is reality for most teams. The app has the provider API key directly. Maybe it's in a K8s Secret, maybe it's in a .env file. Finance gets the bill at the end of the month from the OpenAI or Anthropic dashboard. There's one API key for the whole org, or maybe one per environment. When the bill quadruples, there's no way to attribute cost to a team, a service, or a feature. The developer in team-beta didn't do anything malicious — they just built a RAG pipeline that retries aggressively, and each retry processes a large document.

---
## Slide 9: Cost Runaway — Gap to Delta

### Slide Content
- **Gap:** HTTP metrics see 2,400 requests. The bill says $4,200. No way to map one to the other.
- **With gateway:** Real-time spend by team/key/model. Hard caps enforced at request time. Token-aware routing — cheap model for cheap queries, expensive model for hard ones.
- **Delta:**

```
WITHOUT: Runaway agent runs all month. Bill: $3,000 overspend.
WITH:    team-beta hits $50/day cap at 11am. Returns 429.
         Total damage: $50, not $3,000.
```

### Notes
The gap is that HTTP-level metrics count requests and bytes, not tokens and dollars. Nginx logged 2,400 requests. The provider billed $4,200. You cannot map one to the other because a single request can cost anywhere from a fraction of a cent to several dollars depending on the token count. With a gateway like LiteLLM, every request is tagged with the virtual key that made it, the model it used, the token count, and the computed cost. Hard budget caps are enforced at request time — the gateway checks the key's remaining budget BEFORE forwarding to the provider. Token-aware routing means you can automatically route cheap classification queries to gpt-4o-mini at $0.15/1M tokens and reserve claude-opus-4-8 at $15/1M tokens for complex reasoning — without each app team building their own routing logic ad-hoc. The delta is real: $50 of controlled damage versus $3,000 of surprise.

---
## Slide 10: Story 2 — Leaked Credential

### Slide Content
(Section divider)
**Tuesday, 2 a.m.**
"Someone pushed our API key to a public repo."

### Notes
Second story. Same pattern. This one is about credential isolation and blast radius reduction.

---
## Slide 11: Leaked Credential — Status Quo to Break

### Slide Content
- **Status quo:** Each pod has a K8s Secret with `OPENAI_API_KEY=sk-proj-...`. The key has full org-level access.
- **Then:** Developer accidentally pushes `.env` to a public repo. Statistically inevitable.
- **Within hours:** Crypto miners are running prompts on your OpenAI account.

### Notes
This is statistically inevitable. GitGuardian's 2024 report found that API keys are the most common secret leaked to public repositories. The OpenAI key in your K8s Secret has full org-level access — all models, no budget limit, no audit trail at the provider level. When it leaks, the attacker has the same access as your entire organization. They can run any model, spend any amount, and you won't know until the bill arrives or the provider rate-limits you.

---
## Slide 12: Leaked Credential — Gap to Delta

### Slide Content
- **Gap:** K8s RBAC governs who can `get` the Secret. It does NOT bound what the key can do once leaked.
- **With gateway:** Pods get virtual keys (`vkey-team-alpha`). Real provider key lives only in gateway config.
- It's IAM for `llm:Invoke` — scope models, budget, rate limits per key.
- **Delta:**

```
WITHOUT: Leaked key = unlimited access to your entire provider account.
WITH:    Leaked virtual key = $100/day cap, one team's model allowlist,
         full audit trail, revocable in one API call.
```

### Notes
K8s RBAC is about who can READ the secret. It says nothing about what the secret CAN DO once it's been read — or leaked. A leaked OpenAI key has no budget limit, no model restriction, and no audit trail at the provider level. With virtual keys, the real provider key lives only inside the gateway's config or a secret manager. Pods never see it. Each team gets a scoped virtual key that's limited to specific models, has a daily budget cap, and produces a full audit trail. If it leaks, you revoke it with one API call. Blast radius: one team's daily budget instead of your entire account. Think of it as IAM for LLM access: "This SA can llm:invoke claude-opus-4-8 and llm:invoke gpt-4o-mini, with a $50/day cap on the first, only via /chat/completions, only against approved MCP tools."

---
## Slide 13: Story 3 — Silent Agent Failure

### Slide Content
(Section divider)
**Tuesday, 2 a.m.**
"The chatbot quoted a wrong product price. When did this start?"

### Notes
Third story. This is the observability gap — the one that burns the most engineering hours because you don't even know something is wrong until a user complains.

---
## Slide 14: Silent Agent Failure — Status Quo to Break

### Slide Content
- **Status quo:** App logs in Loki. HTTP traces in Datadog APM. Provider dashboard for token usage.
- **Then:** User complains chatbot quoted wrong product price.
- **You have:**
  - Application logs: request/response logged
  - APM: 6x HTTP 200 to `api.openai.com`, 7.4s total
  - Provider dashboard: token usage was up
- **You don't have:** which prompts were sent, which tool calls fired, which retrieved documents went in.
- **4 hours of forensics.**

### Notes
This is the observability gap that burns engineers. Your APM shows six HTTP 200 responses to the provider. Great, no errors. Your application logs show the user's question and the agent's response. Great, the response was wrong. But you have no visibility into what happened BETWEEN the question and the answer. Which prompts were constructed? Which tools were called? What data did the RAG retrieval return? Was the product catalog tool called, and did it return stale data? You're reconstructing the agent's reasoning from HTTP status codes. It takes four hours because you're correlating logs across three different systems, none of which understand that these six requests were one logical conversation.

---
## Slide 15: Silent Agent Failure — Gap to Delta

### Slide Content
- **Gap:** HTTP monitoring sees status codes and bytes. Can't see prompts, completions, tool I/O, or session boundaries.
- **With gateway + Langfuse:** Search by `user_id`, see session as one trace.
  - 4 LLM calls with full prompts/responses
  - Tool call to `product-catalog` MCP that returned stale price
  - Cost: $0.018, latency: 7.4s, model: `claude-opus-4-8`
  - Cache hit rate: 60%, LLM-as-judge eval score: 0.3 flagging regression
- **Delta:** 4 hours of forensics → 10 minutes of trace inspection.

### Notes
Langfuse is an open-source LLM observability platform. When wired through the gateway, every LLM call is automatically traced — no instrumentation code in your app. You search by user ID, find the session, click in, and see the full conversation: every prompt, every completion, every tool call with its input and output, the cost per call, the model version, the latency breakdown. In this case, you'd immediately see that the product-catalog MCP tool returned a stale price, trace it to a caching issue in the tool, and fix it. The bad case becomes a regression test in your eval dataset. Four hours of forensics becomes ten minutes of trace inspection. Langfuse also supports LLM-as-judge evaluation scores — you can set up automated quality checks that flag regressions before users complain. The root cause is found, and the bad row is saved as an eval case for future regression testing.

---
## Slide 16: What is the gateway, mechanically

### Slide Content
Three primitives:

1. **Virtual keys** — IAM for `llm:Invoke`. Each key scopes: which models, what budget ($), what rate limits (TPM/RPM). Revocable in one call.
2. **Chokepoint** — All LLM/MCP traffic flows through one service. Capture cost, latency, and content without per-app instrumentation.
3. **Normalized event stream** — Cross-provider payload normalization. Cost calculation on every event. Session threading via `litellm_session_id` + `traceparent`.

### Notes
Three primitives, that's it. Virtual keys are IAM for LLM access — the same concept as IAM roles for cloud resources, but scoped to models, budgets, and rate limits instead of S3 buckets and EC2 instances. The chokepoint pattern is the same as forcing all egress traffic through a proxy — but for LLM calls. Because everything flows through one service, you get observability for free. App teams emit zero instrumentation code. The normalized event stream is what makes the gateway useful for observability backends like Langfuse — it translates provider-specific response formats into a standard schema with token counts, cost, model version, and session IDs attached. Presidio is an open-source PII detection engine from Microsoft that can be added as a guardrail layer — it scans prompts before they leave your network and redacts sensitive data like SSNs, credit card numbers, and email addresses. It's composable with the gateway but sits at a different layer.

---
## Slide 17: Architecture — Block diagram

### Slide Content

```
┌─────────────────────────────────────────────────┐
│ K8s cluster (multi-tenant)                      │
│                                                 │
│  ns:team-alpha           ns:team-beta           │
│  ┌──────────────┐       ┌──────────────┐        │
│  │ agent-app    │       │ rag-pipeline │        │
│  │ vkey-A       │       │ vkey-B       │        │
│  │ BASE_URL=    │       │ BASE_URL=    │        │
│  │ litellm.svc  │       │ litellm.svc  │        │
│  └──────┬───────┘       └──────┬───────┘        │
│         └──────────┬───────────┘                │
│                    ↓                            │
│        Service: litellm (ClusterIP:4000)        │
│        ┌──────────┴──────────┐                  │
│        ↓                     ↓                  │
│   LiteLLM pod           LiteLLM pod             │
│   - vkey auth           - vkey auth             │
│   - budget check        - budget check          │
│   - PII guard           - PII guard             │
│   - route to model      - route to model        │
│   - log + trace         - log + trace           │
│                                                 │
│   ┌─────────────────────────────────┐           │
│   │  In-cluster data tier           │           │
│   │  Postgres → keys, spend, config │           │
│   │  Redis → rate limit state       │           │
│   │  Langfuse → async traces (HTTP) │           │
│   └─────────────────────────────────┘           │
│                                                 │
│        ═══ EGRESS BOUNDARY ═══                  │
│                    │                            │
└────────────────────┼────────────────────────────┘
          ┌──────────┼──────────┐
          ↓          ↓          ↓
      Anthropic   Azure OAI   Bedrock
      (HTTPS)     (HTTPS)     (HTTPS)
```

### Notes
This is the production architecture. Multi-tenant K8s cluster. Each team's namespace has agent apps that point their OPENAI_BASE_URL at the LiteLLM service — a ClusterIP on port 4000. They never see the real provider keys. The LiteLLM pods handle virtual key authentication, budget checks, model routing, and trace emission. Behind the pods sits the data tier: Postgres for persistent state (keys, spend tracking, config), Redis for distributed rate limiting, and Langfuse for async trace ingestion. All provider traffic exits through the egress boundary — this is where network policies and egress gateways can enforce which external endpoints are reachable. The real provider API keys live in the LiteLLM config, sourced from a secret manager. If a virtual key leaks, revoke it. The provider keys never leave the cluster.

---
## Slide 18: Architecture — Sequence diagram

### Slide Content
One request lifecycle:

```
Agent App            LiteLLM Gateway         Provider (Anthropic)    Langfuse
    │                      │                        │                   │
    │── POST /chat/completions ──▶                  │                   │
    │   (vkey-team-alpha)  │                        │                   │
    │                      │── auth: validate vkey  │                   │
    │                      │── budget: check $50 cap│                   │
    │                      │── route: pick model    │                   │
    │                      │                        │                   │
    │                      │── POST /messages ──────▶                   │
    │                      │                        │── inference ──    │
    │                      │◀── 200 + usage ────────│                   │
    │                      │                        │                   │
    │                      │── async: trace + cost ─────────────────────▶
    │                      │                        │                   │
    │◀── 200 + usage ──────│                        │                   │
    │                      │                        │                   │
```

### Notes
One request, step by step. The agent app sends a standard OpenAI-compatible request with a virtual key. The gateway validates the key, checks the remaining budget against the daily cap, picks the right model based on the routing config (primary provider, or fallback if primary is down). It translates the request to the provider's native API — Anthropic uses /messages, not /chat/completions. The provider returns the response with token usage. The gateway asynchronously fans out the trace to Langfuse — this is non-blocking, it doesn't add latency to the response path. Finally, the gateway returns the response to the agent with usage metadata attached. The agent app doesn't know which provider served the request, doesn't know the real API key, and didn't have to write any observability code.

---
## Slide 19: Demo

### Slide Content
(Section divider)
**Let's break all three.**

- Docker Compose: LiteLLM + Langfuse + Redis + Postgres
- Two virtual keys: team-alpha ($50/day), team-beta ($5/day)
- One agent loop that triggers cost, credential, and observability scenarios

### Notes
Single unified demo. Everything runs on Docker Compose — no K8s, no GPU, runs on any laptop. The narrative thread: we create two teams with different budgets, run the agent until the cheap team blows its budget, then flip to Langfuse to inspect what happened. One demo, three payoffs. Act 1 (Cost): run agent with team-beta key, watch spend climb, hit BudgetExceeded. Act 2 (Credentials): show that the virtual key is all that's in the env — the real Anthropic key lives only in the gateway config. Show the audit log. The LiteLLM admin UI has per-session views — you can see exactly which virtual key made which calls, and the spend per key in real time. Act 3 (Observability): open Langfuse, find the session trace, see full prompts, tool calls, per-call cost, model version. The "four hours to ten minutes" delta.

---
## Slide 20: When NOT to use

### Slide Content
- **Single app, single model, single developer.** Just call the API directly. The gateway adds operational overhead.
- **TCO is real.** Postgres HA, Redis, Langfuse infra, upgrades, security patches. Don't underestimate. There's a reason managed services exist.
- **All-in on one cloud?** Bedrock + AgentCore (AWS) or Vertex AI (GCP) might give you 80% of this with zero ops.
- **Already on Kong / Apigee?** Their AI plugins may be enough. Don't add another proxy if you can extend what you have.

### Notes
Thirty seconds of honesty buys enormous credibility. An AI gateway is overhead. If you have one app, one model, one developer, just call the API directly. The operational cost of running Postgres HA, Redis, Langfuse, and keeping LiteLLM upgraded is not zero — production-grade setup and infra management is a hard problem. There's a reason managed services like Portkey exist. And if you're already all-in on AWS, Bedrock with AgentCore gives you routing, budgets, and observability through IAM and CloudWatch with zero self-hosted infra. Same for GCP with Vertex AI — cleanest IAM story, narrowest model catalog. If you already live in Kong or Apigee, their AI gateway plugins are the path of least resistance. The self-hosted OSS stack (LiteLLM + Langfuse + Presidio, eventually with agentgateway in front) gives you maximum flexibility but maximum ops burden. The gateway makes sense when you have multiple teams, multiple models, multiple providers, and you need the control plane that comes with centralization. That's the inflection point.

---
## Slide 21: Landscape + composable stack

### Slide Content

| Tool | Sweet spot | Weakness |
|---|---|---|
| **LiteLLM** | Self-hosted, 100+ providers, MCP native | Python perf ceiling, no built-in guardrails |
| **Portkey** | Managed prod, guardrails, PII redaction | Less provider breadth |
| **Helicone** | OSS, Rust, observability-first | Gateway features thinner |
| **agentgateway** | Envoy-lineage, multi-protocol (MCP, A2A) | Young (~1yr), no app-level semantics |
| **Kong AI Gateway** | Already-Kong shops, line-rate perf | Heavy if not on Kong; AI is bolted on |
| **Cloudflare AI GW** | Zero-ops caching/metrics for Cloudflare shops | Not self-hostable, less governance depth |
| **Bedrock + AgentCore** | AWS-native, IAM-everything | Locks into Bedrock model catalog |
| **Vercel AI Gateway** | Vercel/Next.js apps | App-platform-specific |

**The composable stack:**

| Layer | Concern | Tool |
|---|---|---|
| Edge proxy | mTLS, L4 policy, multi-protocol | Service mesh / agentgateway |
| App gateway | LLM routing, virtual keys, budgets | LiteLLM / Portkey / Kong AI |
| Guardrail | PII redaction, jailbreak detection | Portkey, Lakera, Protect AI, Presidio |
| Observability | Traces, evals, prompt versioning | Langfuse / Helicone / Arize / LangSmith |
| Tool surface | MCP + A2A routing and governance | agentgateway, LiteLLM MCP gateway |

### Notes
This is not a "pick one" situation. These layers compose — they don't replace each other. A mature stack often has all three-to-five layers. agentgateway at the edge for protocol-level routing and mTLS. LiteLLM or Portkey in the middle for application-level model routing, virtual keys, and budgets. Langfuse, Helicone, Arize Phoenix, or LangSmith at the observability layer for traces, evals, and prompt versioning. Helicone does double duty — it functions as both a lightweight gateway and an observability layer. Portkey is a managed alternative to LiteLLM that includes built-in guardrails and PII redaction — good if you don't want to self-host. Kong AI Gateway or Apigee is the right choice if you already run those and want to add AI capabilities to your existing API management. Cloudflare AI Gateway is zero-ops but not self-hostable — only works if you're already on Cloudflare. Presidio (Microsoft open-source) can be added as a guardrail layer for PII redaction at any point in the stack. MCP federation — the ability to route and govern tool calls across multiple MCP servers — is supported by LiteLLM natively, making it the application gateway for both LLM and tool traffic. The "tool surface" row is important: as agents call more external tools via MCP and delegate to other agents via A2A, the gateway needs to govern those calls too — not just LLM completions.

---
## Slide 22: Try it

### Slide Content

```bash
git clone https://github.com/avivka/scaling-ai-agents-techgym
cd demo-agenticai-gateway
cp env.example .env   # add your API keys
make up               # LiteLLM + Langfuse + Redis + Postgres
make keys             # create virtual keys with budgets
make demo             # run the agent loop
make bust-budget KEY=<beta-key>   # trigger BudgetExceeded
```

- LiteLLM admin: http://localhost:4000
- Langfuse traces: http://localhost:3000

### Notes
The repo is public. Clone it, add your API keys, run make up. You'll have a working AI gateway stack on your laptop. LiteLLM admin UI on port 4000 shows your virtual keys, spend tracking, model routing, and per-session views — you can see exactly which key called which model at what cost. Langfuse on port 3000 shows full traces with prompts, completions, tool calls, and cost per call. The Makefile has targets for each demo scenario. Start with make demo to see the basic flow, then make bust-budget to trigger the BudgetExceeded response. A great talk without a starting point gets nods; a mediocre talk with a git clone everyone tries that night gets adopted. If you only do one thing past the slides, make it the repo. Try it tonight.

---
## Slide 23: Closing

### Slide Content
- Your existing proxy can't see tokens, cost, or sessions.
- Now you know what can.
- Questions?

### Notes
One-line takeaway: your existing proxy can't see tokens, cost, or sessions. Now you know what can — and you have a repo to prove it. Open the floor for Q&A. Expected questions: "How does this work with streaming?" (LiteLLM supports streaming pass-through with token counting on the accumulated response). "What about PII?" (Presidio integration is a guardrail layer — it scans prompts and redacts sensitive data before they leave your network). "How do you handle multi-agent?" (Each agent gets its own virtual key, Langfuse traces can be correlated by session ID across agents, and per-session multi-step agent threading is tagged with litellm_session_id and traceparent). "Performance overhead?" (LiteLLM adds 1-3ms per request — negligible compared to LLM inference latency of 1-15 seconds).
