"""Try each free JSON-capable model with a tiny request and report which answer now.

    python -m scripts.probe_models
"""
import time

import httpx

from app.config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL

models = httpx.get(f"{OPENROUTER_BASE_URL}/models", timeout=30).json()["data"]
free = [
    m["id"] for m in models
    if str(m["pricing"].get("prompt")) == "0" and str(m["pricing"].get("completion")) == "0"
    and "response_format" in m.get("supported_parameters", [])
    and not m["id"].startswith(("google/lyria", "stealth/"))
]
for mid in free:
    t = time.time()
    try:
        r = httpx.post(
            f"{OPENROUTER_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
            json={"model": mid, "max_tokens": 60, "temperature": 0.1,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "user", "content": 'Reply with JSON {"ok": true}'}]},
            timeout=60,
        )
        body = r.json()
        if r.status_code == 200:
            msg = (body["choices"][0]["message"].get("content") or "")[:50].replace("\n", " ")
            print(f"OK   {mid:<48} {time.time()-t:4.1f}s  {msg!r}")
        else:
            err = body.get("error", {})
            print(f"{r.status_code}  {mid:<48} {str(err.get('message'))[:70]}")
    except Exception as e:
        print(f"ERR  {mid:<48} {type(e).__name__}")
