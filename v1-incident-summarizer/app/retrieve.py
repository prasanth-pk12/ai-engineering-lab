from dataclasses import dataclass

from app.config import chunk_config
from app.embedding import embed


@dataclass
class Chunk:
    source: str
    chunk_index: int
    content: str
    distance: float  # cosine distance: 0 = identical direction, 2 = opposite


def retrieve(conn, question: str, k: int = 3, config: str | None = None) -> list[Chunk]:
    config = config or chunk_config()
    vec = embed(question)
    rows = conn.execute(
        "SELECT source, chunk_index, content, embedding <=> %s AS distance "
        "FROM runbook_chunks WHERE config = %s "
        "ORDER BY embedding <=> %s LIMIT %s",
        (vec, config, vec, k),
    ).fetchall()
    return [Chunk(*r) for r in rows]
