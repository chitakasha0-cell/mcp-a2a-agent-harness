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
