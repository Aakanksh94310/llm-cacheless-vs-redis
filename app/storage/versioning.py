from __future__ import annotations

import hashlib
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.storage.models import Document


def compute_doc_version(db: Session) -> str:
    count_stmt = select(func.count(Document.id))
    max_stmt = select(func.max(Document.created_at))
    docs_stmt = select(Document.id, Document.version).order_by(Document.id.asc())

    doc_count = db.execute(count_stmt).scalar_one()
    max_created = db.execute(max_stmt).scalar_one()

    rows = db.execute(docs_stmt).all()
    base = f"count={doc_count}|max_created={max_created}|pairs=" + ",".join(
        [f"{r[0]}:{r[1]}" for r in rows]
    )

    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
