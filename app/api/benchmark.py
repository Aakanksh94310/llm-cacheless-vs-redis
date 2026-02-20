from __future__ import annotations

import statistics
import time
import uuid
import io
import csv
import random
from typing import List

import httpx
import asyncio
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.chat import query
from app.api.schemas import ChatRequest
from app.storage.db import get_db
from app.storage.models import RequestMetric, QueryEmbedding

router = APIRouter(prefix="/benchmark", tags=["benchmark"])

@router.get("/vectors")
def get_vectors(limit: int = 100, db: Session = Depends(get_db)):
    stmt = select(QueryEmbedding).order_by(QueryEmbedding.created_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    
    if not rows:
        return []

    random.seed(42) 
    dim = len(rows[0].vector)
    projection = [[random.gauss(0, 1) for _ in range(dim)] for _ in range(3)]
    
    data = []
    for row in rows:
        vec = row.vector
        x = sum(projection[0][i] * vec[i] for i in range(dim))
        y = sum(projection[1][i] * vec[i] for i in range(dim))
        z = sum(projection[2][i] * vec[i] for i in range(dim))
        
        data.append({
            "text": row.normalized_query,
            "x": x, "y": y, "z": z,
            "id": row.id
        })
        
    return data

@router.post("/run")
def run_benchmark(
    rounds: int = Query(5),
    repeats: int = Query(2),
    db: Session = Depends(get_db),
):
    run_id = str(uuid.uuid4())[:8]
    test_questions = [f"Benchmark question {run_id} - {i}" for i in range(rounds)]

    for q_text in test_questions:
        for _ in range(repeats):
            req = ChatRequest(message=q_text)
            query(req)

    return {"status": "completed", "total_requests": rounds * repeats}


@router.post("/burst")
async def burst_benchmark(
    concurrency: int = Query(10),
    message: str = Query("What is the benefit of caching?"),
    base_url: str = Query("http://127.0.0.1:8000"),
    mode: str = Query("redis")
):
    start_time = time.time()
    
    async def run_burst(m):
        async with httpx.AsyncClient(timeout=120.0) as client:
            tasks = [client.post(f"{base_url}/chat/query", json={"message": message, "mode": m}) for _ in range(concurrency)]
            return await asyncio.gather(*tasks, return_exceptions=True)

    if mode == "both":
        results = await asyncio.gather(run_burst("redis"), run_burst("redisless"))
        all_res = results[0] + results[1]
    else:
        all_res = await run_burst(mode)
    
    end_time = time.time()
    
    success_count = 0
    cache_hits = {"exact": 0, "semantic": 0, "dedupe": 0, "none": 0}
    for resp in all_res:
        if isinstance(resp, httpx.Response) and resp.status_code == 200:
            success_count += 1
            hit_type = resp.json().get("metrics", {}).get("cache_hit_type", "none")
            cache_hits[hit_type] = cache_hits.get(hit_type, 0) + 1

    return {
        "total_requests": len(all_res),
        "total_time_sec": round(end_time - start_time, 2),
        "cache_distribution": cache_hits
    }


@router.get("/report")
def report(db: Session = Depends(get_db)):
    stmt = (
        select(
            RequestMetric.mode,
            RequestMetric.cache_hit_type,
            func.count(RequestMetric.request_id),
            func.avg(RequestMetric.latency_ms_total),
            func.sum(RequestMetric.latency_ms_llm)
        )
        .group_by(RequestMetric.mode, RequestMetric.cache_hit_type)
    )
    rows = db.execute(stmt).all()

    summary = []
    baselines = {}
    
    for r in rows:
        if r[1] == "none":
            baselines[r[0]] = float(r[3])

    total_ms_saved = 0
    total_llm_time_spent = 0
    
    for r in rows:
        mode, hit_type, count, avg_lat, sum_llm_lat = r[0], r[1], r[2], float(r[3]), float(r[4] or 0)
        total_llm_time_spent += sum_llm_lat
        
        saved_for_this_row = 0
        if hit_type != "none" and mode in baselines:
            saved_for_this_row = max(0, (baselines[mode] - avg_lat) * count)
            total_ms_saved += saved_for_this_row

        summary.append({
            "mode": mode,
            "cache_type": hit_type,
            "count": count,
            "avg_latency_ms": round(avg_lat, 2),
            "ms_saved": round(saved_for_this_row, 2),
            "llm_time_spent": sum_llm_lat
        })

    def get_mode_stats(m):
        m_rows = [s for s in summary if s["mode"] == m]
        count = sum(r["count"] for r in m_rows)
        if count == 0: return {"count": 0, "avg_lat": 0, "llm_calls": 0, "total_time_ms": 0, "hits": 0}
        
        avg_lat = sum(r["avg_latency_ms"] * r["count"] for r in m_rows) / count
        llm_calls = sum(r["count"] for r in m_rows if r["cache_type"] == "none")
        total_time = sum(r["avg_latency_ms"] * r["count"] for r in m_rows)
        
        return {
            "count": count,
            "avg_lat": round(avg_lat, 2),
            "llm_calls": llm_calls,
            "total_time_ms": total_time,
            "hits": sum(r["count"] for r in m_rows if r["cache_type"] != "none")
        }

    return {
        "summary": summary,
        "total_ms_saved": round(total_ms_saved, 2),
        "total_llm_ms": total_llm_time_spent,
        "total_requests": sum(r["count"] for r in summary),
        "comparison": {
            "redis": get_mode_stats("redis"),
            "redisless": get_mode_stats("redisless")
        }
    }

@router.get("/recent")
def recent_requests(limit: int = 20, db: Session = Depends(get_db)):
    stmt = select(RequestMetric).order_by(RequestMetric.created_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return rows


@router.get("/export")
def export_metrics(db: Session = Depends(get_db)):
    stmt = select(RequestMetric).order_by(RequestMetric.created_at.desc())
    metrics = db.execute(stmt).scalars().all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["request_id", "mode", "cache_hit_type", "latency_ms_total", "created_at"])
    for m in metrics:
        writer.writerow([m.request_id, m.mode, m.cache_hit_type, m.latency_ms_total, m.created_at.isoformat()])
    output.seek(0)
    return StreamingResponse(output, media_type="text/csv", headers={'Content-Disposition': 'attachment; filename="metrics.csv"'})


@router.post("/clear")
def clear_metrics(db: Session = Depends(get_db)):
    from sqlalchemy import delete
    db.execute(delete(RequestMetric))
    db.commit()
    return {"status": "metrics cleared"}
