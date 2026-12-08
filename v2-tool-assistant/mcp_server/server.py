"""MCP server: the same VM tools, offered to any MCP client (this assistant, Claude Code, an IDE...).

MCP builds each tool's JSON schema from the function signature below. The raw tool-calling path
writes its schemas in vmtools/tools.py. tests/test_mcp_server.py checks the two stay in step.
"""
import argparse
import functools
import json
import os
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as McpToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from vmtools import tools
from vmtools.cloud import ToolError

mcp = MCPServer(
    "vm-tools",
    instructions="Read-only tools for inspecting VMs in a (mock) cloud: status, CPU, memory and logs.",
)

VmId = Annotated[str, Field(min_length=1, description=tools.VmArgs.model_fields["vm_id"].description)]
Minutes = Annotated[int, Field(ge=1, le=180, description=tools.MetricArgs.model_fields["minutes"].description)]
Lines = Annotated[int, Field(ge=1, le=200, description=tools.LogArgs.model_fields["lines"].description)]
Level = Annotated[
    Literal["INFO", "WARN", "ERROR"] | None, Field(description=tools.LogArgs.model_fields["level"].description)
]


def expected_errors(fn):
    """MCP shows the model the text of its own ToolError only; any other exception is a hidden crash."""

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return json.dumps(await fn(*args, **kwargs))  # compact JSON, identical to the raw path
        except ToolError as e:
            raise McpToolError(str(e)) from e  # str(e) is the JSON the raw path shows the model too

    return wrapper


async def list_vms() -> list[dict]:
    return await tools.list_vms()


async def get_vm_status(vm_id: VmId) -> dict:
    return await tools.get_vm_status(vm_id)


async def get_cpu_metrics(vm_id: VmId, minutes: Minutes = 15) -> dict:
    return await tools.get_cpu_metrics(vm_id, minutes)


async def get_memory_metrics(vm_id: VmId, minutes: Minutes = 15) -> dict:
    return await tools.get_memory_metrics(vm_id, minutes)


async def get_system_logs(vm_id: VmId, lines: Lines = 50, level: Level = None) -> dict:
    return await tools.get_system_logs(vm_id, lines, level)


for _fn in (list_vms, get_vm_status, get_cpu_metrics, get_memory_metrics, get_system_logs):
    # Descriptions come from the registry, so both paths tell the model the same thing.
    mcp.add_tool(
        expected_errors(_fn), name=_fn.__name__, description=tools.BY_NAME[_fn.__name__].description,
        structured_output=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="VM tools MCP server")
    parser.add_argument("--stdio", action="store_true", help="talk over stdin/stdout instead of HTTP")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MCP_PORT", "8200")))
    args = parser.parse_args()
    if args.stdio:
        mcp.run("stdio")
    else:
        # Docker reaches us as "mcp:8200", so allow that Host header as well as localhost.
        security = TransportSecuritySettings(
            allowed_hosts=["127.0.0.1:*", "localhost:*", "mcp:*"],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"],
        )
        mcp.run("streamable-http", host=args.host, port=args.port, transport_security=security)


if __name__ == "__main__":
    main()
