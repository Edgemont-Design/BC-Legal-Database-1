from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.search import (
    get_decision_by_id,
    keyword_search_decisions,
    semantic_search_decisions,
)

router = APIRouter(prefix="/decisions", tags=["decisions"])


class DecisionSummary(BaseModel):
    id: int
    canlii_id: str | None
    citation: str
    style_of_cause: str
    decision_date: str | None
    jurisdiction_code: str
    jurisdiction_name: str
    summary: str | None
    keywords: list[str] | None
    judges: list[str] | None
    decision_outcome: str | None

    model_config = {"from_attributes": True}


class SearchResult(BaseModel):
    total_returned: int
    results: list[dict]


@router.get("/search", response_model=SearchResult, summary="Keyword search decisions")
async def search_decisions(
    q: Annotated[str, Query(description="Search query", min_length=2)],
    jurisdiction: Annotated[str | None, Query(description="Jurisdiction code e.g. scc, bcca, bcsc")] = None,
    date_from: Annotated[str | None, Query(description="ISO date YYYY-MM-DD")] = None,
    date_to: Annotated[str | None, Query(description="ISO date YYYY-MM-DD")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
):
    """
    Full-text keyword search across all indexed decisions.
    Supports filtering by jurisdiction, date range, and pagination.
    """
    results = await keyword_search_decisions(db, q, jurisdiction, date_from, date_to, limit, offset)
    return SearchResult(total_returned=len(results), results=results)


@router.get("/semantic-search", response_model=SearchResult, summary="Semantic / AI search decisions")
async def semantic_search(
    q: Annotated[str, Query(description="Natural language query", min_length=5)],
    jurisdiction: Annotated[str | None, Query(description="Jurisdiction code")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    db: AsyncSession = Depends(get_db),
):
    """
    Vector similarity search — finds decisions that are conceptually related
    to the query even when exact keywords don't match. Ideal for AI agents.
    """
    results = await semantic_search_decisions(db, q, jurisdiction, limit)
    return SearchResult(total_returned=len(results), results=results)


@router.get("/{decision_id}", summary="Get a single decision by ID")
async def get_decision(decision_id: int, db: AsyncSession = Depends(get_db)):
    """Retrieve the full text and metadata of a single decision."""
    decision = await get_decision_by_id(db, decision_id)
    if not decision:
        raise HTTPException(status_code=404, detail="Decision not found")
    return decision
