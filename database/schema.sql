-- BC Legal Database — PostgreSQL schema
-- Requires: pgvector extension

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- trigram index for fuzzy text search

-- ─────────────────────────────────────────────────────────────────────────────
-- Reference tables
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE jurisdictions (
    id          SERIAL PRIMARY KEY,
    code        VARCHAR(10)  NOT NULL UNIQUE,  -- e.g. "bcca", "bcsc", "scc"
    name        VARCHAR(255) NOT NULL,
    level       VARCHAR(50)  NOT NULL          -- "supreme", "appeal", "provincial"
);

INSERT INTO jurisdictions (code, name, level) VALUES
    ('scc',    'Supreme Court of Canada',               'supreme'),
    ('bcca',   'British Columbia Court of Appeal',      'appeal'),
    ('bcsc',   'British Columbia Supreme Court',        'superior'),
    ('bcpc',   'British Columbia Provincial Court',     'provincial'),
    ('bcsc-f', 'BC Supreme Court — Family Division',   'superior');

-- ─────────────────────────────────────────────────────────────────────────────
-- Core: decisions (case law)
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE decisions (
    id                  BIGSERIAL PRIMARY KEY,
    canlii_id           VARCHAR(100) UNIQUE,           -- e.g. "2024scc12"
    jurisdiction_id     INT NOT NULL REFERENCES jurisdictions(id),
    citation            VARCHAR(500) NOT NULL,          -- neutral citation
    style_of_cause      TEXT NOT NULL,                 -- case name
    decision_date       DATE,
    docket_number       VARCHAR(100),
    language            VARCHAR(5)   DEFAULT 'en',
    url_canlii          TEXT,
    url_official        TEXT,
    full_text           TEXT,                          -- raw text of decision
    summary             TEXT,                          -- AI-generated or official
    keywords            TEXT[],                        -- tag array
    statutes_considered TEXT[],                        -- statutes cited
    cases_cited         TEXT[],                        -- neutral citations of cited cases
    judges              TEXT[],                        -- names of judges
    decision_outcome    VARCHAR(100),                  -- "allowed", "dismissed", etc.
    indexed_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_decisions_jurisdiction ON decisions(jurisdiction_id);
CREATE INDEX idx_decisions_date         ON decisions(decision_date DESC);
CREATE INDEX idx_decisions_keywords     ON decisions USING GIN(keywords);
CREATE INDEX idx_decisions_statutes     ON decisions USING GIN(statutes_considered);
CREATE INDEX idx_decisions_cases_cited  ON decisions USING GIN(cases_cited);
-- Full-text search index
CREATE INDEX idx_decisions_fts ON decisions
    USING GIN(to_tsvector('english', coalesce(style_of_cause,'') || ' ' || coalesce(full_text,'')));
-- Trigram index for partial citation matching
CREATE INDEX idx_decisions_citation_trgm ON decisions USING GIN(citation gin_trgm_ops);

-- ─────────────────────────────────────────────────────────────────────────────
-- Vector embeddings (semantic search)
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE decision_chunks (
    id              BIGSERIAL PRIMARY KEY,
    decision_id     BIGINT NOT NULL REFERENCES decisions(id) ON DELETE CASCADE,
    chunk_index     INT    NOT NULL,           -- ordering within the decision
    chunk_text      TEXT   NOT NULL,
    embedding       vector(1536),              -- OpenAI text-embedding-3-small dim
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- HNSW index for fast approximate nearest-neighbour search
CREATE INDEX idx_chunks_embedding ON decision_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX idx_chunks_decision ON decision_chunks(decision_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- Statutes & regulations
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE statutes (
    id              BIGSERIAL PRIMARY KEY,
    jurisdiction    VARCHAR(20) NOT NULL,      -- "BC" | "CA" (federal)
    statute_type    VARCHAR(20) NOT NULL,      -- "act" | "regulation"
    short_title     TEXT NOT NULL,
    long_title      TEXT,
    chapter         VARCHAR(50),               -- e.g. "RSBC 1996 c 68"
    current_to_date DATE,
    url_official    TEXT,
    full_text       TEXT,
    indexed_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_statutes_jurisdiction ON statutes(jurisdiction);
CREATE INDEX idx_statutes_fts ON statutes
    USING GIN(to_tsvector('english', coalesce(short_title,'') || ' ' || coalesce(full_text,'')));
CREATE INDEX idx_statutes_title_trgm ON statutes USING GIN(short_title gin_trgm_ops);

CREATE TABLE statute_chunks (
    id          BIGSERIAL PRIMARY KEY,
    statute_id  BIGINT NOT NULL REFERENCES statutes(id) ON DELETE CASCADE,
    section_ref VARCHAR(100),                  -- e.g. "s. 12(3)(a)"
    chunk_text  TEXT NOT NULL,
    embedding   vector(1536),
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_statute_chunks_embedding ON statute_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- ─────────────────────────────────────────────────────────────────────────────
-- Ingestion job tracking
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE ingestion_jobs (
    id              BIGSERIAL PRIMARY KEY,
    source          VARCHAR(50) NOT NULL,      -- "canlii", "bc_laws", "scc_site"
    status          VARCHAR(20) DEFAULT 'pending',
    records_fetched INT        DEFAULT 0,
    records_indexed INT        DEFAULT 0,
    error_message   TEXT,
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─────────────────────────────────────────────────────────────────────────────
-- API key management (for external AI agent access)
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE api_keys (
    id          BIGSERIAL PRIMARY KEY,
    key_hash    VARCHAR(64) NOT NULL UNIQUE,   -- SHA-256 of the actual key
    label       VARCHAR(255),
    is_active   BOOLEAN DEFAULT TRUE,
    rate_limit  INT DEFAULT 60,                -- requests per minute
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    last_used   TIMESTAMPTZ
);
