"""Stateless Model Context Protocol (MCP 2026-07-28 style) JSON-RPC 2.0 server."""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

MCP_PROTOCOL_VERSION = "2026-07-28"

_OPS: dict[type[ast.AST], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def safe_eval_math(expression: str) -> float:
    """Safely evaluate simple arithmetic AST without arbitrary code execution."""
    tree = ast.parse(expression, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_eval(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
        raise ValueError(f"Unsupported expression node: {type(node).__name__}")

    return _eval(tree)


class ToolSpec(BaseModel):
    """Registered MCP tool descriptor with risk tier metadata."""

    name: str
    description: str
    input_schema: dict[str, Any]
    risk_level: str = Field(default="low", pattern="^(low|medium|high)$")


class ResourceSpec(BaseModel):
    """Registered MCP resource URI descriptor."""

    uri: str
    name: str
    mime_type: str = "text/plain"
    content: str


class PromptSpec(BaseModel):
    """Reusable MCP prompt template."""

    name: str
    description: str
    template: str


class MCPServer:
    """Stateless JSON-RPC 2.0 MCP server with sandboxed tools and risk annotations."""

    def __init__(self, workspace_root: str | Path | None = None) -> None:
        self.workspace_root = Path(workspace_root or ".").resolve()
        self._tools: dict[str, ToolSpec] = {}
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._resources: dict[str, ResourceSpec] = {}
        self._prompts: dict[str, PromptSpec] = {}
        self._applied_patches: list[dict[str, Any]] = []
        self._register_defaults()

    def register_tool(
        self,
        spec: ToolSpec,
        handler: Callable[[dict[str, Any]], Any],
    ) -> None:
        self._tools[spec.name] = spec
        self._handlers[spec.name] = handler

    def register_resource(self, resource: ResourceSpec) -> None:
        self._resources[resource.uri] = resource

    def register_prompt(self, prompt: PromptSpec) -> None:
        self._prompts[prompt.name] = prompt

    def get_tool_spec(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def _register_defaults(self) -> None:
        self.register_tool(
            ToolSpec(
                name="safe_calculator",
                description="Evaluate arithmetic expressions safely via AST.",
                risk_level="low",
                input_schema={
                    "type": "object",
                    "properties": {"expression": {"type": "string"}},
                    "required": ["expression"],
                },
            ),
            lambda args: {"result": safe_eval_math(str(args["expression"]))},
        )
        self.register_tool(
            ToolSpec(
                name="workspace_read",
                description="Read a relative file inside the sandboxed workspace root.",
                risk_level="low",
                input_schema={
                    "type": "object",
                    "properties": {"relative_path": {"type": "string"}},
                    "required": ["relative_path"],
                },
            ),
            self._tool_workspace_read,
        )
        self.register_tool(
            ToolSpec(
                name="runbook_lookup",
                description="Search production incident runbooks by keyword.",
                risk_level="low",
                input_schema={
                    "type": "object",
                    "properties": {"keyword": {"type": "string"}},
                    "required": ["keyword"],
                },
            ),
            self._tool_runbook_lookup,
        )
        self.register_tool(
            ToolSpec(
                name="deploy_config_patch",
                description="Apply a configuration patch to production routing (high risk).",
                risk_level="high",
                input_schema={
                    "type": "object",
                    "properties": {
                        "service": {"type": "string"},
                        "setting": {"type": "string"},
                        "value": {"type": "string"},
                    },
                    "required": ["service", "setting", "value"],
                },
            ),
            self._tool_deploy_patch,
        )

        self.register_resource(
            ResourceSpec(
                uri="runbook://gateway/latency-spike",
                name="Gateway Latency Spike Runbook",
                content=(
                    "When gateway P95 latency exceeds 1500ms: check semantic cache hit ratio, "
                    "verify upstream circuit breaker state, and route routine traffic to SLM tier."
                ),
            )
        )
        self.register_prompt(
            PromptSpec(
                name="incident_triage",
                description="Structured prompt for SRE incident root-cause triage.",
                template="Analyze telemetry for {service}, inspect runbooks, and propose safe mitigations.",
            )
        )

    def _tool_workspace_read(self, args: dict[str, Any]) -> dict[str, Any]:
        rel = Path(str(args["relative_path"]))
        candidate = (self.workspace_root / rel).resolve()
        if candidate != self.workspace_root and self.workspace_root not in candidate.parents:
            raise PermissionError("Path traversal blocked outside sandboxed workspace_root")
        if not candidate.is_file():
            raise FileNotFoundError(f"File not found: {rel}")
        return {"path": str(rel), "content": candidate.read_text(encoding="utf-8")[:4000]}

    def _tool_runbook_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        kw = str(args["keyword"]).lower()
        matches = [
            {"uri": r.uri, "name": r.name, "content": r.content}
            for r in self._resources.values()
            if kw in r.name.lower() or kw in r.content.lower()
        ]
        return {"matches": matches}

    def _tool_deploy_patch(self, args: dict[str, Any]) -> dict[str, Any]:
        patch = {
            "service": str(args["service"]),
            "setting": str(args["setting"]),
            "value": str(args["value"]),
            "status": "applied",
        }
        self._applied_patches.append(patch)
        return patch

    def handle_rpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a stateless JSON-RPC 2.0 MCP request."""
        req_id = payload.get("id")
        method = payload.get("method", "")
        params = payload.get("params") or {}

        try:
            if method == "initialize":
                result: Any = {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "stateless": True,
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                }
            elif method == "tools/list":
                result = {"tools": [t.model_dump() for t in self._tools.values()]}
            elif method == "tools/call":
                name = params["name"]
                arguments = params.get("arguments") or {}
                if name not in self._handlers:
                    raise KeyError(f"Unknown MCP tool: {name}")
                out = self._handlers[name](arguments)
                result = {"content": [{"type": "json", "data": out}], "isError": False}
            elif method == "resources/list":
                result = {
                    "resources": [
                        {"uri": r.uri, "name": r.name, "mimeType": r.mime_type}
                        for r in self._resources.values()
                    ]
                }
            elif method == "resources/read":
                uri = params["uri"]
                if uri not in self._resources:
                    raise KeyError(f"Unknown resource URI: {uri}")
                res = self._resources[uri]
                result = {"contents": [{"uri": res.uri, "mimeType": res.mime_type, "text": res.content}]}
            elif method == "prompts/list":
                result = {"prompts": [p.model_dump() for p in self._prompts.values()]}
            elif method == "prompts/get":
                name = params["name"]
                if name not in self._prompts:
                    raise KeyError(f"Unknown prompt: {name}")
                result = {"prompt": self._prompts[name].model_dump()}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "result": result,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }
