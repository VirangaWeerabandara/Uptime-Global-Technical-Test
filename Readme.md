# Task Management API

A REST API for managing users and tasks, built with FastAPI.

> **Status:** project scaffold. The API currently exposes only a health check. Users, tasks and the database are added in later steps.

## Requirements

- Python 3.13 (see `.python-version`)

## Setup

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

`requirements.txt` holds the runtime dependencies and `requirements-dev.txt` adds the test and lint tools. All versions are pinned.

## Environment variables

Settings are read from environment variables, or from a `.env` file in the project root.

| Variable   | Default               | Description                           |
| ---------- | --------------------- | ------------------------------------- |
| `APP_NAME` | `Task Management API` | Title shown in the OpenAPI docs.      |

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

## Tests

```bash
pytest --cov                 # full run with coverage report; fails below 90%
pytest                       # quick run without coverage
```

Tests are organised as:

- `tests/api/`: HTTP tests through FastAPI's `TestClient`
- `tests/unit/`: tests that need no running server or database

Warnings are treated as errors, so deprecated API usage fails the test run.

## Linting and formatting

```bash
ruff check .                 # lint
ruff format --check .        # check formatting
ruff format .                # apply formatting
```

## Continuous integration

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push to `dev` and `main`, and on pull requests targeting `dev` or `main`. It uses the Python version from `.python-version` and runs the same commands as above, in this order:

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest --cov
```

Any failing step fails the workflow, including coverage below 90%. When a newer commit is pushed, older runs are cancelled on `dev` and pull requests, but never on `main`.

## Project structure

```
.github/workflows/ci.yml  # CI pipeline
app/
  main.py                 # app factory and router registration
  core/config.py          # settings loaded from environment variables
  api/                    # route handlers
  schemas/                # Pydantic request and response models
tests/
  api/                    # endpoint tests
  unit/                   # tests that need no database
```
