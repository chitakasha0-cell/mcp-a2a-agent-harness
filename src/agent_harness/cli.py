"""CLI demo for Project 02: MCP + A2A Agent Harness."""

from __future__ import annotations

import argparse
import json

from agent_harness.harness import AgentHarness


def run_demo() -> dict[str, object]:
    harness = AgentHarness()
    tools_resp = harness.mcp.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    paused = harness.start_task(
        "Investigate gateway latency incident, calculate SLA gain, and patch routing config"
    )
    resumed = harness.approve_and_resume(paused.task_id, approved=True)
    return {
        "project": "02-mcp-a2a-agent-harness",
        "mcp_tools": [t["name"] for t in tools_resp["result"]["tools"]],
        "a2a_agent_card": harness.a2a.primary_card.name,
        "paused_status": paused.status.value,
        "pending_action": paused.pending_action,
        "resumed_status": resumed.status.value,
        "steps_completed": resumed.steps_completed,
        "delegations": resumed.delegations,
        "trace_count": len(harness.traces.list_traces()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP + A2A Agent Harness CLI")
    parser.add_argument("--demo", action="store_true", help="Run HITL + MCP + A2A demo")
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(run_demo(), indent=2))


if __name__ == "__main__":
    main()
