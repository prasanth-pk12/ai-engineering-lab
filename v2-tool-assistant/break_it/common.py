"""Shared helpers for the break-it scripts. They need the stack running: docker compose up -d"""
import contextlib

import httpx

from assistant import config
from assistant.cli import print_response
from assistant.ask import ask
from assistant.toolsource import LocalTools
from vmtools import tools
from vmtools.cloud import CloudClient


@contextlib.contextmanager
def fault(mode: str, delay_s: float = 0.0):
    """Make the mock cloud misbehave for the duration of the block, then always put it right."""
    admin = f"{tools.cloud().base_url}/admin/faults"
    httpx.post(admin, json={"mode": mode, "delay_s": delay_s}).raise_for_status()
    print(f"[mock cloud fault on: {mode} {delay_s or ''}]")
    try:
        yield
    finally:
        httpx.delete(admin)
        tools.configure(None)
        print("[mock cloud fault cleared]")


async def run(question: str, source=None, **kwargs):
    print(f"\nQUESTION: {question}")
    async with (source or LocalTools()) as src:
        resp = await ask(question, src, **kwargs)
    print_response(resp)
    return resp


def with_timeout(seconds: float) -> None:
    tools.configure(CloudClient(timeout_s=seconds))
