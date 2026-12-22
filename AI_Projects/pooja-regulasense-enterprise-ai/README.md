# Pooja RegulaSense Enterprise AI

An enterprise-oriented regulatory document intelligence platform combining document ingestion, hybrid retrieval, AI-assisted question answering, document version comparison, and human-in-the-loop governance.

---

## Core capabilities

- PDF ingestion and document version tracking.
- Text extraction, document chunking, and metadata storage.
- PostgreSQL with pgvector for semantic retrieval.
- Lexical and semantic hybrid retrieval using Reciprocal Rank Fusion.
- AI-assisted answers grounded in retrieved document passages.
- Source citations with document, version, and page information.
- Unsupported-question abstention and human-review signalling.
- Tenant-scoped document, search, approval, and audit operations.
- Text-level comparison between document versions.
- React-based web interface.

---

## Architecture

```text
                 React Web Application
                         |
                         v
                    FastAPI API
                         |
          +--------------+--------------+
          |              |              |
          v              v              v
      Document       Hybrid Search    Governance
      Ingestion      and Answering    and Audit
          |              |
          v              v
      PDF Parsing    Embedding Service
          |              |
          +-------+------+
                  |
                  v
          PostgreSQL + pgvector
                  |
          +-------+-------+
          |               |
          v               v
       Redis        Object Storage
```

---

## **Technology stack**

| Layer          | Technologies                       |
| -------------- | ---------------------------------- |
| Backend        | Python, FastAPI                    |
| Frontend       | React, TypeScript, Vite            |
| Database       | PostgreSQL                         |
| Vector search  | pgvector                           |
| Cache          | Redis                              |
| Object storage | Silo-compatible object storage     |
| AI             | OpenAI API                         |
| Retrieval      | Lexical search, vector search, RRF |
| Testing        | Pytest                             |
| Linting        | Ruff                               |
| Infrastructure | Docker Compose                     |

---

## **Local setup**

1. Create and activate a Python virtual environment.
2. Install the project dependencies.
3. Configure the environment variables using `.env.example`.
4. Start the infrastructure:

```
docker compose up -d --build
```

5. Apply the Phase 2 database migration if it has not already been applied:

```
python scripts/apply_phase2_migration.py
```

6. Backfill embeddings:

```
docker compose exec api python scripts/backfill_embeddings.py --batch-size 32
```

7. Open the application:

- Web: [http://localhost:5173](http://localhost:5173?utm_source=chatgpt.com)
- API health: [http://localhost:8000/health](http://localhost:8000/health?utm_source=chatgpt.com)
- API documentation: [http://localhost:8000/docs](http://localhost:8000/docs?utm_source=chatgpt.com)

Use the configured authentication token for protected API operations.

---

## **Main API capabilities**

| Endpoint                    | Purpose                               |
| --------------------------- | ------------------------------------- |
| GET /health                 | Service health                        |
| GET /v1/me                  | Authenticated user and tenant context |
| POST /v1/documents          | Upload and ingest a PDF               |
| GET /v1/documents           | List tenant documents                 |
| GET /v1/search              | Search indexed passages               |
| POST /v1/answers            | Generate evidence-grounded answers    |
| GET /v1/documents//versions | List document versions                |
| GET /v1/documents//compare  | Compare document versions             |
| GET /v1/documents//content  | Retrieve document content             |
| GET /v1/approvals           | List approval requests                |
| GET /v1/audit-events        | List audit events                     |

See the live OpenAPI specification for request and response schemas.

---

## **Testing**

Run from the activated project virtual environment:

```
python -m compileall -q src/regulasense
python -m pytest -q
ruff check src tests
cd apps/web && npm run build
```

---

## **Documentation**

- [Phase 2 implementation and validation](https://docs/PHASE2.md?utm_source=chatgpt.com)
- [Security and tenant isolation](https://docs/SECURITY_AND_TENANCY.md?utm_source=chatgpt.com)

---

## **Important limitations**

- AI-generated answers are research assistance, not legal determinations.
- Citation validation is structural; semantic entailment is not independently guaranteed.
- Version comparison is text-level and may be affected by PDF extraction and reflow.
- Scanned pages without usable OCR text cannot be compared reliably.
- Tenant filtering and authentication have been inspected in the implementation,\
  but a complete two-tenant adversarial isolation test remains outstanding.
- Production deployment requires production-grade identity configuration,\
  secrets management, monitoring, backups, and security testing.

---

## **Project status**

Phase 2 implementation and local validation have passed. See the Phase 2\
document for the exact validation results and outstanding production checks.\
EOF

---