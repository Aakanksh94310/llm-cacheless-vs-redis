# LLM Cacheless vs Redis

A performance comparison and benchmarking tool for LLM caching strategies, featuring **Semantic Caching**, **Single-Flight Deduplication**, and **Local RAG**.

## Architecture

```mermaid
graph TD
    User((User/Client)) -->|POST /chat/query| API[FastAPI]
    
    subgraph Caching Layer
        API -->|1. Check Exact| RedisExact[(Redis: Exact Cache)]
        API -->|2. Semantic Match| Semantic[Semantic Search Logic]
        Semantic -->|Cosine Similarity| DB_Embed[Postgres: QueryEmbeddings]
        API -->|3. Locking| SingleFlight[Single-Flight Dedupe]
        SingleFlight -->|setnx| RedisLock[(Redis: Locks)]
    end

    subgraph RAG Pipeline
        SingleFlight -->|Miss: Leader Only| Retriever[RAG Retriever]
        Retriever -->|Search| FAISS[FAISS Vector Index]
        Retriever -->|Fetch| PG[Postgres: Chunks]
    end

    subgraph Inference
        Retriever -->|Prompt| LLM[Ollama: Llama 3.2]
    end

    LLM -->|Result| API
    API -->|Write Cache| RedisExact
```

## Key Features

- **Exact Caching:** instant returns for identical prompt-bundles (Model + Docs + History + User Message).
- **Semantic Caching:** Recognizes similar intent (e.g., "What is..." vs "What's...") using local embeddings.
- **Single-Flight Deduplication:** Prevents "cache stampede" by collapsing concurrent identical requests into one LLM call.
- **Safety Guardrails:** Prevents semantic stale-hits by checking for temporal words (today, now) and length divergence.
- **Local LLM Integration:** Optimized for Ollama (Llama 3.2) and local embedding models.

## Dashboard

The project includes a real-time dashboard at `http://127.0.0.1:8000` to visualize:
- **Milliseconds Saved:** Total LLM compute time avoided.
- **Hit Rate Distribution:** Breakdown of Exact, Semantic, and Dedupe hits.
- **Latency Comparison:** Visual bar charts comparing different cache types.

## Setup

1. **Install dependencies:** `pip install -r requirements.txt`
2. **Environment:** Copy `.env.example` to `.env` and set `APP_MODE=redis`.
3. **Database:** `alembic upgrade head`.
4. **Local LLM:** `ollama run llama3.2` and `ollama pull mxbai-embed-large`.
5. **Run:** `uvicorn app.main:app --reload`.
