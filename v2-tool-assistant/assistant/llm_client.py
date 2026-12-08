"""OpenRouter client with a fallback key.

If the first key is refused or out of quota, the same request is sent with the next key. It looks like the
SDK client to the rest of the app: `client.chat.send(...)` and `await client.chat.send_async(...)`.

Which errors trigger a switch: 401 (bad key), 402 (no credit), 403 (forbidden) and 429 (rate or daily
limit). Anything else (a 400 for a bad request, a 500) would fail the same way with another key, so it is
raised as before. A key that failed is skipped for COOLDOWN_S, so later calls do not wait on it again.
Keys are never logged; only their position ("key 1 of 2") is.
"""
import logging
import time

from openrouter import OpenRouter
from openrouter.errors import OpenRouterError
from openrouter.utils import BackoffStrategy, RetryConfig

log = logging.getLogger("llm_client")

FAILOVER_STATUS = {401, 402, 403, 429}
COOLDOWN_S = 300


class FailoverClient:
    def __init__(self, clients: list):
        self._clients = clients
        self._down_until = [0.0] * len(clients)
        self.chat = self  # so client.chat.send(...) works like the SDK

    def _order(self) -> list[int]:
        now = time.monotonic()
        usable = [i for i in range(len(self._clients)) if self._down_until[i] <= now]
        return usable or list(range(len(self._clients)))  # every key is cooling down: try them all anyway

    def _failed(self, i: int, e: OpenRouterError) -> None:
        self._down_until[i] = time.monotonic() + COOLDOWN_S
        more = i < len(self._clients) - 1
        log.warning("OpenRouter key %d of %d failed (HTTP %s). %s", i + 1, len(self._clients), e.status_code,
                    "Trying the next key." if more else "No key left.")

    def send(self, **kwargs):
        last = None
        for i in self._order():
            try:
                return self._clients[i].chat.send(**kwargs)
            except OpenRouterError as e:
                if e.status_code not in FAILOVER_STATUS:
                    raise
                self._failed(i, e)
                last = e
        raise last

    async def send_async(self, **kwargs):
        last = None
        for i in self._order():
            try:
                return await self._clients[i].chat.send_async(**kwargs)
            except OpenRouterError as e:
                if e.status_code not in FAILOVER_STATUS:
                    raise
                self._failed(i, e)
                last = e
        raise last


def _sdk_client(api_key: str, timeout_ms: int, max_elapsed_ms: int) -> OpenRouter:
    return OpenRouter(
        api_key=api_key,
        timeout_ms=timeout_ms,
        # Free models hit shared rate limits (429), so retry with backoff. All times in ms.
        retry_config=RetryConfig(
            "backoff",
            BackoffStrategy(initial_interval=1_000, max_interval=10_000, exponent=2.0, max_elapsed_time=max_elapsed_ms),
            retry_connection_errors=True,
            status_codes_override=["429", "500", "502", "503", "504"],
        ),
    )


def build_client(api_keys: list[str], timeout_ms: int = 120_000) -> FailoverClient:
    """Keys in priority order. Every key but the last retries briefly, so a dead key fails over fast."""
    last = len(api_keys) - 1
    return FailoverClient([
        _sdk_client(key, timeout_ms, 60_000 if i == last else 10_000) for i, key in enumerate(api_keys)
    ])


_shared: FailoverClient | None = None


def shared_client(api_keys: list[str], timeout_ms: int = 120_000) -> FailoverClient:
    """One client for the whole process, so a key that failed stays skipped across requests, not just within one."""
    global _shared
    if _shared is None:
        _shared = build_client(api_keys, timeout_ms)
    return _shared
