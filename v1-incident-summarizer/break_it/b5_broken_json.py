"""Break it #5: cut the output off with a tiny max_tokens.

    python -m break_it.b5_broken_json
"""
from app.summarize import SummarizeError, TruncatedOutput, summarize
from break_it.common import db, load_scenario

metrics, logs = load_scenario("oom_kill")
try:
    summarize(db(), metrics, logs, max_tokens=40)
    print("no failure - raise the difficulty (lower max_tokens)")
except TruncatedOutput as e:
    print("caught TruncatedOutput:", e)
except SummarizeError as e:
    print("caught SummarizeError:", e)
print("LOOK FOR: a clean, typed error instead of a JSON parse crash.")
