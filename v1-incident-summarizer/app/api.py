from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from openrouter.errors import NoResponseError, OpenRouterError

from app.db import connect, init_schema
from app.schema import IncidentReport, SummarizeRequest
from app.summarize import SummarizeError, TruncatedOutput, summarize


@asynccontextmanager
async def lifespan(_: FastAPI):
    with connect() as conn:
        init_schema(conn)
    yield


app = FastAPI(title="Incident summarizer v1", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/summarize", response_model=IncidentReport)
def summarize_endpoint(req: SummarizeRequest):
    with connect() as conn:
        try:
            return summarize(conn, req.metrics, req.logs)
        except TruncatedOutput as e:
            raise HTTPException(502, f"model output truncated: {e}")
        except SummarizeError as e:
            raise HTTPException(502, f"model output rejected: {e}")
        except (OpenRouterError, NoResponseError) as e:
            raise HTTPException(502, f"LLM API error: {e}")
