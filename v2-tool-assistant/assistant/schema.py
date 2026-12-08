from typing import Literal

from pydantic import BaseModel, Field


class IncidentReport(BaseModel):
    """v1's report, minus runbook_refs (v2 has no runbook search yet)."""

    summary: str
    observations: list[str]      # facts seen in tool results
    possible_causes: list[str]   # hypotheses, not conclusions
    next_checks: list[str]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, description="For example: why is vm-app-02 slow?")
    via: Literal["local", "mcp"] | None = Field(None, description="How tools are reached. Default: TOOLS_VIA.")


class ToolTrace(BaseModel):
    """One tool call the model asked for. Recorded by our code, not written by the model."""

    name: str
    arguments: dict
    ok: bool
    error_code: str | None = None
    duration_ms: int
    result_chars: int


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_calls: int = 0


class AskResponse(BaseModel):
    report: IncidentReport
    tool_calls: list[ToolTrace]
    usage: Usage
    via: str
    model: str
    latency_s: float
