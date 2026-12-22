# Task Management API

A REST API for managing users and tasks, built with FastAPI and PostgreSQL.

> **Status:** the database connection and migration tooling are in place, but there are no tables yet. The API currently exposes only a health check. Users and tasks are added in later steps.

## Requirements

- Python 3.13 (see `.python-version`)
- Docker with Docker Compose, used only to run PostgreSQL 18

## Setup

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # local development values; change the password if you like
docker compose up -d --wait   # starts PostgreSQL and waits until it is healthy
alembic upgrade head          # applies database migrations
```

`requirements.txt` holds the runtime dependencies and `requirements-dev.txt` adds the test and lint tools. All versions are pinned.

### Database

`docker-compose.yml` runs one PostgreSQL 18 container with two databases:

- `taskdb` (`POSTGRES_DB`) for the running app
- `taskdb_test` (`<POSTGRES_DB>_test`) for the test suite, created by [`docker/postgres/init/01-create-test-database.sh`](docker/postgres/init/01-create-test-database.sh)

The init script runs only when the data volume is first created. To start again from an empty database, remove the volume:

```bash
docker compose down -v        # deletes all local data
docker compose up -d --wait
```

The container is published on host port 5433, so it does not clash with a PostgreSQL server already installed on 5432. Change `POSTGRES_PORT`, and the port in both URLs, to use a different one.

## Environment variables

Settings are read from environment variables, or from a `.env` file in the project root. See [`.env.example`](.env.example).

| Variable            | Required | Used by        | Description                                                                 |
| ------------------- | -------- | -------------- | --------------------------------------------------------------------------- |
| `APP_NAME`          | No       | App            | Title shown in the OpenAPI docs. Default `Task Management API`.             |
| `DATABASE_URL`      | Yes      | App, Alembic   | SQLAlchemy URL, e.g. `postgresql+psycopg://user:password@localhost:5433/taskdb`. |
| `TEST_DATABASE_URL` | For tests | Test suite    | Test database URL. Its database name must end in `_test`, because tests delete data in it. |
| `POSTGRES_USER`     | For Docker | Docker Compose | Database user created in the container.                                   |
| `POSTGRES_PASSWORD` | For Docker | Docker Compose | Password for that user. Local development only.                           |
| `POSTGRES_DB`       | For Docker | Docker Compose | Main database name. The test database is this name plus `_test`.          |
| `POSTGRES_PORT`     | No       | Docker Compose | Host port for the container. Default `5433`.                                |

The app fails to start if `DATABASE_URL` is missing, rather than guessing a database.

## Running the API

```bash
uvicorn app.main:app --reload
```

The API listens on http://127.0.0.1:8000. Interactive docs are at http://127.0.0.1:8000/docs.

## Endpoints

| Method | Path      | Description    | Success response       |
| ------ | --------- | -------------- | ---------------------- |
| GET    | `/health` | Liveness check | `200 {"status": "ok"}` |

```bash
curl http://127.0.0.1:8000/health
```

`/health` reports only that the process is up. It does not check the database.

## Migrations

Migrations live in [`migrations/`](migrations/) and are managed with Alembic. The database URL comes from `DATABASE_URL`, not from `alembic.ini`.

```bash
alembic upgrade head                          # apply all migrations
alembic downgrade -1                          # undo the latest migration
alembic current                               # show the applied revision
alembic revision --autogenerate -m "message"  # create a migration from model changes
```

New migration files are linted and formatted with Ruff automatically.

## Tests

The tests need PostgreSQL running (`docker compose up -d --wait`) and `TEST_DATABASE_URL` set. They never use `DATABASE_URL`'s database.

```bash
pytest --cov                 # full run with coverage report; fails below 90%
pytest                       # quick run without coverage
```

The test session applies all migrations to the test database before the first test runs.

Tests are organised as:

- `tests/api/`: HTTP tests through FastAPI's `TestClient`
- `tests/db/`: tests against the PostgreSQL test database
- `tests/unit/`: tests that need no database

Warnings are treated as errors, so deprecated API usage fails the test run.

## Linting and formatting

```bash
ruff check .                 # lint
ruff format --check .        # check formatting
ruff format .                # apply formatting
```

## Continuous integration

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push to `dev` and `main`, and on pull requests targeting `dev` or `main`. It uses the Python version from `.python-version` and a PostgreSQL 18 service container with a health check. The database credentials are throwaway values that exist only inside the CI job.

The steps run in this order:

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
createdb taskdb_test         # inside the service container
alembic upgrade head
pytest --cov
```

Any failing step fails the workflow, including coverage below 90%. When a newer commit is pushed, older runs are cancelled on `dev` and pull requests, but never on `main`.

## Project structure

```
.github/workflows/ci.yml  # CI pipeline
app/
  main.py                 # app factory and router registration
  core/config.py          # settings loaded from environment variables
  db/base.py              # SQLAlchemy declarative base and constraint naming
  db/session.py           # engine and per-request session dependency
  api/                    # route handlers
  schemas/                # Pydantic request and response models
migrations/               # Alembic environment and migration scripts
docker/postgres/init/     # scripts run when the database volume is created
docker-compose.yml        # local PostgreSQL
tests/
  conftest.py             # test database, migrations and client fixtures
  api/                    # endpoint tests
  db/                     # database tests
  unit/                   # tests that need no database
```
