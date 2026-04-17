# MCP + A2A Agent Harness & Control Plane

A production-style **Agent Harness** unifying the **Model Context Protocol (MCP 2026-07-28 stateless spec)** for tool/resource connectivity with the **Agent2Agent (A2A)** protocol for cross-agent delegation, backed by SQLite checkpoints and Human-in-the-Loop (HITL) approval gates.

## Features
- **Stateless MCP JSON-RPC 2.0 Server (`/mcp`):** Exposes `tools/list`, `tools/call`, `resources/list`, `resources/read`, and `prompts/list` with risk classification and workspace sandbox guards.
