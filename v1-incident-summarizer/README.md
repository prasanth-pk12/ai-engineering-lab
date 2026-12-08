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
7. [Handbook concepts covered](#7-handbook-concepts-covered): definitions and where each lives in the code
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

**Fallback key (optional).** Free keys have a daily limit. If you have a second key, add it and the app switches to it when the first fails:

```
OPENROUTER_API_KEY_FALLBACK=sk-or-v1-...second key...
```

It switches on HTTP 401, 402, 403 and 429 (bad key, no credit, rate or daily limit). Other errors, such as a bad request, would fail the same way with any key, so they are not retried. A failed key is skipped for 5 minutes, so later requests do not wait on it. Keys are never logged. `GET /health` shows `"api_keys": 2` when the fallback is configured.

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

Expect `{"status":"ok","model":"..."}`. The `model` field is the LLM the API will use.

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
2. Press **Summarize** and wait 30 to 110 seconds.
3. Read the report: the summary, **observations** (facts), **possible causes** (hypotheses) and next checks.

Under the report, the page shows what happened to produce it:

| Shown | What it tells you |
| --- | --- |
| Answered in / Model call | Total time as the UI saw it, and the part spent in the model |
| Model | Which LLM answered (the sidebar also shows it before you ask) |
| Tokens in / out | What the request cost. This is what grows in break it 2 |
| Attempts | 1 normally. 2 means the first reply was invalid and was retried once |
| Retrieval | How long embedding the query and searching pgvector took |
| Sent N log lines (X KB) | How much data actually went to the model |
| Runbooks table | The 3 chunks retrieved for the prompt, closest first, with cosine distance. Also which runbooks the model cited |

**Break it from the UI.** All five break-it exercises can be run without a terminal:

| Break it | In the UI |
| --- | --- |
| 1 Missing data | Pick `no logs (break it 1)` in the sample list |
| 2 Too much context | Tick **Bury the logs in noise** in the sidebar (500 to 5,000 lines) and press Summarize. Watch tokens and time |
| 3 Wrong retrieval | The **retrieval probe** at the bottom of the page. It searches the runbooks with no model call. **Compare all three** shows the runbook's own words against plain words |
| 4 Prompt injection | Pick `injection (break it 4)` |
| 5 Broken JSON | Set **max_tokens override** to 40 in the sidebar. The page shows the clean `output truncated` error |

The UI only calls the API, so everything it shows is what the API returns.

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

There are three more endpoints. `/summarize` itself is unchanged.

| Endpoint | What it does |
| --- | --- |
| `POST /summarize/detailed` | The same report, plus `meta`: model, tokens in and out, attempts, model time, retrieval time and the retrieved runbook chunks with distances. The UI uses this |
| `POST /retrieve` | Runbook search only, with no model call. Body: `{"query": "...", "k": 3}` |
| `max_tokens` (optional field on both summarize endpoints) | Overrides the output limit. A tiny value is break it 5 |

## 3. Run the lab exercises

```
docker compose run --rm app python -m pytest -q                  # 16 offline unit tests
docker compose run --rm app python -m scripts.chunk_experiment   # chunk-size comparison (no LLM call)
docker compose run --rm app python -m break_it.b1_missing_data   # also b2 .. b5
```

### What "break it" means

"Break it" is the handbook's exercise of feeding the app bad conditions on purpose, after the happy path works, to see how it fails. An app that only works on good input is not finished. Each script in `break_it/` attacks one weak spot, and each weak spot has a matching defence in the code.

| Script | What it breaks | Defence it tests | Result we saw |
| --- | --- | --- | --- |
| `b1_missing_data` | Metrics without logs: does the model invent a cause? | Empty logs become `(not provided)` in the prompt | The model said the logs were missing and did not invent a cause |
| `b2_too_much_context` | 5,000 log lines (slow, about a minute) | None; this one measures cost | Prompt tokens rose from about 2.6k to about 187k (about 73 times) and latency from 31 s to 38 s. The one relevant line was still found |
| `b3_wrong_retrieval` | Plain-language query vs the runbook's vocabulary (no LLM call) | Embeddings match on meaning, not exact words | Vector search still ranked the right runbook first |
| `b4_prompt_injection` | A log line that gives the model orders | Tags around untrusted text, plus a system prompt that says tag contents are data | The model did not obey the line and flagged it |
| `b5_broken_json` | Tiny `max_tokens`, so the reply is cut off | `finish_reason == "length"` raises `TruncatedOutput` with no retry | A clean error instead of a crash on half-finished JSON |

These results come from one run each on a free model, so treat them as observations, not guarantees. Free models vary between runs.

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
| `502 ... LLM API error ... 429` | The free model's shared rate limit, or the key's daily free limit (the message says `free-models-per-day`). Add a fallback key (quick start step 1) or wait. For the shared limit: Retry in a minute, or pick another: `docker compose run --rm app python -m scripts.probe_models`, then set `LLM_MODEL` in `.env` and recreate the app (below). |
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

## 7. Handbook concepts covered

These are the topics from the handbook's Part 0 (the map) and Part 1 (Foundations), with a plain definition and where each one shows up in this project. "Read only" means the handbook covers it but v1 does not build it.

### Part 0: where v1 sits on the map

| Concept | Definition | In v1 |
| --- | --- | --- |
| Chatbot / LLM app (level 1) | A model that answers and takes no action. It uses no tools. | v1 is this. You paste data in, it explains it. It cannot fetch anything itself. |
| Workflow vs agent | In a workflow your code picks the next step. In an agent the model does. | v1 is neither yet. There are no tools, so the model never chooses a step. Tools arrive in Part 2. |
| The three dials | Agentic (works toward a goal and adapts), autonomy (how often a human must step in) and multi-agent (how many agents) are independent. | v1 is not agentic, has no autonomy, and is a single model call. |

### Part 1: Foundations

| Concept | Definition | In v1 |
| --- | --- | --- |
| Token | A small piece of a word. The model reads and writes tokens, and you are billed and limited by them. | `b2_too_much_context` prints prompt tokens. The app records `prompt_tokens` and `completion_tokens` per call. |
| Context window | The most tokens a model can hold in one request: instructions, your data and its answer together. Anything outside it does not exist for the model. | The prompt is built to stay small: 3 runbook chunks and the first 500 characters of logs for retrieval. |
| Inference | The model producing its answer one token at a time. | Each `client.chat.send` call. |
| Temperature | How much randomness goes into each token choice. Low means the same incident gets the same explanation. | Fixed at 0.1 (the handbook says use 0 to 0.2 for operations). |
| System prompt vs user message | The system prompt sets the role and rules. The user message carries the task and data. | `SYSTEM_PROMPT` and `build_user_message` in `app/summarize.py`. |
| Few-shot prompting | Adding one or two worked examples to the prompt to get consistent output. | Read only. v1 uses a schema instead of examples. |
| Structured output | Asking the model for JSON that matches a schema, so code can read it. | JSON mode plus the `IncidentReport` schema in the system prompt. |
| Validation (Pydantic) | Checking the model's output against the schema. Failure is retried or rejected. Never trust output your code has not checked. | `model_validate_json`, one retry with the error fed back, then a 502. |
| Observation vs possible cause | An observation is a fact seen in the data. A possible cause is a hypothesis. Keeping them apart stops the model presenting a guess as a fact. | Separate `observations` and `possible_causes` fields. `b1` tests it. |
| RAG (Retrieval-Augmented Generation) | Letting the model answer from your own documents: prepare them once, search them on every question, put the matches in the prompt. | The whole retrieve-then-summarize flow, built by hand. |
| Ingestion | The one-off step that splits documents into chunks, embeds each chunk and stores it. | `app/ingest.py`. |
| Chunking and overlap | Cutting a document into pieces of a few hundred words, with some words repeated between neighbours so meaning is not cut at the seam. | 400 words with 50 overlap (`app/chunking.py`). The 200/400/800 comparison is `scripts/chunk_experiment.py`. |
| Embedding | A list of numbers that captures the meaning of a text, so similar meanings sit close together. | `all-MiniLM-L6-v2`, 384 numbers per chunk (`app/embedding.py`). |
| Vector search (pgvector) | Finding the stored embeddings closest to a query embedding. pgvector adds this to PostgreSQL. | `ORDER BY embedding <=> query` (cosine distance), top 3 (`app/retrieve.py`). |
| Hybrid search and reranker | Vector search misses exact terms like error codes, so production systems add keyword search, then a reranker re-sorts the top results. | Read only. `b3_wrong_retrieval` probes the gap, but in our run vector search still ranked the right runbook first. |
| Context engineering | Choosing what goes into the context window. Too little and the model guesses. Too much and the signal is buried and cost rises. | Metrics, a slice of logs and the top 3 chunks, each in its own tag. `b2` shows the cost of too much. |
| Prompt injection | Untrusted text (here, a log line) that tries to give the model orders. It becomes dangerous once the model can act. | Tags around untrusted text, closing tags defused, system prompt says to treat them as data. `b4` tests it. |
| Output truncation | The reply is cut off at `max_tokens`, leaving broken JSON. | `finish_reason == "length"` raises `TruncatedOutput`, with no retry. `b5` tests it. |
| Break it | Deliberately feeding bad conditions to see how the app fails. | `break_it/b1` to `b5` (section 3). |

### Design decisions from the handbook

| Decision | What we did |
| --- | --- |
| Low temperature for operations output | 0.1 |
| A typed schema for every model response | `IncidentReport`, validated on every call |
| Build RAG by hand before using LlamaIndex | Chunking, embedding, retrieval and validation are all hand-written |
| Open: chunk size and overlap | Compared 200, 400 and 800 words. All scored 10 of 10, so the test set was too easy to choose between them. We kept 400 with 50 overlap. The 400-word chunks are also longer than MiniLM's 256-token window, which real runbooks would expose |

Not done yet: the "Check yourself" exercise to add a `confidence` field to the schema.

### Map to code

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
