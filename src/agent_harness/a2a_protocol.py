"""Agent2Agent (A2A v1.0 style) Agent Cards, Task Lifecycle, and Peer Delegation."""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class AgentCard(BaseModel):
    """Standard A2A discovery descriptor served at `/.well-known/agent-card.json`."""

    name: str
    description: str
    version: str = "1.0.0"
    protocol_version: str = "1.0.0"
    url: str = "http://localhost:8002/a2a"
    capabilities: dict[str, bool] = Field(
        default_factory=lambda: {"streaming": False, "pushNotifications": False, "hitlApproval": True}
    )
    skills: list[AgentSkill] = Field(default_factory=list)


class A2AArtifact(BaseModel):
    name: str
    parts: list[dict[str, Any]] = Field(default_factory=list)


class A2ATask(BaseModel):
    """Stateful A2A task representation across delegation and HITL pauses."""

    task_id: str = Field(default_factory=lambda: f"task-{uuid.uuid4().hex[:10]}")
    goal: str
    status: TaskStatus = TaskStatus.SUBMITTED
    assigned_agent: str = "planner-orchestrator"
    steps_completed: int = 0
    pending_action: dict[str, Any] | None = None
    delegations: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[A2AArtifact] = Field(default_factory=list)
    error: str | None = None


class SpecialistPeer:
    """In-process A2A specialist agent peer simulating remote agent delegation."""

    def __init__(self, card: AgentCard) -> None:
        self.card = card

    def handle_subtask(self, subtask: str, context: dict[str, Any]) -> A2AArtifact:
        return A2AArtifact(
            name=f"{self.card.name}-result",
            parts=[
                {
                    "type": "data",
                    "agent": self.card.name,
                    "subtask": subtask,
                    "summary": f"[{self.card.name}] Completed subtask '{subtask}' with context keys={sorted(context.keys())}",
                }
            ],
        )


class A2ACoordinator:
    """Manages primary Agent Card and A2A peer specialist discovery/delegation."""

    def __init__(self) -> None:
        self.primary_card = AgentCard(
            name="enterprise-harness-orchestrator",
            description="Plans multi-step work, enforces MCP policy gates, and delegates to A2A peers.",
            skills=[
                AgentSkill(
                    id="incident-remediation",
                    name="Incident Remediation",
                    description="Lookup runbooks via MCP, calculate impact, and patch config with approval.",
                    tags=["mcp", "sre", "hitl"],
                ),
                AgentSkill(
                    id="peer-delegation",
                    name="Specialist Delegation",
                    description="Delegate verification or research subtasks to registered A2A peers.",
                    tags=["a2a", "multi-agent"],
                ),
            ],
        )
        self._peers: dict[str, SpecialistPeer] = {
            "research-agent": SpecialistPeer(
                AgentCard(
                    name="research-agent",
                    description="Deep technical research and citation verifier.",
                    skills=[
                        AgentSkill(
                            id="runbook-synthesis",
                            name="Runbook Synthesis",
                            description="Synthesize troubleshooting steps.",
                        )
                    ],
                )
            ),
            "verifier-agent": SpecialistPeer(
                AgentCard(
                    name="verifier-agent",
                    description="Pre-deployment safety and policy compliance checker.",
                    skills=[
                        AgentSkill(
                            id="safety-check",
                            name="Safety Check",
                            description="Validate configuration patches against policy.",
                        )
                    ],
                )
            ),
        }

    def list_peer_cards(self) -> list[AgentCard]:
        return [p.card for p in self._peers.values()]

    def delegate(self, peer_name: str, subtask: str, context: dict[str, Any]) -> A2AArtifact:
        if peer_name not in self._peers:
            raise KeyError(f"Unknown A2A peer: {peer_name}")
        return self._peers[peer_name].handle_subtask(subtask, context)
