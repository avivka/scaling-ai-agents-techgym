# AgenticAI Session Plan: AI Gateways for Production Agent Workloads

> **Speaker:** Aviv Kabesa — Cloud Solutions Architect
> **Audience:** AgenticAI TechGym group (led by Ofir Cohen) — engineers working with AI agents day-to-day
> **Duration:** 45 minutes (talk + single unified demo + Q&A)
> **Format:** Storytelling-driven talk + 1 pre-recorded demo + public repo
> **Origin:** Adapted from the "Scaling AI Agents" DevOps TechGym session, refocused per Ofir's direction

---

## Context: What Ofir Asked For

From the June 27-28 conversation, Ofir's key directives:

1. **Focus on AI Gateways** — "litellm זה קטלני ממש" / "דיברנו קצת על AI gateways אבל לא נכנסנו מספיק לעומק"
2. **Three use cases, no more** — cost governance, credential isolation + RBAC, observability. "לא צריך יותר מ3 כי אף אחד לא יזכור יותר מזה"
3. **Motivation-first storytelling** — "אם לא מדברים איתי על עולם הבעיה והpain point ומקשרים לי את זה לשיטות שונות לפיתרון ואיפה הן נכשלות אז הנוירונים במוח פשוט לא מתחברים"
4. **"Tuesday at 2am" pattern** — each use case follows: status quo → breakage → gap → solution → concrete delta
5. **Single demo touching all three failure modes** — not five disconnected feature demos
6. **Docker Compose for the demo** — "נראה demo פשוט עם docker compose"
7. **Architecture + sequence diagrams** — show block diagram of pods → gateway → providers and a sequence diagram of one request's lifecycle
8. **"When NOT to use" section** — "גם לדעת מתי לא להשתמש זה טוב, כמעט אף הרצאה לא מדברת על זה"
9. **Mention agentgateway** — as the Envoy-lineage, CNCF-track alternative (~90s aside)
10. **Production-grade stack: LiteLLM + Langfuse + Presidio** — the composable OSS stack
11. **Public repo with `git clone && make up`** — "A mediocre talk with a git clone everyone tries that night gets adopted"

### What to DROP from the original talk

- The 8 DevOps questions framework (too broad for this audience that already works with agents)
- The 5-resource model deep-dive (KV cache, GPU VRAM, etc.)
- Demo 1 (vLLM + KEDA autoscaling) — not relevant to the gateway focus
- Real production stories section (Klarna, NVIDIA AI-Q, etc.) — keep only Uber cost blowup as motivation
- The "Monday checklist" wrap

### What to KEEP / ADAPT from the original talk

- LiteLLM gateway content (Demo 2) — this becomes the core, expanded significantly
- Observability section — refocused on Langfuse integration through the gateway chokepoint
- Cost governance content — expanded from Q4 into a full "Tuesday at 2am" story
- The agent-loop code snippet (brief, 30 seconds) — just to establish "why is this different from HTTP"

---

## Proposed Title

**"Your Service Mesh Doesn't Speak Agent: Why LLM + MCP Traffic Needs Its Own Gateway"**

Subtitle: *Why LLM and MCP traffic needs its own gateway — and what LiteLLM (and agentgateway) actually do about it.*

(Alternatives from Ofir: "Tuesday, 2 a.m., $4,000 bill: a talk about AI gateways" / "Sessions, tokens, dollars: what your existing proxy can't see")

---

## Talk Structure (45 min)

The arc follows Ofir's prescribed shape:

```
WHY   →  WHAT  →  HOW  →  TRY IT
Pain     Arch     Demo    Repo
```

| Time | Section | Goal |
|---|---|---|
| 0–1 | **Hook** | Two requests side by side — HTTP vs agent. Same 200, wildly different cost/risk |
| 1–4 | **Why this isn't HTTP** | Four properties that break existing proxy assumptions |
| 4–7 | **Why not service mesh** | Wrong runtime, wrong abstractions (+90s agentgateway aside) |
| 7–16 | **Three "Tuesday at 2am" stories** | The buy-in. 3 min each, same pattern |
| 16–19 | **So what is the gateway, mechanically** | Virtual keys + chokepoint + normalized event stream |
| 19–22 | **Architecture diagrams** | Block diagram + sequence diagram |
| 22–30 | **Demo** | Single narrative, all three failure modes triggered live |
| 30–32 | **Landscape: when NOT to use** | Honest trade-offs, TCO warning |
| 32–35 | **The composable stack** | LiteLLM + Langfuse + Presidio — how layers compose |
| 35–37 | **Try it — the repo** | `git clone && docker compose up` |
| 37–45 | **Q&A** | |

---

## Detailed Section Breakdown

### Section 0 — Hook (0:00–1:00)

**Slide:** Two requests side by side.

Left: `curl -X POST /api/orders` → 200 OK, 43ms, $0.00002 compute.
Right: `curl -X POST /v1/chat/completions` → 200 OK, 14s, 47K tokens, $0.38, 12 tool calls, held a connection open for 14 seconds.

**Line to land:** "Both returned 200. Your nginx access log looks identical. Your bill does not."

Real-world hook: Uber burned their entire 2026 AI budget by April on Claude Code. ([Forbes, May 2026](https://www.forbes.com/sites/janakirammsv/2026/05/17/uber-burns-its-2026-ai-budget-in-four-months-on-claude-code/))

### Section 1 — Why this isn't HTTP (1:00–4:00)

Four properties that break assumptions of traditional HTTP proxies:

1. **Requests are sessions, not transactions.** An agent session runs 5s–5min, spawns 10–40 tool calls. RPS is meaningless; concurrent sessions is the unit.
2. **Cost is per-token, not per-request.** Two identical-looking 200 responses can differ by 100× in cost. HTTP-level metrics see bytes, not tokens.
3. **The payload is the product.** In HTTP, the response body is opaque. In LLM traffic, the prompt/completion IS the thing you need to observe, audit, and govern.
4. **Non-determinism is structural.** Same prompt, different run, different tool calls, different cost. Retries are not safe by default.

**Slide:** 4-row table, one property per row: "What HTTP proxies assume" vs "What agent traffic does"

### Section 2 — Why not service mesh (4:00–7:00)

**The honest framing:** "You're thinking: I already have Istio / Linkerd / an API gateway. Can't I just add a filter?"

Two reasons it doesn't work:
- **Wrong runtime layer.** Service mesh operates at L4/L7 network. AI gateway operates at application semantics — tokens, models, virtual keys, tool calls.
- **Wrong abstractions.** You need per-model routing, per-key budget enforcement, prompt/response inspection, session-aware tracing. None of these exist in Envoy's filter chain.

**The 90-second agentgateway aside:**
- Built by Solo.io (kgateway / Envoy / Ambient Mesh lineage). Rust data plane.
- Native protocols: HTTP, gRPC, MCP, A2A, LLM — not just LLM-as-HTTP.
- Donated to Linux Foundation Aug 2025. Backers: Microsoft, T-Mobile, Dell, CoreWeave, Akamai.
- "If your mental model is 'I want Envoy/Istio for agents, with MCP and A2A as first-class L7 protocols,' agentgateway is exactly that."
- Composable with LiteLLM — they sit at different layers, not competitors.

### Section 3 — Three "Tuesday at 2am" stories (7:00–16:00)

Each story follows Ofir's prescribed pattern:
```
Status quo → Where it breaks → Domain-specific gap → Tailored solution → Concrete delta
```

#### Story 1: Cost Runaway (7:00–10:00)

- **Status quo:** App calls OpenAI directly. Finance reconciles monthly from the provider dashboard.
- **Breaks at:** "Why is our bill 4× this month?" A developer in team-beta shipped a RAG pipeline that retries on every partial failure. No per-team attribution exists.
- **Gap:** HTTP-level metrics see request count, not token count or cost. Nginx logged 2,400 requests. The bill says $4,200. There's no way to map one to the other.
- **With gateway:** Real-time spend by team/key/model. Hard caps enforced at request time. LiteLLM returns `BudgetExceeded` *before* the request ever hits the provider.
- **Delta:** Runaway agent in team-beta hits its $50/day cap at 11am. Returns 429. Total damage: $50, not $3,000.

#### Story 2: Leaked Credential (10:00–13:00)

- **Status quo:** Each pod has a K8s Secret with `OPENAI_API_KEY=sk-proj-...`. The key has full org-level access.
- **Breaks at:** Developer accidentally pushes `.env` to a public repo (statistically inevitable). Within hours, crypto miners are running prompts on your OpenAI account.
- **Gap:** K8s RBAC governs who can `get` the Secret. It does not bound what the Secret can do once leaked. The key has no budget limit, no model restriction, no audit trail at the provider level.
- **With gateway:** Pods get virtual keys (`vkey-team-alpha`). The real provider key lives only in the gateway's config (secret manager). A leaked virtual key = $100/day cap, one team's model allowlist, full audit trail, revocable in one API call.
- **Delta:** Same leak, blast radius is one team's daily budget instead of your entire OpenAI/Anthropic account.

**Slide:** Ofir's architecture diagram — multi-tenant K8s cluster with ns:team-alpha and ns:team-beta, each pod pointing `OPENAI_BASE_URL=http://litellm.litellm.svc`, using virtual keys.

#### Story 3: Silent Agent Failure (13:00–16:00)

- **Status quo:** App logs in Loki, HTTP traces in Datadog APM, provider's own dashboard for token usage.
- **Breaks at:** Tuesday 2am. User complains the chatbot quoted a wrong product price. You have: application logs showing request/response, APM showing 6x HTTP 200 to `api.openai.com` totaling 7.4s, provider dashboard showing token usage was up. No record of which prompts were sent, which MCP tool calls fired, which retrieved documents went in.
- **Gap:** HTTP-level monitoring sees status codes and bytes. It can't see prompts, completions, tool I/O, token cost, or which N requests belong to the same logical conversation. You spend 4 hours reconstructing what happened.
- **With gateway + Langfuse:** Search by `user_id`, see the session as one trace. Click in: 4 LLM calls with full prompts/responses, the tool call to `product-catalog` MCP that returned the stale price, cost $0.018, latency 7.4s, model `claude-opus-4-8`, cache-hit rate 60%, LLM-as-judge eval score 0.3 already flagging regression.
- **Delta:** 4 hours of forensics → 10 minutes of trace inspection. The bad case becomes a regression test in your eval dataset.

### Section 4 — So what is the gateway, mechanically (16:00–19:00)

Three primitives that make it work:

1. **Virtual keys** — IAM for `llm:Invoke`. Each key scopes: which models, what budget, what TPM/RPM limits. "This SA can `llm:invoke claude-opus-4-8` and `llm:invoke gpt-4o-mini`, with a $50/day cap on the first, only via `/chat/completions`, only against approved MCP tools."
2. **Chokepoint** — All LLM/MCP traffic flows through one service. Capture without per-app instrumentation. App teams emit zero observability code.
3. **Normalized event stream** — Cross-provider payload normalization. Cost calculation attached to every event. Multi-step agent threading via `litellm_session_id` + `traceparent`. Eval scores with LLM-as-judge for tracking trends.

### Section 5 — Architecture diagrams (19:00–22:00)

**Slide 1: Block diagram** (based on Ofir's screenshots)

```
Outside cluster (humans, dashboards)
    ↓ HTTPS (443)
Ingress Controller (nginx/ALB/Istio GW) + WAF, rate limit
    ↓ HTTP(S) east-west
┌─────────────────────────────────────────────┐
│ K8s cluster (multi-tenant)                  │
│                                             │
│  ns:team-alpha          ns:team-beta        │
│  ┌─────────────┐       ┌──────────────┐     │
│  │ agent-app   │       │ rag-pipeline │     │
│  │ vkey-A      │       │ vkey-B       │     │
│  │ BASE_URL=   │       │ BASE_URL=    │     │
│  │ litellm.svc │       │ litellm.svc  │     │
│  └──────┬──────┘       └──────┬───────┘     │
│         └──────────┬──────────┘             │
│                    ↓                        │
│         Service: litellm (ClusterIP:4000)   │
│         ┌──────────┴──────────┐             │
│         ↓                     ↓             │
│    LiteLLM pod           LiteLLM pod (HPA)  │
│    - vkey auth           - vkey auth        │
│    - quota chk           - quota chk        │
│    - PII guard           - PII guard        │
│    - route               - route            │
│    - log+trace           - log+trace        │
│         │                                   │
│    ┌────┴────────────────────┐              │
│    │  in-cluster data tier   │              │
│    │  Postgres (HA) → keys/spend/config     │
│    │  Redis → distributed rate state        │
│    │  Langfuse ingest → async traces (HTTP) │
│    └─────────────────────────┘              │
│                    │                        │
│         ═══ EGRESS BOUNDARY ═══             │
│                    │                        │
└────────────────────┼────────────────────────┘
           ┌────────┼────────┐
           ↓        ↓        ↓
       OpenAI   Anthropic  Bedrock/
       (HTTPS)  (HTTPS)    Vertex
           ← real provider keys live
             in LiteLLM config / secret mgr
```

**Slide 2: Sequence diagram** — one request's lifecycle:
virtual-key auth → routing decision → provider call → async trace fan-out to Langfuse → response with cost metadata back to caller

### Section 6 — Demo (22:00–30:00)

**Single unified demo, pre-recorded, touching all three failure modes.**

Stack: Docker Compose with LiteLLM + Langfuse + Redis + Postgres + sample agent pod.

**Demo flow (one narrative thread, three payoffs):**

1. **Setup** (~1 min): Show `docker-compose.yml`. Four services. `docker compose up`. Show LiteLLM admin UI.
2. **Act 1 — Cost** (~2 min): Create two virtual keys (team-alpha: $50/day, team-beta: $5/day). Run agent loop for team-beta. Watch spend climb in real-time on admin UI. Push past budget → `BudgetExceeded` 429 before hitting Anthropic.
3. **Act 2 — Credentials** (~2 min): Show that team-beta's virtual key is all that's in the pod env. Reveal: "imagine this leaked." Show the audit log — every request logged with key ID, model, tokens, cost. Show that real Anthropic key lives only in gateway config. Revoke virtual key in one API call.
4. **Act 3 — Observability** (~3 min): Open Langfuse. Find the agent session trace. Click in: see the 4 LLM calls with full prompts, the tool call that returned stale data, per-call cost, model version, latency breakdown. Show LLM-as-judge eval score. "This is the 4 hours → 10 minutes delta."

### Section 7 — When NOT to use + landscape (30:00–32:00)

**"30 seconds of honesty buys enormous credibility"** (Ofir's words)

When an AI gateway is overkill or wrong:
- **Single app, single model, single developer.** Just call the API directly. The gateway adds operational overhead.
- **Production-grade self-hosted setup is a hard problem.** TCO includes: Postgres HA, Redis, Langfuse infra, upgrades, security patches. Don't underestimate it.
- **If you're already all-in on one cloud:** Bedrock + AgentCore (AWS) or Vertex AI (GCP) might give you 80% of this with zero ops.

**Landscape slide** (from Ofir's competitor table):

| Tool | Sweet spot | Weakness |
|---|---|---|
| **LiteLLM** | Self-hosted, broadest provider coverage (100+), MCP native | Python perf ceiling, no built-in guardrails |
| **Portkey** | Managed prod with guardrails, PII redaction | Less provider breadth |
| **agentgateway** | Envoy-lineage, multi-protocol (MCP, A2A), CNCF-track | Young (~1yr), no app-level semantics |
| **Kong AI Gateway** | Already-Kong shops, line-rate perf | Heavy if not already on Kong |
| **Cloudflare AI GW** | Zero-ops for Cloudflare shops | Not self-hostable |
| **Bedrock + AgentCore** | AWS-native, IAM-everything | Locks into Bedrock catalog |

**The composable stack (Ofir's recommendation):**

| Layer | Concern | Tool |
|---|---|---|
| Edge proxy | Network identity, mTLS, L4 policy | Service mesh / agentgateway |
| Application gateway | LLM routing, virtual keys, budgets | LiteLLM / Portkey / Kong AI |
| Guardrail layer | PII redaction, jailbreak detection | Portkey, Lakera, Presidio |
| Observability / evals | Trace, eval, prompt versioning | Langfuse / Helicone / Arize |
| Tool surface | MCP, A2A | agentgateway, LiteLLM MCP gateway |

"These layers compose — they don't replace each other. A mature stack often has all three."

### Section 8 — Try it (35:00–37:00)

**Slide:** Public GitHub repo link.

```bash
git clone https://github.com/avivka/scaling-ai-agents-techgym
cd demo-agenticai-gateway
docker compose up
# Open http://localhost:4000 — LiteLLM admin
# Open http://localhost:3000 — Langfuse traces
```

The repo includes:
- `docker-compose.yml` — LiteLLM + Langfuse + Redis + Postgres
- `config.yaml` — LiteLLM config with two providers + fallback
- `agent_loop.py` — simple agent that triggers all three scenarios
- `create_keys.sh` — script to create virtual keys with budgets
- `README.md` — step-by-step walkthrough

---

## Changes Required to the Repo

### New files to create

1. **`demo-agenticai-gateway/docker-compose.yml`**
   - Services: litellm, langfuse, redis, postgres
   - No K8s dependency — pure Docker Compose for accessibility

2. **`demo-agenticai-gateway/config.yaml`**
   - LiteLLM config with:
     - Two model aliases (primary: Anthropic, fallback: Azure OpenAI)
     - Redis caching enabled
     - Langfuse callback configured
     - Presidio PII guard (optional/commented)

3. **`demo-agenticai-gateway/agent_loop.py`**
   - Simple agent loop using OpenAI-compatible SDK pointed at LiteLLM
   - Demonstrates: tool calls, multi-step conversation, cost tracking
   - Should trigger budget exceeded when run repeatedly

4. **`demo-agenticai-gateway/create_keys.sh`**
   - Creates virtual keys for team-alpha and team-beta with different budgets/TPM limits

5. **`demo-agenticai-gateway/Makefile`**
   - `make up` / `make down` / `make keys` / `make demo` / `make clean`

6. **`demo-agenticai-gateway/README.md`**
   - Getting started, prerequisites, step-by-step demo walkthrough

### Files to modify

7. **`scaling-ai-agents-lecture.md`**
   - No changes — this remains the original DevOps TechGym lecture plan

### Files to NOT touch

- `demo-1-keda-vllm/` — keep as-is (original talk)
- `demo-2-litellm-gateway/` — keep as-is (original talk)
- Presentation files — slides will be built separately

---

## Differences from the Original Talk

| Aspect | Original (DevOps TechGym) | AgenticAI Session |
|---|---|---|
| **Duration** | 40 min | 45 min |
| **Focus** | Broad scaling playbook | AI Gateway deep-dive |
| **Audience** | Senior DevOps (new to agents) | Engineers already building agents |
| **Narrative** | Framework + resource model | Pain → architecture → demo |
| **# of demos** | 2 (vLLM+KEDA, LiteLLM) | 1 unified demo (all three pains) |
| **Demo infra** | K8s + Helm | Docker Compose |
| **Key takeaway** | "Same DevOps questions, new metrics" | "Your existing proxy can't see tokens, cost, or sessions — here's what can" |
| **vLLM / KEDA** | Central | Dropped |
| **LiteLLM** | One of two demos | The star |
| **agentgateway** | Not mentioned | 90-second aside |
| **Langfuse** | Mentioned in a list | Integrated in demo |
| **"When NOT to use"** | Not included | Explicit section |

---

## Open Questions for Aviv

- [ ] Title: which of Ofir's suggestions resonates? ("Tuesday 2am $4,000 bill" is the most punchy)
- [ ] Presidio PII guard: include in demo or mention as "next step"?
- [ ] Langfuse: self-hosted in compose or cloud free tier for simpler demo?
- [ ] agentgateway: just talk about it or also show a quick config?
- [ ] Language: Hebrew or English? (Ofir's group seems Hebrew-comfortable)
- [ ] Date: needs to be coordinated — Ofir mentioned "TechGym מחזור #6"

---

*End of session plan.*
