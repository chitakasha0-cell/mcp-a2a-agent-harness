"""Tests for Project 02: MCP + A2A Agent Harness."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent_harness.api import create_app
from agent_harness.harness import AgentHarness, CheckpointStore, PlannedStep, PolicyRule
from agent_harness.mcp_server import MCP_PROTOCOL_VERSION, MCPServer
from ai_core.telemetry import invoke_asgi


class AgentHarnessTests(unittest.TestCase):
    def test_mcp_stateless_tools_and_path_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.txt").write_text("MCP 2026-07-28 stateless spec", encoding="utf-8")
            mcp = MCPServer(workspace_root=root)

            init_resp = mcp.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            self.assertEqual(init_resp["result"]["protocolVersion"], MCP_PROTOCOL_VERSION)
            self.assertTrue(init_resp["result"]["stateless"])

            ok = mcp.handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "workspace_read", "arguments": {"relative_path": "notes.txt"}},
                }
            )
            self.assertIn("stateless spec", ok["result"]["content"][0]["data"]["content"])

            blocked = mcp.handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "workspace_read", "arguments": {"relative_path": "../../etc/passwd"}},
                }
            )
            self.assertIn("error", blocked)
