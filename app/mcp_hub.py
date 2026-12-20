"""Connects to every MCP server in config.MCP_SERVERS and exposes their tools to Gemini.

Flow: MCP tool list -> Gemini function declarations (once at startup)
      Gemini function call -> hub.call(name, args) -> right MCP server -> JSON result
"""
import json
import logging
from contextlib import AsyncExitStack
from typing import Any

from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

log = logging.getLogger("mcp_hub")


def _clean_schema(node: Any) -> Any:
    """Drop 'title' keys that MCP adds to JSON schemas; Gemini does not need them."""
    if isinstance(node, dict):
        return {k: _clean_schema(v) for k, v in node.items() if k != "title"}
    if isinstance(node, list):
        return [_clean_schema(v) for v in node]
    return node


class MCPHub:
    def __init__(self, servers: dict[str, StdioServerParameters]):
        self._servers = servers
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}
        self._tool_owner: dict[str, str] = {}
        self._declarations: list[types.FunctionDeclaration] = []

    async def start(self) -> None:
        # Start/stop must happen in the same asyncio task (FastAPI lifespan does this).
        for name, params in self._servers.items():
            read, write = await self._stack.enter_async_context(stdio_client(params))
            session = await self._stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            self._sessions[name] = session
            for tool in (await session.list_tools()).tools:
                if tool.name in self._tool_owner:
                    raise ValueError(f"Duplicate tool name '{tool.name}' (servers must not overlap)")
                self._tool_owner[tool.name] = name
                self._declarations.append(
                    types.FunctionDeclaration(
                        name=tool.name,
                        description=tool.description or "",
                        parameters_json_schema=_clean_schema(tool.inputSchema),
                    )
                )
            log.info("MCP server '%s' ready", name)

    async def stop(self) -> None:
        await self._stack.aclose()

    @property
    def function_declarations(self) -> list[types.FunctionDeclaration]:
        return self._declarations

    @property
    def tool_names(self) -> dict[str, str]:
        """tool name -> server name"""
        return dict(self._tool_owner)

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run a tool. Always returns a dict (Gemini needs one); errors become {"error": ...}."""
        server = self._tool_owner.get(name)
        if server is None:
            return {"error": f"Unknown tool '{name}'"}
        try:
            result = await self._sessions[server].call_tool(name, args)
        except Exception as exc:  # network/process failure, bad arguments, etc.
            log.exception("Tool %s failed", name)
            return {"error": f"{type(exc).__name__}: {exc}"}

        text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        if result.isError:
            return {"error": text or "Tool returned an error"}
        if result.structuredContent is not None:
            return result.structuredContent
        try:
            return {"result": json.loads(text)}
        except json.JSONDecodeError:
            return {"result": text}
