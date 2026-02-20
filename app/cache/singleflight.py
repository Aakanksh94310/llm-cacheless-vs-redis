from __future__ import annotations

import time
from typing import Optional

from app.cache.base import CacheBackend


class SingleFlight:
    def __init__(self, cache: CacheBackend) -> None:
        self.cache = cache

    def acquire_lock(self, key: str, ttl_s: int = 30) -> bool:
        ok = self.cache.setnx_json(key, {"locked": True}, ttl_s=ttl_s)
        if ok:
             print(f"DEBUG: Acquired lock {key}")
        return ok

    def release_lock(self, key: str) -> None:
        # We can't easily delete via CacheBackend yet, but we can set it to expired or None.
        # For now, let's just use a very short TTL to effectively release it.
        self.cache.set_json(key, {"locked": False}, ttl_s=1)

    def wait_for_value(
        self,
        value_key: str,
        timeout_s: int = 20,
        poll_ms: int = 100,
    ) -> Optional[dict]:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            val = self.cache.get_json(value_key)
            if val is not None:
                return val
            time.sleep(poll_ms / 1000.0)
        return None
