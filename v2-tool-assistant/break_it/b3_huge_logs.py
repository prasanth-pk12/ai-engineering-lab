"""Break it 3: a tool that returns ~35 MB of logs.

Without a cap this would blow the context window (and the bill). The cloud client stops reading at
MAX_RESPONSE_BYTES and returns an error that tells the model how to ask better.
Run: docker compose run --rm app python -m break_it.b3_huge_logs
"""
import asyncio

from break_it.common import fault, run
from vmtools import config


async def main():
    with fault("huge_logs"):
        resp = await run("Show me the recent logs from vm-web-01.")
    t = resp.tool_calls[0] if resp.tool_calls else None
    print(f"\nCHECK: read cap {config.MAX_RESPONSE_BYTES} bytes -> error {t and t.error_code}, "
          f"the model saw {t and t.result_chars} characters. Prompt tokens used: {resp.usage.prompt_tokens}")


asyncio.run(main())
