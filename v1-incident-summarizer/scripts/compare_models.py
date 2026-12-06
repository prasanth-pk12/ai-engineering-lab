"""Run the real v1 prompt against several free models and report which give a valid report.

    python -m scripts.compare_models model1 model2 ...
"""
import sys
import time

import app.summarize as S
from app.retrieve import retrieve
from break_it.common import db, load_scenario

metrics, logs = load_scenario("disk_full")
chunks = retrieve(db(), S.retrieval_query(metrics, logs))
for mid in sys.argv[1:]:
    S.LLM_MODEL = mid
    t = time.time()
    try:
        report, meta = S.generate_report(metrics, logs, chunks)
        print(f"OK   {mid:<42} {time.time()-t:5.1f}s attempts={meta.attempts} "
              f"tokens={meta.prompt_tokens}/{meta.output_tokens} refs={report.runbook_refs}")
        print("     causes:", report.possible_causes[:2])
    except Exception as e:
        print(f"FAIL {mid:<42} {time.time()-t:5.1f}s {type(e).__name__}: {str(e)[:90]}")
