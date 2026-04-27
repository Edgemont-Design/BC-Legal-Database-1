"""
CanLII API ingester.

CanLII offers a public REST API — request a key at https://api.canlii.org/
This script pages through decisions for target jurisdictions and upserts them
into the local database.

Usage:
    python canlii_ingester.py --jurisdiction bcca --max 500
    python canlii_ingester.py --jurisdiction scc --max 2000
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import date

import httpx
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from tenacity import retry, stop_after_attempt, wait_exponential

load_dotenv()

CANLII_BASE = "https://api.canlii.org/v1"
API_KEY = os.getenv("CANLII_API_KEY", "")

# Map our internal jurisdiction codes to CanLII's database IDs
JURISDICTION_MAP = {
    "scc":  ("en", "csc-scc"),
    "bcca": ("en", "bcca"),
    "bcsc": ("en", "bcsc"),
    "bcpc": ("en", "bcpc"),
}

DATABASE_URL = (
    f"postgresql+asyncpg://{os.getenv('POSTGRES_USER','bc_legal_user')}:"
    f"{os.getenv('POSTGRES_PASSWORD','changeme')}@"
    f"{os.getenv('POSTGRES_HOST','localhost')}:"
    f"{os.getenv('POSTGRES_PORT','5432')}/"
    f"{os.getenv('POSTGRES_DB','bc_legal')}"
)


@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=2, max=30))
async def fetch_json(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    params["api_key"] = API_KEY
    r = await client.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


async def get_or_create_jurisdiction_id(db: AsyncSession, code: str) -> int:
    result = await db.execute(
        text("SELECT id FROM jurisdictions WHERE code = :code"),
        {"code": code},
    )
    row = result.fetchone()
    if row:
        return row.id
    raise ValueError(f"Jurisdiction '{code}' not found in DB — run schema.sql first")


async def upsert_decision(db: AsyncSession, jurisdiction_id: int, data: dict) -> int | None:
    canlii_id = data.get("caseId", {}).get("en") or data.get("databaseId")
    if not canlii_id:
        return None

    citation = data.get("citation", "")
    style_of_cause = data.get("title", "") or data.get("style_of_cause", "")
    decision_date_raw = data.get("decisionDate") or data.get("decision_date")
    decision_date = decision_date_raw[:10] if decision_date_raw else None

    result = await db.execute(
        text("""
            INSERT INTO decisions
                (canlii_id, jurisdiction_id, citation, style_of_cause, decision_date, url_canlii)
            VALUES
                (:canlii_id, :jid, :citation, :style_of_cause, :decision_date, :url)
            ON CONFLICT (canlii_id) DO UPDATE SET
                citation       = EXCLUDED.citation,
                style_of_cause = EXCLUDED.style_of_cause,
                decision_date  = EXCLUDED.decision_date,
                updated_at     = NOW()
            RETURNING id
        """),
        {
            "canlii_id": canlii_id,
            "jid": jurisdiction_id,
            "citation": citation,
            "style_of_cause": style_of_cause,
            "decision_date": decision_date,
            "url": f"https://www.canlii.org/en/{data.get('databaseId','')}/{canlii_id}/",
        },
    )
    row = result.fetchone()
    return row.id if row else None


async def fetch_full_text(client: httpx.AsyncClient, lang: str, db_id: str, case_id: str) -> str | None:
    """Fetch the full HTML text of a decision and strip to plain text."""
    try:
        url = f"{CANLII_BASE}/caseBrowse/{lang}/{db_id}/{case_id}/"
        data = await fetch_json(client, url, {})
        return data.get("content")
    except Exception:
        return None


async def run_ingestion(jurisdiction_code: str, max_records: int):
    if jurisdiction_code not in JURISDICTION_MAP:
        print(f"Unknown jurisdiction: {jurisdiction_code}. Options: {list(JURISDICTION_MAP)}")
        sys.exit(1)

    lang, canlii_db = JURISDICTION_MAP[jurisdiction_code]
    engine = create_async_engine(DATABASE_URL, echo=False)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with httpx.AsyncClient() as client:
        async with Session() as db:
            jid = await get_or_create_jurisdiction_id(db, jurisdiction_code)
            offset = 0
            batch_size = 100
            total_saved = 0

            print(f"Ingesting {jurisdiction_code} ({canlii_db}) — target: {max_records} records")

            while total_saved < max_records:
                data = await fetch_json(
                    client,
                    f"{CANLII_BASE}/caseBrowse/{lang}/{canlii_db}/",
                    {"offset": offset, "resultCount": min(batch_size, max_records - total_saved)},
                )
                cases = data.get("cases", [])
                if not cases:
                    print("No more cases returned — done.")
                    break

                for case in cases:
                    decision_id = await upsert_decision(db, jid, case)
                    if decision_id:
                        total_saved += 1

                await db.commit()
                print(f"  Saved {total_saved} records so far (offset={offset})")
                offset += batch_size

            print(f"Done. Total saved: {total_saved}")

    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest decisions from CanLII API")
    parser.add_argument("--jurisdiction", required=True, choices=list(JURISDICTION_MAP))
    parser.add_argument("--max", type=int, default=500, dest="max_records")
    args = parser.parse_args()
    asyncio.run(run_ingestion(args.jurisdiction, args.max_records))
