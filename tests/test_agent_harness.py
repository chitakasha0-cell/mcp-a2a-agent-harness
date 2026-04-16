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

    def test_hitl_pause_and_sqlite_checkpoint_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "checkpoints.db"
            harness1 = AgentHarness(checkpoints=CheckpointStore(db_path))
            paused = harness1.start_task("Inspect latency incident and deploy config patch")
            self.assertEqual(paused.status.value, "input-required")
            self.assertEqual(paused.pending_action["tool"], "deploy_config_patch")

            # Simulate process restart loading the same SQLite checkpoint store
            harness2 = AgentHarness(checkpoints=CheckpointStore(db_path))
            completed = harness2.approve_and_resume(paused.task_id, approved=True)
            self.assertEqual(completed.status.value, "completed")
            self.assertEqual(len(harness2.mcp._applied_patches), 1)

    def test_step_budget_enforced(self) -> None:
        harness = AgentHarness(policy=PolicyRule(max_steps=1))
        steps = [
            PlannedStep(kind="mcp_tool", target="safe_calculator", arguments={"expression": "2 + 2"}),
            PlannedStep(kind="mcp_tool", target="safe_calculator", arguments={"expression": "3 + 3"}),
        ]
        res = harness.start_task("Compute twice", explicit_steps=steps)
        self.assertEqual(res.status.value, "failed")
        self.assertIn("max_steps", res.error or "")

    def test_a2a_card_and_http_endpoints(self) -> None:
        app = create_app()
        s_card, _, card = invoke_asgi(app, "GET", "/.well-known/agent-card.json")
        self.assertEqual(s_card, 200)
        self.assertEqual(card["name"], "enterprise-harness-orchestrator")

        s_send, _, sent = invoke_asgi(
            app,
            "POST",
            "/a2a",
            json_body={
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tasks/send",
                "params": {"goal": "Mitigate gateway latency and deploy patch"},
            },
        )
        self.assertEqual(s_send, 200)
        task_id = sent["result"]["task_id"]
        self.assertEqual(sent["result"]["status"], "input-required")

        s_app, _, approved = invoke_asgi(
            app,
            "POST",
            f"/tasks/{task_id}/approve",
            json_body={"approved": True},
        )
        self.assertEqual(s_app, 200)
        self.assertEqual(approved["status"], "completed")

    def test_hitl_rejection_cancels_task_and_cli_demo(self) -> None:
        from agent_harness.cli import run_demo

        harness = AgentHarness()
        paused = harness.start_task("Inspect latency incident and deploy config patch")
        rejected = harness.approve_and_resume(paused.task_id, approved=False)
        self.assertEqual(rejected.status.value, "canceled")
        demo = run_demo()
        self.assertEqual(demo["resumed_status"], "completed")


if __name__ == "__main__":
    unittest.main()
