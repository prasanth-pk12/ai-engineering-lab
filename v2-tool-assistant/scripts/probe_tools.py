"""Which free models can do tool calling right now?  docker compose run --rm app python -m scripts.probe_tools

Sends one small tool-calling request to each model, with retries off so a 429 shows up at once.
"""
import sys
import time

from openrouter import OpenRouter

from assistant import config
from vmtools import tools

CANDIDATES = [
    "particle-ai/particle-1:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3.5-lightning:free",
    "recursive/flint-v1.1:free",
    "liquid/lfm-3-1.7b:free",
]

client = OpenRouter(api_key=config.OPENROUTER_API_KEY, timeout_ms=60_000)
for model in sys.argv[1:] or CANDIDATES:
    start = time.perf_counter()
    try:
        resp = client.chat.send(
            model=model,
            messages=[{"role": "user", "content": "Check the CPU of vm-app-02 for the last 5 minutes."}],
            tools=tools.specs(), tool_choice="auto", max_tokens=400, temperature=0.1,
        )
        choice = resp.choices[0]
        calls = [(c.function.name, c.function.arguments) for c in (choice.message.tool_calls or [])]
        print(f"{model:45s} OK   {time.perf_counter() - start:5.1f}s finish={choice.finish_reason} calls={calls}")
    except Exception as e:
        print(f"{model:45s} FAIL {time.perf_counter() - start:5.1f}s {type(e).__name__}: {str(e)[:80]}")
