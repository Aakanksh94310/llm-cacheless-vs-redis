from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.storage.models import Message


def fetch_last_messages(db: Session, conversation_id: str, n: int) -> list[Message]:
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(n)
    )
    rows = db.execute(stmt).scalars().all()
    return list(reversed(rows))
