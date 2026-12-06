from functools import lru_cache

import numpy as np

from app.config import EMBED_MODEL


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBED_MODEL)  # 384-dimension vectors


def embed(text: str) -> np.ndarray:
    return _model().encode(text).astype(np.float32)


def embed_many(texts: list[str]) -> np.ndarray:
    return _model().encode(texts).astype(np.float32)
