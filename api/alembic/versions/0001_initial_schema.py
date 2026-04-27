"""Initial schema

Revision ID: 0001
Revises:
Create Date: 2026-04-27

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "jurisdictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(10), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("level", sa.String(50), nullable=False),
    )
    op.execute("""
        INSERT INTO jurisdictions (code, name, level) VALUES
            ('scc',    'Supreme Court of Canada',               'supreme'),
            ('bcca',   'British Columbia Court of Appeal',      'appeal'),
            ('bcsc',   'British Columbia Supreme Court',        'superior'),
            ('bcpc',   'British Columbia Provincial Court',     'provincial'),
            ('bcsc-f', 'BC Supreme Court — Family Division',   'superior')
    """)

    op.create_table(
        "decisions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("canlii_id", sa.String(100), unique=True),
        sa.Column("jurisdiction_id", sa.Integer(), sa.ForeignKey("jurisdictions.id"), nullable=False),
        sa.Column("citation", sa.String(500), nullable=False),
        sa.Column("style_of_cause", sa.Text(), nullable=False),
        sa.Column("decision_date", sa.Date()),
        sa.Column("docket_number", sa.String(100)),
        sa.Column("language", sa.String(5), server_default="en"),
        sa.Column("url_canlii", sa.Text()),
        sa.Column("url_official", sa.Text()),
        sa.Column("full_text", sa.Text()),
        sa.Column("summary", sa.Text()),
        sa.Column("keywords", postgresql.ARRAY(sa.Text())),
        sa.Column("statutes_considered", postgresql.ARRAY(sa.Text())),
        sa.Column("cases_cited", postgresql.ARRAY(sa.Text())),
        sa.Column("judges", postgresql.ARRAY(sa.Text())),
        sa.Column("decision_outcome", sa.String(100)),
        sa.Column("indexed_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_decisions_jurisdiction", "decisions", ["jurisdiction_id"])
    op.create_index("idx_decisions_date", "decisions", [sa.text("decision_date DESC")])
    op.execute("""
        CREATE INDEX idx_decisions_fts ON decisions
        USING GIN(to_tsvector('english',
            coalesce(style_of_cause,'') || ' ' || coalesce(full_text,'')))
    """)
    op.execute("CREATE INDEX idx_decisions_citation_trgm ON decisions USING GIN(citation gin_trgm_ops)")
    op.execute("CREATE INDEX idx_decisions_keywords ON decisions USING GIN(keywords)")
    op.execute("CREATE INDEX idx_decisions_statutes ON decisions USING GIN(statutes_considered)")

    op.create_table(
        "decision_chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("decision_id", sa.BigInteger(), sa.ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", sa.Text()),  # stored as vector type via raw SQL below
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    # Convert embedding column to vector type after table creation
    op.execute("ALTER TABLE decision_chunks ALTER COLUMN embedding TYPE vector(1536) USING NULL")
    op.execute("""
        CREATE INDEX idx_chunks_embedding ON decision_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    op.create_index("idx_chunks_decision", "decision_chunks", ["decision_id"])

    op.create_table(
        "statutes",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("jurisdiction", sa.String(20), nullable=False),
        sa.Column("statute_type", sa.String(20), nullable=False),
        sa.Column("short_title", sa.Text(), nullable=False),
        sa.Column("long_title", sa.Text()),
        sa.Column("chapter", sa.String(50)),
        sa.Column("current_to_date", sa.Date()),
        sa.Column("url_official", sa.Text()),
        sa.Column("full_text", sa.Text()),
        sa.Column("indexed_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.execute("""
        CREATE INDEX idx_statutes_fts ON statutes
        USING GIN(to_tsvector('english',
            coalesce(short_title,'') || ' ' || coalesce(full_text,'')))
    """)
    op.execute("CREATE INDEX idx_statutes_title_trgm ON statutes USING GIN(short_title gin_trgm_ops)")

    op.create_table(
        "statute_chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("statute_id", sa.BigInteger(), sa.ForeignKey("statutes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_ref", sa.String(100)),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", sa.Text()),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.execute("ALTER TABLE statute_chunks ALTER COLUMN embedding TYPE vector(1536) USING NULL")
    op.execute("""
        CREATE INDEX idx_statute_chunks_embedding ON statute_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("records_fetched", sa.Integer(), server_default="0"),
        sa.Column("records_indexed", sa.Integer(), server_default="0"),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "api_keys",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("label", sa.String(255)),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("rate_limit", sa.Integer(), server_default="60"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("last_used", sa.TIMESTAMP(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("api_keys")
    op.drop_table("ingestion_jobs")
    op.drop_table("statute_chunks")
    op.drop_table("statutes")
    op.drop_table("decision_chunks")
    op.drop_table("decisions")
    op.drop_table("jurisdictions")
