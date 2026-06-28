from __future__ import annotations

import asyncio
import json
import logging
import sys
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server.fastmcp import FastMCP

from .tools import (
    get_issue_details_tool,
    list_repo_issues_tool,
    register_tools,
    search_repo_issues_tool,
)


PROTOCOL_VERSION = "2025-06-18"

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_repo_issues",
        "description": (
            "List read-only GitHub issues for a repository. Supports state, "
            "comma-separated labels, and a result limit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "state": {"type": "string", "enum": ["open", "closed", "all"]},
                "labels": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["owner", "repo"],
        },
    },
    {
        "name": "search_repo_issues",
        "description": (
            "Search read-only GitHub issues within one repository by keyword. "
            "Supports state, comma-separated labels, and a result limit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "query": {"type": "string"},
                "state": {"type": "string", "enum": ["open", "closed", "all"]},
                "labels": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["owner", "repo", "query"],
        },
    },
    {
        "name": "get_issue_details",
        "description": (
            "Fetch read-only details for one GitHub issue, optionally including "
            "recent comments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "issue_number": {"type": "integer"},
                "include_comments": {"type": "boolean", "default": True},
                "max_comments": {"type": "integer", "default": 10},
            },
            "required": ["owner", "repo", "issue_number"],
        },
    },
]

TOOL_HANDLERS: dict[str, Callable[..., Awaitable[dict[str, Any]]]] = {
    "list_repo_issues": list_repo_issues_tool,
    "search_repo_issues": search_repo_issues_tool,
    "get_issue_details": get_issue_details_tool,
}


def create_mcp_server() -> FastMCP:
    mcp = FastMCP("github-issues")
    register_tools(mcp)
    return mcp


def _write_message(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _success_response(message_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def _error_response(message_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": message_id,
        "error": {"code": code, "message": message},
    }


async def _handle_tool_call(message_id: Any, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    arguments = params.get("arguments") or {}
    if name not in TOOL_HANDLERS:
        return _error_response(message_id, -32602, f"Unknown tool: {name}")
    if not isinstance(arguments, dict):
        return _error_response(message_id, -32602, "Tool arguments must be an object")

    result = await TOOL_HANDLERS[name](**arguments)
    return _success_response(
        message_id,
        {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(result, separators=(",", ":")),
                }
            ],
            "isError": result.get("ok") is False,
        },
    )


async def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    message_id = message.get("id")
    params = message.get("params") or {}

    if method == "initialize":
        return _success_response(
            message_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "github-issues", "version": "0.1.0"},
            },
        )
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return _success_response(message_id, {})
    if method == "tools/list":
        return _success_response(message_id, {"tools": TOOL_DEFINITIONS})
    if method == "tools/call":
        return await _handle_tool_call(message_id, params)

    if message_id is None:
        return None
    return _error_response(message_id, -32601, f"Method not found: {method}")


async def run_stdio() -> None:
    while line := sys.stdin.readline():
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _write_message(_error_response(None, -32700, "Invalid JSON"))
            continue

        try:
            response = await handle_message(message)
        except Exception:
            logging.exception("Unhandled MCP request failure")
            response = _error_response(message.get("id"), -32603, "Internal error")

        if response is not None:
            _write_message(response)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run_stdio())


if __name__ == "__main__":
    main()
