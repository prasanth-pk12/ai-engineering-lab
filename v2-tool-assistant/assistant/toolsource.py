"""Where the assistant gets its tools from. Two sources, one interface:

    specs()  -> the tool list, in the format the model API wants
    call()   -> run one tool call and return a ToolOutcome (never raises)

LocalTools runs the functions in vmtools directly. McpTools asks an MCP server to run them.
Everything above this file (the ask loop) does not know which one it has.
"""
import contextlib
import json
import time

from mcp import Client

from vmtools import tools
from vmtools.runner import ToolOutcome, cap_output, error_json, execute, parse_arguments


class LocalTools:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def specs(self) -> list[dict]:
        return tools.specs()

    async def call(self, name: str, raw_arguments: str | dict | None) -> ToolOutcome:
        return await execute(name, raw_arguments)


class McpTools:
    def __init__(self, url):
        self.url = url  # a URL, or (in tests) an in-process MCPServer
        self._client: Client | None = None

    async def __aenter__(self):
        self._client = Client(self.url)
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc):
        if self._client is not None:
            await self._client.__aexit__(*exc)

    async def specs(self) -> list[dict]:
        listed = await self._client.list_tools()
        return [
            {
                "type": "function",
                "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema},
            }
            for t in listed.tools
        ]

    async def call(self, name: str, raw_arguments: str | dict | None) -> ToolOutcome:
        start = time.perf_counter()

        def done(ok: bool, content: str, args: dict, code: str | None = None) -> ToolOutcome:
            return ToolOutcome(name, args, ok, content, round((time.perf_counter() - start) * 1000), code)

        try:
            arguments = parse_arguments(raw_arguments)
        except ValueError as e:
            return done(False, error_json("invalid_arguments", f"Arguments are not a JSON object: {e}"), {},
                        "invalid_arguments")
        try:
            result = await self._client.call_tool(name, arguments)
        except Exception as e:  # the MCP server is a separate process: treat it like any other tool failure
            return done(False, error_json("mcp_error", f"{type(e).__name__}: {e}"), arguments, "mcp_error")

        text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        code = None
        if result.is_error:
            # The server wraps the tool's JSON error as "Error executing tool X: {...}". Show the model
            # the same JSON the local path would, and keep its error code for the trace.
            start_of_json = text.find("{")
            try:
                code = json.loads(text[start_of_json:]).get("error")
                text = text[start_of_json:]
            except (ValueError, AttributeError):
                code = "tool_error"
                text = error_json("tool_error", text)
        content, too_big = cap_output(text)  # never trust a server to keep its answers small
        if too_big:
            return done(False, content, arguments, too_big)
        return done(not result.is_error, content, arguments, code)


def _first_leaf(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


@contextlib.asynccontextmanager
async def open_tools(via: str, mcp_url):
    """Open a tool source for the length of one question.

    The MCP client runs inside an anyio task group, which wraps any error raised in the body (for example
    the model API's HTTP 429) in an ExceptionGroup. Callers match on the real error type, so unwrap it here.
    """
    source = McpTools(mcp_url) if via == "mcp" else LocalTools()
    try:
        async with source:
            yield source
    except BaseExceptionGroup as group:
        raise _first_leaf(group) from None
