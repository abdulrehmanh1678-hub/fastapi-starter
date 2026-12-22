.PHONY: install dev test lint format migrate revision up down

install:
	pip install -r requirements-dev.txt

dev:
	uvicorn app.main:app --reload

test:
	pytest --cov=app

lint:
	ruff check . && ruff format --check .

format:
	ruff check --fix . && ruff format .

migrate:
	alembic upgrade head

revision:
	alembic revision --autogenerate -m "$(m)"

up:
	docker compose up --build

down:
	docker compose down
