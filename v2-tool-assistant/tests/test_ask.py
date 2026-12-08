import json
from types import SimpleNamespace

import pytest

from assistant import config
from assistant.ask import AskError, TruncatedOutput, ask
from assistant.toolsource import LocalTools

GOOD = json.dumps({
    "summary": "vm-app-02 CPU is pinned by report-worker.",
    "observations": ["CPU 98%"], "possible_causes": ["regex backtracking"], "next_checks": ["profile it"],
})


def tool_call(call_id, name, args):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=args))


def reply(content="", calls=None, reason="stop"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls), finish_reason=reason)],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
    )


class FakeClient:
    """Replays canned model replies and remembers what we sent."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []
        self.chat = SimpleNamespace(send_async=self.send_async)

    async def send_async(self, **kwargs):
        self.sent.append(kwargs)
        return self.replies.pop(0)


async def run(client, question="why is vm-app-02 slow?"):
    async with LocalTools() as src:
        return await ask(question, src, client=client)


async def test_tool_round_then_report():
    client = FakeClient(
        reply(calls=[tool_call("c1", "get_cpu_metrics", '{"vm_id":"vm-app-02","minutes":5}'),
                     tool_call("c2", "get_system_logs", '{"vm_id":"vm-app-02","level":"WARN"}')]),
        reply(GOOD),
    )
    resp = await run(client)
    assert resp.report.observations == ["CPU 98%"]
    assert [t.name for t in resp.tool_calls] == ["get_cpu_metrics", "get_system_logs"]
    assert all(t.ok for t in resp.tool_calls) and resp.usage.llm_calls == 2
    # the second request carries the assistant's tool calls and one tool message per call id
    second = client.sent[1]["messages"]
    assert second[2]["role"] == "assistant" and len(second[2]["tool_calls"]) == 2
    assert [m["tool_call_id"] for m in second if m["role"] == "tool"] == ["c1", "c2"]
    assert "tools" in client.sent[0] and "tools" not in client.sent[1]


async def test_failed_tool_is_reported_to_the_model_not_raised():
    client = FakeClient(reply(calls=[tool_call("c1", "get_vm_status", '{"vm_id":"vm-nope-99"}')]), reply(GOOD))
    resp = await run(client)
    assert resp.tool_calls[0].ok is False and resp.tool_calls[0].error_code == "vm_not_found"
    tool_msg = next(m for m in client.sent[1]["messages"] if m["role"] == "tool")
    assert "vm_not_found" in tool_msg["content"]


async def test_model_inventing_a_tool_gets_an_error_back():
    client = FakeClient(reply(calls=[tool_call("c1", "restart_vm", '{"vm_id":"vm-web-01"}')]), reply(GOOD))
    resp = await run(client)
    assert resp.tool_calls[0].error_code == "unknown_tool"


async def test_extra_tool_calls_beyond_the_limit_are_refused(monkeypatch):
    monkeypatch.setattr(config, "MAX_TOOL_CALLS", 1)
    calls = [tool_call("a", "list_vms", "{}"), tool_call("b", "list_vms", "{}")]
    client = FakeClient(reply(calls=calls), reply(GOOD))
    resp = await run(client)
    assert [t.ok for t in resp.tool_calls] == [True, False]
    assert resp.tool_calls[1].error_code == "too_many_calls"
    assert len([m for m in client.sent[1]["messages"] if m["role"] == "tool"]) == 2  # still one per id


async def test_no_tool_calls_still_produces_a_report():
    client = FakeClient(reply("I need a VM id."), reply(GOOD))
    resp = await run(client, "is it broken?")
    assert resp.tool_calls == [] and resp.report.summary
    assert client.sent[1]["messages"][-1]["role"] == "user"


async def test_invalid_report_is_retried_once():
    client = FakeClient(reply(calls=[tool_call("c1", "list_vms", "{}")]), reply("not json"), reply(GOOD))
    resp = await run(client)
    assert resp.usage.llm_calls == 3 and resp.report.summary


async def test_invalid_report_twice_raises():
    client = FakeClient(reply(calls=[tool_call("c1", "list_vms", "{}")]), reply("x"), reply("y"))
    with pytest.raises(AskError):
        await run(client)


async def test_truncated_final_answer_raises_without_retry():
    client = FakeClient(reply(calls=[tool_call("c1", "list_vms", "{}")]), reply('{"summary":"cut', reason="length"))
    with pytest.raises(TruncatedOutput):
        await run(client)
    assert len(client.sent) == 2


async def test_fenced_json_is_accepted():
    client = FakeClient(reply(calls=[tool_call("c1", "list_vms", "{}")]), reply("```json\n" + GOOD + "\n```"))
    assert (await run(client)).report.summary
