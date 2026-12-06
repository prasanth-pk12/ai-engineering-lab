from pydantic import BaseModel, Field


class IncidentReport(BaseModel):
    summary: str
    observations: list[str]       # facts seen in the data
    possible_causes: list[str]    # hypotheses, not conclusions
    next_checks: list[str]
    runbook_refs: list[str]


class SummarizeRequest(BaseModel):
    metrics: str = Field(min_length=1)
    logs: str = ""
