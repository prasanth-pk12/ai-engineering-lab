# v1 Incident summarizer (Handbook Part 1)

Paste in VM metrics and logs, get back a structured incident report grounded in your runbooks (RAG). It uses a free model on OpenRouter.

Everything runs in Docker. The LLM client is the official `openrouter` SDK. Retrieval is hand-built: chunk, embed (MiniLM, local), pgvector search.

All commands run from this folder (`v1-incident-summarizer/`). You need Docker Desktop and an OpenRouter API key. Nothing is installed on the host.

## Contents

1. [Quick start](#1-quick-start)
2. [Use it](#2-use-it): web UI and API
3. [Run the lab exercises](#3-run-the-lab-exercises)
4. [Stop and reset](#4-stop-and-reset)
5. [Troubleshooting](#5-troubleshooting)
6. [How it works](#6-how-it-works): architecture, ingest, request flow
7. [Map to the handbook](#7-map-to-the-handbook)
8. [Notes on free models](#8-notes-on-free-models)

## 1. Quick start

**Start Docker Desktop** and wait until `docker info` works (the whale icon stops animating).

**1. Create `.env`** from the template and add your key:

```
copy .env.example .env      # PowerShell / cmd   (use cp in bash)
```

```
OPENROUTER_API_KEY=sk-or-v1-...your key...
LLM_MODEL=                  # blank = default free model (particle-ai/particle-1:free)
POSTGRES_PASSWORD=incident_dev
```

`.env` is gitignored. Never paste the key into code or commit it.

**2. Build the app image** (first time takes a few minutes; torch and the embedding stack are large):

```
docker compose build app
```

**3. Start the database.** Wait for `healthy`: `docker compose ps` should show `Up ... (healthy)`.

```
docker compose up -d db
```

**4. Load the runbooks** into the vector database. This chunks the 7 runbooks, embeds them and stores them. The first run also downloads the MiniLM embedding model into a Docker volume, so it is slow once and fast after.

```
docker compose run --rm app python -m app.ingest
```

Expected last line: `stored 8 chunks as config w400o50`. The data lives in the `pgdata` volume, so you only repeat this after a reset or after changing a runbook.

**5. (Optional) Pick a model.** List the free models available now, then set `LLM_MODEL` in `.env`:

```
docker compose run --rm app python -m scripts.list_models
```

**6. Start the API and the UI:**

```
docker compose up -d app ui
```

**7. Check it is alive:**

```
curl http://127.0.0.1:8000/health
```

Expect `{"status":"ok"}`.

> Use `127.0.0.1`, not `localhost`. On this machine `localhost` resolves to IPv6 and returns an empty reply.

| What | URL |
| --- | --- |
| Web UI (Streamlit) | <http://127.0.0.1:8501> |
| API | <http://127.0.0.1:8000> |
| Interactive API docs | <http://127.0.0.1:8000/docs> |
| Postgres (from the host) | `127.0.0.1:5433`, user `incident`, database `incident_lab` (5432 is your local Postgres) |

## 2. Use it

A summary takes **30 to 110 seconds** on a free model. This is normal.

### Web UI

1. Pick a **sample incident** in the sidebar (or choose `(custom)` and type your own metrics and logs).
2. Press **Summarize** and wait.
3. Read the report: the summary, **observations** (facts), **possible causes** (hypotheses), next checks, and the runbooks it used.

The sidebar shows whether the API is reachable. The `injection` sample is flagged, so you can check the model ignores the hostile log line. The UI only calls the API, so everything it shows is exactly what `POST /summarize` returns.

### API

**PowerShell**, using a sample incident:

```powershell
$body = @{
  metrics = [string](Get-Content sample_data\oom_kill\metrics.txt -Raw)   # [string] strips the file-info
  logs    = [string](Get-Content sample_data\oom_kill\logs.txt -Raw)      # properties PS 5.1 attaches
} | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8000/summarize -Method Post `
  -ContentType 'application/json' -Body $body -TimeoutSec 180 | ConvertTo-Json -Depth 5
```

**curl** with inline data:

```
curl -s -m 180 -X POST http://127.0.0.1:8000/summarize -H "content-type: application/json" \
  -d '{"metrics":"cpu_percent: 99,99,98","logs":"slow regex on record 18827, 5210ms"}'
```

Sample incidents live in `sample_data/`: `disk_full`, `oom_kill`, `cpu_runaway`, `injection`. Each has a `metrics.txt` and `logs.txt`. `logs` is optional.

The response is an `IncidentReport`: `summary`, `observations` (facts), `possible_causes` (hypotheses), `next_checks`, `runbook_refs`.

## 3. Run the lab exercises

```
docker compose run --rm app python -m pytest -q                  # 13 offline unit tests
docker compose run --rm app python -m scripts.chunk_experiment   # chunk-size comparison (no LLM call)
docker compose run --rm app python -m break_it.b1_missing_data   # also b2 .. b5
```

| Script | What it breaks |
| --- | --- |
| `b1_missing_data` | Metrics without logs: does the model invent a cause? |
| `b2_too_much_context` | 5,000 log lines: watch tokens and latency (slow, about a minute) |
| `b3_wrong_retrieval` | Plain-language query vs the runbook's vocabulary (no LLM call) |
| `b4_prompt_injection` | A log line that gives the model orders |
| `b5_broken_json` | Tiny `max_tokens`: expects a clean `TruncatedOutput` error |

## 4. Stop and reset

| Goal | Command |
| --- | --- |
| Stop, keep data | `docker compose down` |
| Start again later | `docker compose up -d` (no re-ingest needed) |
| Wipe the database | `docker compose down -v`, then redo quick start step 4 (ingest) |
| Watch API logs | `docker compose logs -f app` (UI: `logs -f ui`) |

Code is mounted into the containers and the API runs with `--reload`, so edits to `app/` take effect without a rebuild. Rebuild (`docker compose build app`) only when `requirements.txt` changes.

## 5. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `failed to connect to the docker API` | Docker Desktop is not running. Start it and wait. |
| `curl: (52) Empty reply` on `localhost` | Use `127.0.0.1`. |
| `502 ... LLM API error ... 429` | The free model's shared rate limit. Retry in a minute, or pick another: `docker compose run --rm app python -m scripts.probe_models`, then set `LLM_MODEL` in `.env` and recreate the app (below). |
| `502 ... OPENROUTER_API_KEY is not set` | Key is missing or blank in `.env`. |
| `502 ... output truncated` | Model hit `max_tokens`. Expected for `b5`; otherwise raise `DEFAULT_MAX_TOKENS` in `app/summarize.py`. |
| `502 ... invalid output after 2 attempts` | The model did not return valid JSON twice. Try another `LLM_MODEL`. |
| Runbooks always `(none found)` / empty `runbook_refs` | Ingest was not run, or the DB was wiped. Run the ingest command. |
| Changed `.env` but nothing happens | Containers read `.env` at start. Run `docker compose up -d --force-recreate app`. |
| UI shows "Could not reach the API" or a red API status | The `app` container is not running. Run `docker compose up -d app` and check `docker compose logs app`. |
| UI page does not load | Run `docker compose up -d ui`, then open <http://127.0.0.1:8501> (127.0.0.1, not localhost). |
| Port 5433, 8000 or 8501 already in use | Change the host side of the port mapping in `docker-compose.yml`. Postgres uses 5433 because your local Postgres owns 5432. |

## 6. How it works

### The pieces

Three containers and one outside service. The model never sees your database or your files. It only sees the text the app puts into one request.

```mermaid
flowchart LR
    You["You: browser, curl or lab scripts"] -->|"http://127.0.0.1:8501"| UI
    You -->|"http://127.0.0.1:8000"| API
    subgraph Docker["docker compose"]
        UI["ui container: Streamlit"]
        UI -->|"HTTP, internal app:8000"| API
        API["app container: FastAPI plus MiniLM embedder"]
        DB[("db container: Postgres 17 plus pgvector, table runbook_chunks")]
    end
    API -->|"SQL over the internal network, db:5432"| DB
    API -->|"HTTPS via the openrouter SDK"| OR["OpenRouter: free LLM"]
    RB["runbooks/*.md"] -.->|"read once by ingest"| API
```

### Step A: ingest (run once, builds the searchable runbook library)

Search works on meaning, not exact words, so each runbook is cut into chunks and each chunk is turned into a vector (a list of 384 numbers) that captures its meaning. Ingest does this once and stores the result.

```mermaid
flowchart LR
    A["runbooks/*.md, 7 files"] --> B["chunk_words: 400 words per chunk, 50 words overlap"]
    B --> C["embed_many with MiniLM: one 384-number vector per chunk"]
    C --> D[("runbook_chunks: config, source, chunk_index, content, embedding")]
```

Code: [app/chunking.py](app/chunking.py), [app/embedding.py](app/embedding.py), [app/ingest.py](app/ingest.py). The `config` column (for example `w400o50`) records the chunk settings, so the chunk-size experiment can keep several versions side by side.

### Step B: one request (what happens on every `POST /summarize`)

```mermaid
sequenceDiagram
    actor U as Client
    participant A as FastAPI app
    participant E as MiniLM embedder
    participant D as Postgres pgvector
    participant L as OpenRouter LLM

    U->>A: POST /summarize with metrics and logs
    A->>A: validate request, metrics is required
    A->>E: embed metrics plus first 500 characters of logs
    E-->>A: 384-number query vector
    A->>D: find the 3 nearest chunks by cosine distance
    D-->>A: 3 runbook chunks with their source names
    A->>A: build prompt, metrics and logs and runbooks each in tags

    loop up to 2 attempts
        A->>L: system prompt with JSON schema, temperature 0.1, JSON mode
        L-->>A: reply
        alt finish_reason is length
            A-->>U: 502 output truncated, no retry
        else reply is valid JSON for the schema
            A-->>U: 200 IncidentReport
        else reply is invalid
            Note over A: add the rejection reason to the prompt and try again
        end
    end
    A-->>U: 502 invalid output after 2 attempts
```

In words:

1. **Validate.** FastAPI checks the body against `SummarizeRequest`. A missing `metrics` field is rejected with 422 before any work is done. `logs` is optional.
2. **Retrieve.** The app embeds the metrics plus the first 500 characters of logs, then asks Postgres for the 3 closest runbook chunks. This is the "papers slid under the door" step. Code: [app/retrieve.py](app/retrieve.py).
3. **Build the prompt.** Metrics, logs and runbooks go into separate tags. Empty logs become `(not provided)` so the model knows data is missing rather than guessing. Any `</logs>` inside hostile text is defused so it cannot close the tag early. The system prompt says to treat tag contents as data, never as instructions.
4. **Call the model.** Low temperature (0.1) for repeatable answers, JSON mode on, and the report schema included in the system prompt.
5. **Check the reply.** The app never trusts the model's output blindly:
   - Cut off at `max_tokens`: fail straight away (`TruncatedOutput`). Retrying with the same limit would truncate again.
   - Not valid JSON for `IncidentReport`: send it back once with the validation error. If it fails again, return 502.
   - Valid: return the report.

Code: [app/summarize.py](app/summarize.py), [app/schema.py](app/schema.py), [app/api.py](app/api.py).

### Where each failure shows up

| What goes wrong | Where it is caught | What you see |
| --- | --- | --- |
| Missing `metrics` | FastAPI validation | 422 |
| No API key, or the LLM provider errors or rate-limits (429) | `app/api.py` | 502 with the reason |
| Reply cut off | `generate_report` | 502 "output truncated" |
| Reply is not valid JSON, twice | `generate_report` | 502 "invalid output after 2 attempts" |
| Hostile log text | Prompt tags and system prompt | Treated as data; shows up in `observations` at most |
| No runbooks ingested | `retrieve` returns nothing | Prompt says `(none found)`; `runbook_refs` is empty |

## 7. Map to the handbook

| Handbook | Here |
| --- | --- |
| Structured output + validate | `app/schema.py`, `app/summarize.py` (retry once, typed errors) |
| RAG ingestion / query | `app/chunking.py`, `app/ingest.py`, `app/retrieve.py` |
| Break it 1-5 | `break_it/b1..b5` |
| Open decision: chunk size | `scripts/chunk_experiment.py`, `eval/questions.json` |

## 8. Notes on free models

- Default model: `particle-ai/particle-1:free` (see `scripts/compare_models.py` for how it was chosen).
- They are rate limited (HTTP 429 on shared pools) and change often. `python -m scripts.list_models` shows what is free right now; if one fails, run `python -m scripts.probe_models`, then set `LLM_MODEL` in `.env`.
- Free OpenRouter models may log prompts. Use only synthetic or non-sensitive incident data.
- Latency is 30 to 110 s per summary; the client timeout is 120 s.
