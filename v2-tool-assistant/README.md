# v2 Tool-using assistant (Handbook Part 2)

v1 only explained data you pasted in. v2 **fetches the data itself**: you ask "why is vm-app-02 slow?", the model asks for CPU, memory and logs, your code fetches them from a (mock) cloud, and the model writes the report.

It is built twice on purpose, as the handbook says: first with **raw SDK tool calling**, then the same tools offered through an **MCP server**.

Everything runs in Docker. All commands run from this folder (`v2-tool-assistant/`). You need Docker Desktop and an OpenRouter API key.

## Contents

1. [Quick start](#1-quick-start)
2. [Use it](#2-use-it)
3. [Run the lab exercises](#3-run-the-lab-exercises)
4. [Stop, reset, troubleshoot](#4-stop-reset-troubleshoot)
5. [How it works](#5-how-it-works): architecture, tool calling, MCP
6. [Handbook concepts covered](#6-handbook-concepts-covered)
7. [What v2 deliberately does not do](#7-what-v2-deliberately-does-not-do)

## 1. Quick start

**1. Create `.env`** (copy `.env.example`, or reuse v1's key):

```
OPENROUTER_API_KEY=sk-or-v1-...your key...
LLM_MODEL=              # blank = nvidia/nemotron-3.5-super-vl:free. It MUST support tool calling.
TOOLS_VIA=local         # local = call the tools directly, mcp = go through the MCP server
```

**Fallback key (optional).** Free keys have a daily limit. If you have a second key, add it and the app switches to it when the first fails:

```
OPENROUTER_API_KEY_FALLBACK=sk-or-v1-...second key...
```

It switches on HTTP 401, 402, 403 and 429 (bad key, no credit, rate or daily limit). Other errors, such as a bad request, would fail the same way with any key, so they are not retried. A failed key is skipped for 5 minutes, so later requests do not wait on it. Keys are never logged. `GET /health` shows `"api_keys": 2` when the fallback is configured.

**2. Build and start** the four services (first build takes about a minute):

```
docker compose up -d --build
docker compose ps
```

**3. Check they are alive** (use `127.0.0.1`, not `localhost`, on this machine):

```
curl http://127.0.0.1:8100/health      # mock cloud
curl http://127.0.0.1:8010/health      # assistant
```

| Service | URL | What it is |
| --- | --- | --- |
| `mock-cloud` | <http://127.0.0.1:8100/docs> | The fake cloud provider that owns the VMs |
| `mcp` | `http://127.0.0.1:8200/mcp` | The VM tools as an MCP server (streamable HTTP) |
| `app` | <http://127.0.0.1:8010/docs> | The assistant API: `POST /ask` |
| `ui` | <http://127.0.0.1:8511> | Streamlit page: ask questions, see the tool calls, switch faults on |

v2 runs beside v1: v1 uses ports 8000, 8501 and 5433, v2 uses 8010, 8100, 8200 and 8511.

## 2. Use it

A question makes two model calls (choose tools, then write the report). On `nemotron-3.5-super-vl` that took 9 to 30 seconds. Free models vary, and a busy one can take minutes or return HTTP 429.

### Web UI

Open <http://127.0.0.1:8511>.

1. Pick an **example question** (or write your own) and choose how tools are reached in the sidebar: `local` or `mcp`.
2. Press **Ask**. The page shows the metrics for the run, a table of **every tool the model asked for** (arguments, result, time, characters sent back), then the summary, observations, possible causes and next checks.
3. To try the break-it cases without a terminal, use **Break it: faults** in the sidebar. Choose Slow, Error or Huge logs, press **Apply fault**, then ask again and watch the tool table show `timeout`, `internal_error` or `response_too_large`. Choose **No fault** to put the cloud right.

The sidebar also lists the mock fleet and shows whether the API is up and which model it uses. The UI only calls HTTP services (`POST /ask` and the mock cloud), so what it shows is exactly what the API returns.

### Terminal

**From the terminal** (shows which tools the model chose):

```
docker compose exec app python -m assistant.cli "Why is vm-app-02 slow?"
docker compose exec app python -m assistant.cli "Is vm-batch-03 out of memory?" --via mcp
```

**From the API:**

```
curl -s -m 300 -X POST http://127.0.0.1:8010/ask -H "content-type: application/json" \
  -d '{"question":"What is wrong with vm-db-01?","via":"mcp"}'
```

The response has `report` (summary, observations, possible causes, next checks), `tool_calls` (every tool the model asked for, with arguments, success, error code and time) and `usage` (tokens and model calls).

### The mock fleet

| VM | Scenario | What the tools show |
| --- | --- | --- |
| `vm-web-01` | healthy | CPU about 13%, memory about 43%, normal nginx logs |
| `vm-app-02` | CPU runaway | CPU pinned at 96 to 99%; `report-worker` pid 4821 at 96%; "slow regex" log lines |
| `vm-db-01` | disk full | `/var/lib/postgresql` at 100%; "No space left on device" errors |
| `vm-batch-03` | out of memory | memory 96 to 99%, swap full; the OOM killer killed `java` pid 3310 |
| `vm-gw-04` | stopped | No metrics (HTTP 409); logs end at shutdown |

The data is generated, not recorded, and is the same for the same minute. The incidents began 25 minutes ago.

### Use the MCP server from other tools

The MCP server is a normal MCP server, so any MCP client can use it, not just this assistant. For Claude Code, add it to a `.mcp.json`:

```json
{ "mcpServers": { "vm-tools": { "type": "http", "url": "http://127.0.0.1:8200/mcp" } } }
```

Or run it over stdio: `docker compose run -i --rm mcp python -m mcp_server.server --stdio`.

## 3. Run the lab exercises

```
docker compose run --rm app python -m pytest -q                    # 34 offline tests, no network, no LLM
docker compose run --rm app python -m break_it.b1_bad_args         # also b2 .. b4
```

| Script | What it breaks | Defence it tests | Result we saw |
| --- | --- | --- | --- |
| `b1_bad_args` | A VM id that does not exist | The 404 becomes an error that lists the valid ids | The model tried all four tools, got `vm_not_found` four times, and reported that the VM does not exist, naming the real ids |
| `b2_timeout` | The cloud answers after 8 s; the tool deadline is 2 s | One deadline per tool call, then a `timeout` error the model can read | All four calls ended at 2.0 s (they run in parallel). The report said no data was available and invented nothing |
| `b3_huge_logs` | The cloud returns about 35 MB of logs | The client stops reading at 256 KB and returns `response_too_large` | The model saw 153 characters, not 35 MB, and the call used 1,808 prompt tokens. But its summary said "I am retrying with a smaller line count", which v2 cannot do. It promised a second round it does not have |
| `b4_vague_tools` | Every tool description becomes "Gets data." | None. It shows the description is part of your prompt | No failure on this model and question. With clear descriptions it called 3 tools; with vague ones it called all 4. It chose more, not worse. A harder question or more tools would show more |

The scripts switch a fault on in the mock cloud (`POST /admin/faults`), run a question and always switch it off again.

## 4. Stop, reset, troubleshoot

| Goal | Command |
| --- | --- |
| Stop | `docker compose down` |
| Rebuild after changing `requirements.txt` | `docker compose up -d --build` |
| Watch logs | `docker compose logs -f app` (or `mcp`, `mock-cloud`, `ui`) |
| Clear a stuck fault | `curl -X DELETE http://127.0.0.1:8100/admin/faults` |

`mock-cloud` and `app` reload when you edit code. The `mcp` service does not, so after editing `mcp_server/` or `vmtools/` run `docker compose restart mcp`.

| Symptom | Cause and fix |
| --- | --- |
| `LLM API error ... TooManyRequests` (429) | The free model's shared rate limit, or the key's daily free limit (the message says `free-models-per-day`). Add a fallback key (quick start step 1) or wait. The SDK already retried for 60 s. `particle-ai/particle-1:free` (v1's default) and the Gemma models returned 429 on tool requests while testing v2. Wait, or set another tool-capable `LLM_MODEL`. |
| The model never calls tools | Its model does not support tool calling. Run `docker compose exec app python -m scripts.probe_tools` to see which free models do. |
| Changed `LLM_MODEL` in `.env` but nothing changed | Run `docker compose up -d --force-recreate app`. Check that `.env` does not still pin an old model: `curl http://127.0.0.1:8010/health` shows the model in use. |
| `MCP server error` | The `mcp` container is down. `docker compose up -d mcp`. |
| Tool errors named `cloud_unreachable` | The `mock-cloud` container is down. |
| UI shows a red API status or "Could not reach the API" | The `app` container is down. `docker compose up -d app`, then check `docker compose logs app`. |
| UI page does not load | `docker compose up -d ui`, then open <http://127.0.0.1:8511> (127.0.0.1, not localhost). |

To check which free models can do tool calling right now (one small request each, retries off):

```
docker compose exec app python -m scripts.probe_tools
```

When this was tested, the three Nemotron models, `flint` and `lfm` answered with tool calls. `particle-1` and both Gemma models were rate limited.

## 5. How it works

### The pieces

```mermaid
flowchart LR
    You["You: browser, terminal or curl"] -->|":8511"| UI["ui: Streamlit"]
    UI -->|"POST /ask"| APP
    UI -->|"fleet list, fault switch"| CLOUD
    You --> APP
    subgraph Docker["docker compose"]
        APP["app: assistant, asks the model, validates the report"]
        MCP["mcp: MCP server, the VM tools"]
        CLOUD["mock-cloud: fake cloud API, 5 VMs"]
        APP -->|"TOOLS_VIA=local: call the functions"| TOOLS["vmtools: tool code"]
        APP -->|"TOOLS_VIA=mcp: MCP over HTTP"| MCP
        MCP --> TOOLS
        TOOLS -->|"HTTP"| CLOUD
    end
    APP -->|"HTTPS via the openrouter SDK"| LLM["OpenRouter: free LLM"]
```

The tool code lives in one place (`vmtools/`). The `local` path calls it directly from the app container. The `mcp` path asks the MCP server to call it. In both, the tool code reaches the VMs only through the cloud's HTTP API, exactly as it would against a real provider.

### One question, step by step

```mermaid
sequenceDiagram
    actor U as You
    participant A as Assistant
    participant L as Model
    participant T as Tools, local or MCP
    participant C as Cloud API

    U->>A: Why is vm-app-02 slow?
    A->>L: question + the tool list (name, description, JSON schema)
    L-->>A: I want get_cpu_metrics(vm-app-02) and get_system_logs(vm-app-02)
    Note over L: The model runs nothing. It only asks.
    par each requested call
        A->>T: run get_cpu_metrics
        T->>C: GET /vms/vm-app-02/metrics/cpu
        C-->>T: numbers
        T-->>A: JSON result or JSON error
    end
    A->>L: the same conversation plus one tool message per call
    L-->>A: report as JSON
    A->>A: validate with Pydantic, retry once if invalid
    A-->>U: report + which tools were called
```

1. **Describe the tools.** Each tool has a name, a plain-English description and a JSON schema for its arguments (`vmtools/tools.py`). The model picks tools from these descriptions alone.
2. **The model asks.** The reply has no answer yet, only tool calls: a tool name and the arguments as a JSON string.
3. **Your code runs them** (`vmtools/runner.py`). Arguments are checked first. A broken JSON string, an unknown tool name or a value out of range becomes an error message sent back to the model, never a crash.
4. **Send the results back** as `tool` messages, one per call id. The model now sees real data.
5. **The model writes the report**, validated exactly like v1: JSON, schema, one retry with the error fed back, a clean failure if it was cut off.

The model call and tool loop are in [assistant/ask.py](assistant/ask.py).

Two things only showed up on a real model. A weaker model first returned the JSON *schema* instead of a filled-in report, so the prompt now shows an example of the shape instead. And one model spent its single round on `list_vms` although the question named the VM, so the prompt now says to use a given id directly.

### Raw tool calling vs MCP

| | Raw tool calling | MCP |
| --- | --- | --- |
| Where the tools live | In your app's code | In a separate server any client can use |
| Who writes the JSON schema | You, in `vmtools/tools.py` | The MCP SDK, from the Python function signature in `mcp_server/server.py` |
| Who runs the tool | Your app | The MCP server |
| Good for | One app, full control | Sharing the same tools with many apps and IDEs |

`tests/test_mcp_server.py` checks that the schema you write by hand and the schema MCP derives agree on names, required arguments and bounds.

### Where each failure shows up

| What goes wrong | Where it is caught | What the model sees |
| --- | --- | --- |
| Model invents a tool name | `execute` | `unknown_tool` with the list of real tools |
| Model sends broken or out-of-range arguments | `execute` (raw) or MCP validation | `invalid_arguments` with the reason |
| VM id does not exist | cloud returns 404 | `vm_not_found` with the valid ids |
| VM is stopped | cloud returns 409 | `vm_stopped` |
| Cloud is slow | `CloudClient` deadline | `timeout` |
| Cloud returns far too much | `CloudClient` read cap | `response_too_large` |
| A result is still too big for the model | `cap_output` | `result_too_large` |
| Model asks for more than 6 calls at once | `ask` | `too_many_calls` for the extras |
| MCP server is down | `McpTools.call` | `mcp_error` |

## 6. Handbook concepts covered

| Concept | Definition | In v2 |
| --- | --- | --- |
| Tool (function) calling | You describe each tool with a name and a JSON schema. The model replies with a request to call one. Your code runs it and sends the result back. The model never runs anything itself. | `vmtools/tools.py` and `assistant/ask.py` |
| Tool schema | The JSON Schema that says which arguments a tool takes, their types and limits. The model reads it to know how to call the tool. | Built from Pydantic models; `additionalProperties: false` rejects invented arguments |
| Tool description | The plain-English text that tells the model when to use a tool. It acts like part of the prompt. | `b4_vague_tools` shows what vague text does |
| Tool message | The reply that carries a tool's result back to the model, matched to the request by call id. | `{"role":"tool","tool_call_id":...}` |
| Tool errors as data | A failed tool returns a readable error to the model instead of raising, so the model can explain or work around it. | `ToolOutcome`, error codes in section 5 |
| MCP (Model Context Protocol) | A standard protocol for offering tools to any compatible client, so tools are written once and reused. | `mcp_server/server.py`, streamable HTTP at `/mcp` |
| MCP server vs client | The server offers tools. The client lists them, calls them and passes the results to the model. | `MCPServer` and `McpTools` |
| Mock cloud / mock API | A fake service with the same shape as the real one, so you can build and break things safely and repeatably. | `mock_cloud/` |
| Fault injection | Deliberately making a dependency slow, broken or huge to see how the app copes. | `/admin/faults` and the break-it scripts |
| Timeout and size caps | A tool must not be allowed to hang the request or flood the context window. | `TOOL_TIMEOUT_S`, `MAX_RESPONSE_BYTES`, `MAX_TOOL_OUTPUT_CHARS` |
| Prompt injection via tool results | Log text fetched by a tool is untrusted input, just as pasted logs were in v1. | The system prompt says tool results are data. v1's `b4` attack now arrives through a tool |
| Workflow vs agent | In a workflow your code picks the steps. In an agent the model picks them. | v2 has one fixed round of tool calls. See section 7 |

## 7. What v2 deliberately does not do

- **One round of tool calls only.** The model cannot read a result and then decide to call another tool. If it asks about a bad VM id, it cannot retry with a good one. That loop is the agent, Part 3.
- **No runbook search.** v1's RAG is not carried over, to keep this image small. It comes back as a tool later.
- **Read-only tools.** Nothing can restart or change a VM. Risky actions arrive with approval controls in Part 5.
- **No authentication** on the MCP server or the mock cloud. Identity and policy are Part 7.
- **Mock data.** Numbers are generated. The shape matches a real provider, the values do not.
