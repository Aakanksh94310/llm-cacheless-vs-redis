from __future__ import annotations

import hashlib
import uuid
import numpy as np
from datetime import datetime
from typing import List, Tuple, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.storage.models import QueryEmbedding


def make_emb_key(embedding_model: str, normalized_query: str) -> str:
    s = f"{embedding_model}|{normalized_query}"
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def get_cached_embedding(db: Session, cache_key: str) -> QueryEmbedding | None:
    stmt = select(QueryEmbedding).where(QueryEmbedding.cache_key == cache_key)
    return db.execute(stmt).scalars().first()


def find_semantic_match(
    db: Session, 
    query_vector: List[float], 
    threshold: float = 0.90, # Lowering to 0.90 for better hit rate during testing
    exclude_text: Optional[str] = None
) -> Optional[Tuple[QueryEmbedding, float]]:
    stmt = select(QueryEmbedding)
    if exclude_text:
        stmt = stmt.where(QueryEmbedding.normalized_query != exclude_text)
        
    rows = db.execute(stmt).scalars().all()
    if not rows:
        return None

    best_match = None
    best_score = -1.0
    
    vec_a = np.array(query_vector)
    norm_a = np.linalg.norm(vec_a)
    if norm_a > 1e-10:
        vec_a = vec_a / norm_a

    for row in rows:
        vec_b = np.array(row.vector)
        norm_b = np.linalg.norm(vec_b)
        if norm_b > 1e-10:
            vec_b = vec_b / norm_b
            
        score = np.dot(vec_a, vec_b)
        if score > best_score:
            best_score = float(score)
            best_match = row
            
    if best_match:
        # We always return the match if we found one, but the caller will check the threshold
        return best_match, best_score
        
    return None


def store_embedding(
    db: Session,
    cache_key: str,
    embedding_model: str,
    normalized_query: str,
    vector: list[float],
) -> QueryEmbedding:
    row = QueryEmbedding(
        id=str(uuid.uuid4()),
        cache_key=cache_key,
        embedding_model=embedding_model,
        normalized_query=normalized_query,
        vector=vector,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    return row
