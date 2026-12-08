# AI Agents Lab

One folder per version of the handbook's running project (see `AI Agents Learning Handbook.md`). Each version runs on its own with Docker Compose and its own ports, so you can run several at once.

| Version | Handbook part | What it does | Ports |
| --- | --- | --- | --- |
| [v1-incident-summarizer](v1-incident-summarizer/) | 1 Foundations | Explains metrics and logs you paste in, grounded in runbooks (RAG) | 8000 API, 8501 UI, 5433 Postgres |
| [v2-tool-assistant](v2-tool-assistant/) | 2 Tool calling | Fetches CPU, memory and logs itself through tools, raw and over MCP, against a mock cloud | 8010 API, 8511 UI, 8100 mock cloud, 8200 MCP |

Secrets live in each version's `.env` (gitignored). Only the template `.env.example` is committed.
