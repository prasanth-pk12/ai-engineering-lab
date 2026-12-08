import json

import mock_cloud.data as data
from mock_cloud.server import FAULTS
from vmtools import runner, tools
from vmtools.cloud import CloudClient
from vmtools.runner import execute

import httpx
from mock_cloud.server import app


async def test_happy_path_returns_json():
    out = await execute("get_cpu_metrics", '{"vm_id": "vm-app-02", "minutes": 5}')
    assert out.ok and json.loads(out.content)["latest_percent"] > 90


async def test_unknown_tool_is_an_error_not_a_crash():
    out = await execute("restart_vm", "{}")
    assert not out.ok and out.error_code == "unknown_tool"
    assert "get_vm_status" in json.loads(out.content)["known_tools"]


async def test_broken_json_arguments():
    out = await execute("get_vm_status", '{"vm_id": ')
    assert not out.ok and out.error_code == "invalid_arguments"


async def test_missing_and_extra_arguments_are_rejected():
    assert (await execute("get_vm_status", "{}")).error_code == "invalid_arguments"
    assert (await execute("get_vm_status", '{"vm_id":"vm-web-01","force":true}')).error_code == "invalid_arguments"


async def test_out_of_range_argument_is_rejected_before_any_http_call():
    out = await execute("get_cpu_metrics", '{"vm_id":"vm-web-01","minutes":9999}')
    assert out.error_code == "invalid_arguments" and "minutes" in out.content


async def test_nonexistent_vm_returns_a_hint_the_model_can_use():
    out = await execute("get_vm_status", '{"vm_id":"vm-nope-99"}')
    body = json.loads(out.content)
    assert not out.ok and body["error"] == "vm_not_found" and "vm-web-01" in body["known_ids"]


async def test_stopped_vm_metrics_error():
    out = await execute("get_cpu_metrics", '{"vm_id":"vm-gw-04"}')
    assert out.error_code == "vm_stopped"


async def test_timeout_becomes_a_tool_error():
    FAULTS.update(mode="slow", delay_s=1.0)
    tools.configure(CloudClient("http://mock", timeout_s=0.2, transport=httpx.ASGITransport(app=app)))
    out = await execute("list_vms", "{}")
    assert not out.ok and out.error_code == "timeout"


async def test_cloud_500_becomes_a_tool_error():
    FAULTS.update(mode="error")
    out = await execute("list_vms", "{}")
    assert not out.ok and out.error_code == "internal_error"


async def test_huge_response_is_cut_off_not_passed_on(monkeypatch):
    original = data.huge_log_stream
    monkeypatch.setattr(data, "huge_log_stream", lambda vm: original(vm, 5000))  # keep the test fast
    FAULTS.update(mode="huge_logs")
    tools.configure(CloudClient("http://mock", max_bytes=10_000, transport=httpx.ASGITransport(app=app)))
    out = await execute("get_system_logs", '{"vm_id":"vm-web-01"}')
    assert not out.ok and out.error_code == "response_too_large"
    assert len(out.content) < 500


async def test_long_result_is_capped_before_it_reaches_the_model(monkeypatch):
    monkeypatch.setattr(runner.config, "MAX_TOOL_OUTPUT_CHARS", 500)
    out = await execute("get_cpu_metrics", '{"vm_id":"vm-web-01","minutes":60}')
    assert out.error_code == "result_too_large" and len(out.content) < 600


def test_specs_describe_every_tool_with_a_json_schema():
    specs = tools.specs()
    assert [s["function"]["name"] for s in specs] == [t.name for t in tools.TOOLS]
    logs = next(s for s in specs if s["function"]["name"] == "get_system_logs")["function"]["parameters"]
    assert logs["required"] == ["vm_id"] and logs["additionalProperties"] is False
