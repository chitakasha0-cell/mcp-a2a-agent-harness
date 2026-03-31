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
