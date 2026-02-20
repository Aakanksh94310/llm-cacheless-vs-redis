from __future__ import annotations


def resp_key(request_key: str) -> str:
    return f"resp:{request_key}"

def lock_key(request_key: str) -> str:
    return f"lock:{request_key}"