"""Break it 4: tool descriptions so vague the model cannot choose well.

Same question, same tools, same schemas. Only the descriptions change. The model chooses tools from
the description alone, so the description is part of your prompt.
Run: docker compose run --rm app python -m break_it.b4_vague_tools
"""
import asyncio

from break_it.common import run
from assistant.toolsource import LocalTools

QUESTION = "Is vm-batch-03 running out of memory?"


class VagueTools(LocalTools):
    async def specs(self):
        specs = await super().specs()
        for s in specs:
            s["function"]["description"] = "Gets data."
        return specs


async def main():
    print("=== clear descriptions ===")
    good = await run(QUESTION)
    print("\n=== every description is 'Gets data.' ===")
    bad = await run(QUESTION, VagueTools())
    print("\nCOMPARE tools chosen:")
    print("  clear:", sorted({t.name for t in good.tool_calls}))
    print("  vague:", sorted({t.name for t in bad.tool_calls}))


asyncio.run(main())
