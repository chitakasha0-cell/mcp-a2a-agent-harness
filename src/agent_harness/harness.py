"""Agent Control Plane & Harness: SQLite checkpoints, RBAC policy, step budgets, and HITL gates."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from agent_harness.a2a_protocol import A2AArtifact, A2ACoordinator, A2ATask, TaskStatus
from agent_harness.mcp_server import MCPServer
from ai_core.models import TraceSpan
from ai_core.telemetry import TraceStore


class PolicyRule(BaseModel):
    """Control-plane policy controlling tool permissions, risk gates, and budgets."""

    allowed_tools: set[str] = Field(
        default_factory=lambda: {"safe_calculator", "workspace_read", "runbook_lookup", "deploy_config_patch"}
    )
    require_approval_risks: set[str] = Field(default_factory=lambda: {"high"})
    max_steps: int = 8


class PlannedStep(BaseModel):
    """Single deterministic or LLM-planned harness action."""

    kind: str = Field(..., pattern="^(mcp_tool|a2a_delegate)$")
    target: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class CheckpointStore:
    """SQLite persistence layer for pause/resume A2A task execution."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS task_checkpoints (
                task_id TEXT PRIMARY KEY,
                task_json TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                cursor INTEGER NOT NULL
            )
            """
        )
        self._conn.commit()

    def save(self, task: A2ATask, plan: list[PlannedStep], cursor: int) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO task_checkpoints (task_id, task_json, plan_json, cursor)
            VALUES (?, ?, ?, ?)
            """,
            (
                task.task_id,
                task.model_dump_json(),
                json.dumps([s.model_dump() for s in plan]),
                cursor,
            ),
        )
        self._conn.commit()

    def load(self, task_id: str) -> tuple[A2ATask, list[PlannedStep], int] | None:
        row = self._conn.execute(
            "SELECT task_json, plan_json, cursor FROM task_checkpoints WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        task = A2ATask.model_validate_json(row["task_json"])
        plan = [PlannedStep.model_validate(item) for item in json.loads(row["plan_json"])]
        return task, plan, int(row["cursor"])


class AgentHarness:
    """Orchestrates multi-step MCP + A2A plans with budgets, policy gates, and checkpoints."""

    def __init__(
        self,
        mcp: MCPServer | None = None,
        a2a: A2ACoordinator | None = None,
        checkpoints: CheckpointStore | None = None,
        traces: TraceStore | None = None,
        policy: PolicyRule | None = None,
    ) -> None:
        self.mcp = mcp or MCPServer()
        self.a2a = a2a or A2ACoordinator()
        self.checkpoints = checkpoints or CheckpointStore(":memory:")
        self.traces = traces or TraceStore(":memory:")
        self.policy = policy or PolicyRule()

    def build_plan(self, goal: str, explicit_steps: list[PlannedStep] | None = None) -> list[PlannedStep]:
        """Convert a goal into a deterministic multi-step MCP + A2A execution plan."""
        if explicit_steps is not None:
            return explicit_steps

        lowered = goal.lower()
        plan: list[PlannedStep] = []
        if "latency" in lowered or "runbook" in lowered or "incident" in lowered:
            plan.append(
                PlannedStep(
                    kind="mcp_tool",
                    target="runbook_lookup",
                    arguments={"keyword": "latency"},
                )
            )
            plan.append(
                PlannedStep(
                    kind="a2a_delegate",
                    target="research-agent",
                    arguments={"subtask": "Synthesize remediation plan from runbook"},
                )
            )
        if "calculate" in lowered or "budget" in lowered or "sla" in lowered:
            plan.append(
                PlannedStep(
                    kind="mcp_tool",
                    target="safe_calculator",
                    arguments={"expression": "(1850 - 920) / 1850"},
                )
            )
        if "patch" in lowered or "deploy" in lowered or "mitigate" in lowered:
            plan.append(
                PlannedStep(
                    kind="a2a_delegate",
                    target="verifier-agent",
                    arguments={"subtask": "Pre-flight policy check for routing patch"},
                )
            )
            plan.append(
                PlannedStep(
                    kind="mcp_tool",
                    target="deploy_config_patch",
                    arguments={"service": "smart-gateway", "setting": "slm_offload_ratio", "value": "0.65"},
                )
            )
        if not plan:
            plan.append(
                PlannedStep(
                    kind="a2a_delegate",
                    target="research-agent",
                    arguments={"subtask": f"Analyze request: {goal}"},
                )
            )
        return plan

    def start_task(
        self,
        goal: str,
        explicit_steps: list[PlannedStep] | None = None,
    ) -> A2ATask:
        """Create and run an A2A task until completion or HITL pause."""
        task = A2ATask(goal=goal, status=TaskStatus.WORKING)
        plan = self.build_plan(goal, explicit_steps=explicit_steps)
        return self._execute_from(task, plan, cursor=0, approved_current=False)

    def approve_and_resume(self, task_id: str, *, approved: bool = True) -> A2ATask:
        """Resume a paused `input-required` task after human approval or rejection."""
        loaded = self.checkpoints.load(task_id)
        if loaded is None:
            raise KeyError(f"Unknown task_id: {task_id}")
        task, plan, cursor = loaded
        if task.status == TaskStatus.CANCELED:
            return task
        if task.status != TaskStatus.INPUT_REQUIRED:
            return task
        if not approved:
            task.status = TaskStatus.CANCELED
            task.pending_action = None
            task.error = "Rejected by human reviewer at approval gate."
            self.checkpoints.save(task, plan, cursor)
            return task
        task.status = TaskStatus.WORKING
        task.pending_action = None
        return self._execute_from(task, plan, cursor=cursor, approved_current=True)

    def cancel_task(self, task_id: str) -> A2ATask:
        loaded = self.checkpoints.load(task_id)
        if loaded is None:
            raise KeyError(f"Unknown task_id: {task_id}")
        task, plan, cursor = loaded
        task.status = TaskStatus.CANCELED
        task.pending_action = None
        self.checkpoints.save(task, plan, cursor)
        return task
