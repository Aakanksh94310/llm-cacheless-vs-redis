from __future__ import annotations

import hashlib
import os
from typing import List

import numpy as np

try:
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore

from app.config import settings


def _hash_to_unit_vector(text: str, dim: int = 384) -> List[float]:
    """Fallback: Deterministic but NON-SEMANTIC."""
    h = hashlib.sha256(text.encode("utf-8")).digest()
    rng = np.random.default_rng(int.from_bytes(h[:8], "big", signed=False))
    v = rng.normal(size=(dim,))
    v = v / (np.linalg.norm(v) + 1e-12)
    return v.astype(float).tolist()


def embed_text(text: str, model: Optional[str] = None) -> List[float]:
    model = model or settings.EMBEDDING_MODEL
    
    if OpenAI is not None:
        try:
            client = OpenAI(
                base_url=settings.LLM_BASE_URL,
                api_key=settings.OPENAI_API_KEY,
            )
            resp = client.embeddings.create(model=model, input=text)
            return resp.data[0].embedding  # type: ignore
        except Exception as e:
            print(f"DEBUG: Ollama/OpenAI embedding failed: {e}. Falling back to Hash.")

    return _hash_to_unit_vector(text)
