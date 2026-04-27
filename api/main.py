from contextlib import asynccontextmanager
import os

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from config import settings
from routers import decisions, statutes, jurisdictions, admin

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")


def run_migrations():
    alembic_cfg = Config("/app/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations()
    yield


limiter = Limiter(key_func=get_remote_address, default_limits=[f"{settings.api_rate_limit_per_minute}/minute"])

app = FastAPI(
    lifespan=lifespan,
    title="BC Legal Database API",
    description=(
        "Searchable database of Supreme Court of Canada and BC jurisdiction decisions, "
        "statutes, and regulations. Supports full-text and semantic (vector) search. "
        "Designed for access by AI agents, chatbots, and legal researchers."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

app.include_router(decisions.router, prefix="/v1")
app.include_router(statutes.router, prefix="/v1")
app.include_router(jurisdictions.router, prefix="/v1")
app.include_router(admin.router)


@app.get("/", tags=["frontend"], include_in_schema=False)
async def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/admin-panel", tags=["frontend"], include_in_schema=False)
async def serve_admin():
    return FileResponse(os.path.join(FRONTEND_DIR, "admin.html"))


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok"}
