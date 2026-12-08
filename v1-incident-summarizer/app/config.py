import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://incident:incident_dev@localhost:5433/incident_lab"
)
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
OPENROUTER_API_KEY_FALLBACK = os.environ.get("OPENROUTER_API_KEY_FALLBACK")  # used if the first key fails
OPENROUTER_API_KEYS = [k for k in (OPENROUTER_API_KEY, OPENROUTER_API_KEY_FALLBACK) if k]
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
# Free models come and go: `python -m scripts.list_models` shows what is available now.
LLM_MODEL = os.environ.get("LLM_MODEL") or "particle-ai/particle-1:free"

EMBED_MODEL = "all-MiniLM-L6-v2"
EMBED_DIM = 384

# Chunking: the handbook's OPEN DECISION. 400/50 is the starting point;
# scripts/chunk_experiment.py compares alternatives.
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", "400"))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", "50"))


def chunk_config(size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> str:
    return f"w{size}o{overlap}"
