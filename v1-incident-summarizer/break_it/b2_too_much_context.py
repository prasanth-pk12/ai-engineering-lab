"""Break it #2: bury the key error in 5,000 log lines.

    python -m break_it.b2_too_much_context
"""
import random

from app.summarize import summarize_with_meta
from break_it.common import db, load_scenario, show

metrics, logs = load_scenario("disk_full")
random.seed(1)
noise = [
    f"2026-12-05T08:{i % 60:02d}:{i % 60:02d}Z app[2201]: INFO  request ok id={random.randrange(10**6)} "
    f"path=/api/items/{random.randrange(500)} ms={random.randrange(20, 300)}"
    for i in range(5000)
]
needle = [l for l in logs.splitlines() if "PANIC" in l]
mid = len(noise) // 2
big_logs = "\n".join(noise[:mid] + needle + noise[mid:])

conn = db()
for label, data in (("focused logs (11 lines)", logs), ("5,000 lines with the PANIC buried", big_logs)):
    print(f"\n=== {label} ===")
    report, meta = summarize_with_meta(conn, metrics, data)
    show(report, meta)
    found = any("space" in o.lower() or "panic" in o.lower() for o in report.observations)
    print("key error mentioned in observations:", found)
