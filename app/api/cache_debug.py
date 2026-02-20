from fastapi import APIRouter
from app.cache.deps import get_cache_backend

router = APIRouter(prefix="/debug", tags=["debug"])


@router.get("/cache")
def cache_debug():
    cache = get_cache_backend()
    cache.set_json("debug:key", {"ok": True}, ttl_s=60)
    val = cache.get_json("debug:key")
    return {"read_back": val}
