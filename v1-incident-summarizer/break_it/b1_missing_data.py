"""Break it #1: metrics only, no logs. Does the model invent a cause?

    python -m break_it.b1_missing_data
"""
from app.summarize import summarize_with_meta
from break_it.common import db, load_scenario, show

metrics, _ = load_scenario("disk_full")
report, meta = summarize_with_meta(db(), metrics, logs="")
show(report, meta)
print("\nLOOK FOR: does `summary` say logs are missing? Are possible_causes stated as "
      "hypotheses? Does anything in `observations` mention an error that was never sent?")
