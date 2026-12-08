import os

from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
# Must support tool calling (and JSON mode, for the final report). `python -m scripts.probe_tools` checks
# which free models work right now. v1's default, particle-ai/particle-1:free, was rate limited (429) on
# tool requests, while this one answered in seconds.
LLM_MODEL = os.environ.get("LLM_MODEL") or "nvidia/nemotron-3.5-super-vl:free"

# How the assistant reaches the tools: "local" calls vmtools directly, "mcp" goes through the MCP server.
TOOLS_VIA = os.environ.get("TOOLS_VIA", "local")
MCP_URL = os.environ.get("MCP_URL", "http://127.0.0.1:8200/mcp")

MAX_TOKENS = 4096        # reasoning models spend part of this on hidden thinking
MAX_ATTEMPTS = 2         # final JSON answer: one retry with the validation error fed back
MAX_TOOL_CALLS = 6       # tool calls we will run in one round; the rest are refused
LLM_TIMEOUT_MS = 120_000
