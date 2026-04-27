"""
Admin API — protected by JWT issued at /admin/auth/login.
All routes require a valid Bearer token in the Authorization header.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db

router = APIRouter(prefix="/admin", tags=["admin"])
bearer = HTTPBearer()

ALGORITHM = "HS256"


# ─── Auth helpers ─────────────────────────────────────────────────────────────

def _make_token() -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.admin_token_expire_hours)
    return jwt.encode({"sub": "admin", "exp": expire}, settings.api_secret_key, algorithm=ALGORITHM)


def _verify_token(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> None:
    try:
        payload = jwt.decode(credentials.credentials, settings.api_secret_key, algorithms=[ALGORITHM])
        if payload.get("sub") != "admin":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")


AdminAuth = Annotated[None, Depends(_verify_token)]


# ─── Auth endpoints ───────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    password: str


@router.post("/auth/login", summary="Obtain admin JWT")
async def login(body: LoginRequest):
    # Use compare_digest to prevent timing attacks
    if not secrets.compare_digest(body.password, settings.admin_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password")
    return {"token": _make_token(), "expires_in_hours": settings.admin_token_expire_hours}


# ─── Stats ────────────────────────────────────────────────────────────────────

@router.get("/stats", summary="Database statistics")
async def get_stats(_: AdminAuth, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rows = await db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM decisions)                                          AS total_decisions,
            (SELECT COUNT(*) FROM decisions WHERE full_text IS NOT NULL)              AS decisions_with_text,
            (SELECT COUNT(DISTINCT decision_id) FROM decision_chunks)                 AS decisions_with_embeddings,
            (SELECT COUNT(*) FROM statutes)                                           AS total_statutes,
            (SELECT COUNT(*) FROM statute_chunks)                                     AS statute_chunks,
            (SELECT COUNT(*) FROM api_keys WHERE is_active = true)                    AS active_api_keys,
            (SELECT COUNT(*) FROM ingestion_jobs WHERE status = 'running')            AS running_jobs,
            (SELECT MAX(finished_at) FROM ingestion_jobs WHERE status = 'completed')  AS last_successful_ingest
    """))
    stats = dict(rows.fetchone()._mapping)

    # Decisions per jurisdiction
    jur_rows = await db.execute(text("""
        SELECT j.code, j.name, COUNT(d.id) AS count
        FROM jurisdictions j
        LEFT JOIN decisions d ON d.jurisdiction_id = j.id
        GROUP BY j.id
        ORDER BY count DESC
    """))
    stats["decisions_by_jurisdiction"] = [dict(r._mapping) for r in jur_rows.fetchall()]

    return stats


# ─── Ingestion jobs ───────────────────────────────────────────────────────────

@router.get("/jobs", summary="List ingestion jobs")
async def list_jobs(
    _: AdminAuth,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    result = await db.execute(text("""
        SELECT id, source, status, records_fetched, records_indexed,
               error_message, started_at, finished_at, created_at
        FROM ingestion_jobs
        ORDER BY created_at DESC
        LIMIT :limit
    """), {"limit": limit})
    return [dict(r._mapping) for r in result.fetchall()]


class TriggerJobRequest(BaseModel):
    source: str        # "canlii_scc" | "canlii_bcca" | "canlii_bcsc" | "bc_laws"
    max_records: int = 500


@router.post("/jobs/trigger", summary="Trigger an ingestion job")
async def trigger_job(
    body: TriggerJobRequest,
    _: AdminAuth,
    db: AsyncSession = Depends(get_db),
) -> dict:
    valid_sources = {"canlii_scc", "canlii_bcca", "canlii_bcsc", "canlii_bcpc", "bc_laws"}
    if body.source not in valid_sources:
        raise HTTPException(status_code=400, detail=f"Unknown source. Valid: {sorted(valid_sources)}")

    # Create job record
    result = await db.execute(text("""
        INSERT INTO ingestion_jobs (source, status, started_at)
        VALUES (:source, 'queued', NOW())
        RETURNING id
    """), {"source": body.source})
    job_id = result.fetchone().id
    await db.commit()

    # Queue Celery task
    try:
        from tasks.celery_app import celery_app
        if body.source == "bc_laws":
            celery_app.send_task("tasks.ingestion.sync_bc_laws",
                                 kwargs={"max_records": body.max_records},
                                 queue="ingestion")
        else:
            jurisdiction = body.source.replace("canlii_", "")
            celery_app.send_task("tasks.ingestion.sync_canlii",
                                 kwargs={"jurisdiction": jurisdiction, "max_records": body.max_records},
                                 queue="ingestion")
    except Exception as e:
        await db.execute(text("""
            UPDATE ingestion_jobs SET status='failed', error_message=:err WHERE id=:id
        """), {"err": str(e), "id": job_id})
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to queue task: {e}")

    return {"job_id": job_id, "status": "queued"}


@router.get("/jobs/{job_id}", summary="Get a single job")
async def get_job(_: AdminAuth, job_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(
        text("SELECT * FROM ingestion_jobs WHERE id = :id"), {"id": job_id}
    )
    row = result.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row._mapping)


# ─── API key management ───────────────────────────────────────────────────────

@router.get("/api-keys", summary="List API keys")
async def list_api_keys(_: AdminAuth, db: AsyncSession = Depends(get_db)) -> list[dict]:
    result = await db.execute(text("""
        SELECT id, label, is_active, rate_limit, created_at, last_used
        FROM api_keys
        ORDER BY created_at DESC
    """))
    return [dict(r._mapping) for r in result.fetchall()]


class CreateKeyRequest(BaseModel):
    label: str
    rate_limit: int = 60


@router.post("/api-keys", summary="Create a new API key", status_code=201)
async def create_api_key(
    body: CreateKeyRequest,
    _: AdminAuth,
    db: AsyncSession = Depends(get_db),
) -> dict:
    raw_key = "bclegal_" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    result = await db.execute(text("""
        INSERT INTO api_keys (key_hash, label, rate_limit)
        VALUES (:hash, :label, :rate_limit)
        RETURNING id, created_at
    """), {"hash": key_hash, "label": body.label, "rate_limit": body.rate_limit})
    row = result.fetchone()
    await db.commit()

    # Raw key returned once — cannot be recovered later
    return {"id": row.id, "key": raw_key, "label": body.label, "created_at": row.created_at}


@router.patch("/api-keys/{key_id}", summary="Enable or disable an API key")
async def toggle_api_key(
    key_id: int,
    is_active: bool,
    _: AdminAuth,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(text("""
        UPDATE api_keys SET is_active = :active WHERE id = :id
    """), {"active": is_active, "id": key_id})
    await db.commit()
    return {"id": key_id, "is_active": is_active}


@router.delete("/api-keys/{key_id}", summary="Delete an API key", status_code=204)
async def delete_api_key(key_id: int, _: AdminAuth, db: AsyncSession = Depends(get_db)):
    await db.execute(text("DELETE FROM api_keys WHERE id = :id"), {"id": key_id})
    await db.commit()
