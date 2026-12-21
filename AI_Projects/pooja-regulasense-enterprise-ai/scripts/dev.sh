#!/usr/bin/env bash
set -euo pipefail
if [[ ! -f .env ]]; then cp .env.example .env; echo "Created .env; review local-only credentials."; fi
docker compose up --build -d
echo "API: http://localhost:8000/docs"
echo "Local dev bearer token is configured in .env (never use in production)."
