from __future__ import annotations

import hashlib
import time
import uuid
import traceback
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import ChatRequest, ChatResponse
from app.cache.deps import get_cache_backend
from app.cache.keys import lock_key, resp_key
from app.cache.singleflight import SingleFlight
from app.config import settings
from app.rag.embeddings import embed_text
from app.rag.prompt import build_prompt
from app.storage.db import get_db, SessionLocal
from app.storage.emb_cache import make_emb_key, get_cached_embedding, store_embedding, find_semantic_match
from app.storage.models import Conversation, Message, RequestMetric
from app.storage.queries import fetch_last_messages
from app.storage.versioning import compute_doc_version
from app.rag.llm import get_llm_chat_completion

router = APIRouter(prefix="/chat", tags=["chat"])

TEMPORAL_WORDS = {"today", "now", "latest", "current", "recent", "yesterday", "tomorrow", "tonight"}

def now_ms() -> int:
    return int(time.perf_counter() * 1000)

def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def contains_temporal_context(text: str) -> bool:
    tokens = set(re.findall(r'\b\w+\b', text.lower()))
    return not tokens.isdisjoint(TEMPORAL_WORDS)

def get_dynamic_threshold(text: str) -> float:
    """
    Adjusts similarity threshold based on query complexity.
    Short queries need strict matching; long queries can be looser.
    """
    word_count = len(text.split())
    if word_count < 5:
        return 0.95
    if word_count > 20:
        return 0.85
    return 0.90

@router.post("/query", response_model=ChatResponse)
def query(req: ChatRequest):
    try:
        return _query_logic(req)
    except Exception as e:
        print(f"ERROR in /chat/query: {str(e)}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

def _query_logic(req: ChatRequest):
    t_total_start = now_ms()
    mode = (req.mode or settings.APP_MODE or "redisless").strip().lower()
    if mode not in {"redisless", "redis"}:
        mode = "redisless"

    cache = get_cache_backend()
    sf = SingleFlight(cache)

    with SessionLocal() as db:
        doc_version = compute_doc_version(db)
        conversation_id = req.conversation_id or str(uuid.uuid4())
        conv = db.get(Conversation, conversation_id)
        if conv is None:
            db.add(Conversation(id=conversation_id, user_id=req.user_id, created_at=datetime.utcnow()))
            db.flush()

        db.add(Message(id=str(uuid.uuid4()), conversation_id=conversation_id, role="user", content=req.message, created_at=datetime.utcnow()))
        last_n = settings.CONTEXT_LAST_N
        msgs = fetch_last_messages(db, conversation_id, last_n)
        conversation_history = [{"role": m.role, "content": m.content} for m in msgs]
        db.commit()

    if mode == "redis":
        history_hash = sha256(str(conversation_history))
        prompt_bundle = f"{settings.MODEL_NAME}|{doc_version}|{req.message}|{history_hash}"
        exact_key = sha256(prompt_bundle)

        cached_val = cache.get_json(resp_key(exact_key))
        if cached_val is not None:
            return _finalize_response(t_total_start, mode, conversation_id, cached_val["answer"], cached_val.get("sources", []), "exact", exact_key)

    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as db:
        normalized_query = req.message.strip().lower()
        embedding_model = settings.EMBEDDING_MODEL
        emb_key = make_emb_key(embedding_model, normalized_query)
        emb_row = get_cached_embedding(db, emb_key)
        if emb_row:
            query_embedding = emb_row.vector
        else:
            query_embedding = embed_text(normalized_query)
            try:
                store_embedding(db, emb_key, embedding_model, normalized_query, query_embedding)
                db.commit()
            except IntegrityError:
                db.rollback()
                emb_row = get_cached_embedding(db, emb_key)
                if emb_row:
                    query_embedding = emb_row.vector

        semantic_score = 0.0
        if mode == "redis":
            if not contains_temporal_context(normalized_query):
                threshold = get_dynamic_threshold(normalized_query)
                match_data = find_semantic_match(db, query_embedding, threshold=threshold, exclude_text=normalized_query)
                if match_data:
                    match_row, score = match_data
                    semantic_score = score
                    len_diff = abs(len(normalized_query) - len(match_row.normalized_query))
                    max_len = max(len(normalized_query), len(match_row.normalized_query))
                    
                    if (len_diff / max_len) < 0.5:
                        match_bundle = f"{settings.MODEL_NAME}|{doc_version}|{match_row.normalized_query}|{history_hash}"
                        match_key = sha256(match_bundle)
                        cached_val = cache.get_json(resp_key(match_key))
                        if cached_val:
                            return _finalize_response(t_total_start, mode, conversation_id, cached_val["answer"], cached_val.get("sources", []), "semantic", match_key, semantic_score=score)

    if mode == "redis":
        got_lock = sf.acquire_lock(lock_key(exact_key), ttl_s=30)
        if not got_lock:
            waited = sf.wait_for_value(resp_key(exact_key), timeout_s=25, poll_ms=200)
            if waited is not None:
                return _finalize_response(t_total_start, mode, conversation_id, waited["answer"], waited.get("sources", []), "dedupe", exact_key)

    with SessionLocal() as db:
        t_ret_start = now_ms()
        try:
            from app.rag.faiss_index import fetch_chunks_by_ids, search_faiss
            chunk_ids = search_faiss(query_embedding, top_k=req.top_k)
            chunks = fetch_chunks_by_ids(db, chunk_ids)
        except Exception:
            from app.rag.retriever import retrieve_top_k_db_text
            chunks = retrieve_top_k_db_text(db, normalized_query, top_k=req.top_k)
        
        from app.rag.retriever import build_context
        context_text, sources = build_context(chunks)
        t_ret_end = now_ms()

        sys_instructions = (
            "You are a factual assistant. Use the following context to answer the user's question. "
            "If the context is irrelevant, use your own knowledge. "
            "IMPORTANT: Be direct. Do not say 'Hello' or 'How can I help'. Just answer the question."
        )
        if context_text.strip():
            sys_instructions += f"\n\nCONTEXT FROM DATABASE:\n{context_text}"

        messages = [{"role": "system", "content": sys_instructions}]
        for m in conversation_history[:-1]:
            messages.append({"role": m["role"], "content": m["content"]})
        
        messages.append({"role": "user", "content": req.message})
        
        t_llm_start = now_ms()
        test_sleep = int(getattr(settings, "SINGLEFLIGHT_TEST_SLEEP_MS", 0) or 0)
        if mode == "redis" and test_sleep > 0:
            time.sleep(test_sleep / 1000.0)
        
        answer = get_llm_chat_completion(messages)
        t_llm_end = now_ms()

        if mode == "redis":
            cache.set_json(resp_key(exact_key), {"answer": answer, "sources": sources}, ttl_s=3600)
            sf.release_lock(lock_key(exact_key))

        db.add(Message(id=str(uuid.uuid4()), conversation_id=conversation_id, role="assistant", content=answer, created_at=datetime.utcnow()))
        
        request_id = str(uuid.uuid4())
        metric = RequestMetric(
            request_id=request_id, mode=mode, endpoint="/chat/query",
            latency_ms_total=max(0, now_ms() - t_total_start),
            latency_ms_llm=max(0, t_llm_end - t_llm_start),
            cache_hit_type="none",
            created_at=datetime.utcnow()
        )
        db.add(metric)
        db.commit()

        return ChatResponse(
            conversation_id=conversation_id, request_id=request_id, 
            answer=answer, sources=sources, 
            metrics={
                "mode": mode, "cache_hit_type": "none",
                "latency_ms_total": metric.latency_ms_total,
                "latency_ms_llm": metric.latency_ms_llm,
                "cache_backend": cache.__class__.__name__,
                "semantic_score": semantic_score if 'semantic_score' in locals() else 0.0
            }
        )

def _finalize_response(t_start, mode, conv_id, answer, sources, hit_type, req_key, semantic_score=0.0):
    request_id = str(uuid.uuid4())
    latency = now_ms() - t_start
    with SessionLocal() as db:
        metric = RequestMetric(
            request_id=request_id, mode=mode, endpoint="/chat/query",
            latency_ms_total=latency, latency_ms_llm=0,
            cache_hit_type=hit_type, created_at=datetime.utcnow()
        )
        db.add(metric)
        db.add(Message(id=str(uuid.uuid4()), conversation_id=conv_id, role="assistant", content=answer, created_at=datetime.utcnow()))
        db.commit()

    return ChatResponse(
        conversation_id=conv_id, request_id=request_id, answer=answer, sources=sources,
        metrics={
            "mode": mode, "cache_hit_type": hit_type, "latency_ms_total": latency,
            "latency_ms_llm": 0, "request_key_prefix": req_key[:12],
            "semantic_score": semantic_score
        }
    )
