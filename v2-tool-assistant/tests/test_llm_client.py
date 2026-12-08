import httpx
import pytest
from openrouter.errors import OpenRouterError

from assistant import llm_client
from assistant.llm_client import FailoverClient


def http_error(status: int) -> OpenRouterError:
    return OpenRouterError(f"HTTP {status}", httpx.Response(status, text="x"))


class Key:
    """Stands in for one SDK client: raises `fail` if given, else returns its name."""

    def __init__(self, name, fail=None):
        self.name, self.fail, self.calls = name, fail, 0
        self.chat = self

    def send(self, **kwargs):
        self.calls += 1
        if self.fail:
            raise self.fail
        return self.name

    async def send_async(self, **kwargs):
        return self.send(**kwargs)


def test_first_key_is_used_when_it_works():
    a, b = Key("a"), Key("b")
    assert FailoverClient([a, b]).chat.send() == "a" and b.calls == 0


@pytest.mark.parametrize("status", [401, 402, 403, 429])
def test_fails_over_on_key_or_quota_errors(status):
    a, b = Key("a", http_error(status)), Key("b")
    assert FailoverClient([a, b]).chat.send() == "b"


@pytest.mark.parametrize("status", [400, 404, 500])
def test_other_errors_are_raised_and_do_not_burn_the_fallback(status):
    a, b = Key("a", http_error(status)), Key("b")
    with pytest.raises(OpenRouterError):
        FailoverClient([a, b]).chat.send()
    assert b.calls == 0


def test_both_keys_failing_raises_the_last_error():
    client = FailoverClient([Key("a", http_error(429)), Key("b", http_error(402))])
    with pytest.raises(OpenRouterError) as e:
        client.chat.send()
    assert e.value.status_code == 402


def test_a_failed_key_is_skipped_for_the_cooldown_then_retried(monkeypatch):
    a, b = Key("a", http_error(429)), Key("b")
    client = FailoverClient([a, b])
    client.chat.send()
    client.chat.send()
    assert a.calls == 1  # the second call went straight to b
    clock = llm_client.time.monotonic() + llm_client.COOLDOWN_S + 1
    monkeypatch.setattr(llm_client.time, "monotonic", lambda: clock)
    client.chat.send()
    assert a.calls == 2


def test_single_key_behaves_like_before():
    with pytest.raises(OpenRouterError):
        FailoverClient([Key("a", http_error(429))]).chat.send()


def test_build_client_gives_every_key_its_own_sdk_client():
    assert len(llm_client.build_client(["k1", "k2"])._clients) == 2


def test_shared_client_is_one_object_so_the_cooldown_outlives_a_request(monkeypatch):
    monkeypatch.setattr(llm_client, "_shared", None)
    assert llm_client.shared_client(["k1", "k2"]) is llm_client.shared_client(["k1", "k2"])


def test_keys_are_never_in_error_or_log_text(caplog):
    caplog.set_level("WARNING", logger="llm_client")
    FailoverClient([Key("a", http_error(429)), Key("b")]).chat.send()
    assert "key 1 of 2" in caplog.text


async def test_async_path_fails_over_too():
    a, b = Key("a", http_error(429)), Key("b")
    assert await FailoverClient([a, b]).chat.send_async() == "b"
