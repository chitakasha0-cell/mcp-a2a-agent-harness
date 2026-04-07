"""FastAPI server exposing stateless MCP, A2A Agent Cards, and HITL task endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agent_harness.a2a_protocol import A2ACoordinator, A2ATask
from agent_harness.harness import AgentHarness, CheckpointStore
from agent_harness.mcp_server import MCPServer
from ai_core.telemetry import TraceStore


class ApprovalRequest(BaseModel):
    approved: bool = True


def create_app(workspace_root: str | Path | None = None) -> FastAPI:
    app = FastAPI(title="MCP + A2A Agent Harness", version="1.0.0")
    mcp = MCPServer(workspace_root=workspace_root)
    a2a = A2ACoordinator()
    checkpoints = CheckpointStore(":memory:")
    traces = TraceStore(":memory:")
    harness = AgentHarness(mcp=mcp, a2a=a2a, checkpoints=checkpoints, traces=traces)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/.well-known/agent-card.json")
    def agent_card() -> dict[str, Any]:
        return a2a.primary_card.model_dump()

    @app.get("/a2a/peers")
    def peer_cards() -> dict[str, Any]:
        return {"peers": [c.model_dump() for c in a2a.list_peer_cards()]}

    @app.post("/mcp")
    def mcp_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
        return mcp.handle_rpc(payload)

    @app.post("/a2a")
    def a2a_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
        req_id = payload.get("id")
        method = payload.get("method")
        params = payload.get("params") or {}
        if method == "tasks/send":
            task = harness.start_task(goal=str(params["goal"]))
            return {"jsonrpc": "2.0", "id": req_id, "result": task.model_dump()}
        if method == "tasks/get":
            loaded = checkpoints.load(str(params["task_id"]))
            if loaded is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32004, "message": "Task not found"}}
            return {"jsonrpc": "2.0", "id": req_id, "result": loaded[0].model_dump()}
        if method == "tasks/cancel":
            task = harness.cancel_task(str(params["task_id"]))
            return {"jsonrpc": "2.0", "id": req_id, "result": task.model_dump()}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}

    @app.post("/tasks/{task_id}/approve", response_model=A2ATask)
    def approve_task(task_id: str, req: ApprovalRequest) -> A2ATask:
        try:
            return harness.approve_and_resume(task_id, approved=req.approved)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/traces")
    def list_traces() -> dict[str, Any]:
        return {"traces": traces.list_traces()}

    return app


app = create_app()
