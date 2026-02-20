from __future__ import annotations

import json
from typing import Optional

import redis


class RedisBackend:
    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        # decode_responses=False => bytes (we'll handle json ourselves)
        self.client = redis.Redis.from_url(redis_url, decode_responses=False)

    def get_json(self, key: str) -> Optional[dict]:
        raw = self.client.get(key)
        if raw is None:
            return None
        try:
            if isinstance(raw, (bytes, bytearray)):
                raw = raw.decode("utf-8")
            return json.loads(raw)
        except Exception:
            return None

    def set_json(self, key: str, value: dict, ttl_s: int) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.client.set(name=key, value=payload, ex=int(ttl_s))

    def setnx_json(self, key: str, value: dict, ttl_s: int) -> bool:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        # SET key value NX EX ttl
        return bool(self.client.set(name=key, value=payload, nx=True, ex=int(ttl_s)))

    def incr(self, key: str, ttl_s: int) -> int:
        pipe = self.client.pipeline()
        pipe.incr(key)
        pipe.expire(key, int(ttl_s))
        val, _ = pipe.execute()
        return int(val)
    
    def delete(self, key: str) -> None:
        self.client.delete(key)