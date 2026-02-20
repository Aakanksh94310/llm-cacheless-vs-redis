from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.rag.embeddings import embed_text
from app.storage.models import Chunk, ChunkEmbedding
from app.config import settings


def embed_all_chunks(db: Session, embedding_model: Optional[str] = None) -> int:
    model = embedding_model or settings.EMBEDDING_MODEL
    chunks = db.execute(select(Chunk)).scalars().all()

    existing = set(db.execute(select(ChunkEmbedding.chunk_id)).scalars().all())

    created = 0
    for ch in chunks:
        if ch.id in existing:
            continue
        vec = embed_text(ch.text, model=model)
        db.add(
            ChunkEmbedding(
                id=str(uuid.uuid4()),
                chunk_id=ch.id,
                embedding_model=model,
                vector=vec,
                created_at=datetime.utcnow(),
            )
        )
        created += 1
    db.commit()
    return created
