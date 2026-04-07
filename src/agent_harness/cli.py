"""CLI demo for Project 02: MCP + A2A Agent Harness."""

from __future__ import annotations

import argparse
import json

from agent_harness.harness import AgentHarness


def run_demo() -> dict[str, object]:
    harness = AgentHarness()
    tools_resp = harness.mcp.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
