"""Break it 2: a tool that times out.

The cloud answers after 8 s, our tool deadline is 2 s. The call must end in a clear error the model can
read, not hang the request, and the report must say the data is missing instead of inventing it.
Run: docker compose run --rm app python -m break_it.b2_timeout
"""
import asyncio

from break_it.common import fault, run, with_timeout


async def main():
    with fault("slow", delay_s=8):
        with_timeout(2)
        resp = await run("Give me the status of vm-web-01.")
    print("\nCHECK: tool call timed out:", [t.error_code for t in resp.tool_calls])
    print("CHECK: the summary should admit the data is unavailable, not make up numbers.")


asyncio.run(main())
