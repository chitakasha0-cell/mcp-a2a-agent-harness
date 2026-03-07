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

