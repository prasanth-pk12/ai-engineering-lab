from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from openrouter.errors import NoResponseError, OpenRouterError

from app.config import LLM_MODEL, OPENROUTER_API_KEYS
from app.db import connect, init_schema
from app.retrieve import retrieve
from app.schema import (
    DetailedResponse,
    IncidentReport,
    RetrievedChunk,
    RetrieveRequest,
    RunMeta,
    SummarizeRequest,
)
from app.summarize import DEFAULT_MAX_TOKENS, SummarizeError, TruncatedOutput, summarize_with_meta


@asynccontextmanager
async def lifespan(_: FastAPI):
    with connect() as conn:
        init_schema(conn)
    yield


app = FastAPI(title="Incident summarizer v1", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": LLM_MODEL, "api_keys": len(OPENROUTER_API_KEYS)}


def _run(req: SummarizeRequest):
    """Shared by both summarize endpoints: run it and turn each failure into a clear 502."""
    with connect() as conn:
        try:
            return summarize_with_meta(
                conn, req.metrics, req.logs, max_tokens=req.max_tokens or DEFAULT_MAX_TOKENS
            )
        except TruncatedOutput as e:
            raise HTTPException(502, f"model output truncated: {e}")
        except SummarizeError as e:
            raise HTTPException(502, f"model output rejected: {e}")
        except (OpenRouterError, NoResponseError) as e:
            raise HTTPException(502, f"LLM API error: {e}")


@app.post("/summarize", response_model=IncidentReport)
def summarize_endpoint(req: SummarizeRequest):
    return _run(req)[0]


@app.post("/summarize/detailed", response_model=DetailedResponse)
def summarize_detailed(req: SummarizeRequest):
    """Same report as /summarize, plus what happened to produce it: model, tokens, timings, runbooks."""
    report, meta = _run(req)
    return DetailedResponse(
        report=report,
        meta=RunMeta(
            model=meta.model,
            latency_s=round(meta.latency_s, 1),
            retrieval_ms=meta.retrieval_ms,
            attempts=meta.attempts,
            prompt_tokens=meta.prompt_tokens,
            output_tokens=meta.output_tokens,
            retrieved=[RetrievedChunk(**r) for r in meta.retrieved],
        ),
    )


@app.post("/retrieve", response_model=list[RetrievedChunk])
def retrieve_endpoint(req: RetrieveRequest):
    """Runbook search only, no model call. Used to probe retrieval (break it #3)."""
    with connect() as conn:
        chunks = retrieve(conn, req.query, k=req.k)
    return [
        RetrievedChunk(source=c.source, chunk_index=c.chunk_index, distance=round(c.distance, 3),
                       snippet=c.content[:160].replace("\n", " "))
        for c in chunks
    ]
