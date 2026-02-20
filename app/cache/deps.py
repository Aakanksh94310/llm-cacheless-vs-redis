from __future__ import annotations

from app.cache.none_cache import NoCacheBackend
from app.cache.redis_cache import RedisBackend
from app.config import settings


def get_cache_backend():
    mode = (settings.APP_MODE or "redisless").strip().lower()
    if mode == "redis":
        return RedisBackend(settings.REDIS_URL)
    return NoCacheBackend()