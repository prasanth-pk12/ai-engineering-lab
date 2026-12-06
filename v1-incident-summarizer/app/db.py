import psycopg
from pgvector.psycopg import register_vector

from app.config import DATABASE_URL, EMBED_DIM

DDL = f"""
CREATE TABLE IF NOT EXISTS runbook_chunks (
    id          serial PRIMARY KEY,
    config      text   NOT NULL,           -- chunking settings, e.g. w400o50
    source      text   NOT NULL,           -- runbook name
    chunk_index int    NOT NULL,
    content     text   NOT NULL,
    embedding   vector({EMBED_DIM}) NOT NULL
);
CREATE INDEX IF NOT EXISTS runbook_chunks_config_idx ON runbook_chunks (config);
"""
# No ANN index on purpose: with a few dozen chunks an exact scan is fastest
# and avoids approximate-search surprises while you are learning.


def connect() -> psycopg.Connection:
    """Open a connection. The extension must exist before register_vector runs."""
    conn = psycopg.connect(DATABASE_URL, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def init_schema(conn: psycopg.Connection) -> None:
    conn.execute(DDL)
