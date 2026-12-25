# FastAPI Starter

[![CI](https://github.com/abdulrehmanh1678-hub/fastapi-starter/actions/workflows/ci.yml/badge.svg)](https://github.com/abdulrehmanh1678-hub/fastapi-starter/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A production-style REST API template built with **FastAPI**, **SQLAlchemy 2** and **Alembic**. It ships with JWT authentication, role-based access control, a complete CRUD resource with pagination and filtering, structured logging, Docker, and a CI pipeline that tests against both SQLite and PostgreSQL.

Use it as the starting point for a new backend, or as a reference for how the pieces fit together.

## Features

- **Auth:** register, login (OAuth2 password flow), refresh tokens, sign out everywhere, password change, bcrypt hashing, short-lived access tokens
- **Roles:** `user` and `admin`, enforced with a reusable `require_role(...)` dependency
- **Tasks resource:** full CRUD with pagination, filtering (status, priority, due date range, text search), sorting and per-user ownership
- **Admin endpoints:** list, filter and manage users
- **Database:** SQLAlchemy 2 typed models, Alembic migrations, SQLite by default and PostgreSQL through one env var
- **Config:** Pydantic Settings reading from environment variables or `.env`
- **Observability:** structured logs (key=value in development, JSON in production), request timing, liveness and readiness probes, and a request ID that leads from an error response to its traceback in the log
- **Quality:** 82 tests at 99% coverage, ruff lint and format, GitHub Actions on Python 3.12 and 3.13 against SQLite and PostgreSQL
- **Deploy:** multi-stage Dockerfile running as a non-root user, health check, docker-compose with PostgreSQL, migrations applied on start

## Quick start

### With Docker (PostgreSQL)

```bash
git clone https://github.com/abdulrehmanh1678-hub/fastapi-starter.git
cd fastapi-starter
docker compose up --build
```

The API is at http://localhost:8000 and interactive docs at http://localhost:8000/docs.

To create an admin on first start, set `FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD` before running compose.

### Locally (SQLite)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # then set SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

## Configuration

All settings come from environment variables (or `.env`). See [`.env.example`](.env.example).

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./app.db` | Any SQLAlchemy URL, e.g. `postgresql+psycopg2://user:pass@host/db` |
| `SECRET_KEY` | dev placeholder | Signs JWTs. With `ENVIRONMENT=production` the app doesn't start until it is your own |
| `ENVIRONMENT` | `development` | `development`, `test` or `production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_MINUTES` | `10080` | Refresh token lifetime (7 days) |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed browser origins (JSON list) |
| `LOG_LEVEL` / `LOG_JSON` | `INFO` / `false` | Log verbosity and format |
| `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` | unset | Create an admin on startup if both are set |

## API overview

All endpoints except health checks live under `/api/v1`. Full schema at `/docs` (Swagger) or `/redoc`.

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/health` | none | Liveness probe |
| GET | `/health/ready` | none | Readiness probe (checks the database) |
| POST | `/auth/register` | none | Create an account |
| POST | `/auth/login` | none | Get an access and refresh token (form: `username`, `password`) |
| POST | `/auth/refresh` | none | Exchange a refresh token for a new pair |
| GET | `/auth/me` | user | Current user |
| POST | `/auth/password` | user | Change your password, sign out everywhere else, get a new pair |
| POST | `/auth/logout` | user | Sign out on every device |
| PATCH | `/users/me` | user | Update your name |
| GET | `/users` | admin | List users, filter by `role` and `is_active` |
| GET / PATCH | `/users/{id}` | admin | View a user, change role or active status |
| GET | `/tasks` | user | List your tasks (admins see all) |
| POST | `/tasks` | user | Create a task |
| GET / PATCH / DELETE | `/tasks/{id}` | owner or admin | Read, partially update or delete a task |

### Listing tasks

`GET /api/v1/tasks` supports:

- `page`, `size` (1 to 100)
- `status` (`todo`, `in_progress`, `done`), `priority` (`low`, `medium`, `high`)
- `q`: case-insensitive search across title and description
- `due_before`, `due_after`: ISO dates
- `owner_id`: admins only
- `sort`: `created_at`, `due_date`, `priority` or `title`, with a leading `-` for descending

Responses are paginated:

```json
{ "items": [ ... ], "total": 42, "page": 1, "size": 20, "pages": 3 }
```

### Example session

```bash
curl -X POST localhost:8000/api/v1/auth/register \
  -H 'content-type: application/json' \
  -d '{"email":"me@example.com","password":"a-strong-password"}'

TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login \
  -d 'username=me@example.com&password=a-strong-password' | jq -r .access_token)

curl -X POST localhost:8000/api/v1/tasks -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"title":"Ship v1","priority":"high"}'

curl "localhost:8000/api/v1/tasks?priority=high&sort=-created_at" -H "Authorization: Bearer $TOKEN"
```

## Architecture

```
app/
├── main.py            # App factory: middleware, error handlers, routers, startup
├── core/              # Cross-cutting concerns
│   ├── config.py      # Pydantic Settings
│   ├── security.py    # bcrypt hashing, JWT create/decode
│   ├── logging.py     # JSON and key=value formatters
│   └── exceptions.py  # Domain errors mapped to HTTP responses
├── db/                # Declarative base, naming conventions, engine and session
├── models/            # SQLAlchemy ORM models (User, Task)
├── schemas/           # Pydantic request/response models
├── services/          # Business logic, independent of HTTP
└── api/
    ├── deps.py        # DB session, current user, role checks
    ├── router.py      # Mounts versioned routers
    └── routes/        # Thin HTTP handlers
alembic/               # Migrations
tests/                 # pytest suite
```

Requests flow through three layers:

1. **Routes** (`api/routes`) handle HTTP only: parse input with Pydantic, call a service, return a schema.
2. **Services** (`services`) hold the business rules, such as ownership checks, uniqueness and pagination. They raise domain errors (`NotFoundError`, `ConflictError`) rather than HTTP exceptions, so they can be reused from scripts or background jobs.
3. **Models** (`models`) define the schema. Alembic migrations are generated from them.

Some design choices worth noting:

- **Ownership returns 404, not 403.** A user asking for someone else's task gets "not found", so IDs can't be probed.
- **Typed tokens.** Access and refresh tokens carry a `type` claim, so a refresh token can't be used as an access token and vice versa.
- **Tokens can be called back.** Each user has a `token_version`, and each token carries the one it was issued under. Signing out or changing the password raises it, so stolen tokens stop working at once, not when they expire. It costs no extra query, because the user is loaded for every request anyway. The price is that signing out ends all of a user's sessions, not one.
- **Bad input stops at the schemas.** Limits on numbers, text and nulls live in `app/schemas/common.py`, because SQLite and PostgreSQL each fail in their own way on input that they can't hold.
- **Both databases give the same answers.** Priorities sort by meaning, tasks with no due date come last, and `%` in a search is a percent sign, on SQLite as on PostgreSQL.
- **Constraint naming conventions** keep Alembic migrations portable between SQLite and PostgreSQL.
- **The app factory** (`create_app`) makes it easy to build isolated app instances in tests.

## Development

```bash
make test       # pytest with coverage
make lint       # ruff check and format check
make format     # auto-fix
make revision m="add projects table"   # new migration from model changes
make migrate    # apply migrations
```

Run the test suite against PostgreSQL by pointing `TEST_DATABASE_URL` at an empty database:

```bash
TEST_DATABASE_URL=postgresql+psycopg2://app:app@localhost:5432/app_test pytest
```

### Adding a new resource

1. Add a model in `app/models/` and import it in `app/models/__init__.py`.
2. Run `make revision m="add <thing>"` and review the generated migration.
3. Add schemas in `app/schemas/`, a service in `app/services/` and routes in `app/api/routes/`.
4. Register the router in `app/api/router.py` and add tests.

## Deployment notes

- Set your own `SECRET_KEY` and `ENVIRONMENT=production`. The app refuses to start in production with a key from this repository.
- Set `LOG_JSON=true` so logs can be ingested by your log platform.
- The container runs `alembic upgrade head` before starting, so migrations apply on every deploy.
- Put the app behind HTTPS (a reverse proxy or your platform's load balancer).
- Limit how often one address can try to log in, at the proxy. The app itself doesn't count attempts.

## License

[MIT](LICENSE)
