from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.search import search_statutes

router = APIRouter(prefix="/statutes", tags=["statutes"])


@router.get("/search", summary="Search statutes and regulations")
async def search(
    q: Annotated[str, Query(description="Search query", min_length=2)],
    jurisdiction: Annotated[str | None, Query(description="BC or CA")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
):
    """
    Full-text search across BC statutes and federal statutes (as indexed).
    """
    results = await search_statutes(db, q, jurisdiction, limit, offset)
    return {"total_returned": len(results), "results": results}
