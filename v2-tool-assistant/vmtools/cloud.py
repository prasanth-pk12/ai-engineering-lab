"""The only code that talks to the cloud API. Every failure becomes a ToolError with a stable code."""
import asyncio
import json

import httpx

from vmtools import config


class ToolError(Exception):
    """A tool failed in a way the model can read and react to. str(e) is the JSON the model sees."""

    def __init__(self, code: str, message: str, **extra):
        self.code, self.message, self.extra = code, message, extra
        super().__init__(json.dumps({"error": code, "message": message, **extra}))


class CloudClient:
    def __init__(self, base_url: str | None = None, *, timeout_s: float | None = None,
                 max_bytes: int | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url or config.CLOUD_URL
        self.timeout_s = timeout_s if timeout_s is not None else config.TOOL_TIMEOUT_S
        self.max_bytes = max_bytes if max_bytes is not None else config.MAX_RESPONSE_BYTES
        self.transport = transport  # tests point this at the mock cloud app, with no network

    async def get(self, path: str, **params):
        params = {k: v for k, v in params.items() if v is not None}
        try:
            async with asyncio.timeout(self.timeout_s):  # one deadline for the whole call
                async with httpx.AsyncClient(base_url=self.base_url, transport=self.transport) as http:
                    async with http.stream("GET", path, params=params) as resp:
                        body = await self._read_capped(resp)
                        return self._parse(resp.status_code, body)
        except TimeoutError:
            raise ToolError("timeout", f"The cloud API did not answer within {self.timeout_s:g}s. Try again later.")
        except httpx.TransportError as e:
            raise ToolError("cloud_unreachable", f"Could not reach the cloud API: {type(e).__name__}")

    async def _read_capped(self, resp: httpx.Response) -> bytes:
        """Stop reading at max_bytes, so a 50 MB reply costs us 256 KB, not 50 MB."""
        chunks, size = [], 0
        async for chunk in resp.aiter_bytes():
            size += len(chunk)
            if size > self.max_bytes:
                raise ToolError(
                    "response_too_large",
                    f"The cloud API returned more than {self.max_bytes} bytes. "
                    "Ask for fewer lines, a shorter window or a log level filter.",
                )
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    def _parse(status: int, body: bytes):
        try:
            payload = json.loads(body)
        except ValueError:
            raise ToolError("bad_response", f"The cloud API sent invalid JSON (HTTP {status})")
        if status < 400:
            return payload
        detail = payload.get("detail", payload) if isinstance(payload, dict) else payload
        if isinstance(detail, dict) and "error" in detail:
            extra = {k: v for k, v in detail.items() if k not in ("error", "message")}
            raise ToolError(detail["error"], detail.get("message", ""), **extra)
        if status == 422:
            raise ToolError("invalid_arguments", f"The cloud API rejected the arguments: {detail}")
        raise ToolError("cloud_error", f"The cloud API failed (HTTP {status})")
