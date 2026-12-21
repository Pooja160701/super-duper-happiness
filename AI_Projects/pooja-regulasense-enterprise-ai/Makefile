.PHONY: up down logs test lint
up:
	cp -n .env.example .env || true
	docker compose up --build -d
down:
	docker compose down
logs:
	docker compose logs -f api
test:
	python -m pytest -q
lint:
	ruff check src tests
