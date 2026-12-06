"""Ingestion: split runbooks into chunks, embed each, store in Postgres.

    python -m app.ingest [--size 400] [--overlap 50]
"""
import argparse
from pathlib import Path

from app.chunking import chunk_words
from app.config import CHUNK_OVERLAP, CHUNK_SIZE, chunk_config
from app.db import connect, init_schema
from app.embedding import embed_many

RUNBOOK_DIR = Path(__file__).resolve().parent.parent / "runbooks"


def ingest(conn, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> int:
    """(Re)build the chunks for one chunking config. Returns the chunk count."""
    config = chunk_config(size, overlap)
    rows = []  # (source, index, text)
    for path in sorted(RUNBOOK_DIR.glob("*.md")):
        for i, text in enumerate(chunk_words(path.read_text(encoding="utf-8"), size, overlap)):
            rows.append((path.stem, i, text))
    vectors = embed_many([r[2] for r in rows])
    with conn.transaction():
        conn.execute("DELETE FROM runbook_chunks WHERE config = %s", (config,))
        for (source, i, text), vec in zip(rows, vectors):
            conn.execute(
                "INSERT INTO runbook_chunks (config, source, chunk_index, content, embedding) "
                "VALUES (%s, %s, %s, %s, %s)",
                (config, source, i, text, vec),
            )
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=CHUNK_OVERLAP)
    args = ap.parse_args()
    conn = connect()
    init_schema(conn)
    n = ingest(conn, args.size, args.overlap)
    print(f"stored {n} chunks as config {chunk_config(args.size, args.overlap)}")
