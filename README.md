# ContractSense

**AI-powered contract review agent for legal & compliance teams.**

> AI Agent Olympics Hackathon — Vultr Challenge

ContractSense is a web-based agentic AI that analyzes enterprise contracts (NDA, Service Agreements, Employment Contracts) for risky clauses, missing mandatory obligations, and EU regulatory compliance. It reasons across multiple steps using a LangGraph agent, cross-references EU regulations via EUR-Lex, and produces a structured risk report with actionable recommendations.

---

## Architecture

```
Vultr VM (Docker Compose)
├── Nginx          — reverse proxy + SSL (Let's Encrypt)
├── FastAPI        — REST API + LangGraph agent backend
├── Qdrant         — vector DB (contracts + regulations, port 6333)
├── PostgreSQL     — contract metadata + analysis history
└── Streamlit      — web frontend (port 8501)

External services:
├── Vultr Serverless Inference  — Llama 3.x LLM
├── EUR-Lex REST API            — EU regulation texts
└── sentence-transformers       — local embedding model (fallback)
```

### LangGraph Agent Flow

```
ingest → extract_clauses → regulation_check → gap_check → generate_report
```

Each node is a distinct reasoning step. The agent uses MCP-style `@tool` functions to search the contract, query the regulations knowledge base, and call EUR-Lex live.

---

## Quick Start (Local)

### Prerequisites
- Docker + Docker Compose
- A Vultr API key (or any OpenAI-compatible endpoint for the LLM)

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_ORG/contractsense.git
cd contractsense
cp .env.example .env
# Edit .env — at minimum set VULTR_API_KEY and POSTGRES_PASSWORD
```

### 2. Start services

```bash
docker-compose up -d
```

### 3. Seed EU regulations into Qdrant

```bash
docker-compose exec api python scripts/seed_regulations.py
```

### 4. Open the app

- Frontend: http://localhost:8501
- API docs: http://localhost:8000/docs
- Qdrant dashboard: http://localhost:6333/dashboard

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/health` | Health check |
| `POST` | `/api/contracts/upload` | Upload PDF/DOCX + contract type |
| `POST` | `/api/contracts/{id}/analyze` | Trigger LangGraph analysis |
| `GET`  | `/api/contracts/{id}/report` | Get structured JSON report |
| `POST` | `/api/contracts/{id}/chat` | SSE streaming Q&A |
| `GET`  | `/api/contracts/` | List all contracts |

### Example: Upload + Analyze

```bash
# Upload
curl -X POST http://localhost:8000/api/contracts/upload \
  -F "file=@contract.pdf" \
  -F "contract_type=ServiceAgreement"
# → {"contract_id": "abc-123", "status": "uploaded"}

# Trigger analysis
curl -X POST http://localhost:8000/api/contracts/abc-123/analyze

# Poll for report
curl http://localhost:8000/api/contracts/abc-123/report
```

---

## Deployment on Vultr

```bash
# 1. Provision Ubuntu 22.04 VM (4 vCPU / 8 GB RAM minimum)
# 2. Install Docker + Compose
curl -fsSL https://get.docker.com | sh
sudo apt-get install -y docker-compose-plugin

# 3. Clone repo on server, configure .env
# 4. Get SSL certificate (replace YOUR_DOMAIN)
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d YOUR_DOMAIN

# 5. Update infra/nginx.conf with your domain
# 6. Start
docker-compose up -d

# 7. Seed regulations
docker-compose exec api python scripts/seed_regulations.py
```

---

## Project Structure

```
contractsense/
├── backend/
│   ├── main.py                  # FastAPI entrypoint
│   ├── config.py                # Settings (pydantic-settings)
│   ├── agent/
│   │   ├── graph.py             # LangGraph StateGraph
│   │   ├── state.py             # TypedDict agent state
│   │   ├── tools.py             # MCP-style @tool functions
│   │   └── prompts.py           # LLM prompts
│   ├── ingestion/
│   │   ├── parser.py            # PDF + DOCX parser
│   │   ├── chunker.py           # Clause-aware chunking
│   │   ├── embedder.py          # Embedding wrapper
│   │   └── vector_store.py      # Qdrant wrapper
│   ├── regulations/
│   │   └── eurlex_fetcher.py    # EUR-Lex API client
│   ├── models/
│   │   ├── contract.py          # SQLAlchemy models
│   │   └── report.py            # Pydantic report schema
│   └── api/
│       ├── contracts.py         # Contract routes
│       ├── chat.py              # SSE chat endpoint
│       └── deps.py              # DB dependency injection
├── frontend/
│   └── app.py                   # Streamlit app
├── scripts/
│   └── seed_regulations.py      # One-time Qdrant seeding
├── infra/
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Supported Contract Types

| Type | Mandatory Clauses |
|------|-------------------|
| NDA | confidentiality, governing_law, termination, dispute_resolution |
| ServiceAgreement | payment, liability, termination, governing_law, dispute_resolution, IP, data_protection |
| EmploymentContract | payment, termination, governing_law, non_compete, confidentiality, data_protection |

## Pre-seeded EU Regulations

| Regulation | Topic |
|------------|-------|
| GDPR (32016R0679) | Data protection |
| Directive 2011/7/EU | Late payments |
| Directive 86/653/EEC | Commercial agents |
| Directive 93/13/EEC | Unfair contract terms |
| Directive 2019/1152 | Transparent working conditions |

---

## License

MIT
