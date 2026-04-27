from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db

router = APIRouter(prefix="/jurisdictions", tags=["jurisdictions"])


@router.get("/", summary="List all indexed jurisdictions")
async def list_jurisdictions(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("""
        SELECT j.id, j.code, j.name, j.level, COUNT(d.id) AS decision_count
        FROM jurisdictions j
        LEFT JOIN decisions d ON d.jurisdiction_id = j.id
        GROUP BY j.id
        ORDER BY j.id
    """))
    return [dict(row._mapping) for row in result.fetchall()]
