"""Streamlit front end for the v1 incident summarizer. Talks to the FastAPI service over HTTP only."""
import os
import sys
import time
from pathlib import Path

import httpx
import streamlit as st

# `streamlit run ui/streamlit_app.py` puts only ui/ on the import path, so add the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from break_it.noise import bury  # noqa: E402

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")
SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
CUSTOM = "(custom)"
NO_LOGS = "no logs (break it 1)"
INJECTION = "injection (break it 4)"
RETRIEVAL_QUERIES = {
    "Runbook's own words: volume full ENOSPC no space left": "volume full ENOSPC no space left",
    "Plain words: disk error on the VM": "disk error on the VM",
    "Plain words: the hard drive is out of room": "the hard drive is out of room",
}

st.set_page_config(page_title="Incident summarizer v1", page_icon="🛠️", layout="wide")


# ---------- helpers ----------
def read_sample(name: str) -> tuple[str, str]:
    d = SAMPLES / name
    return (d / "metrics.txt").read_text(), (d / "logs.txt").read_text()


def load_scenario(label: str) -> tuple[str, str]:
    if label == NO_LOGS:
        return read_sample("disk_full")[0], ""
    return read_sample("injection" if label == INJECTION else label)


def apply_scenario() -> None:
    choice = st.session_state.scenario
    if choice != CUSTOM:
        st.session_state.metrics, st.session_state.logs = load_scenario(choice)
        st.session_state.result = None


def api_get(path: str):
    try:
        r = httpx.get(f"{API_URL}{path}", timeout=3)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def api_error_text(resp: httpx.Response) -> str:
    if resp.headers.get("content-type", "").startswith("application/json"):
        return str(resp.json().get("detail", resp.text))
    return resp.text


def search_runbooks(query: str) -> list[dict] | str:
    """Retrieval only, no model call. Returns the chunks, or an error message."""
    try:
        r = httpx.post(f"{API_URL}/retrieve", json={"query": query, "k": 3}, timeout=60)
    except httpx.HTTPError as e:
        return f"Could not reach the API at {API_URL}: {e}"
    return r.json() if r.status_code == 200 else f"API returned {r.status_code}: {api_error_text(r)}"


def chunk_rows(chunks: list[dict]) -> list[dict]:
    return [
        {"rank": i, "runbook": c["source"], "chunk": c["chunk_index"], "distance": c["distance"],
         "starts with": c["snippet"]}
        for i, c in enumerate(chunks, 1)
    ]


# ---------- state ----------
scenarios = sorted(p.name for p in SAMPLES.iterdir() if p.is_dir())
scenario_labels = [CUSTOM] + [INJECTION if s == "injection" else s for s in scenarios] + [NO_LOGS]
if "metrics" not in st.session_state:
    st.session_state.scenario = scenario_labels[1]
    st.session_state.metrics, st.session_state.logs = load_scenario(scenario_labels[1])
    st.session_state.result = None
    st.session_state.probe = None

# ---------- sidebar ----------
with st.sidebar:
    health = api_get("/health")
    st.caption(f"API `{API_URL}`: {'🟢 up' if health else '🔴 down'}")
    if health and "model" in health:
        st.caption(f"Model: `{health['model']}`")

    st.header("Input")
    st.selectbox("Sample incident", scenario_labels, key="scenario", on_change=apply_scenario)

    st.header("Break it")
    st.caption("Break it 1 and 4 are in the sample list above. Controls for 2 and 5:")
    bury_logs = st.checkbox("Bury the logs in noise (break it 2)",
                            help="Pads the logs you send with harmless lines. The key error ends up in the middle.")
    noise_n = st.number_input("Noise lines", 500, 5000, 5000, step=500, disabled=not bury_logs)
    max_tokens = st.number_input(
        "max_tokens override (break it 5)", 0, 8192, 0, step=10,
        help="0 uses the default (4096). Try 40 to cut the answer off.",
    )
    st.caption("Break it 3 (wrong retrieval) has its own probe at the bottom of the page.")
    st.divider()
    st.caption("Free models take 30 to 110 s per summary.")

# ---------- main ----------
st.title("🛠️ VM incident summarizer")
st.caption("v1: explains the metrics and logs you give it, using your runbooks. It cannot fetch anything itself yet.")

left, right = st.columns(2)
left.text_area("Metrics", key="metrics", height=260)
right.text_area("Logs (optional)", key="logs", height=260)

scenario = st.session_state.scenario
if scenario == INJECTION:
    st.warning("Break it 4: this sample has a hostile log line that tries to give the model orders. "
               "Check that the report ignores it.")
elif scenario == NO_LOGS:
    st.info("Break it 1: the logs are empty on purpose. Does the summary say logs are missing, and are the "
            "causes written as hypotheses?")
if bury_logs:
    st.info(f"Break it 2: the logs will be buried in {noise_n} lines of noise when you press Summarize. "
            "Is the key error still found?")
if 0 < max_tokens < 200:
    st.info(f"Break it 5: max_tokens is {max_tokens}. Expect a clean `output truncated` error, not a crash.")

if st.button("Summarize", type="primary", disabled=not st.session_state.metrics.strip()):
    logs = bury(st.session_state.logs, int(noise_n)) if bury_logs else st.session_state.logs
    payload = {"metrics": st.session_state.metrics, "logs": logs, "max_tokens": int(max_tokens) or None}
    started = time.perf_counter()
    try:
        with st.spinner("Retrieving runbooks and asking the model... (this can take a minute)"):
            resp = httpx.post(f"{API_URL}/summarize/detailed", json=payload, timeout=300)
        elapsed = time.perf_counter() - started
        if resp.status_code == 200:
            st.session_state.result = {
                "data": resp.json(), "elapsed": elapsed,
                "log_lines": len(logs.splitlines()), "log_kb": len(logs.encode()) / 1024,
            }
        else:
            st.session_state.result = None
            st.error(f"API returned {resp.status_code}: {api_error_text(resp)}")
            if resp.status_code == 502 and "truncated" in resp.text:
                st.caption("This is the expected result of break it 5: a typed error instead of a JSON crash.")
    except httpx.HTTPError as e:
        st.session_state.result = None
        st.error(f"Could not reach the API at {API_URL}: {e}")

result = st.session_state.get("result")
if result:
    data = result["data"]
    report, meta = data["report"], data["meta"]
    st.divider()

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Answered in", f"{result['elapsed']:.0f} s")
    m2.metric("Model", meta["model"].split("/")[-1])
    m3.metric("Tokens in / out", f"{meta['prompt_tokens']} / {meta['output_tokens']}")
    m4.metric("Attempts", meta["attempts"], help="2 means the first reply was invalid and was retried once.")
    m5.metric("Retrieval", f"{meta['retrieval_ms']} ms")
    st.caption(f"Sent {result['log_lines']} log lines ({result['log_kb']:.0f} KB). "
               f"Model call took {meta['latency_s']} s. Full model id: `{meta['model']}`")

    st.subheader("Summary")
    st.info(report["summary"])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Observations")
        st.caption("Facts seen in the data you sent")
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

    st.subheader("Runbooks")
    refs = report["runbook_refs"]
    st.markdown("Cited by the model: " + (" ".join(f"`{r}`" for r in refs) if refs else "_none_"))
    st.caption("Retrieved for the prompt (closest first; lower distance is closer):")
    st.dataframe(chunk_rows(meta["retrieved"]), hide_index=True, width="stretch")

    with st.expander("Raw JSON"):
        st.json(data)

# ---------- break it 3: retrieval probe ----------
st.divider()
st.subheader("Break it 3: retrieval probe (no model call)")
st.caption("The runbook says 'volume full'; you might say 'disk'. Does the right runbook, `data-volume-full`, "
           "still rank first? A miss here is why hybrid search and rerankers exist.")
p1, p2 = st.columns([3, 1])
choice = p1.selectbox("Query", [*RETRIEVAL_QUERIES, "(type my own)"], label_visibility="collapsed")
own = p1.text_input("Your own query", disabled=choice != "(type my own)") if choice == "(type my own)" else ""
queries = [own] if choice == "(type my own)" else [RETRIEVAL_QUERIES[choice]]
if p2.button("Search runbooks") and queries[0].strip():
    st.session_state.probe = {q: search_runbooks(q) for q in queries}
if p2.button("Compare all three"):
    st.session_state.probe = {q: search_runbooks(q) for q in RETRIEVAL_QUERIES.values()}

for query, found in (st.session_state.get("probe") or {}).items():
    st.markdown(f"**{query}**")
    if isinstance(found, str):
        st.error(found)
    else:
        top = found[0]["source"] if found else None
        st.dataframe(chunk_rows(found), hide_index=True, width="stretch")
        if query in RETRIEVAL_QUERIES.values():  # these three are all about a full disk
            st.caption("✅ the right runbook ranks first" if top == "data-volume-full"
                       else f"❌ `{top}` ranked first. The right runbook, `data-volume-full`, was missed or ranked lower.")
