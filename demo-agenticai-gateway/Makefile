.PHONY: up down keys demo bust-budget logs clean

# ─── Start the stack ─────────────────────────────────────
up:
	@echo "Starting AI Gateway stack..."
	docker compose up -d
	@echo ""
	@echo "Waiting for services to be healthy..."
	@sleep 10
	@echo ""
	@echo "LiteLLM admin:  http://localhost:4000"
	@echo "Langfuse UI:    http://localhost:3000"
	@echo "  Email:    admin@local.dev"
	@echo "  Password: password"
	@echo ""
	@echo "Next: run 'make keys' to create virtual keys"

# ─── Stop the stack ──────────────────────────────────────
down:
	docker compose down

# ─── Create virtual keys with budgets ────────────────────
keys:
	@chmod +x create_keys.sh
	./create_keys.sh

# ─── Run the agent loop ─────────────────────────────────
demo:
	@echo "Running agent loop..."
	@echo "Set LITELLM_TENANT_KEY to a virtual key from 'make keys'"
	@echo ""
	python3 agent_loop.py

# ─── Bust the budget ────────────────────────────────────
bust-budget:
	@if [ -z "$(KEY)" ]; then \
		echo "Usage: make bust-budget KEY=<team-beta-key>"; \
		echo "Get the key from: make keys"; \
		exit 1; \
	fi
	@chmod +x budget_bust.sh
	./budget_bust.sh $(KEY)

# ─── View logs ───────────────────────────────────────────
logs:
	docker compose logs -f

# ─── Clean up everything ────────────────────────────────
clean:
	docker compose down -v
	@echo "Volumes removed."
