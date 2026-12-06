"""Streamlit front end for the v1 incident summarizer. Talks to the FastAPI service over HTTP."""
import os
import time
from pathlib import Path

import httpx
import streamlit as st

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")
SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
CUSTOM = "(custom)"

st.set_page_config(page_title="Incident summarizer v1", page_icon="🛠️", layout="wide")


def load_sample(name: str) -> tuple[str, str]:
    d = SAMPLES / name
    return (d / "metrics.txt").read_text(), (d / "logs.txt").read_text()


def apply_sample() -> None:
    choice = st.session_state.sample
    if choice != CUSTOM:
        st.session_state.metrics, st.session_state.logs = load_sample(choice)
        st.session_state.result = None


@st.cache_data(ttl=5)
def api_health() -> str:
    try:
        r = httpx.get(f"{API_URL}/health", timeout=3)
        return "up" if r.status_code == 200 else f"HTTP {r.status_code}"
    except httpx.HTTPError:
        return "down"


sample_names = sorted(p.name for p in SAMPLES.iterdir() if p.is_dir())
if "metrics" not in st.session_state:
    st.session_state.sample = sample_names[0]
    st.session_state.metrics, st.session_state.logs = load_sample(sample_names[0])
    st.session_state.result = None

# ---------- sidebar ----------
with st.sidebar:
    st.header("Input")
    st.selectbox("Sample incident", [CUSTOM, *sample_names], key="sample", on_change=apply_sample)
    status = api_health()
    st.caption(f"API `{API_URL}`: {'🟢 up' if status == 'up' else '🔴 ' + status}")
    st.divider()
    st.caption(
        "Metrics and logs are sent to the API, which retrieves the 3 closest runbook "
        "chunks and asks the model for a typed report. Free models take 30-110 s."
    )

st.title("🛠️ VM incident summarizer")
st.caption("v1: explains the metrics and logs you give it, using your runbooks. It cannot fetch anything itself yet.")

left, right = st.columns(2)
left.text_area("Metrics", key="metrics", height=260)
right.text_area("Logs (optional)", key="logs", height=260)

if st.session_state.sample == "injection":
    st.warning("This sample contains a hostile log line that tries to give the model orders. "
               "Check that the report ignores it.")

if st.button("Summarize", type="primary", disabled=not st.session_state.metrics.strip()):
    started = time.perf_counter()
    try:
        with st.spinner("Retrieving runbooks and asking the model... (this can take a minute)"):
            resp = httpx.post(
                f"{API_URL}/summarize",
                json={"metrics": st.session_state.metrics, "logs": st.session_state.logs},
                timeout=300,
            )
        elapsed = time.perf_counter() - started
        if resp.status_code == 200:
            st.session_state.result = {"report": resp.json(), "elapsed": elapsed}
        else:
            st.session_state.result = None
            detail = resp.json().get("detail", resp.text) if resp.headers.get(
                "content-type", "").startswith("application/json") else resp.text
            st.error(f"API returned {resp.status_code}: {detail}")
    except httpx.HTTPError as e:
        st.session_state.result = None
        st.error(f"Could not reach the API at {API_URL}: {e}")

result = st.session_state.get("result")
if result:
    report = result["report"]
    st.divider()
    st.subheader("Summary")
    st.info(report["summary"])
    st.caption(f"Answered in {result['elapsed']:.0f} s")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Observations")
        st.caption("Facts seen in the data you sent")
        for item in report["observations"]:
            st.markdown(f"- {item}")
    with c2:
        st.subheader("Possible causes")
        st.caption("Hypotheses, not conclusions")
        for item in report["possible_causes"]:
            st.markdown(f"- {item}")

    st.subheader("Next checks")
    for item in report["next_checks"]:
        st.markdown(f"- {item}")

    st.subheader("Runbook references")
    refs = report["runbook_refs"]
    st.markdown(" ".join(f"`{r}`" for r in refs) if refs else "_none_")

    with st.expander("Raw JSON"):
        st.json(report)
