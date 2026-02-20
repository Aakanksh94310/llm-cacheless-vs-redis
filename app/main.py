import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.config import settings
from app.api.chat import router as chat_router
from app.api.ingest import router as ingest_router
from app.api.benchmark import router as benchmark_router
from app.api.cache_debug import router as debug_router

app = FastAPI(title=settings.APP_NAME)

# Ensure static directory exists
os.makedirs("app/static", exist_ok=True)

app.include_router(debug_router)
app.include_router(chat_router)
app.include_router(ingest_router)
app.include_router(benchmark_router)

# Serve static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.get("/")
def read_index():
    return FileResponse("app/static/index.html")

@app.get("/health")
def health():
    return {
        "ok": True,
        "mode": settings.APP_MODE,
        "cwd": os.getcwd(),
        "env_mode": os.getenv("APP_MODE"),
        "redis_url_env": os.getenv("REDIS_URL"),
    }
