"""Break it 1: a VM id that does not exist.

The model gets an error that names the valid ids. With only one round of tool calls in v2 it cannot
retry with a good id, so it has to say so honestly. A loop that can retry is Part 3.
Run: docker compose run --rm app python -m break_it.b1_bad_args
"""
import asyncio

from break_it.common import run


async def main():
    resp = await run("Why is vm-nope-99 slow?")
    print("\nCHECK: every tool call failed:", all(not t.ok for t in resp.tool_calls),
          "| error codes:", {t.error_code for t in resp.tool_calls})


asyncio.run(main())
