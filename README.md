# MCP + A2A Agent Harness & Control Plane

A production-style **Agent Harness** unifying the **Model Context Protocol (MCP 2026-07-28 stateless spec)** for tool/resource connectivity with the **Agent2Agent (A2A)** protocol for cross-agent delegation, backed by SQLite checkpoints and Human-in-the-Loop (HITL) approval gates.

## Features
- **Stateless MCP JSON-RPC 2.0 Server (`/mcp`):** Exposes `tools/list`, `tools/call`, `resources/list`, `resources/read`, and `prompts/list` with risk classification and workspace sandbox guards.
- **A2A Protocol (`/.well-known/agent-card.json`, `/a2a`):** Supports Agent Card capability discovery, `tasks/send`, `tasks/get`, `tasks/cancel`, and specialist sub-agent delegation.
- **Control Plane & HITL Gates:** Enforces step/token budgets, tool RBAC policies, SQLite execution checkpoints, and pauses high-risk mutating tools in `input-required` until explicitly approved.

## Quickstart
```bash
PYTHONPATH=src python3 -m agent_harness.cli --demo
```

## Standalone Setup & Verification

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run unit and integration tests
make test

# Run lint checks
make lint
```

## Optional Live LLM Configuration

Copy `.env.example` to `.env` and set `LLM_BASE_URL` (e.g., Ollama `http://localhost:11434/v1`) or `OPENAI_API_KEY` to switch from `LocalEngineProvider` to a live model backend.
