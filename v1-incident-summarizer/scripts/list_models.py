"""Show the free models OpenRouter offers right now (to pick LLM_MODEL).

    python -m scripts.list_models
"""
import httpx

models = httpx.get("https://openrouter.ai/api/v1/models", timeout=30).json()["data"]
for m in sorted(models, key=lambda m: m["id"]):
    p = m.get("pricing", {})
    if str(p.get("prompt")) == "0" and str(p.get("completion")) == "0":
        sp = m.get("supported_parameters", [])
        print(f'{m["id"]:<52} ctx={m.get("context_length"):<8} json_mode={"response_format" in sp}')
