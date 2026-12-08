"""Break it #2: bury the key error in 5,000 log lines.

    python -m break_it.b2_too_much_context
"""
from app.summarize import summarize_with_meta
from break_it.common import db, load_scenario, show
from break_it.noise import bury

metrics, logs = load_scenario("disk_full")
needle = "\n".join(l for l in logs.splitlines() if "PANIC" in l)
big_logs = bury(needle, 5000)

conn = db()
for label, data in (("focused logs (11 lines)", logs), ("5,000 lines with the PANIC buried", big_logs)):
    print(f"\n=== {label} ===")
    report, meta = summarize_with_meta(conn, metrics, data)
    show(report, meta)
    found = any("space" in o.lower() or "panic" in o.lower() for o in report.observations)
    print("key error mentioned in observations:", found)
