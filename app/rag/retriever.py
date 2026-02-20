from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.storage.models import Chunk


def retrieve_top_k_db_text(
    db: Session,
    query: str,
    top_k: int = 5,
    max_candidates: int = 200,
) -> list[Chunk]:
    """
    Very simple baseline:
    - if query term appears in chunk text, rank higher
    - otherwise fall back to first N chunks
    """
    q = query.strip().lower()
    stmt = select(Chunk).limit(max_candidates)
    chunks = db.execute(stmt).scalars().all()

    def score(ch: Chunk) -> int:
        t = ch.text.lower()
        return 1 if q and q in t else 0

    chunks.sort(key=score, reverse=True)
    return chunks[:top_k]


def build_context(chunks: list[Chunk]) -> tuple[str, list[dict]]:
    parts = []
    sources = []
    for ch in chunks:
        parts.append(ch.text)
        sources.append(
            {
                "chunk_id": ch.id,
                "document_id": ch.document_id,
                "chunk_index": ch.chunk_index,
                "source_name": ch.meta.get("source_name"),
            }
        )
    context_text = "\n\n---\n\n".join(parts)
    return context_text, sources
