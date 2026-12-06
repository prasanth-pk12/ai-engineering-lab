"""Break it #3: vocabulary mismatch. The runbook says 'volume full'; you say 'disk'.

    python -m break_it.b3_wrong_retrieval
"""
from app.retrieve import retrieve
from break_it.common import db

conn = db()
for q in (
    "volume full ENOSPC no space left",       # words the runbook uses
    "disk error on the VM",                    # words you might use
    "the hard drive is out of room",
):
    print(f"\nquery: {q!r}")
    for c in retrieve(conn, q, k=3):
        print(f"  {c.distance:.3f}  {c.source} #{c.chunk_index}")
print("\nLOOK FOR: does data-volume-full still rank first for the plain-language queries? "
      "A miss here is why hybrid (vector + keyword) search and rerankers exist.")
