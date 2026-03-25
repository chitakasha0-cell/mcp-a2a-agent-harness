"""Stateless Model Context Protocol (MCP 2026-07-28 style) JSON-RPC 2.0 server."""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

MCP_PROTOCOL_VERSION = "2025-11-25"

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
