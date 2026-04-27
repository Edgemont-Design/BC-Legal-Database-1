"""
BC Laws ingester.

BC Laws (bclaws.gov.bc.ca) provides a public REST API for accessing BC statutes
and regulations as XML/HTML. No API key required.

API docs: https://www.bclaws.gov.bc.ca/civix/content/complete/statreg/

Usage:
    python bc_laws_ingester.py --type act --max 200
    python bc_laws_ingester.py --type regulation --max 500
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from xml.etree import ElementTree as ET

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from tenacity import retry, stop_after_attempt, wait_exponential

load_dotenv()

BCLAWS_BASE = "https://www.bclaws.gov.bc.ca/civix/content"
DATABASE_URL = (
    f"postgresql+asyncpg://{os.getenv('POSTGRES_USER','bc_legal_user')}:"
    f"{os.getenv('POSTGRES_PASSWORD','changeme')}@"
    f"{os.getenv('POSTGRES_HOST','localhost')}:"
    f"{os.getenv('POSTGRES_PORT','5432')}/"
    f"{os.getenv('POSTGRES_DB','bc_legal')}"
)


@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=2, max=30))
async def get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    r = await client.get(url, timeout=30)
    r.raise_for_status()
    return r


async def list_acts(client: httpx.AsyncClient) -> list[dict]:
    """Fetch the index of all BC Acts from the bclaws CIVIX API."""
    r = await get(client, f"{BCLAWS_BASE}/complete/statreg/?content-type=application/json")
    data = r.json()
    documents = data.get("civixDocumentResponse", {}).get("documents", {}).get("document", [])
    if isinstance(documents, dict):
        documents = [documents]
    return documents


def strip_html(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    return soup.get_text(separator="\n", strip=True)


async def fetch_act_text(client: httpx.AsyncClient, doc_id: str) -> str | None:
    try:
        r = await get(client, f"{BCLAWS_BASE}/complete/statreg/{doc_id}/xml")
        root = ET.fromstring(r.content)
        return " ".join(root.itertext())
    except Exception:
        try:
            r = await get(client, f"{BCLAWS_BASE}/complete/statreg/{doc_id}/html")
            return strip_html(r.text)
        except Exception:
            return None


async def upsert_statute(db: AsyncSession, doc: dict, full_text: str | None) -> int | None:
    title = doc.get("CIVIX_DOCUMENT_TITLE", "").strip()
    if not title:
        return None

    chapter = doc.get("CIVIX_DOCUMENT_ID", "")
    url = f"https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/{chapter}"

    result = await db.execute(
        text("""
            INSERT INTO statutes
                (jurisdiction, statute_type, short_title, chapter, url_official, full_text)
            VALUES
                ('BC', 'act', :title, :chapter, :url, :full_text)
            ON CONFLICT DO NOTHING
            RETURNING id
        """),
        {"title": title, "chapter": chapter, "url": url, "full_text": full_text},
    )
    row = result.fetchone()
    return row.id if row else None


async def run_ingestion(statute_type: str, max_records: int):
    engine = create_async_engine(DATABASE_URL, echo=False)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with httpx.AsyncClient() as client:
        async with Session() as db:
            print("Fetching BC Laws index...")
            docs = await list_acts(client)
            print(f"Found {len(docs)} documents in index")

            saved = 0
            for doc in docs[:max_records]:
                doc_id = doc.get("CIVIX_DOCUMENT_ID", "")
                title = doc.get("CIVIX_DOCUMENT_TITLE", "unknown")
                print(f"  Fetching: {title} ({doc_id})")

                full_text = await fetch_act_text(client, doc_id)
                statute_id = await upsert_statute(db, doc, full_text)
                if statute_id:
                    saved += 1

                if saved % 10 == 0:
                    await db.commit()

            await db.commit()
            print(f"Done. Saved {saved} statutes.")

    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest BC statutes from bclaws.gov.bc.ca")
    parser.add_argument("--type", default="act", choices=["act", "regulation"])
    parser.add_argument("--max", type=int, default=200, dest="max_records")
    args = parser.parse_args()
    asyncio.run(run_ingestion(args.type, args.max_records))
