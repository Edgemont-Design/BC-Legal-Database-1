# BC Legal Database

A searchable database of Supreme Court of Canada and BC jurisdiction decisions, statutes, and regulations — built for access by AI agents, chatbots, and legal researchers.

## What this is

- **Full-text search** across SCC, BCCA, BCSC, and BCPC decisions
- **Semantic / vector search** — find conceptually related cases using natural language
- **Statute search** — BC and federal acts and regulations
- **REST API** with auto-generated OpenAPI spec (machine-readable for any AI agent)
- **MCP server** — lets Claude and other MCP-compatible AI tools call the database as native tools
- Self-hosted on **Hostinger VPS**

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Hostinger VPS                        │
│                                                             │
│  ┌──────────────┐   ┌──────────────┐   ┌───────────────┐  │
│  │  FastAPI     │   │ PostgreSQL   │   │  MCP Server   │  │
│  │  REST API    │──▶│ + pgvector   │   │  (Node.js)    │  │
│  │  :8000       │   │  :5432       │   │  :3000        │  │
│  └──────────────┘   └──────────────┘   └───────────────┘  │
│         ▲                  ▲                   │            │
│         │                  │                   ▼            │
│  ┌──────────────┐   ┌──────────────┐   ┌───────────────┐  │
│  │  Celery      │   │  Redis       │   │  AI Agents /  │  │
│  │  Workers     │──▶│  :6379       │   │  Claude       │  │
│  │  (ingestion) │   │  (queue)     │   │  Chatbots     │  │
│  └──────────────┘   └──────────────┘   └───────────────┘  │
│         ▲                                                   │
│  ┌──────────────────────────────────────┐                  │
│  │  Ingestion scripts                   │                  │
│  │  canlii_ingester.py (CanLII API)     │                  │
│  │  bc_laws_ingester.py (bclaws.ca API) │                  │
│  └──────────────────────────────────────┘                  │
│                                                             │
│  Nginx (reverse proxy, TLS)                                 │
└─────────────────────────────────────────────────────────────┘
```

### Data sources

| Source | Content | Access |
|---|---|---|
| [CanLII API](https://api.canlii.org/) | SCC, BCCA, BCSC, BCPC decisions | Free API key (request on site) |
| [BC Laws](https://www.bclaws.gov.bc.ca/) | BC Acts & Regulations | Public REST API, no key needed |
| [Federal Laws](https://laws-lois.justice.gc.ca/) | Federal statutes | Public, XML download |

---

## Project structure

```
├── api/                  FastAPI application
│   ├── main.py           App entry point, middleware
│   ├── config.py         Settings (from env vars)
│   ├── database.py       SQLAlchemy async engine
│   ├── models/           ORM models (decisions, statutes)
│   ├── routers/          API routes (decisions, statutes, jurisdictions)
│   ├── services/         Search logic, embedding service
│   ├── tasks/            Celery tasks (ingestion, embedding)
│   ├── requirements.txt
│   └── Dockerfile
├── ingestion/            Standalone ingestion scripts
│   ├── canlii_ingester.py
│   └── bc_laws_ingester.py
├── mcp-server/           MCP server for AI agent access
│   ├── server.js
│   └── package.json
├── database/
│   └── schema.sql        PostgreSQL schema (run once on fresh DB)
├── docker-compose.yml    Local development stack
└── .env.example          Environment variable template
```

---

## Quick start (local development)

### Prerequisites
- Docker & Docker Compose
- An OpenAI API key (for embeddings) — or set `EMBEDDING_PROVIDER=cohere`
- A CanLII API key — request free at https://api.canlii.org/

### 1. Configure environment

```bash
cp .env.example .env
# Edit .env — set OPENAI_API_KEY and CANLII_API_KEY at minimum
```

### 2. Start the stack

```bash
docker compose up -d
```

This starts:
- PostgreSQL with pgvector (auto-runs `database/schema.sql`)
- Redis
- FastAPI server at http://localhost:8000
- Celery worker
- MCP server at http://localhost:3000

### 3. Verify

```bash
curl http://localhost:8000/health
# {"status": "ok"}

# API docs (OpenAPI UI)
open http://localhost:8000/docs
```

### 4. Run initial data ingestion

```bash
# Ingest last 500 SCC decisions
docker compose exec worker python /app/../ingestion/canlii_ingester.py --jurisdiction scc --max 500

# Ingest BCCA decisions
docker compose exec worker python /app/../ingestion/canlii_ingester.py --jurisdiction bcca --max 1000

# Ingest BC statutes
docker compose exec worker python /app/../ingestion/bc_laws_ingester.py --max 200
```

### 5. Generate embeddings (for semantic search)

After ingestion, trigger embedding generation via Celery:
```bash
docker compose exec worker celery -A tasks.celery_app call tasks.ingestion.sync_canlii
```

---

## API reference

Base URL: `http://your-domain.com/v1`

| Endpoint | Method | Description |
|---|---|---|
| `/v1/decisions/search` | GET | Keyword search decisions |
| `/v1/decisions/semantic-search` | GET | Vector/semantic search |
| `/v1/decisions/{id}` | GET | Get full decision |
| `/v1/statutes/search` | GET | Search statutes |
| `/v1/jurisdictions/` | GET | List courts with counts |

Full interactive docs at `/docs` — AI agents can read the OpenAPI spec at `/openapi.json`.

### Example: keyword search

```bash
curl "http://localhost:8000/v1/decisions/search?q=wrongful+dismissal&jurisdiction=bcsc&limit=5"
```

### Example: semantic search

```bash
curl "http://localhost:8000/v1/decisions/semantic-search?q=employer+duty+to+accommodate+disability&limit=5"
```

---

## MCP server (for Claude / AI agents)

The MCP server exposes 5 tools:

| Tool | Description |
|---|---|
| `search_caselaw` | Keyword search with filters |
| `semantic_search` | Natural language / AI search |
| `get_decision` | Full decision retrieval |
| `search_statutes` | Statute search |
| `list_jurisdictions` | Available courts |

### Connect to Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "bc-legal": {
      "command": "node",
      "args": ["/path/to/bc-legal-database/mcp-server/server.js"],
      "env": {
        "API_BASE_URL": "http://localhost:8000"
      }
    }
  }
}
```

---

## Hostinger VPS deployment

### Recommended plan
- **KVM2** or higher (2 vCPU, 8 GB RAM minimum for pgvector + embeddings)
- Ubuntu 22.04 LTS

### Steps

```bash
# 1. SSH into your VPS
ssh root@your-vps-ip

# 2. Install Docker
curl -fsSL https://get.docker.com | sh

# 3. Clone the repo
git clone https://github.com/your-org/bc-legal-database.git
cd bc-legal-database

# 4. Configure environment
cp .env.example .env
nano .env   # set all keys, change passwords

# 5. Start with production overrides
docker compose -f docker-compose.yml up -d

# 6. Set up Nginx reverse proxy + TLS (Certbot)
apt install nginx certbot python3-certbot-nginx
certbot --nginx -d your-domain.com
```

### Nginx config (example)

```nginx
server {
    server_name your-domain.com;

    location /v1/ {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location /docs {
        proxy_pass http://localhost:8000/docs;
    }
}
```

---

## Phased build plan

| Phase | Work | Est. time |
|---|---|---|
| 1 (done) | Project scaffold, DB schema, API, ingestion scripts, MCP server | Day 1 |
| 2 | Run initial CanLII + BC Laws ingestion, verify search | Day 2 |
| 3 | Embedding pipeline — embed all indexed decisions | Day 3–4 |
| 4 | Deploy to Hostinger VPS, set up Nginx + TLS | Day 5 |
| 5 | Connect MCP server to Claude Desktop, test agent queries | Day 6 |
| 6 | Optional: simple web frontend for human browsing | Week 2 |
| 7 | Automated daily sync via Celery Beat | Week 2 |

---

## Legal / data notes

- CanLII decisions are freely available for non-commercial research use — review their [terms of use](https://www.canlii.org/en/info/terms.html)
- BC Laws content is Crown copyright — permitted for non-commercial use under the [Queen's Printer licence](https://www.bclaws.gov.bc.ca/civix/content/complete/statreg/)
- For commercial deployment, review licensing requirements for both sources
