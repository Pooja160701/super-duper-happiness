# Phase 1 — Foundation and Core Platform

**Objective**: Set up the infrastructure and application architecture required by the RAG platform.

## Step 1. Create and activate the environment

From Git Bash:

```bash
python -m venv .venv

source .venv/Scripts/activate

python --version
```

The project supports Python 3.11 and 3.12.

## Step 2. Install dependencies

```bash
python -m pip install --upgrade pip

pip install -e ".[dev]"
```

## Step 3. Configure environment variables

```bash
cp .env.example .env
```

Configure your own OpenAI key and local settings in .env.

**Important**:
- Do not commit .env.
- Do not use development authentication in production.
- Configure OIDC issuer, audience and JWKS for production.
- Replace default object-storage credentials before deployment.

## Step 4. Start infrastructure

```bash
docker compose up -d --build
```

Check running containers:

```bash
docker compose ps
```

Check logs:

```bash
docker compose logs -f api
```

Services:

| Service | Local Address |
|---|---|
| API | `http://localhost:8000` |
| API Documentation | `http://localhost:8000/docs` |
| Web Application | `http://localhost:5173` |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |
| Object Storage | `localhost:9000` |
| Storage Console | `http://localhost:9001` |

## Step 5. Verify application health

```bash
curl http://localhost:8000/health
curl http://localhost:8000/health/ready
```

Expected readiness response:

```
{
  "status": "ready",
  "database": "ok"
}
```

The readiness endpoint verifies database connectivity. It does not by itself prove Redis and object storage are healthy.

## Step 6. Verify database and persistent storage

```bash
docker compose exec db pg_isready -U regulasense -d regulasense

docker compose exec redis redis-cli ping
```

Expected Redis response:

```
PONG
```

The Compose file defines named persistent volumes:
- pgdata
- miniodata

Do not run docker compose down -v during normal development. That command removes named volumes and can destroy your database and stored documents.

## Phase 1 completion checklist
- [x] FastAPI starts.
- [x] PostgreSQL connects.
- [x] pgvector is available.
- [x] Redis runs.
- [x] Object storage runs.
- [x] Docker Compose starts the services.
- [x] Centralized environment settings exist.
- [x] API health and readiness work.
- [x] Explicitly test that database and stored files survive container recreation.

---
