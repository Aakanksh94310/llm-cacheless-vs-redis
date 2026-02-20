from __future__ import annotations

from typing import Optional


class CacheBackend:
    def get_json(self, key: str) -> Optional[dict]:
        raise NotImplementedError

    def set_json(self, key: str, value: dict, ttl_s: int) -> None:
        raise NotImplementedError

    def setnx_json(self, key: str, value: dict, ttl_s: int) -> bool:
        raise NotImplementedError
    
    def delete(self, key: str) -> None:
        raise NotImplementedError