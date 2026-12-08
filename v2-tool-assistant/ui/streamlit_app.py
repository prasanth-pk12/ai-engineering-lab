"""Streamlit front end for the v2 tool-using assistant.

It only talks to HTTP services: the assistant API (POST /ask) and the mock cloud (the fleet list and the
fault switch). It never imports the tool code, so what you see is exactly what the API returns.
"""
import os
import time

import httpx
import streamlit as st

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8010")
CLOUD_URL = os.environ.get("CLOUD_URL", "http://127.0.0.1:8100")
CUSTOM = "(write my own)"
EXAMPLES = {
    "CPU runaway: why is vm-app-02 slow?": "Why is vm-app-02 slow?",
    "Disk full: what is wrong with vm-db-01?": "What is wrong with vm-db-01?",
    "Out of memory: is vm-batch-03 running out of memory?": "Is vm-batch-03 running out of memory?",
    "Healthy: is vm-web-01 okay?": "Is vm-web-01 okay?",
    "Stopped VM: what happened to vm-gw-04?": "What happened to vm-gw-04?",
    "Fleet: list all my VMs": "List all my VMs.",
    "Bad VM id: why is vm-nope-99 slow? (break it 1)": "Why is vm-nope-99 slow?",
}
FAULT_MODES = {
    "none": "No fault",
    "slow": "Slow: the cloud answers late (break it 2)",
    "error": "Error: the cloud returns HTTP 500",
    "huge_logs": "Huge logs: about 35 MB reply (break it 3)",
}

st.set_page_config(page_title="Tool-using assistant v2", page_icon="🔧", layout="wide")


def get_json(url: str):
    try:
        r = httpx.get(url, timeout=3)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def apply_example() -> None:
    choice = st.session_state.example
    if choice != CUSTOM:
        st.session_state.question = EXAMPLES[choice]
        st.session_state.result = None


if "question" not in st.session_state:
    st.session_state.example = next(iter(EXAMPLES))
    st.session_state.question = EXAMPLES[st.session_state.example]
    st.session_state.result = None

# ---------- sidebar ----------
with st.sidebar:
    health = get_json(f"{API_URL}/health")
    st.caption(f"Assistant API `{API_URL}`: {'🟢 up' if health else '🔴 down'}")
    if health:
        st.caption(f"Model: `{health['model']}`")

    st.header("How tools are reached")
    via = st.radio(
        "Tools via", ["local", "mcp"], horizontal=True, label_visibility="collapsed",
        help="local: the assistant calls the tool functions directly. mcp: it asks the MCP server to call them.",
    )
    st.caption("Same tools, same data. `mcp` goes through the MCP server on port 8200.")

    st.header("Fleet (mock cloud)")
    fleet = get_json(f"{CLOUD_URL}/vms")
    if fleet is None:
        st.error("Mock cloud is not reachable")
    else:
        for vm in fleet:
            st.markdown(f"{'🟢' if vm['state'] == 'running' else '⚫'} `{vm['id']}` {vm['name']}")

    st.header("Break it: faults")
    current = get_json(f"{CLOUD_URL}/admin/faults") or {"mode": "none", "delay_s": 0}
    mode = st.selectbox(
        "Make the cloud misbehave", list(FAULT_MODES), format_func=FAULT_MODES.get,
        index=list(FAULT_MODES).index(current["mode"]),
    )
    delay = st.slider("Delay (seconds, for Slow)", 1, 20, int(current["delay_s"]) or 8) if mode == "slow" else 0
    if st.button("Apply fault"):
        try:
            httpx.post(f"{CLOUD_URL}/admin/faults", json={"mode": mode, "delay_s": delay}, timeout=3)
            st.rerun()
        except httpx.HTTPError as e:
            st.error(f"Could not set the fault: {e}")
    if current["mode"] != "none":
        st.warning(f"Fault active: **{current['mode']}**. Tool calls have a 5 s deadline.")
    st.caption("Faults are reset when you pick No fault, or with DELETE /admin/faults.")

# ---------- main ----------
st.title("🔧 VM assistant with tools")
st.caption("v2: you ask a question, the model asks for CPU, memory and logs, and our code fetches them. "
           "One round of tool calls; letting the model keep going is Part 3.")

st.selectbox("Example question", [*EXAMPLES, CUSTOM], key="example", on_change=apply_example)
st.text_area("Question", key="question", height=90)

if st.button("Ask", type="primary", disabled=not st.session_state.question.strip()):
    started = time.perf_counter()
    try:
        with st.spinner("The model is choosing tools, then writing the report..."):
            resp = httpx.post(
                f"{API_URL}/ask", json={"question": st.session_state.question, "via": via}, timeout=300
            )
        elapsed = time.perf_counter() - started
        if resp.status_code == 200:
            st.session_state.result = {"data": resp.json(), "elapsed": elapsed}
        else:
            st.session_state.result = None
            ctype = resp.headers.get("content-type", "")
            detail = resp.json().get("detail", resp.text) if ctype.startswith("application/json") else resp.text
            st.error(f"API returned {resp.status_code}: {detail}")
    except httpx.HTTPError as e:
        st.session_state.result = None
        st.error(f"Could not reach the API at {API_URL}: {e}")

result = st.session_state.get("result")
if result:
    data = result["data"]
    report, calls, usage = data["report"], data["tool_calls"], data["usage"]
    st.divider()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Answered in", f"{result['elapsed']:.0f} s")
    m2.metric("Tools via", data["via"])
    m3.metric("Model calls", usage["llm_calls"])
    m4.metric("Tokens in / out", f"{usage['prompt_tokens']} / {usage['completion_tokens']}")

    st.subheader("Tools the model asked for")
    st.caption(f"Model: `{data['model']}`. The model only asks. Our code ran each call.")
    if calls:
        st.dataframe(
            [
                {
                    "tool": c["name"],
                    "arguments": ", ".join(f"{k}={v}" for k, v in c["arguments"].items()),
                    "result": "✅ ok" if c["ok"] else f"❌ {c['error_code']}",
                    "ms": c["duration_ms"],
                    "chars sent to model": c["result_chars"],
                }
                for c in calls
            ],
            hide_index=True, width="stretch",
        )
    else:
        st.info("The model did not call any tool.")

    st.subheader("Summary")
    st.info(report["summary"])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Observations")
        st.caption("Facts seen in the tool results")
        for item in report["observations"] or ["_none_"]:
            st.markdown(f"- {item}")
    with c2:
        st.subheader("Possible causes")
        st.caption("Hypotheses, not conclusions")
        for item in report["possible_causes"] or ["_none_"]:
            st.markdown(f"- {item}")

    st.subheader("Next checks")
    for item in report["next_checks"] or ["_none_"]:
        st.markdown(f"- {item}")

    with st.expander("Raw JSON"):
        st.json(data)
