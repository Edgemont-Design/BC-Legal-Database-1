"""
Search service — handles both full-text (keyword) and semantic (vector) search.
"""
from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.embeddings import get_embedding


async def keyword_search_decisions(
    db: AsyncSession,
    query: str,
    jurisdiction: str | None,
    date_from: str | None,
    date_to: str | None,
    limit: int,
    offset: int,
) -> list[dict[str, Any]]:
    filters = ["to_tsvector('english', coalesce(d.style_of_cause,'') || ' ' || coalesce(d.full_text,'')) @@ plainto_tsquery('english', :query)"]
    params: dict[str, Any] = {"query": query, "limit": limit, "offset": offset}

    if jurisdiction:
        filters.append("j.code = :jurisdiction")
        params["jurisdiction"] = jurisdiction
    if date_from:
        filters.append("d.decision_date >= :date_from")
        params["date_from"] = date_from
    if date_to:
        filters.append("d.decision_date <= :date_to")
        params["date_to"] = date_to

    where = " AND ".join(filters)
    sql = text(f"""
        SELECT
            d.id, d.canlii_id, d.citation, d.style_of_cause, d.decision_date,
            d.summary, d.keywords, d.judges, d.decision_outcome,
            j.code AS jurisdiction_code, j.name AS jurisdiction_name,
            ts_rank(to_tsvector('english', coalesce(d.style_of_cause,'') || ' ' || coalesce(d.full_text,'')),
                    plainto_tsquery('english', :query)) AS rank
        FROM decisions d
        JOIN jurisdictions j ON j.id = d.jurisdiction_id
        WHERE {where}
        ORDER BY rank DESC
        LIMIT :limit OFFSET :offset
    """)
    result = await db.execute(sql, params)
    return [dict(row._mapping) for row in result.fetchall()]


async def semantic_search_decisions(
    db: AsyncSession,
    query: str,
    jurisdiction: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    embedding = await get_embedding(query)
    embedding_str = "[" + ",".join(str(v) for v in embedding) + "]"

    jurisdiction_filter = "AND j.code = :jurisdiction" if jurisdiction else ""
    params: dict[str, Any] = {"embedding": embedding_str, "limit": limit}
    if jurisdiction:
        params["jurisdiction"] = jurisdiction

    sql = text(f"""
        SELECT
            d.id, d.canlii_id, d.citation, d.style_of_cause, d.decision_date,
            d.summary, d.keywords, d.judges, d.decision_outcome,
            j.code AS jurisdiction_code, j.name AS jurisdiction_name,
            1 - (dc.embedding <=> :embedding::vector) AS similarity,
            dc.chunk_text AS matching_passage
        FROM decision_chunks dc
        JOIN decisions d ON d.id = dc.decision_id
        JOIN jurisdictions j ON j.id = d.jurisdiction_id
        WHERE dc.embedding IS NOT NULL
        {jurisdiction_filter}
        ORDER BY dc.embedding <=> :embedding::vector
        LIMIT :limit
    """)
    result = await db.execute(sql, params)
    return [dict(row._mapping) for row in result.fetchall()]


async def get_decision_by_id(db: AsyncSession, decision_id: int) -> dict[str, Any] | None:
    sql = text("""
        SELECT d.*, j.code AS jurisdiction_code, j.name AS jurisdiction_name
        FROM decisions d
        JOIN jurisdictions j ON j.id = d.jurisdiction_id
        WHERE d.id = :id
    """)
    result = await db.execute(sql, {"id": decision_id})
    row = result.fetchone()
    return dict(row._mapping) if row else None


async def search_statutes(
    db: AsyncSession,
    query: str,
    jurisdiction: str | None,
    limit: int,
    offset: int,
) -> list[dict[str, Any]]:
    filters = ["to_tsvector('english', coalesce(s.short_title,'') || ' ' || coalesce(s.full_text,'')) @@ plainto_tsquery('english', :query)"]
    params: dict[str, Any] = {"query": query, "limit": limit, "offset": offset}

    if jurisdiction:
        filters.append("s.jurisdiction = :jurisdiction")
        params["jurisdiction"] = jurisdiction.upper()

    where = " AND ".join(filters)
    sql = text(f"""
        SELECT s.id, s.jurisdiction, s.statute_type, s.short_title, s.long_title,
               s.chapter, s.current_to_date, s.url_official
        FROM statutes s
        WHERE {where}
        ORDER BY ts_rank(to_tsvector('english', coalesce(s.short_title,'') || ' ' || coalesce(s.full_text,'')),
                         plainto_tsquery('english', :query)) DESC
        LIMIT :limit OFFSET :offset
    """)
    result = await db.execute(sql, params)
    return [dict(row._mapping) for row in result.fetchall()]
