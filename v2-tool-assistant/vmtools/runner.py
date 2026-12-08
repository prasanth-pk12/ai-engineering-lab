"""Runs one tool call the model asked for. It never raises: every failure becomes JSON the model can read."""
import json
import time
from dataclasses import dataclass

from pydantic import ValidationError

from vmtools import config
from vmtools.cloud import ToolError
from vmtools.tools import BY_NAME


@dataclass
class ToolOutcome:
    name: str
    arguments: dict
    ok: bool
    content: str          # exactly what goes back to the model
    duration_ms: int
    error_code: str | None = None


def error_json(code: str, message: str, **extra) -> str:
    return json.dumps({"error": code, "message": message, **extra})


def cap_output(content: str) -> tuple[str, str | None]:
    """Never hand the model more than MAX_TOOL_OUTPUT_CHARS. Returns (content, error_code or None)."""
    if len(content) <= config.MAX_TOOL_OUTPUT_CHARS:
        return content, None
    return error_json(
        "result_too_large",
        f"The result was {len(content)} characters, over the {config.MAX_TOOL_OUTPUT_CHARS} limit. "
        "Ask for fewer lines or a shorter window.",
    ), "result_too_large"


def parse_arguments(raw: str | dict | None) -> dict:
    """Models send arguments as a JSON string. A broken string is the model's mistake, not a crash."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("arguments must be a JSON object")
    return value


async def execute(name: str, raw_arguments: str | dict | None) -> ToolOutcome:
    start = time.perf_counter()

    def done(ok: bool, content: str, args: dict, code: str | None = None) -> ToolOutcome:
        return ToolOutcome(name, args, ok, content, round((time.perf_counter() - start) * 1000), code)

    tool = BY_NAME.get(name)
    if tool is None:
        return done(False, error_json("unknown_tool", f"No tool named '{name}'", known_tools=sorted(BY_NAME)),
                    {}, "unknown_tool")
    try:
        arguments = parse_arguments(raw_arguments)
    except ValueError as e:  # json.JSONDecodeError is a ValueError
        return done(False, error_json("invalid_arguments", f"Arguments are not a JSON object: {e}"), {},
                    "invalid_arguments")
    try:
        parsed = tool.args.model_validate(arguments)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'arguments'}: {err['msg']}" for err in e.errors())
        return done(False, error_json("invalid_arguments", problems), arguments, "invalid_arguments")

    try:
        result = await tool.run(**parsed.model_dump())
    except ToolError as e:
        return done(False, str(e), arguments, e.code)
    except Exception as e:  # a bug in a tool must not take the assistant down
        return done(False, error_json("internal_error", f"{type(e).__name__} while running {name}"), arguments,
                    "internal_error")

    content, code = cap_output(json.dumps(result))
    return done(code is None, content, arguments, code)
