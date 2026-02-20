from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.rag.chunking import simple_chunk
from app.rag.indexer import embed_all_chunks
from app.storage.db import get_db
from app.storage.models import Document, Chunk
from app.storage.versioning import compute_doc_version
from app.rag.faiss_index import rebuild_faiss

router = APIRouter(prefix="/ingest", tags=["ingest"])


class AddTextRequest(BaseModel):
    source_name: str
    text: str
    version: str | None = None


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {"status": "ok", "doc_version": compute_doc_version(db)}


@router.post("/add_text")
def add_text(req: AddTextRequest, db: Session = Depends(get_db)):
    doc_id = str(uuid.uuid4())
    doc_version = req.version or "v1"

    doc = Document(
        id=doc_id,
        source_name=req.source_name,
        version=doc_version,
        created_at=datetime.utcnow(),
    )
    db.add(doc)
    db.flush()

    chunks = simple_chunk(req.text)
    for idx, ch in enumerate(chunks):
        db.add(
            Chunk(
                id=str(uuid.uuid4()),
                document_id=doc_id,
                chunk_index=idx,
                text=ch,
                meta={"source_name": req.source_name},
            )
        )

    db.commit()

    return {
        "document_id": doc_id,
        "chunks_created": len(chunks),
        "doc_version_now": compute_doc_version(db),
    }


@router.post("/sync")
def sync(db: Session = Depends(get_db)):
    try:
        embedded = embed_all_chunks(db)
        rebuild = rebuild_faiss(db)
        return {
            "status": "synchronized",
            "new_embeddings": embedded,
            "index_status": rebuild,
            "doc_version": compute_doc_version(db),
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
