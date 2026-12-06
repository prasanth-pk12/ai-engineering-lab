"""Open decision: chunk size and overlap. Needs the DB and embedder, not an LLM key.

For each setting, ingest the runbooks and ask the 10 questions in eval/questions.json.
  source_hit : the right runbook is in the top 3
  fact_hit   : a top-3 chunk from that runbook contains the fact that answers the question

    python -m scripts.chunk_experiment
"""
import json
from pathlib import Path

from app.config import chunk_config
from app.db import connect, init_schema
from app.ingest import ingest
from app.retrieve import retrieve

SETTINGS = [(200, 40), (400, 80), (800, 100)]
questions = json.loads((Path(__file__).resolve().parent.parent / "eval" / "questions.json").read_text())

conn = connect()
init_schema(conn)
print(f"{'config':<9}{'chunks':>7}{'source_hit':>12}{'fact_hit':>10}   misses")
for size, overlap in SETTINGS:
    n = ingest(conn, size, overlap)
    cfg = chunk_config(size, overlap)
    source_hits = fact_hits = 0
    misses = []
    for item in questions:
        top = retrieve(conn, item["q"], k=3, config=cfg)
        src = [c for c in top if c.source == item["source"]]
        source_hits += bool(src)
        fact = any(item["fact"].lower() in c.content.lower() for c in src)
        fact_hits += fact
        if not fact:
            misses.append(item["fact"])
    print(f"{cfg:<9}{n:>7}{source_hits:>9}/{len(questions)}{fact_hits:>7}/{len(questions)}   {misses}")
