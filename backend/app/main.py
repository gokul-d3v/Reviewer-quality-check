from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analytics, auth, interviews, recordings, reports, reviewers
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(settings.temp_dir).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan,
              description="Evaluates interviewer behaviour in recorded technical interviews. "
                          "Videos are processed temporarily and deleted; only transcripts and scores are stored.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth, reviewers, interviews, recordings, reports, analytics):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    from app.ai.providers import get_provider, get_stt_provider
    from app.ai.providers.base import ProviderNotConfigured
    try:
        get_stt_provider().check_configured()
        get_provider().check_configured()
        ai = "configured"
    except ProviderNotConfigured as e:
        ai = f"not configured: {e}"
    return {"status": "ok", "ai": ai}
