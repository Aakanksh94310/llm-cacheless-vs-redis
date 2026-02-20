from __future__ import annotations

import os
import pickle
from typing import List, Tuple

import numpy as np

try:
    import faiss  # type: ignore
except Exception:  # pragma: no cover
    faiss = None  # type: ignore

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.storage.models import ChunkEmbedding, Chunk


INDEX_DIR = "data"
INDEX_PATH = os.path.join(INDEX_DIR, "chunks.index")
MAP_PATH = os.path.join(INDEX_DIR, "chunks.map.pkl")


def rebuild_faiss(db: Session) -> dict:
    if faiss is None:
        raise RuntimeError("faiss is not installed. Install faiss-cpu.")

    os.makedirs(INDEX_DIR, exist_ok=True)

    rows = db.execute(select(ChunkEmbedding.chunk_id, ChunkEmbedding.vector)).all()
    if not rows:
        return {"ok": False, "reason": "no chunk embeddings found"}

    chunk_ids = [r[0] for r in rows]
    mat = np.asarray([r[1] for r in rows], dtype="float32")

    dim = mat.shape[1]
    index = faiss.IndexFlatIP(dim)

    faiss.normalize_L2(mat)
    index.add(mat)

    faiss.write_index(index, INDEX_PATH)
    with open(MAP_PATH, "wb") as f:
        pickle.dump(chunk_ids, f)

    return {"ok": True, "count": len(chunk_ids), "dim": dim}


def load_faiss() -> tuple[object, list[str]]:
    if faiss is None:
        raise RuntimeError("faiss is not installed. Install faiss-cpu.")
    index = faiss.read_index(INDEX_PATH)
    with open(MAP_PATH, "rb") as f:
        chunk_ids = pickle.load(f)
    return index, chunk_ids


def search_faiss(query_vec: List[float], top_k: int = 5) -> list[str]:
    if faiss is None:
        raise RuntimeError("faiss is not installed. Install faiss-cpu.")

    index, chunk_ids = load_faiss()

    q = np.asarray([query_vec], dtype="float32")
    faiss.normalize_L2(q)

    scores, idxs = index.search(q, top_k)
    out = []
    for i in idxs[0]:
        if i == -1:
            continue
        out.append(chunk_ids[int(i)])
    return out


def fetch_chunks_by_ids(db: Session, ids: list[str]) -> list[Chunk]:
    if not ids:
        return []
    rows = db.execute(select(Chunk).where(Chunk.id.in_(ids))).scalars().all()
    by_id = {c.id: c for c in rows}
    return [by_id[i] for i in ids if i in by_id]
