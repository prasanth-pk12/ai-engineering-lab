from fastapi import FastAPI, HTTPException
from openrouter.errors import NoResponseError, OpenRouterError

from assistant import config
from assistant.ask import AskError, TruncatedOutput, ask
from assistant.schema import AskRequest, AskResponse
from assistant.toolsource import open_tools

app = FastAPI(title="Tool-using assistant v2")


@app.get("/health")
def health():
    return {
        "status": "ok", "model": config.LLM_MODEL, "tools_via": config.TOOLS_VIA,
        "api_keys": len(config.OPENROUTER_API_KEYS),  # 2 means the fallback key is configured
    }


@app.post("/ask", response_model=AskResponse)
async def ask_endpoint(req: AskRequest):
    via = req.via or config.TOOLS_VIA
    try:
        async with open_tools(via, config.MCP_URL) as source:
            return await ask(req.question, source, via=via)
    except TruncatedOutput as e:
        raise HTTPException(502, f"model output truncated: {e}")
    except AskError as e:
        raise HTTPException(502, f"model output rejected: {e}")
    except (OpenRouterError, NoResponseError) as e:
        raise HTTPException(502, f"LLM API error: {e}")
    except Exception as e:
        # Reaching here with via=mcp means the MCP connection itself failed (server down, refused, ...).
        if via == "mcp":
            raise HTTPException(502, f"MCP server error: {type(e).__name__}: {e}")
        raise
