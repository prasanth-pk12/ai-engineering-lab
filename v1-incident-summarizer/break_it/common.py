from pathlib import Path

from app.db import connect, init_schema

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


def load_scenario(name: str) -> tuple[str, str]:
    d = SAMPLES / name
    return (d / "metrics.txt").read_text(), (d / "logs.txt").read_text()


def db():
    conn = connect()
    init_schema(conn)
    return conn


def show(report, meta=None):
    print("summary:        ", report.summary)
    for label in ("observations", "possible_causes", "next_checks", "runbook_refs"):
        print(f"{label}:")
        for item in getattr(report, label):
            print("  -", item)
    if meta:
        print(f"[tokens in/out: {meta.prompt_tokens}/{meta.output_tokens}  "
              f"latency: {meta.latency_s:.1f}s  attempts: {meta.attempts}  "
              f"runbooks: {meta.sources}]")
