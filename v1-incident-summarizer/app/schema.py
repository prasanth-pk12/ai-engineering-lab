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
    max_tokens: int | None = Field(None, ge=1, le=8192, description="Override the output limit (break it #5).")


class RetrievedChunk(BaseModel):
    source: str
    chunk_index: int
    distance: float               # cosine distance: lower is closer
    snippet: str = ""


class RunMeta(BaseModel):
    model: str
    latency_s: float              # time in the model call(s)
    retrieval_ms: int             # time to embed the query and search pgvector
    attempts: int
    prompt_tokens: int | None
    output_tokens: int | None
    retrieved: list[RetrievedChunk]


class DetailedResponse(BaseModel):
    report: IncidentReport
    meta: RunMeta


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    k: int = Field(3, ge=1, le=10)
