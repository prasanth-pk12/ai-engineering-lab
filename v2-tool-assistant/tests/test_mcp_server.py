import json

from mcp import Client

from assistant.toolsource import McpTools
from mcp_server.server import mcp
from vmtools import tools


async def test_mcp_lists_the_same_tools_as_the_raw_specs():
    async with Client(mcp) as client:
        listed = {t.name: t for t in (await client.list_tools()).tools}
    assert set(listed) == {t.name for t in tools.TOOLS}
    for spec in tools.specs():
        fn = spec["function"]
        mcp_tool = listed[fn["name"]]
        assert mcp_tool.description == fn["description"]
        raw, derived = fn["parameters"], mcp_tool.input_schema
        assert set(raw["properties"]) == set(derived["properties"]), fn["name"]
        assert raw.get("required", []) == derived.get("required", []), fn["name"]
        for name, prop in raw["properties"].items():  # bounds must agree too
            for bound in ("minimum", "maximum"):
                assert prop.get(bound) == derived["properties"][name].get(bound), (fn["name"], name, bound)


async def test_calling_a_tool_over_mcp_returns_the_same_data():
    async with Client(mcp) as client:
        result = await client.call_tool("get_cpu_metrics", {"vm_id": "vm-app-02", "minutes": 5})
    assert not result.is_error
    assert json.loads(result.content[0].text)["latest_percent"] > 90


async def test_tool_failure_comes_back_as_an_error_result():
    async with Client(mcp) as client:
        result = await client.call_tool("get_vm_status", {"vm_id": "vm-nope-99"})
    assert result.is_error and "vm_not_found" in result.content[0].text


async def test_bad_arguments_are_rejected_by_mcp_validation():
    async with Client(mcp) as client:
        result = await client.call_tool("get_cpu_metrics", {"vm_id": "vm-web-01", "minutes": 9999})
    assert result.is_error


async def test_errors_raised_inside_an_mcp_session_keep_their_real_type():
    """The MCP client wraps body errors in an ExceptionGroup. open_tools must hand back the original."""
    import pytest

    from assistant.toolsource import open_tools

    class ModelRateLimited(Exception):
        pass

    with pytest.raises(ModelRateLimited):
        async with open_tools("mcp", mcp):
            raise ModelRateLimited("HTTP 429 from the model API")
