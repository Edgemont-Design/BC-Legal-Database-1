"""
Celery task: generate and store embeddings for a decision or statute.
Called after a document is ingested.
"""
import asyncio

from sqlalchemy import text

from database import SessionLocal
from services.embeddings import embed_document_chunks
from tasks.celery_app import celery_app


@celery_app.task(name="tasks.embed.embed_decision", bind=True, max_retries=3)
def embed_decision(self, decision_id: int):
    asyncio.run(_embed_decision(decision_id))


async def _embed_decision(decision_id: int):
    async with SessionLocal() as db:
        row = await db.execute(
            text("SELECT full_text FROM decisions WHERE id = :id"),
            {"id": decision_id},
        )
        decision = row.fetchone()
        if not decision or not decision.full_text:
            return

        await db.execute(
            text("DELETE FROM decision_chunks WHERE decision_id = :id"),
            {"id": decision_id},
        )

        chunks = await embed_document_chunks(decision.full_text)
        for idx, chunk_text, embedding in chunks:
            await db.execute(
                text("""
                    INSERT INTO decision_chunks (decision_id, chunk_index, chunk_text, embedding)
                    VALUES (:decision_id, :idx, :chunk_text, :embedding)
                """),
                {
                    "decision_id": decision_id,
                    "idx": idx,
                    "chunk_text": chunk_text,
                    "embedding": "[" + ",".join(str(v) for v in embedding) + "]",
                },
            )
        await db.commit()


@celery_app.task(name="tasks.embed.embed_statute", bind=True, max_retries=3)
def embed_statute(self, statute_id: int):
    asyncio.run(_embed_statute(statute_id))


async def _embed_statute(statute_id: int):
    async with SessionLocal() as db:
        row = await db.execute(
            text("SELECT full_text FROM statutes WHERE id = :id"),
            {"id": statute_id},
        )
        statute = row.fetchone()
        if not statute or not statute.full_text:
            return

        await db.execute(
            text("DELETE FROM statute_chunks WHERE statute_id = :id"),
            {"id": statute_id},
        )

        chunks = await embed_document_chunks(statute.full_text)
        for idx, chunk_text, embedding in chunks:
            await db.execute(
                text("""
                    INSERT INTO statute_chunks (statute_id, section_ref, chunk_text, embedding)
                    VALUES (:statute_id, :section_ref, :chunk_text, :embedding)
                """),
                {
                    "statute_id": statute_id,
                    "section_ref": f"chunk_{idx}",
                    "chunk_text": chunk_text,
                    "embedding": "[" + ",".join(str(v) for v in embedding) + "]",
                },
            )
        await db.commit()
