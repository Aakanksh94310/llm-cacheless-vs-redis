from __future__ import annotations
from app.config import settings

def get_mode() -> str:
    return (settings.APP_MODE or "redisless").strip().lower()