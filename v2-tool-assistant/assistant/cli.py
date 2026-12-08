"""Ask from the terminal:  python -m assistant.cli "why is vm-app-02 slow?" [--via mcp]"""
import argparse
import asyncio

from assistant import config
from assistant.ask import ask
from assistant.toolsource import open_tools


def print_response(resp) -> None:
    print(f"model={resp.model}  tools via {resp.via}  {resp.latency_s}s  "
          f"tokens in/out={resp.usage.prompt_tokens}/{resp.usage.completion_tokens}  llm calls={resp.usage.llm_calls}\n")
    print("Tool calls the model asked for:")
    for t in resp.tool_calls:
        status = "ok" if t.ok else f"FAILED ({t.error_code})"
        print(f"  {t.name}({t.arguments})  {status}  {t.duration_ms}ms  {t.result_chars} chars")
    r = resp.report
    print(f"\nSUMMARY\n  {r.summary}")
    for title, items in (("OBSERVATIONS", r.observations), ("POSSIBLE CAUSES", r.possible_causes),
                         ("NEXT CHECKS", r.next_checks)):
        print(f"\n{title}")
        for item in items:
            print(f"  - {item}")


async def run(question: str, via: str) -> None:
    async with open_tools(via, config.MCP_URL) as source:
        resp = await ask(question, source, via=via)
    print_response(resp)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--via", choices=["local", "mcp"], default=config.TOOLS_VIA)
    args = parser.parse_args()
    asyncio.run(run(args.question, args.via))


if __name__ == "__main__":
    main()
