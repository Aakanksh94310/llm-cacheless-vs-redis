from __future__ import annotations

from typing import Optional

from app.cache.base import CacheBackend


class NoCacheBackend(CacheBackend):
    def get_json(self, key: str) -> Optional[dict]:
        return None

    def set_json(self, key: str, value: dict, ttl_s: int) -> None:
        return

    def setnx_json(self, key: str, value: dict, ttl_s: int) -> bool:
        return False
    
    def delete(self, key: str) -> None:
        return
