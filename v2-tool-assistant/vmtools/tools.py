"""The VM tools, defined once: a name, a description, an argument schema and the function to run.

Raw tool calling sends `spec()` to the model. The MCP server exposes the very same functions.
"""
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field

from vmtools.cloud import CloudClient

_cloud: CloudClient | None = None


def configure(cloud: CloudClient | None) -> None:
    """Swap the cloud client (tests use this); None goes back to the default."""
    global _cloud
    _cloud = cloud


def cloud() -> CloudClient:
    global _cloud
    if _cloud is None:
        _cloud = CloudClient()
    return _cloud


# --- the tool functions ---------------------------------------------------------------------------

async def list_vms() -> list[dict]:
    return await cloud().get("/vms")


async def get_vm_status(vm_id: str) -> dict:
    return await cloud().get(f"/vms/{vm_id}")


async def get_cpu_metrics(vm_id: str, minutes: int = 15) -> dict:
    return await cloud().get(f"/vms/{vm_id}/metrics/cpu", minutes=minutes)


async def get_memory_metrics(vm_id: str, minutes: int = 15) -> dict:
    return await cloud().get(f"/vms/{vm_id}/metrics/memory", minutes=minutes)


async def get_system_logs(vm_id: str, lines: int = 50, level: str | None = None) -> dict:
    return await cloud().get(f"/vms/{vm_id}/logs", lines=lines, level=level)


# --- the schemas the model sees -------------------------------------------------------------------

class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")  # an argument we did not define is an error


class NoArgs(_Args):
    pass


class VmArgs(_Args):
    vm_id: str = Field(min_length=1, description="VM id such as 'vm-web-01'. Call list_vms if you do not know it.")


class MetricArgs(VmArgs):
    minutes: int = Field(15, ge=1, le=180, description="How many minutes of history to return.")


class LogArgs(VmArgs):
    lines: int = Field(50, ge=1, le=200, description="Maximum number of log lines, newest last.")
    level: Literal["INFO", "WARN", "ERROR"] | None = Field(None, description="Only return lines of this level.")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[_Args]
    run: Callable[..., Awaitable[Any]]


TOOLS: list[Tool] = [
    Tool("list_vms", "List every VM with its id, name and state (running or stopped). "
         "Use it to find the right VM id.", NoArgs, list_vms),
    Tool("get_vm_status", "Get one VM's state, size, disks (used percent per mount), "
         "current CPU and memory, and active alerts. A good first call for any VM.", VmArgs, get_vm_status),
    Tool("get_cpu_metrics", "Get CPU usage percent per minute for one VM, plus the user/system/iowait/steal "
         "split, load average and the top processes by CPU. Does not work on stopped VMs.",
         MetricArgs, get_cpu_metrics),
    Tool("get_memory_metrics", "Get memory used percent per minute for one VM, plus swap use and the top "
         "processes by memory. Does not work on stopped VMs.", MetricArgs, get_memory_metrics),
    Tool("get_system_logs", "Get recent log lines from one VM, optionally only INFO, WARN or ERROR. "
         "Works on stopped VMs too.", LogArgs, get_system_logs),
]
BY_NAME = {t.name: t for t in TOOLS}


def spec(tool: Tool, description: str | None = None) -> dict:
    """The tool as the model API wants it: a name, a description and a JSON schema for the arguments."""
    schema = tool.args.model_json_schema()
    schema.pop("title", None)
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": description if description is not None else tool.description,
            "parameters": schema,
        },
    }


def specs() -> list[dict]:
    return [spec(t) for t in TOOLS]
